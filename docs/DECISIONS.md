# Decisions and why

**Model: `openai/gpt-5-mini`, not o4-mini.** The plan said o4-mini, but OpenRouter returns 404 for `openai/o4-mini` (it has been retired there). gpt-5-mini was tested on the real sections and the real RFP. Every section passed the validator, at about $0.05 per full inception report. `openai/gpt-4o-mini` also works and is cheaper but writes weaker text. The model is a setting on the Model & cost page, not code.

**A standalone app at dpragent.geoapp.in, not part of Sankalp.** This was asked for as its own website. It reuses Sankalp's idea of seed data (staff, roles) but has its own database and containers, so a problem in one app cannot take down the other.

**One generic `data_rows` table for all forms.** The forms are defined in `agent/forms.py`. The screens, the Excel workbook and the checks all read that one definition, so adding a column is a one-line change and needs no database migration.

**A worker process plus a jobs table instead of background threads.** Model calls take seconds to minutes. A separate worker keeps the web fast, survives restarts, and gives every job a visible log.

**The validator is code, not another model.** "Every number must come from the facts" can be checked exactly, and a second model call would add cost without adding certainty.

**Public repo, private assets.** The GitHub repo is public, so GDRPL's Word templates, the extracted company text and the staff list are kept in `private_assets/` on the server only (gitignored). Without them the app still runs, with a blank Word layout and no staff list.

**Area facts need a person's confirmation.** Model knowledge about a district (population, rainfall, soil) can be wrong, so drafted rows are excluded from reports until someone ticks Confirmed.

**Approve is blocked while the validator has problems**, even for a person's own edit. That keeps unsupported numbers out of approved text.

**Commits carry no AI co-author lines.** This is the repo owner's rule.

**Stage timings come from the RFP when it states them**, otherwise from `specs/stages.yaml` (which matches the sample RFP's Enclosure III).

**December 2026: default model changed to `openai/gpt-4o-mini`.** The owner chose it for cost. Tested on the demo: Feasibility and LA-I (22 model sections) in under 80 seconds for $0.004, about a seventh of gpt-5-mini's cost. One section failed the validator by adding up a total that was not in the facts; the validator caught it, as designed. The writing is a little looser than gpt-5-mini's. If reviewers send back many sections, switch back to `openai/gpt-5-mini` on the Model & cost page; no code change is needed.
