# DPR Studio: notes for AI assistants working in this repo

- Read `docs/README.md` first; `docs/ARCHITECTURE.md` maps the folders.
- Code computes numbers, the model writes words. Never let a model produce a figure that is not in the facts; put new numbers in `backend/app/agent/facts.py` (inception) or `facts_stages.py` (stage 2-8 reports, MPR). The list of reports is `backend/specs/reports.yaml`.
- The agent never submits anything to a client. Gates: person approves sections → DGM approves report → a person records the submission.
- The process lives in `backend/specs/` (stages, roles, 163 activities, report sections). Change behaviour there before changing code.
- This repo is PUBLIC. Never commit `.env`, API keys, passwords, `backend/private_assets/` (company templates, staff names) or real project data.
- Commits and PR descriptions: no Claude / AI co-author or attribution lines.
- The VPS hosts other apps. Only touch `dpragent-*` containers, `/opt/dpragent`, and the nginx file `sites-available/dpragent`; run `nginx -t` before any reload. Ask before changing anything in production.
- Run `cd backend && python -m pytest -q` and `cd frontend && npm run build` before pushing.
