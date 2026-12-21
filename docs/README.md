# DPR Studio docs

DPR Studio is GDRPL's website for running DPR consultancy projects: from the RFP, through the 9 stages and 163 activities, to the reports. AI agents write first drafts, and people check and approve everything.

Live at **https://dpragent.geoapp.in**. The code is in this repo. Company templates and the staff list are kept only on the server, because this repo is public.

## Read in this order

| File | What you learn |
|---|---|
| [USER_GUIDE.md](USER_GUIDE.md) | How the team uses it, screen by screen: project, RFP, data desk, checks, review desk, gates |
| [ARCHITECTURE.md](ARCHITECTURE.md) | The parts (web API, worker, database, front end), the folders and the tables |
| [AGENT.md](AGENT.md) | How a report gets written: facts, the model, the validator, retries, lessons, the RFP reader |
| [STAGE_REPORTS.md](STAGE_REPORTS.md) | The stage 2 to 8 reports and the MPR: their data forms, what code computes, templates |
| [ROLE_BOTS.md](ROLE_BOTS.md) | Roles, the bot per role, inbox items, handover, project overrides |
| [DEPLOY.md](DEPLOY.md) | How it runs on the VPS, how to update it, backups, and what not to touch |
| [DEBUGGING.md](DEBUGGING.md) | Logs, common errors and fixes, running it on your laptop, tests |
| [DECISIONS.md](DECISIONS.md) | Why things are the way they are (o4-mini, standalone app, public repo, and so on) |

## The rules the system is built on

1. **Code computes numbers. The AI writes words.** Every length, percentage and count comes from Python over the data tables. The model only turns those facts into sentences, and a validator rejects any number that is not in the facts.
2. **The agent never submits.** People approve every section, the DGM approves the report, and a person sends it to the client and records the letter number.
3. **The RFP decides the scope.** Anything the client asks for beyond the RFP is excess. It goes in the Excess register, and once accepted it becomes a tracked activity.
4. **Work belongs to roles, not people.** When someone leaves, the role is handed over and the open work moves with it.
5. **Experience comes from corrections.** A send-back with a comment becomes a proposed lesson. A person approves it, and it goes into the prompt on every later project.
6. **The process lives in files.** Stages, roles, the 163 activities and the report sections are in `backend/specs/`. To change the process, edit those files, not the code.

## Quick start on your laptop

```bash
cd backend
pip install -r requirements.txt
export ADMIN_PASSWORD='something-long'          # first admin: admin@geoapp.in
export OPENROUTER_API_KEY='sk-or-...'            # only needed for agent work
python -m app.demo                               # optional: a sample project with every form filled
uvicorn app.main:app --reload --port 8000        # web + API
python -m app.worker                             # second terminal: the agent worker
cd ../frontend && npm install && npm run dev     # third terminal: http://localhost:5173
```

Without `DATABASE_URL` it uses SQLite (`dev.sqlite` at the repo root). API docs are at `/api/docs`.
