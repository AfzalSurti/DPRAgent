"""Direct inputs: read an uploaded document and copy what it says into the data tables.

specs/source_documents.yaml lists, per report, the document types offered by default (RFP, work order,
IRC manual, KMZ, team list, ...) and which tables and project fields each may fill. A project can add
its own types, change the tables a type fills, or hide a default type (stored in project.extra).

The same rule as the reports: code computes numbers, the model reads words.
- The model copies values that are written in the document. It must not guess or compute anything.
- Every number it returns is looked up in the document text; any it cannot find is flagged for a person.
- For a KMZ the chainage of every marked point is worked out by code from the coordinates along the
  alignment; the model only says what the point is (a junction, a culvert, ...) and copies its label.
- Project details are filled only where they are still empty: a person's entry is never overwritten.
- Reading a document again replaces the rows it made before, and never touches rows a person typed.
"""
import json
import math
import re
import uuid
import zipfile
import xml.etree.ElementTree as ET
from datetime import date, datetime
from functools import lru_cache
from pathlib import Path

import yaml
from sqlalchemy.orm import Session

from ..config import SPECS_DIR
from ..models import DataRow, InboxItem, Project, RfpDocument, SourceDocument
from .forms import FORMS, fmt_km, normalise_row, parse_km
from .llm import call_json
from .reports_registry import report_forms
from .validator import NUM, _num_values

MAX_CHARS = 200_000
MAX_FEATURES = 1500

# project fields a document may fill: label and type
PROJECT_FIELDS = {
    "name": ("Name of work", "text"), "short_name": ("Short name", "text"), "job_no": ("Job number", "text"),
    "road_no": ("Road number", "text"), "client": ("Client", "text"), "client_office": ("Client office / division officer", "text"),
    "division": ("Division", "text"), "state": ("State", "text"), "districts": ("Districts", "text"),
    "start_point": ("Start point (place)", "text"), "end_point": ("End point (place)", "text"),
    "start_ch": ("Start chainage (km)", "km"), "end_ch": ("End chainage (km)", "km"),
    "configuration": ("Proposed configuration (e.g. 2-lane with paved shoulders)", "text"),
    "mode": ("Mode (EPC / HAM / BOT)", "text"), "loa_date": ("LOA date", "date"),
    "agreement_date": ("Agreement date", "date"), "start_date": ("Date of commencement", "date"),
    "duration_days": ("Duration (days)", "int"),
}


# ---------------- document types ----------------

@lru_cache
def _spec() -> dict:
    return yaml.safe_load((SPECS_DIR / "source_documents.yaml").read_text(encoding="utf-8"))["reports"] or {}


def doc_types(project: Project, report_type: str, include_hidden=False) -> list[dict]:
    """The default types for the report, with this project's changes and its own added types."""
    own = ((project.extra or {}).get("source_types") or {}).get(report_type) or []
    by_key = {t["key"]: t for t in own}
    out = []
    for t in _spec().get(report_type) or []:
        merged = {"reader": "text", "accept": ".pdf,.docx,.xlsx", "project": [], "forms": [], **t, "custom": False}
        merged.update({k: v for k, v in (by_key.get(t["key"]) or {}).items() if k not in ("key", "custom")})
        out.append(merged)
    defaults = {t["key"] for t in out}
    for t in own:
        if t["key"] not in defaults:
            out.append({"reader": "text", "accept": ".pdf,.docx,.xlsx,.kmz,.kml", "project": [], "forms": [], "hint": "", **t, "custom": True})
    return out if include_hidden else [t for t in out if not t.get("hidden")]


def find_type(project: Project, report_type: str, key: str) -> dict | None:
    return next((t for t in doc_types(project, report_type, include_hidden=True) if t["key"] == key), None)


