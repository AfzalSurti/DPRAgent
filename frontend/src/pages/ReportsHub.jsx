import { useNavigate } from 'react-router-dom'
import { useReportTypes } from '../components/ui'

// One line on what goes into each report, for the cards.
const ABOUT = {
  inception: 'RFP, work order, IRC and lane manuals, existing KMZ and team list, plus the site visit and photos. Includes the QAP.',
  alignment: 'Alignment options, traffic and the recommended option.',
  feasibility: 'Traffic, growth, axle load, materials, pavement and cost.',
  la1: 'Land to be acquired, villages, notifications and LA cost.',
  utility: 'Utilities within the proposed ROW and their shifting.',
  clearance: 'Forest, environment, wildlife, railway and other clearances.',
  dpr: 'The main report: design, pavement, structures, cost and economics.',
  schedules: 'Civil works contract agreement and technical schedules A to D.',
}

export default function ReportsHub() {
  const nav = useNavigate()
  const types = useReportTypes()
  const menu = types.filter((t) => t.menu).sort((a, b) => a.menu - b.menu)
  const parts = (k) => types.filter((t) => t.part_of === k)
  return (
    <div className="page">
      <div className="pagehead">
        <div>
          <h1>Reports</h1>
          <div className="sub">Pick a report, then the project. Upload the documents it reads (the agent fills the tables from them), type in what is not in any document, and start the report. Nothing is required: whatever is still missing is listed, and you can add it at any time.</div>
        </div>
      </div>
      <div className="cards" role="list">
        {menu.map((t) => (
          <button key={t.key} role="listitem" className="card" onClick={() => nav(`/reports/${t.key}`)}>
            <span className="card-no">{t.menu}</span>
            <b>{t.title}</b>
            <span className="small muted">Stage {t.stage}{parts(t.key).length ? ` · with ${parts(t.key).map((x) => x.short).join(', ')}` : ''}</span>
            <span className="small">{ABOUT[t.key] || ''}</span>
          </button>
        ))}
      </div>
    </div>
  )
}
