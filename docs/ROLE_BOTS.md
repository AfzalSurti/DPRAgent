# Roles and role bots

## Roles

`backend/specs/roles.yaml` lists 20 discipline roles (Inception, Traffic, Pavement, Environment, Hydrology & Safety, LA, Structures, Utility and its sub-roles, Survey, QS, Project Co-ordinator, ...). Each of the 163 activities in `activity_library.json` has a `role_code`, which `tools/build_library.py` sets from stage rules and keywords.

- **Company holder**: one person per role, in `role_holders` (since/until dates). Set the first holders in `private_assets/people.json`. After that, change them with **Hand over** on the Roles & bots page.
- **Project override**: on a project's Team tab, a PM can give a role to someone else *for that project only* (`project_role_overrides`).
- `services.holder_of(db, role, project_id)` returns the override if there is one, otherwise the company holder. Everything uses this function.

## What a bot does (`agent/bots.py: run_bots`)

The bots run every day at `BOT_HOUR` (09:00 IST), and also when someone presses **Run the role bots now**. For every active project and every open activity:

1. It checks each of the activity's inputs:
   - `form`: the data desk table has rows, or is confirmed "none at site"
   - `file`: a file was uploaded against that input
   - `field`: a project field is filled (for example start chainage)
   - `photos`: photos exist
   - `upstream`: another activity is submitted
2. For anything missing, it creates an inbox item for the role holder (`dedupe_key` `in:<activity>:<input>`, so it never repeats).
3. Items whose input is now present are closed.
4. Items held by someone who no longer holds the role move to the new holder.
5. When every input of a report activity (1.5 Inception, 1.3 QAP) is present and, for the inception report, the checks pass, it starts the draft **once**. The reviewers then get "review" items.

## Handover

`POST /api/roles/{code}/handover` (DGM or admin): it closes the old holder's period, opens the new one, moves their open inbox items for that role, and releases their section locks. The audit log keeps who, when and the note.

## Inbox

Every person's **My work** page shows their open items (due dates, overdue in red) and their open activities across projects. "Mark done" closes an item. The bot closes items by itself when the input arrives.