def targets(project: Project, report_type: str, dtype: dict) -> tuple[list[str], list[str]]:
    """Tables and project fields the agent may fill from this type. An added type that names no
    tables may fill any table the report uses, and any project field."""
    forms = [f for f in (dtype.get("forms") or []) if f in FORMS]
    fields = [f for f in (dtype.get("project") or []) if f in PROJECT_FIELDS]
    if dtype.get("custom") and not forms:
        forms = report_forms(report_type)
        fields = fields or list(PROJECT_FIELDS)
    return forms, fields


def add_type(project: Project, report_type: str, name: str, hint: str = "", forms=None, reader: str = "text") -> dict:
    key = "custom_" + re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:30] + "_" + uuid.uuid4().hex[:4]
    t = {"key": key, "name": name.strip(), "hint": hint.strip(), "forms": [f for f in (forms or []) if f in FORMS],
         "reader": "kmz" if reader == "kmz" else "text"}
    _save_own(project, report_type, lambda own: own + [t])
    return t


def change_type(project: Project, report_type: str, key: str, changes: dict):
    """Rename an added type, change the tables any type fills, or hide/show a default type."""
    allowed = {k: v for k, v in changes.items() if k in ("name", "hint", "forms", "project", "hidden")}
    if "forms" in allowed:
        allowed["forms"] = [f for f in allowed["forms"] or [] if f in FORMS]
    if "project" in allowed:
        allowed["project"] = [f for f in allowed["project"] or [] if f in PROJECT_FIELDS]

    def upd(own):
        for t in own:
            if t["key"] == key:
                t.update(allowed)
                return own
        return own + [{"key": key, **allowed}]
    _save_own(project, report_type, upd)


def remove_type(project: Project, report_type: str, key: str):
    """An added type is removed; a default type is hidden for this project."""
    if any(t["key"] == key for t in _spec().get(report_type) or []):
        change_type(project, report_type, key, {"hidden": True})
    else:
        _save_own(project, report_type, lambda own: [t for t in own if t["key"] != key])


def _save_own(project: Project, report_type: str, fn):
    extra = dict(project.extra or {})
    st = dict(extra.get("source_types") or {})
    st[report_type] = fn([dict(t) for t in st.get(report_type) or []])
    extra["source_types"] = st
    project.extra = extra   # reassign so the JSON column is saved


# ---------------- reading files ----------------

