"""End-to-end test of the Inception flow with the model mocked.

    cd backend && python -m pytest -q

Uses a throw-away SQLite database. The model is replaced by a fake that writes one sentence
from the facts, so the test is free, fast and repeatable. A real-model run is in docs/TESTING.md.
"""
import os
import sys
import tempfile
from pathlib import Path

TMP = Path(tempfile.mkdtemp())
os.environ["DATABASE_URL"] = f"sqlite:///{TMP / 'test.sqlite'}"
os.environ["STORAGE_DIR"] = str(TMP / "storage")
os.environ["ADMIN_PASSWORD"] = "admin-pass-123"
os.environ["OPENROUTER_API_KEY"] = "test"
sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from app.agent import llm, validator  # noqa: E402


def fake_call_json(db, messages, purpose, project_id=None, model=None, max_tokens=0, retries=0):
    import json
    user = json.loads(messages[1]["content"]) if messages[1]["content"].startswith("{") else {}
    facts = user.get("FACTS", {})
    nums = [v for v in facts.values() if isinstance(v, (int, float)) and not isinstance(v, bool)]
    text = f"The {user.get('section', 'section')} was reviewed from the reconnaissance data."
    if nums:
        text += f" The value recorded is {nums[0]}."
    if purpose == "background:bad":
        text += " It is 999 km long."
    return {"paragraphs": [text], "missing": []}


@pytest.fixture(scope="module")
def client():
    from app.agent import inception
    inception.call_json = fake_call_json
    from app.main import app
    with TestClient(app) as c:
        r = c.post("/api/auth/login", json={"email": "admin@geoapp.in", "password": "admin-pass-123"})
        assert r.status_code == 200, r.text
        yield c


def test_validator_catches_invented_numbers():
    facts = {"length_km": 20.0, "junctions": 4, "poor": ["12+500 to 13+000"]}
    assert validator.validate("The road is 20 km long with 4 junctions.", facts)["ok"]
    assert validator.validate("Poor from 12+500 to 13+000.", facts)["ok"]
    bad = validator.validate("The road is 25 km long.", facts)
    assert not bad["ok"] and "25" in bad["bad_numbers"]
    assert not validator.validate("As in Mokokchung, the road is 20 km.", facts)["ok"]
    assert validator.validate("Designed as per IRC:SP:73-2018 for 20 km.", facts)["ok"]


def test_whole_flow(client):
    from app.demo import create_demo
    pid = create_demo()
    assert pid
    # checks gate passes on the demo data
    chk = client.get(f"/api/projects/{pid}/checks").json()
    assert chk["ok"], chk["issues"]
    # break coverage -> gate closes
    rows = client.get(f"/api/projects/{pid}/data/T04").json()["rows"]
    r = client.put(f"/api/projects/{pid}/data/T04", json={"rows": rows[:-1]})
    assert r.status_code == 200
    chk = client.get(f"/api/projects/{pid}/checks").json()
    assert not chk["ok"] and any("gap" in i["message"] for i in chk["issues"])
    assert client.post(f"/api/projects/{pid}/reports", json={"report_type": "inception"}).status_code == 400
    client.put(f"/api/projects/{pid}/data/T04", json={"rows": rows})
    # generate
    r = client.post(f"/api/projects/{pid}/reports", json={"report_type": "inception"})
    assert r.status_code == 200, r.text
    rid, jid = r.json()["report_id"], r.json()["job_id"]
    from app.worker import run_job
    run_job(jid)
    job = client.get(f"/api/jobs/{jid}").json()
    assert job["status"] == "done", job
    rep = client.get(f"/api/reports/{rid}").json()
    assert rep["status"] == "in_review"
    assert len(rep["drafts"]) > 50
    pav = next(d for d in rep["drafts"] if d["key"] == "pavement")
    full = client.get(f"/api/drafts/{pav['id']}").json()
    assert full["facts"]["increasing_direction_km"], "facts stored with the draft"
    assert any(b["type"] == "table" for b in full["blocks"])
    # approve every non-approved section, then DGM gate
    for d in rep["drafts"]:
        if d["status"] != "approved":
            x = client.post(f"/api/drafts/{d['id']}/review", json={"decision": "approve"})
            if x.status_code == 400:   # validator problem: fix the text like a reviewer would
                client.put(f"/api/drafts/{d['id']}", json={"text": "Reviewed and corrected by the engineer."})
                x = client.post(f"/api/drafts/{d['id']}/review", json={"decision": "approve"})
            assert x.status_code == 200, x.text
    r = client.post(f"/api/reports/{rid}/to-dgm")
    assert r.status_code == 200, r.text
    from app.db import SessionLocal
    from app.models import Job
    db = SessionLocal()
    for j in db.query(Job).filter(Job.status == "queued").all():
        run_job(j.id)
    db.close()
    assert client.post(f"/api/reports/{rid}/dgm", json={"decision": "approve"}).status_code == 200
    d = client.get(f"/api/reports/{rid}/docx")
    assert d.status_code == 200 and len(d.content) > 10_000
    (TMP / "inception_test.docx").write_bytes(d.content)
    print("docx written to", TMP / "inception_test.docx")
    # submission recorded by a person
    r = client.post(f"/api/reports/{rid}/submitted", json={"letter_no": "GDRPL/DEMO/001"})
    assert r.json()["status"] == "submitted"


