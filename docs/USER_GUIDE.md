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
6. **Reports → Inception Report incl. QAP → pick the project.** Upload the documents (direct inputs): RFP, work order / LOA, IRC codes, the 2/4/6-lane manual, the existing-road KMZ and the team list. The agent copies what each one says into the tables and the empty project details, and lists what it could not find. Anything not in a document is typed on the Data desk (manual inputs: site visit, photos, condition surveys, ...). **Add a document type** for any other document; **Tables** changes what a type fills; **Hide** removes a default type for this project.
7. **Still remaining.** The list (also on the Checks tab) shows what is still missing, what looks wrong (reversed chainage, gaps, bad codes) and what is optional. Nothing blocks the report: press **Start** whenever you are ready; sections without data are left for you to write, and **Rewrite** fills them once the data is in.
8. **Review desk** (Reports → the report). Contents on the left, the section as it will print in the middle, and on the right your decision, the validator result, the facts the agent was given, and the review trail.
   - **Approve**, or **Send back** with a comment (the agent rewrites it and proposes a lesson), or **Edit text** yourself (one person edits a section at a time).
   - "Only sections still to check" hides what is done.
9. **Send to DGM** once every section is approved. The Word file is assembled; download it to check the layout.
10. The DGM uses **Approve report** or **Send back**.
11. A person submits to the client as usual, then uses **Record submission** with the letter number and date. The activity is marked submitted.
12. Client comments: **Log client comments** against sections. This starts R1 with those sections rewritten and everything else carried over approved.

## The 8 reports

**Reports** in the left rail lists the eight reports: 1 Inception (incl. QAP), 2 Alignment Option, 3 Feasibility,
4 Land Acquisition (LA), 5 Utility, 6 Clearance, 7 Detailed Project Report, 8 Contract Documents. Each opens
the same desk: pick the project, upload its documents, see the tables and what is remaining, and **Start**.
The project's Reports tab shows the same eight as a stage ladder. LA-II, Award, Possession and the MPR are
retired from the menu; reports already made with them still open. The review desk, DGM gate and
submission work exactly as for the inception report.

Data for these reports goes in the new Data desk groups (Traffic & pavement, Alignment & design, Cost &
economics, Land acquisition, Utilities & clearances). The **Land acquisition tracker** is one row per village
and feeds the LA report: update its dates as notifications are published. The **Monthly
Progress Report** needs no form: it is built from the Activities tab, so keep statuses and submitted dates
current. Details in [STAGE_REPORTS.md](STAGE_REPORTS.md).

## Excess

Client requests outside the RFP go in the **Excess** tab: the request letter, your decision, the work done and the claim. Accepted items become activity X.n, so they are tracked like any other work.

## Company pages

- **Review queue**: every report waiting on people.
- **Roles & bots**: who holds which role, the history, handover, and running a bot now.
- **Lessons**: approve or reject what the agent learned from send-backs, and see which sections are sent back most.
- **Model & cost** (DGM/admin): the current model, the monthly limit, and the spend by month, project and kind of work.