def read_text(path: str) -> tuple[str, int]:
    """Text of a PDF, Word, Excel or text file, with [page n] / [sheet] markers."""
    ext = Path(path).suffix.lower()
    if ext == ".pdf":
        from .rfp import extract_text
        return extract_text(path)
    if ext == ".docx":
        import docx
        d = docx.Document(path)
        parts = [p.text for p in d.paragraphs if p.text.strip()]
        for ti, t in enumerate(d.tables, 1):
            parts.append(f"\n[table {ti}]")
            for row in t.rows:
                cells = [c.text.strip() for c in row.cells]
                if any(cells):
                    parts.append(" | ".join(cells))
        return "\n".join(parts), max(1, len(parts) // 40)
    if ext in (".xlsx", ".xlsm"):
        import openpyxl
        wb = openpyxl.load_workbook(path, read_only=True, data_only=True)
        parts = []
        for ws in wb.worksheets:
            parts.append(f"\n[sheet {ws.title}]")
            for row in ws.iter_rows(values_only=True):
                cells = ["" if v is None else (v.isoformat()[:10] if isinstance(v, (date, datetime)) else str(v)) for v in row]
                if any(c.strip() for c in cells):
                    parts.append(" | ".join(cells).rstrip(" |"))
        return "\n".join(parts), len(wb.worksheets)
    if ext in (".txt", ".csv"):
        t = Path(path).read_text(encoding="utf-8", errors="replace")
        return t, 1
    raise ValueError(f"Cannot read a {ext or 'file without an extension'} file. Upload a PDF, Word (.docx), Excel (.xlsx) or KMZ file.")


def select_pages(text: str, keywords: list[str], limit: int = MAX_CHARS) -> str:
    """A long document (an IRC manual is 200+ pages) is cut to the pages that mention what the tables need."""
    if len(text) <= limit:
        return text
    pages = re.split(r"(?=\n\[page \d+\])", text)
    if len(pages) < 3:
        return text[:limit]
    kws = [k.lower() for k in keywords if len(k) > 3]
    scored = sorted(range(len(pages)), key=lambda i: -sum(pages[i].lower().count(k) for k in kws))
    keep, size = set(), 0
    for i in scored:
        if size + len(pages[i]) > limit:
            continue
        keep.add(i)
        size += len(pages[i])
    return "".join(pages[i] for i in sorted(keep))


# ---------------- KMZ / KML ----------------

def _strip_ns(root):
    for el in root.iter():
        if isinstance(el.tag, str) and "}" in el.tag:
            el.tag = el.tag.split("}", 1)[1]
    return root


def _coords(text: str):
    out = []
    for tok in (text or "").split():
        parts = tok.split(",")
        if len(parts) >= 2:
            try:
                out.append((float(parts[0]), float(parts[1])))   # lon, lat
            except ValueError:
                pass
    return out


def _clean(s: str) -> str:
    s = re.sub(r"<[^>]+>", " ", s or "")
    return re.sub(r"\s+", " ", s).strip()[:400]


def read_kml(path: str) -> list[dict]:
    """Every placemark: folder path, name, description, geometry kind and coordinates."""
    data = Path(path).read_bytes()
    if zipfile.is_zipfile(path):
        with zipfile.ZipFile(path) as z:
            kml = next((n for n in z.namelist() if n.lower().endswith(".kml")), None)
            if not kml:
                raise ValueError("The KMZ has no .kml file inside")
            data = z.read(kml)
    root = _strip_ns(ET.fromstring(data))
    out = []

    def walk(el, trail):
        for ch in el:
            if ch.tag in ("Document", "Folder"):
                nm = (ch.findtext("name") or "").strip()
                walk(ch, trail + ([nm] if nm else []))
            elif ch.tag == "Placemark":
                desc = _clean(ch.findtext("description") or "")
                ext = "; ".join(f"{d.get('name')}: {(d.findtext('value') or '').strip()}" for d in ch.iter("Data") if d.get("name"))
                ext += "; ".join(f"{d.get('name')}: {(d.text or '').strip()}" for d in ch.iter("SimpleData") if d.get("name"))
                base = {"folder": " / ".join(trail), "name": (ch.findtext("name") or "").strip()[:200],
                        "description": "; ".join(x for x in (desc, _clean(ext)) if x)}
                for g in ch.iter("Point"):
                    c = _coords(g.findtext("coordinates"))
                    if c:
                        out.append({**base, "geom": "point", "coords": c[:1]})
                for g in ch.iter("LineString"):
                    c = _coords(g.findtext("coordinates"))
                    if len(c) >= 2:
                        out.append({**base, "geom": "line", "coords": c})
                for g in ch.iter("Polygon"):
                    ring = g.find(".//outerBoundaryIs//coordinates")
                    c = _coords(ring.text if ring is not None else "")
                    if len(c) >= 3:
                        out.append({**base, "geom": "polygon", "coords": c})
    walk(root, [])
    return out


def _xy(lon, lat, lat0):
    r = 6371008.8
    return math.radians(lon) * r * math.cos(math.radians(lat0)), math.radians(lat) * r


def _line_length_m(coords):
    lat0 = coords[0][1]
    pts = [_xy(lo, la, lat0) for lo, la in coords]
    return sum(math.dist(a, b) for a, b in zip(pts, pts[1:]))


class Alignment:
    """The existing road as a polyline: chainage and side of any point, by projection (metres, local plane)."""

    def __init__(self, coords, start_km: float = 0.0):
        self.lat0 = coords[0][1]
        self.pts = [_xy(lo, la, self.lat0) for lo, la in coords]
        self.cum = [0.0]
        for a, b in zip(self.pts, self.pts[1:]):
            self.cum.append(self.cum[-1] + math.dist(a, b))
        self.start_km = start_km

    @property
    def length_km(self):
        return self.cum[-1] / 1000.0

    def locate(self, lon, lat):
        """(chainage km, offset m, side 'LHS'/'RHS') of the nearest point on the alignment."""
        p = _xy(lon, lat, self.lat0)
        best = None
        for i, (a, b) in enumerate(zip(self.pts, self.pts[1:])):
            dx, dy = b[0] - a[0], b[1] - a[1]
            seg = dx * dx + dy * dy
            t = 0.0 if seg == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / seg))
            q = (a[0] + t * dx, a[1] + t * dy)
            d = math.dist(p, q)
            if best is None or d < best[0]:
                cross = dx * (p[1] - a[1]) - dy * (p[0] - a[0])
                best = (d, self.cum[i] + t * math.sqrt(seg), "LHS" if cross > 0 else "RHS")
        d, along, side = best
        return round(self.start_km + along / 1000.0, 3), round(d, 1), side


