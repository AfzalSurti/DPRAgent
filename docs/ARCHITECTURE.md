# Architecture

```
 browser ──https──> nginx (dpragent.geoapp.in) ──> dpragent-api :4700 (FastAPI + built React)
                                                        │
                                                        ├── PostgreSQL  dpragent-db  (all state)
                                                        │
                                  dpragent-worker ──────┘   polls the jobs table, calls OpenRouter,
                                                            builds Word files, runs the role bots
```

There are three containers. The API never calls the model itself. It adds a row to `jobs`, and the worker picks it up. A slow model call therefore never blocks a web request, and if the worker restarts, the job is still in the table. The front end polls `/api/jobs/{id}` and shows the log (the `JobWatcher` component).

## Folders

```
backend/
  app/
    main.py          FastAPI app; serves /api/* and the built front end; runs seed() at startup
    config.py        every setting, read from environment variables
    db.py models.py  SQLAlchemy engine and the 24 tables
    security.py      bcrypt passwords, JWT in an httpOnly cookie "dpr_session", access levels, login rate limit
    seed.py          creates tables; loads stages/roles/activity library from specs/; first admin; staff from private_assets/people.json
    services.py      role holder lookup, due dates, creating activities from scope, enqueue()
    audit.py         audit(...) writes a row to audit_log for every change
    worker.py        the job loop (generate_report, build_docx, rfp_scope, area_context, propose_lesson, role_bots) + daily bots
    demo.py          python -m app.demo  -> a sample project with clearly labelled demo data
    routers/
      people.py      login, users, roles, handover, project role overrides
      projects.py    projects, RFP upload, scope, activities, activity files, excess register, /my/activities
      data.py        data desk tables, none-at-site, checks, strip, photos, Excel workbook import/export
      reports.py     reports, sections, review decisions, DGM gate, submission, client comments, lessons, jobs
      sources.py     the report desk: documents per report, upload / read again / remove, document types per project
      admin.py       inbox, dashboard, review queue, model and cost settings, audit log, health
    agent/
      forms.py       definition of every data form (SITEVISIT, T01..T12, TEAM, PROGRAMME, AREA, ...)
      checks.py      the checks gate before writing (coverage gaps, reversed chainages, empty tables)
      facts.py       per-section facts functions: data rows -> numbers + tables
      facts_stages.py  the same for the stage 2-8 reports and the MPR (traffic projection, LA totals, cost...)
      reports_registry.py  reads specs/reports.yaml: report titles, templates, submission codes
      inception.py   report generation: fixed text, code text, model text, retries
      llm.py         the one place that calls OpenRouter; logs cost; monthly limit
      validator.py   number check + banned old-project words
      builder.py     assembles the .docx from the company template
      rfp.py         reads the RFP PDF and proposes the scope
      sources.py     direct inputs: reads an uploaded document (PDF, Word, Excel, KMZ) into the data tables
      area.py        drafts area context (unconfirmed) and proposes lessons from send-backs
      bots.py        the role bots
  specs/             THE PROCESS: stages.yaml, roles.yaml, activity_library.json (163), reports.yaml (the 8 reports on the menu, plus QAP and retired ones), source_documents.yaml (direct inputs per report), <report>_sections.yaml, capacity.yaml, rfp_checklists.json
  private_assets/    NOT IN GIT: people.json, inception_base.docx, inception_fixed.json, qap_base.docx, qap_fixed.json
  tests/test_flow.py the whole flow end to end with a fake model
frontend/src/
  App.jsx            login gate, left rail, routes, access levels (can(me, 'pm'))
  api.js             fetch wrapper, date and chainage formatting, status labels
  components/ui.jsx  Pill, useLoad, JobWatcher, ChainageStrip, GridEditor (paste from Excel)
  pages/             Home (My work), Projects, ReportsHub + ReportDesk (the 8 reports), Project (+ project/ tabs), ReviewQueue, Roles, Lessons, Users, Admin, Account
  styles.css         the whole design system (asphalt rail, km-stone yellow accent, condition colours)
tools/               one-off scripts: build_library.py (163 activities), extract_inception_template.py (+ --base-only), build_checklists.py
deploy/              nginx site file and deploy.sh
```

## Access levels

`field < member < pm < dgm < admin`. In the backend, `require("pm")` allows pm, dgm and admin. Roles (Traffic, Pavement, and so on) are separate from access levels: a role decides *whose work it is*, and an access level decides *what you may change*. An activity can be updated by its role holder or by a PM or above.

## The tables (grouped)

| Group | Tables | Notes |
|---|---|---|
| People | users, roles, role_holders, project_role_overrides | role_holders has since/until dates, which gives the handover history |
| Process | stages, library_activities | loaded from specs/ at every start (upsert) |
| Project | projects, rfp_documents, source_documents, scope_items, project_activities, activity_files, excess_items | `projects.extra` holds what the RFP said about stages, and the project's own document types |
| Data | data_rows, form_confirmations, photos | **one generic table for every form**: `form` + `values` JSON + `ch_from`/`ch_to` in km |
| Reports | reports, section_drafts, reviews, lessons | `section_drafts.tables` holds the blocks (tables, list items, headings, photos) |
| Machinery | jobs, llm_calls, inbox_items, settings, audit_log | llm_calls has the cost of every model call |

Chainages are stored as float km (12.5) and shown as `12+500` (`fmt_km` / `fmtKm`).

## A request, end to end (example: approve a section)

1. Review desk → `POST /api/drafts/{id}/review {"decision":"approve"}`
2. `reports.py: review_section` refuses if the validator still has problems, then writes a `reviews` row and sets `status=approved`
3. `audit()` records who did it
4. The front end reloads the report, and the contents list turns that dot green
