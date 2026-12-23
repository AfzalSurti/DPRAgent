import { Link, useNavigate } from 'react-router-dom'
import { api, fmtDate } from '../../api'
import { Err, Pill, reportName, useLoad, useReportTypes } from '../../components/ui'

const GATES = ['generating', 'in_review', 'dgm_review', 'approved', 'submitted']

export default function Reports({ p }) {
  const nav = useNavigate()
  const types = useReportTypes()
  const [list, , err] = useLoad(() => api.get(`/projects/${p.id}/reports`), [p.id])
  const latest = {}
  for (const r of list || []) if (!latest[r.report_type] || r.id > latest[r.report_type].id) latest[r.report_type] = r
  const menu = types.filter((t) => t.menu || t.part_of).sort((a, b) => (a.menu || 99) - (b.menu || 99))
  const stages = [...new Set(menu.map((t) => t.stage))].sort((a, b) => a - b)
  const open = (t) => (latest[t.key] ? nav(`${latest[t.key].id}`) : nav(`/reports/${t.part_of || t.key}?project=${p.id}`))

  return (
    <div className="stack">
      <div>
        <h2 style={{ margin: 0 }}>Reports</h2>
        <div className="small muted">The agent drafts each section from the data. People approve every section, the DGM approves the report, and a person submits it. The agent never submits.</div>
      </div>
      <div className="ladder" role="list" aria-label="Reports by stage">
        {stages.map((s) => (
          <div className="rung" role="listitem" key={s}>
            <div className="rung-head"><i className="stone" aria-hidden="true" /><span>Stage {s}</span></div>
            {menu.filter((t) => t.stage === s).map((t) => {
              const r = latest[t.key]
              return (
                <button key={t.key} className={`rung-report ${r ? 'has' : ''}`} onClick={() => open(t)}
                  title={r ? `Open ${t.title} ${r.revision}` : `Upload the documents for the ${t.title}, then start it`}>
                  <b>{t.short}</b>
                  {r ? <span className="row" style={{ gap: 6 }}><span className="num small">{r.revision}</span><Pill s={r.status} /></span>
                    : <span className="small muted">Add documents and start</span>}
                </button>
              )
            })}
          </div>
        ))}
      </div>
      <Err e={err} />
      {list && list.length === 0 && <div className="empty">No reports yet. Pick a report above: upload its documents, see what is still remaining, and start the agent.</div>}
      {list && list.length > 0 && (
        <div className="tablewrap">
          <table className="t">
            <thead><tr><th>Report</th><th>Revision</th><th>Where it is</th><th>Sections</th><th>Submitted</th><th /></tr></thead>
            <tbody>
              {list.map((r) => (
                <tr key={r.id}>
                  <td><Link to={`${r.id}`} style={{ fontWeight: 600 }}>{r.title || reportName(types, r.report_type)}</Link></td>
                  <td className="num">{r.revision}</td>
                  <td><GateTrack status={r.status} /></td>
                  <td className="small">{r.counts.approved || 0} of {r.sections} approved{r.counts.failed ? <>, <span style={{ color: 'var(--poor)' }}>{r.counts.failed} failed</span></> : ''}{r.counts.sent_back ? `, ${r.counts.sent_back} sent back` : ''}</td>
                  <td className="small">{r.letter_no ? `${r.letter_no}, ${fmtDate(r.letter_date)}` : ''}</td>
                  <td>{r.has_docx && <a href={`/api/reports/${r.id}/docx`}>Word file</a>}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}

/** The report's gates as a row of km stones: passed, current, ahead. */
export function GateTrack({ status }) {
  if (status === 'client_comments' || status === 'final') return <Pill s={status} />
  const at = GATES.indexOf(status)
  return (
    <span className="row" style={{ gap: 4, flexWrap: 'nowrap' }} title={GATES.map((g, i) => `${i < at ? 'done' : i === at ? 'now' : 'next'}: ${g}`).join('\n')}>
      {GATES.map((g, i) => <span key={g} style={{ width: 10, height: 12, borderRadius: '5px 5px 1px 1px', background: i < at ? 'var(--good)' : i === at ? 'var(--stone)' : 'var(--rule)', border: i === at ? '1px solid #D9A300' : 0 }} />)}
      <Pill s={status} />
    </span>
  )
}