def kml_features(placemarks: list[dict], start_km: float = 0.0):
    """Pick the alignment (the longest line, or one in a folder/name saying alignment / centre line / road),
    then give every other placemark a chainage measured along it. Returns (alignment, features, notes)."""
    lines = [p for p in placemarks if p["geom"] == "line"]
    if not lines:
        raise ValueError("The KMZ has no line for the road alignment. Draw the existing road as a path in Google Earth and export again.")
    named = [p for p in lines if re.search(r"align|centre|center|existing road|road|c/l", f"{p['folder']} {p['name']}", re.I)]
    road = max(named or lines, key=lambda p: _line_length_m(p["coords"]))
    al = Alignment(road["coords"], start_km)
    feats = []
    for p in placemarks:
        if p is road:
            continue
        f = {"id": len(feats) + 1, "folder": p["folder"], "name": p["name"], "description": p["description"]}
        if p["geom"] == "point":
            ch, off, side = al.locate(*p["coords"][0])
            f.update({"kind": "point", "ch": ch, "offset_m": off, "side": side})
        else:
            locs = [al.locate(lo, la) for lo, la in p["coords"]]
            chs = [x[0] for x in locs]
            sides = {x[2] for x in locs}
            f.update({"kind": "stretch", "ch_from": min(chs), "ch_to": max(chs),
                      "side": sides.pop() if len(sides) == 1 else "BOTH", "offset_m": round(min(x[1] for x in locs), 1)})
        feats.append(f)
    notes = [f"Alignment: '{road['name'] or road['folder'] or 'line'}', {al.length_km:.3f} km. Chainages are measured along it "
             f"from its first point, starting at {fmt_km(start_km)}."]
    far = [f for f in feats if f["offset_m"] > 500]
    if far:
        notes.append(f"{len(far)} marked item(s) are more than 500 m from the alignment; check they belong to this road.")
    return al, feats[:MAX_FEATURES], notes


# ---------------- extraction ----------------

SYSTEM = """You copy data from a document into tables for a highway DPR (Detailed Project Report) consultancy in India.
Copy only what the document states. Never guess, estimate, convert or compute a value, and never fill a value from
general knowledge. If a value is not written in the document, leave it out and say so in "not_found".
Reply as JSON only."""


def _table_spec(form: str) -> dict:
    spec = FORMS[form]
    cols = []
    if spec.get("chainage") == "range":
        cols += [{"key": "ch_from", "label": "From chainage (km, e.g. 12+500)"}, {"key": "ch_to", "label": "To chainage (km)"}]
    elif spec.get("chainage") == "point":
        cols += [{"key": "ch", "label": "Chainage (km, e.g. 12+500)"}]
    for c in spec["columns"]:
        if c.get("computed"):
            continue
        col = {"key": c["key"], "label": c["label"], "type": c["type"]}
        if c["type"] == "code":
            col["allowed_codes"] = c["codes"]
        cols.append(col)
    return {"title": spec["title"], "help": spec.get("help", ""), "columns": cols}


