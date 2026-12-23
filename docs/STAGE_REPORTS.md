# The stage 2 to 8 reports and the MPR

The agent drafts eleven reports. They all run through the same engine as the Inception Report (read
[AGENT.md](AGENT.md) first): **code computes every number from the data forms, the model only writes the
words, and the validator rejects any number that is not in the facts.**

| Stage | Report (key) | RFP clause | Needs (checks error if empty) | Section spec |
|---|---|---|---|---|
| 1 | Inception Report incl. QAP (`inception`, `qap`) | 10.2 | the 12 recce forms, site visit, team | `inception_sections.yaml` |
| 2 | Alignment Option Report (`alignment`) | 10.3 | Alignment options, Traffic counts | `alignment_sections.yaml` |
| 2 | Feasibility Report (`feasibility`) | 10.4 | Traffic counts, Growth rates, Cost (FS rows) | `feasibility_sections.yaml` |
| 3 | Land Acquisition (LA) Report (`la1`) | 10.6 | Proposed ROW, LA tracker | `la1_sections.yaml` |
| 3 | Utility Report (`utility`) | 10.7 | Utility shifting | `utility_sections.yaml` |
| 3 | Clearance Report (`clearance`) | 10.8 | Clearances, Trees | `clearance_sections.yaml` |
| 4 | DPR Main Report (`dpr`) | 10.9 | Traffic, Growth, Pavement design, Cost (DPR rows), TCS | `dpr_sections.yaml` |
| 5 | Contract Documents: Agreement & Technical Schedules A to D (`schedules`) | 10.11 | Proposed ROW, TCS, Pavement design | `schedules_sections.yaml` |

These are the 8 reports on the Reports page, in that order. Retired from the menu (old reports still open, the
specs are kept): LA & Clearances - II (`la2`), Land Award LA-III (`award`), Land Possession LA-IV (`possession`)
and the Monthly Progress Report (`mpr`). "Reads" means the tables the report uses; none of them blocks it.
The documents each report reads, and the tables they fill, are in `specs/source_documents.yaml`.

The list itself is `backend/specs/reports.yaml`: title, stage, the activity codes a submission closes,
required and recommended forms, and the Word template. The API (`/api/report-types`), the Reports tab,
the Checks tab and the role bots all read it.

## The data forms behind them (Data desk)

| Group | Forms |
|---|---|
| Traffic & pavement | Traffic count stations (AADT = ADT x seasonal factor, computed), Traffic growth rates, Axle load survey (VDF), Pavement design, Material sources & tests |
| Alignment & design | Alignment options, Proposed ROW (must cover the full length), Typical cross-sections, Proposed structures, Project facilities |
| Cost & economics | Cost estimate (FS and DPR heads, Rs crore), Economic & financial analysis (EIRR, FIRR, ENPV, B/C) |
| Land acquisition | **Land acquisition tracker** (one row per village: areas, CALA, 3a, 3A, JMS, 3D, award, disbursement, 3E, possession), LA issues & next steps |
| Utilities & clearances | Utility shifting, Clearances (one row each; mark *Required = N* with the reason when not applicable), Trees to be felled, Consultations |

One LA tracker feeds four reports: LA-I reads areas and 3a/3A, LA-II reads JMS and 3D, the Award report
reads the award columns, and the Possession report reads 3E and possession. Keep it up to date and every
LA report is current.

A form that does not apply can be marked *Confirm not applicable* on the Data desk; the checks then stop
warning about it.

## What code computes (`backend/app/agent/facts_stages.py`)

- **Traffic projection**: each station's AADT grown year by year with the growth rate of that period,
  from the first "from" year to the last "to" year, tabulated every five years.
- **Lane requirement**: the projected AADT against the design service volumes in `specs/capacity.yaml`
  (LOS B; plain or mountainous from form T5), the configuration needed at the horizon year, and the year
  the proposed configuration reaches capacity. **Check the DSV values in capacity.yaml against the IRC
  edition in force**: they are printed in the report so reviewers see them.
- **Weighted VDF** from the class VDFs and their shares.
- **Land**: approximate land from the proposed ROW (width x length), village totals, notification counts and
  date ranges, area covered by 3D, award and possession areas and percentages, disbursed per cent, and
  whether the report is the 90% status report or the final one.
- **Cost**: totals by head, cost per km, civil cost per km. **Economics**: scenarios meeting the 12% EIRR hurdle.
- **MPR**: the period (before the 16th of a month it covers the previous month), activities completed in the
  period, overdue, due next month, stage-wise progress, progress per cent against time elapsed.

## Section kinds used

Most sections of these reports are `code` sections: a sentence template in the YAML filled from the facts,
plus the table code built. For example:

```yaml
  - key: cost
    kind: code
    facts: cost_fs
    text: ["The total project cost is estimated at Rs {total_project_cost_cr} crore ..."]
    needs_table: true
    fallback: ["The detailed estimate will follow."]
```

A paragraph whose fact is empty is dropped. With `needs_table: true` and no rows, the `fallback` text is
used and the section is left as a draft with a warning, so a person confirms it. The regulatory paragraphs
(NH Act 1956 sections 3a to 3G, EIA Notification 2006, the Forest Conservation Act, the Wildlife Protection
Act, CRZ) are general text in the YAML, written for this system. GDRPL's old LA reports were **not** copied
because they are full of one project's names and figures.

`ai` sections (summaries, discussions, capacity, options comparison) work as in the inception report. If
their facts are empty the agent writes nothing and leaves a warning, rather than inventing.

Every report ends with **the MoRTH checklist for its stage** (`specs/rfp_checklists.json`, built from the
standard "DPR Checklist" by `tools/build_checklists.py`), with blank YES/NO/NA columns for the reviewer.

## Word templates

`specs/reports.yaml` names a template per report in `private_assets/`. They were made from GDRPL's own
reports with the body removed (page setup, styles, header and footer kept):

```
python tools/extract_inception_template.py --base-only la1 "<LA & Clearance-I Report R1.docx>"
```

`--base-only` also drops the old report's images (`slim()`): the inception template went from 19 MB to 42 kB.
Headers and footers can carry `{{PROJECT_NAME}}` and `{{REPORT_TITLE}}`. A missing template falls back to
`inception_base.docx`.

## Bots

The activity that submits each report's first draft (2.7, 2.18, 3.5, 4.17, 5.2, 6.7, 7.2, 8.4, 0.16) now
carries the report key and the required forms as its inputs. The role bot asks the role holder for the
missing forms, and when all are in **and the checks pass**, starts the draft once. The MPR is started at most
once per calendar month.

## Trying it

```
cd backend
python -m app.demo                 # new demo project with every form filled (DEMO data)
python -m app.demo --stage-data    # add the stage 2-8 DEMO data to an existing demo project
python -m pytest -q                # test_stage_reports drafts all nine new reports with a fake model
```

With gpt-5-mini, all nine new reports on the demo took about 4 minutes and cost about $0.15 together
(50 model-written sections, none failed the number check).