def test_role_bots_and_handover(client):
    from app.agent.bots import run_bots
    from app.db import SessionLocal
    db = SessionLocal()
    res = run_bots(db)
    db.close()
    assert res["projects"] >= 1
    roles = client.get("/api/roles").json()
    la = next(r for r in roles if r["code"] == "LA")
    users = client.get("/api/users").json()
    new = next(u for u in users if la["holder"] and u["id"] != la["holder"]["id"])
    r = client.post("/api/roles/LA/handover", json={"user_id": new["id"], "note": "test"})
    assert r.status_code == 200
    roles = client.get("/api/roles").json()
    la2 = next(r for r in roles if r["code"] == "LA")
    assert la2["holder"]["id"] == new["id"] and la2["history"]


def test_excel_roundtrip(client):
    projects = client.get("/api/projects").json()
    pid = projects[0]["id"]
    wb = client.get(f"/api/projects/{pid}/workbook")
    assert wb.status_code == 200
    before = client.get(f"/api/projects/{pid}/data").json()["counts"]
    r = client.post(f"/api/projects/{pid}/workbook", files={"file": ("x.xlsx", wb.content)})
    assert r.status_code == 200, r.text
    after = client.get(f"/api/projects/{pid}/data").json()["counts"]
    assert before == after


def test_stage_reports(client):
    """Every stage 2-8 report and the MPR: checks gate, generation, numbers from code, Word file."""
    from app.agent import builder
    from app.db import SessionLocal
    from app.models import Report
    from app.worker import run_job
    types = {t["key"] for t in client.get("/api/report-types").json()}
    assert {"alignment", "feasibility", "la1", "dpr", "schedules", "la2", "award", "possession", "mpr"} <= types
    pid = next(p["id"] for p in client.get("/api/projects").json() if p["short_name"] == "DEMO road")
    for rt in ["alignment", "feasibility", "la1", "dpr", "schedules", "la2", "award", "possession", "mpr"]:
        chk = client.get(f"/api/projects/{pid}/checks?report_type={rt}").json()
        assert chk["ok"], (rt, chk["issues"])
        r = client.post(f"/api/projects/{pid}/reports", json={"report_type": rt})
        assert r.status_code == 200, (rt, r.text)
        rid = r.json()["report_id"]
        run_job(r.json()["job_id"])
        rep = client.get(f"/api/reports/{rid}").json()
        assert rep["status"] == "in_review", (rt, rep["status"])
        failed = [d["title"] for d in rep["drafts"] if d["status"] == "failed"]
        assert not failed, (rt, failed)
        db = SessionLocal()
        path = builder.build(db, db.get(Report, rid))
        db.close()
        assert Path(path).stat().st_size > 5_000, rt
    # code-computed numbers
    rep = next(x for x in client.get(f"/api/projects/{pid}/reports").json() if x["report_type"] == "feasibility")
    drafts = client.get(f"/api/reports/{rep['id']}").json()["drafts"]
    cap = client.get(f"/api/drafts/{next(d['id'] for d in drafts if d['key'] == 'capacity')}").json()
    need = cap["facts"]["lane_requirement"]
    assert need and need[0]["horizon_aadt_pcu"] > 14091   # 13420 x 1.05 grown for 20 years
    cost = client.get(f"/api/drafts/{next(d['id'] for d in drafts if d['key'] == 'cost')}").json()
    assert cost["facts"]["total_project_cost_cr"] == 369.12   # 298.7 + 42.6 + 6.8 + 3.1 + 8.96 + 8.96
    assert "369.12" in cost["text"]
    rep = next(x for x in client.get(f"/api/projects/{pid}/reports").json() if x["report_type"] == "award")
    drafts = client.get(f"/api/reports/{rep['id']}").json()["drafts"]
    aw = client.get(f"/api/drafts/{next(d['id'] for d in drafts if d['key'] == 'award_table')}").json()
    assert aw["facts"]["villages_awarded"] == 2 and aw["facts"]["award_amount_cr"] == 21.7
    # the award gate closes when no village has an award date
    rows = client.get(f"/api/projects/{pid}/data/LAVILLAGE").json()["rows"]
    stripped = [{**r, "values": {**r["values"], "award_date": ""}} for r in rows]
    assert client.put(f"/api/projects/{pid}/data/LAVILLAGE", json={"rows": stripped}).status_code == 200
    chk = client.get(f"/api/projects/{pid}/checks?report_type=award").json()
    assert not chk["ok"]
    client.put(f"/api/projects/{pid}/data/LAVILLAGE", json={"rows": rows})