def _ask(db, project, doc, dtype, forms, fields, body_label, body):
    task = {
        "document": doc.filename, "document_type": dtype["name"], "about_the_type": dtype.get("hint", ""),
        "project": {"name": project.name, "road_no": project.road_no, "state": project.state},
        "tables": {f: _table_spec(f) for f in forms},
        "project_fields": {k: PROJECT_FIELDS[k][0] for k in fields},
        "reply_format": {"project": {"<field key>": "value as written"},
                         "forms": {"<table key>": [{"<column key>": "value"}]},
                         "not_found": ["each table or field (by its title) the document does not give, in plain words"],
                         "notes": ["anything a person should check"]},
        "rules": [
            "One row per item in the document (one junction, one culvert, one team member, one standard...).",
            "For a code column use one of allowed_codes exactly (the key, e.g. 'G', not 'Good').",
            "Dates as YYYY-MM-DD. Chainages as km, e.g. 12+500 or 12.5. Numbers without units.",
            "For design standards, give the parameter, the terrain if stated, the value with its unit, and the IRC clause or table.",
            "Leave out any table or column the document says nothing about. An empty list is a correct answer.",
        ],
    }
    if dtype.get("reader") == "kmz":
        task["rules"] += [
            "The KMZ items below already carry chainages worked out by code from the coordinates.",
            "For each row give \"feature\": the item id. Do NOT write chainages: they are taken from the item.",
            "Decide which table an item belongs to from its folder, name and description; skip items that fit no table.",
            "Copy only what the folder, name or description says (type, span, width, village name...).",
        ]
    msgs = [{"role": "system", "content": SYSTEM},
            {"role": "user", "content": json.dumps(task, ensure_ascii=False) + f"\n\n{body_label}:\n{body}"}]
    return call_json(db, msgs, purpose=f"source:{doc.report_type}:{dtype['key'][:20]}", project_id=project.id, max_tokens=16000)


def _text_numbers(text: str) -> set[float]:
    out = set()
    for m in NUM.findall(text or ""):
        out |= _num_values(m)
    return out


def _unseen_numbers(values: dict, skip: set, known: set[float]) -> list[str]:
    bad = []
    for k, v in values.items():
        if k in skip or v in (None, "") or isinstance(v, bool):
            continue
        for tok in NUM.findall(str(v)):
            if not (_num_values(tok) & known):
                bad.append(tok)
    return bad


def _parse_date(v) -> date | None:
    s = str(v).strip()
    for fmt in ("%Y-%m-%d", "%d-%m-%Y", "%d.%m.%Y", "%d/%m/%Y", "%d %B %Y", "%d %b %Y", "%d-%b-%Y", "%B %d, %Y", "%d.%m.%y", "%d/%m/%y"):
        try:
            return datetime.strptime(s, fmt).date()
        except ValueError:
            continue
    m = re.match(r"(\d{1,2})(?:st|nd|rd|th)?\s+([A-Za-z]+),?\s+(\d{4})", s)
    if m:
        try:
            return datetime.strptime(f"{m.group(1)} {m.group(2)[:3]} {m.group(3)}", "%d %b %Y").date()
        except ValueError:
            pass
    raise ValueError(f"'{s}' is not a date")


def _set_project_field(project: Project, key: str, value):
    kind = PROJECT_FIELDS[key][1]
    if kind == "km":
        v = parse_km(str(value).lower().replace("km", "").strip())
    elif kind == "date":
        v = _parse_date(value)
    elif kind == "int":
        v = int(round(float(str(value).replace(",", "").split()[0])))
    else:
        v = str(value).strip()[:2000]
    setattr(project, key, v)
    return v.isoformat() if isinstance(v, date) else (fmt_km(v) if kind == "km" else v)


