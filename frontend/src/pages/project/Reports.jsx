import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, fmtDate } from '../../api'
import { Err, Pill, useLoad } from '../../components/ui'

const TYPE = { inception: 'Inception report', qap: 'Quality assurance plan' }
const GATES = ['generating', 'in_review', 'dgm_review', 'approved', 'submitted']

export default function Reports({ p }) {
  const nav = useNavigate()
  const [list, , err] = useLoad(() => api.get(`/projects/${p.id}/reports`), [p.id])
  const [e2, setE2] = useState('')
  const start = async (report_type) => {
    setE2('')
    try { const r = await api.post(`/projects/${p.id}/reports`, { report_type }); nav(`/projects/${p.id}/reports/${r.report_id}`) } catch (x) { setE2(x.message) }
  }
  return (
    <div className="stack">
      <div className="row">
        <div><h2 style={{ margin: 0 }}>Reports</h2><div className="small muted">The agent drafts each section from the data. People approve every section, the DGM approves the report, and a person submits it. The agent never submits.</div></div>
        <span className="spacer" />
        <button onClick={() => start('qap')}>New QAP</button>
        <button className="go" onClick={() => start('inception')}>New inception report</button>
      </div>
      <Err e={err || e2} />
      {list && list.length === 0 && <div className="empty">No reports yet. Fill the Data desk, pass the Checks, then start the inception report.</div>}
      {list && list.length > 0 && (
        <div className="tablewrap">
          <table className="t">
            <thead><tr><th>Report</th><th>Revision</th><th>Where it is</th><th>Sections</th><th>Submitted</th><th /></tr></thead>
            <tbody>
              {list.map((r) => (
                <tr key={r.id}>
                  <td><Link to={`${r.id}`} style={{ fontWeight: 600 }}>{TYPE[r.report_type] || r.report_type}</Link></td>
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
