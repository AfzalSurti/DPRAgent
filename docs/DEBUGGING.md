# Debugging

## Where to look first

| Symptom | Look at |
|---|---|
| Page shows "Server error: ..." | `sudo docker logs --tail 200 dpragent-api` (the full traceback is there) |
| "Agent at work" stays on *Queued* | the worker is down: `sudo docker logs --tail 100 dpragent-worker`, then `sudo docker compose up -d dpragent-worker` |
| A job failed | the job log is shown on screen; also `GET /api/jobs?project_id=N`, or the `jobs` table `error` column |
| A section is "Check failed" | open it: the right panel lists the validator's problems (a number not in the facts, or a banned word) |
| Model errors | **Model & cost → Recent failures** (wrong model id, no credit, monthly limit reached) |
| Who changed what | Team tab → Project log, or `GET /api/admin/audit?project_id=N` |
| Site down | `curl -s 127.0.0.1:4700/api/health` on the server, `sudo docker compose ps`, `sudo nginx -t` |

## Useful commands on the server

```bash
cd /opt/dpragent
sudo docker compose ps
sudo docker compose logs -f --tail 50 dpragent-api dpragent-worker
sudo docker exec -it dpragent-db psql -U dpragent dpragent      # SQL shell
sudo docker exec -it dpragent-api python                         # Python shell inside the app
sudo docker compose restart dpragent-worker
```

Handy SQL:

```sql
select id, kind, status, created_at, left(error, 200) from jobs order by id desc limit 20;
select purpose, model, ok, cost_usd, left(error,150) from llm_calls order by id desc limit 20;
select section_key, status, validation->'problems' from section_drafts where report_id = 1 and status <> 'approved';
update jobs set status='queued' where id = 42;    -- re-run a failed job
```

## Common problems

- **"The checks gate has N error(s)"** when starting a report: open the Checks tab. Usually a coverage gap (for example T04 stops at 19+500 on a 20 km road), or an unconfirmed Area row.
- **A number is flagged that is correct**: it is not in the facts for that section. Add it in the facts function in `agent/facts.py` (the right place), or, if it is a code like "IRC:37", add a pattern to `SAFE_PATTERNS`.
- **Fixed text missing a part**: the heading words in `fixed:` of the section did not match `inception_fixed.json`. Check with `python -c "from app.agent.inception import load_fixed; ..."`, or look at the warning on the section.
- **Login says too many attempts**: 8 failures in 10 minutes from one address and email. Wait, or restart the API (the counter is in memory).
- **Locked section**: an edit lock lasts 30 minutes. A PM can unlock it.
- **OpenRouter 404 "model not available"**: the model was retired. Pick another on Model & cost (see DECISIONS.md about o4-mini).

## Running locally and the tests

See the quick start in [README.md](README.md). Tests:

```bash
cd backend
python -m pytest -q
```

`tests/test_flow.py` runs the whole flow with a fake model: demo project → checks pass → a T04 gap blocks the gate → generate → approve all → to DGM → build Word → DGM approve → download → submitted. It also tests role bots, handover and the Excel round trip. Run it before every deploy.

To try the real model on your laptop, set `OPENROUTER_API_KEY`, run `python -m app.demo`, start the API and the worker, and start a report from the demo project's Checks tab.