def apply(db: Session, project: Project, doc: SourceDocument, forms: list[str], fields: list[str], out: dict,
          source_text: str = "", features: dict | None = None) -> dict:
    """Write the model's reading into the tables. Replaces this document's own earlier rows only."""
    old = (doc.result or {}).get("row_ids") or {}
    old_ids = [i for ids in old.values() for i in ids]
    if old_ids:
        db.query(DataRow).filter(DataRow.project_id == project.id, DataRow.id.in_(old_ids)).delete(synchronize_session=False)
        db.flush()
    known = _text_numbers(source_text)
    if features:
        for f in features.values():
            known |= _text_numbers(f"{f['name']} {f['description']} {f['folder']}")
    row_ids, filled, problems = {}, {}, []
    for form, rows in (out.get("forms") or {}).items():
        if form not in forms or not isinstance(rows, list):
            continue
        spec = FORMS[form]
        start = max([r.sort for r in db.query(DataRow).filter_by(project_id=project.id, form=form)] or [-1]) + 1
        n = 0
        for row in rows:
            if not isinstance(row, dict):
                continue
            vals = {k: v for k, v in row.items() if k != "feature"}
            skip = {c["key"] for c in spec["columns"] if c["type"] in ("code", "date")}
            feat = None
            if features is not None:
                try:
                    feat = features.get(int(row.get("feature")))
                except (TypeError, ValueError):
                    feat = None
                if spec.get("chainage") and not feat:
                    problems.append(f"{spec['title']}: a row without a KMZ item was skipped")
                    continue
                if feat:
                    if spec.get("chainage") == "point":
                        vals["ch"] = feat.get("ch", feat.get("ch_from"))
                    elif spec.get("chainage") == "range":
                        vals["ch_from"] = feat.get("ch_from", feat.get("ch"))
                        vals["ch_to"] = feat.get("ch_to", feat.get("ch"))
                    side_col = next((c for c in spec["columns"] if c["key"] == "side"), None)
                    if side_col and not vals.get("side") and feat.get("side") in (side_col.get("codes") or {}):
                        vals["side"] = feat["side"]
                    skip |= {"ch", "ch_from", "ch_to"}
            clean, chf, cht, errs = normalise_row(form, vals)
            if not any(v not in (None, "") for k, v in clean.items() if k not in ("ch", "ch_from", "ch_to")):
                continue
            n += 1
            r = DataRow(project_id=project.id, form=form, values=clean, ch_from=chf, ch_to=cht, sort=start + n,
                        updated_by=doc.uploaded_by, confirmed=not spec.get("needs_confirmation"))
            db.add(r)
            db.flush()
            row_ids.setdefault(form, []).append(r.id)
            label = f"{spec['title']} row {start + n}"
            if errs:
                problems.append(f"{label}: {'; '.join(errs)}")
            unseen = _unseen_numbers(vals, skip, known)
            if unseen:
                problems.append(f"{label}: {', '.join(unseen[:5])} not found in the document; check it")
        if n:
            filled[form] = n
    proj_filled, kept = {}, []
    for k, v in (out.get("project") or {}).items():
        if k not in fields or v in (None, "", [], {}):
            continue
        if getattr(project, k) not in (None, ""):
            kept.append(PROJECT_FIELDS[k][0])
            continue
        try:
            proj_filled[k] = _set_project_field(project, k, v)
        except (ValueError, TypeError, IndexError) as e:
            problems.append(f"{PROJECT_FIELDS[k][0]}: {e}")
    return {"row_ids": row_ids, "filled": filled, "project": proj_filled, "kept": kept,
            "not_found": [str(x) for x in out.get("not_found") or []][:40],
            "notes": [str(x) for x in out.get("notes") or []][:20], "problems": problems[:60]}


