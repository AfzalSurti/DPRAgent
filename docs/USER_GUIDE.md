# User guide

## Signing in

Each person has their own account (name@geoapp.in). An admin sets a first password on the **People** page, and the person changes it under **Password** at the bottom of the left rail. Staff loaded from the company list have no password until an admin sets one.

| Access | Can do |
|---|---|
| Field staff / Team member | fill data, upload files and photos, update their own activities, review sections |
| Project manager | create projects, RFP and scope, reassign activities, excess register, record submissions, client comments, lessons |
| DGM | everything above, plus approve reports, hand over roles, see model cost |
| Admin | everything, plus people, the model and the monthly limit |

## A project from start to inception report

1. **Projects → New project.** Enter the name of work from the RFP.
2. **Overview tab.** Fill the details: road no., client, state and districts, start and end chainage (`0+000`), configuration, date of commencement. Due dates are counted from the date of commencement.
3. **RFP & scope.** Upload the RFP PDF and wait about 2 minutes while the agent reads it. Check each activity (In scope / Added / Not in scope, with the RFP clause as the reason), add anything missed, then **Confirm scope and create activities**. No RFP? Use the standard list.
4. **Activities.** The 9 stages with every activity, its role holder, due date and status. Open an activity to see its inputs and upload files. The role bots ask people for missing inputs every morning.
5. **Data desk.** Fill the forms: Site visit, T1–T12 recce forms, Team, Programme (**Fill from stage timings**), Departments, Area (**Draft with the agent**, then tick Confirmed on each row you have checked), Standards. You can paste blocks from Excel, or **Download the Excel workbook**, fill it offline and **Import** it. If a recce item does not exist on the road, use **Confirm none at site**. Photos have a chainage and a topic, and go into the matching report section.
6. **Checks.** The road strip shows what each form covers, with gaps hatched. Errors must be fixed; warnings are for you to judge. When it is clean, press **Start the inception report**.
7. **Review desk** (Reports → the report). Contents on the left, the section as it will print in the middle, and on the right your decision, the validator result, the facts the agent was given, and the review trail.
   - **Approve**, or **Send back** with a comment (the agent rewrites it and proposes a lesson), or **Edit text** yourself (one person edits a section at a time).
   - "Only sections still to check" hides what is done.
8. **Send to DGM** once every section is approved. The Word file is assembled; download it to check the layout.
9. The DGM uses **Approve report** or **Send back**.
10. A person submits to the client as usual, then uses **Record submission** with the letter number and date. The activity is marked submitted.
11. Client comments: **Log client comments** against sections. This starts R1 with those sections rewritten and everything else carried over approved.

## Later stages: Alignment, Feasibility, LA, DPR, Schedules, Award, Possession, MPR

The Reports tab shows a **stage ladder**: one km stone per stage, with the reports of that stage under it.
Click a report: if it has never been drafted you land on its Checks, which list the data it still needs
(with an **Open in the Data desk** link per form); once the checks pass, **Start**. If it exists, you open
its latest revision. The review desk, DGM gate and submission work exactly as for the inception report.

Data for these reports goes in the new Data desk groups (Traffic & pavement, Alignment & design, Cost &
economics, Land acquisition, Utilities & clearances). The **Land acquisition tracker** is one row per village
and feeds LA-I, LA-II, Award and Possession: update its dates as notifications are published. The **Monthly
Progress Report** needs no form: it is built from the Activities tab, so keep statuses and submitted dates
current. Details in [STAGE_REPORTS.md](STAGE_REPORTS.md).

## Excess

Client requests outside the RFP go in the **Excess** tab: the request letter, your decision, the work done and the claim. Accepted items become activity X.n, so they are tracked like any other work.

## Company pages

- **Review queue**: every report waiting on people.
- **Roles & bots**: who holds which role, the history, handover, and running a bot now.
- **Lessons**: approve or reject what the agent learned from send-backs, and see which sections are sent back most.
- **Model & cost** (DGM/admin): the current model, the monthly limit, and the spend by month, project and kind of work.
