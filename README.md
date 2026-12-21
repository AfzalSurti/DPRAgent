# DPR Studio

A website for running highway DPR consultancy projects: RFP scope, 9 stages and 163 activities, role-based work with a bot per role, a data desk for the reconnaissance forms, and an agent that drafts the Inception Report and QAP from the data. People review every section, the DGM approves the report, and a person submits it.

- FastAPI + PostgreSQL + a job worker, React (Vite) front end
- Models through OpenRouter (default `openai/gpt-4o-mini`), with every number checked against the data

Start with **[docs/README.md](docs/README.md)**.