def run(db: Session, doc: SourceDocument, log=print) -> dict:
    """The worker job: read the file, ask the model, write the tables."""
    project = db.get(Project, doc.project_id)
    dtype = find_type(project, doc.report_type, doc.doc_key) or {"key": doc.doc_key, "name": doc.doc_key, "custom": True, "reader": "text"}
    forms, fields = targets(project, doc.report_type, dtype)
    doc.status, doc.error = "running", ""
    db.commit()
    try:
        features = None
        if dtype.get("reader") == "kmz" or Path(doc.path).suffix.lower() in (".kmz", ".kml"):
            dtype = {**dtype, "reader": "kmz"}
            marks = read_kml(doc.path)
            log(f"{len(marks)} placemarks in the KMZ")
            start = project.start_ch if project.start_ch is not None else 0.0
            al, feats, notes = kml_features(marks, start)
            features = {f["id"]: f for f in feats}
            doc.pages = len(marks)
            show = [{**f, **({"ch": fmt_km(f["ch"])} if "ch" in f else {"ch_from": fmt_km(f["ch_from"]), "ch_to": fmt_km(f["ch_to"])})} for f in feats]
            out = _ask(db, project, doc, dtype, forms, [f for f in fields if f not in ("start_ch", "end_ch")],
                       "KMZ ITEMS (chainages worked out by code)", json.dumps(show, ensure_ascii=False))
            res = apply(db, project, doc, forms, fields, out, "", features)
            # the alignment itself gives the project chainages, by code
            if "start_ch" in fields and project.start_ch is None:
                project.start_ch = 0.0
                res["project"]["start_ch"] = fmt_km(0.0)
            if "end_ch" in fields and project.end_ch is None:
                project.end_ch = round(project.start_ch + al.length_km, 3)
                res["project"]["end_ch"] = fmt_km(project.end_ch)
            res["notes"] = notes + res["notes"]
            text = ""
        else:
            text, doc.pages = read_text(doc.path)
            log(f"{doc.pages} page(s), {len(text):,} characters")
            if not text.strip():
                raise ValueError("No text could be read from this file. If it is a scanned PDF, upload a text PDF or type the data in.")
            words = [PROJECT_FIELDS[f][0] for f in fields] + [FORMS[f]["title"] for f in forms]
            words += [c["label"] for f in forms for c in FORMS[f]["columns"]]
            if "STANDARDS" in forms:
                words += ["design speed", "lane width", "shoulder", "right of way", "radius", "gradient", "camber",
                          "sight distance", "carriageway", "median", "superelevation", "vertical clearance"]
            body = select_pages(text, words)
            log(f"Asking the model to fill: {', '.join(FORMS[f]['title'] for f in forms) or 'project details'}")
            out = _ask(db, project, doc, dtype, forms, fields, "DOCUMENT TEXT", body)
            res = apply(db, project, doc, forms, fields, out, text)
        if dtype.get("rfp") and text and not db.query(RfpDocument).filter_by(project_id=project.id).first():
            from ..services import enqueue
            rfp = RfpDocument(project_id=project.id, filename=doc.filename, path=doc.path, pages=doc.pages, text=text,
                              uploaded_by=doc.uploaded_by)
            db.add(rfp)
            db.flush()
            enqueue(db, "rfp_scope", project_id=project.id, user_id=doc.uploaded_by, rfp_id=rfp.id)
            res["notes"].append("The RFP is also being read for the scope and the stage schedule: see the RFP & scope tab.")
        doc.result, doc.status = res, "done"
        filled = ", ".join(f"{FORMS[f]['title']} {n}" for f, n in res["filled"].items()) or "no table rows"
        log(f"Filled: {filled}; project fields: {', '.join(res['project']) or 'none'}")
        if res["problems"]:
            log(f"{len(res['problems'])} item(s) to check")
        if res["filled"] or res["project"]:
            pm = project.pm_user_id or doc.uploaded_by
            if pm:
                db.add(InboxItem(user_id=pm, project_id=project.id, kind="review", dedupe_key=f"source:{doc.id}:{datetime.now():%Y%m%d%H%M}",
                                 title=f"Check the data read from {doc.filename}",
                                 body=f"Filled: {filled}. Items to check: {len(res['problems'])}.",
                                 link=f"/reports/{doc.report_type}?project={project.id}", due_date=date.today()))
        db.commit()
        return {"filled": res["filled"], "project": list(res["project"]), "problems": len(res["problems"])}
    except Exception as e:
        db.rollback()
        doc = db.get(SourceDocument, doc.id)
        doc.status, doc.error = "failed", str(e)[:1000]
        db.commit()
        raise
