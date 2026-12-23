# How the agent writes a report

## The pipeline for one section

```
data_rows ──facts.py──> FACTS (numbers, lists) + TABLES ──┐
inception_sections.yaml: the section's prompt ────────────┤
approved lessons for this section ────────────────────────┼──> model (OpenRouter, JSON mode) ──> text
reviewer's comment (on a rewrite) ────────────────────────┤                                        │
a style sample from the company's old report ─────────────┘                                        v
                                                                         validator.py: every number in the text
                                                                         must be in FACTS; no banned words
                                                                              ok ──> status "draft" (To check)
                                                                              bad ──> one retry with the problems listed
                                                                              bad again ──> status "failed" (a person writes it)
```

The tables in a section are made by code, not by the model, so they cannot be wrong in a way the model invented.

## The four kinds of section (`kind:` in inception_sections.yaml)

| kind | Who writes it | Example | Review |
|---|---|---|---|
| heading | nobody | "Chapter 3: Project Road" | auto-approved |
| fixed | company standard text from the old report, with placeholders such as `{client}` filled | Approach and methodology | auto-approved unless a placeholder could not be filled |
| code | Python builds text and tables from the data | Team table, programme, manning schedule | auto-approved unless there are warnings |
| ai | the model, from facts | Pavement condition, Land use, Summary | a person must approve |

The fixed text lives in `private_assets/inception_fixed.json`, extracted from GDRPL's Word report with `tools/extract_inception_template.py`. Blocks flagged `needs_edit` (they mention the old project) are skipped with a warning.

## The validator (`agent/validator.py`)

- Collects every number in the text and checks it against every number in the facts (including rounding: 12.46 in the facts allows 12.5 in the text). IRC codes, NH numbers, chapter numbers and "4-lane" are allowed by pattern.
- `BANNED`: words from the old project the template came from (Nagaland, Kohima, NHIDCL, ...). If the model copies from the style sample, the text is rejected.
- A person's own edits are validated too, and Approve stays off while there are problems.

To add a banned word, add it to `BANNED`. To allow a pattern, add it to `SAFE_PATTERNS`.

## Lessons (how it gets better)

1. A reviewer sends a section back with a comment.
2. The section is rewritten with the comment (`generate_report` job with `sections=[key]`), and a `propose_lesson` job asks the model to turn the comment into a general rule.
3. The rule appears on the Lessons page as *proposed*. A PM edits and approves it, or rejects it.
4. Approved lessons for that section key are added to its prompt on every later report.
5. The *Sections sent back most* list shows sections that keep failing. Fix those in the spec or in facts.py, rather than piling up lessons.

## The RFP reader (`agent/rfp.py`)

1. `pypdf` extracts the text, with page markers.
2. `relevant_text` keeps the Terms of Reference and the stage/payment schedule (up to about 280k characters).
3. The model gets the standard activity list and returns JSON: `not_in_scope` (with the clause), `added` (asked for but not in the standard list), the stage days and payment %, and notes.
4. `apply_analysis` writes `scope_items`. The PM checks them on the RFP & scope tab and presses **Confirm scope**, which creates the activities with due dates.

Measured on the sample RFP (396 pages): about 110 s and $0.04.

## Direct inputs: documents into tables (`agent/sources.py`)

Each report has document types (`specs/source_documents.yaml`; a project can add its own, change the tables a
type fills, or hide one). An upload adds a `source_extract` job:

1. The text is read (PDF with page markers, Word paragraphs and tables, Excel sheets). A long document such as
   an IRC manual is cut to the pages that mention what the tables need (about 200k characters).
2. The model gets the column definitions of the target tables and copies values that are written in the
   document. It must not guess, and lists what it could not find (`not_found`, shown as remaining).
3. Code cleans every row with the same `normalise_row` as the Data desk. Every number is looked up in the
   document text; one that is not there is listed under "to check".
4. Project details are filled only where empty. Reading a document again replaces the rows it made before
   (their ids are in `source_documents.result`); rows a person typed are never touched.
5. **KMZ**: the longest line (or the one named alignment / road) is the existing road. Code works out the
   chainage and side of every other placemark by projecting it onto that line; the model only says which
   table an item belongs to and copies its label. Start and end chainage come from the line length.
6. An RFP uploaded here is also read for the scope (an `rfp_scope` job) if the project has no RFP yet.

Nothing blocks a report any more: `checks.py` reports `missing`, `warn` and `optional` items, and a section
with no data is left empty for a person, as before.

## Area context (`agent/area.py`)

The model drafts notes on the state and districts (population, climate, soil, economy). The rows are saved **unconfirmed**, the facts skip unconfirmed rows, and the checks give an error until a person ticks Confirmed. Model knowledge is never used as fact until a person has checked it.

## Cost and model

- `llm.py: call_json` is the only place that calls the model. It logs every call in `llm_calls` with tokens and cost (OpenRouter `usage.include`).
- The model and the monthly limit are set on the **Model & cost** page (`settings` table). At the limit, calls stop with a clear error.
- Measured: a full inception report (23 model sections) took 1 minute and cost $0.05 with `openai/gpt-5-mini` on the demo project (every section passed the validator first time).

## Changing a section

Edit `backend/specs/inception_sections.yaml`: the title, the prompt, `facts:` (which function in facts.py), `photos:` (topic), `fixed:` (heading words to find in the template). Bump `version:` at the top. Deploy, then regenerate the section.
