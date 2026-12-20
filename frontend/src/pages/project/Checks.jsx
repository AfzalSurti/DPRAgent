import { useState } from 'react'
import { useNavigate } from 'react-router-dom'
import { api } from '../../api'
import { ChainageStrip, Err, useLoad } from '../../components/ui'

const FORM_NAME = { PROJECT: 'Project details' }

export default function Checks({ p }) {
  const nav = useNavigate()
  const [type, setType] = useState('inception')
  const [c, reload, err] = useLoad(() => api.get(`/projects/${p.id}/checks?report_type=${type}`), [p.id, type])
  const [strip, reloadStrip] = useLoad(() => api.get(`/projects/${p.id}/strip`), [p.id])
  const [e2, setE2] = useState('')
  const start = async () => {
    setE2('')
    try { const r = await api.post(`/projects/${p.id}/reports`, { report_type: type }); nav(`/projects/${p.id}/reports/${r.report_id}`) } catch (x) { setE2(x.message) }
  }
  const groups = {}
  for (const i of c?.issues || []) (groups[i.form] = groups[i.form] || []).push(i)

  return (
    <div className="stack">
      <div className="row">
        <div><h2 style={{ margin: 0 }}>Checks before the agent writes</h2><div className="small muted">Code checks the data, not the model. Errors block the report; warnings are for you to judge.</div></div>
        <span className="spacer" />
        <select value={type} onChange={(e) => setType(e.target.value)} style={{ width: 'auto' }}><option value="inception">Inception report</option><option value="qap">Quality assurance plan</option></select>
        <button onClick={() => { reload(); reloadStrip() }}>Run checks again</button>
      </div>
      <ChainageStrip start={p.start_ch} end={p.end_ch} lanes={strip?.lanes || []} />
      <Err e={err || e2} />
      {c && (
        <>
          <div className={`banner ${c.ok ? 'ok' : 'err'}`}>
            <div className="row">
              <span>{c.ok ? `Ready. No errors${c.warnings ? `, ${c.warnings} warning(s) to look at` : ''}.` : `${c.errors} error(s) to fix before the agent can write this report${c.warnings ? `, and ${c.warnings} warning(s)` : ''}.`}</span>
              <span className="spacer" />
              {c.ok && <button className="go" onClick={start}>Start the {type === 'qap' ? 'QAP' : 'inception report'}</button>}
            </div>
          </div>
          {Object.entries(groups).map(([form, list]) => (
            <div className="panel" key={form}>
              <h3>{FORM_NAME[form] || form}</h3>
              {list.map((i, k) => <div className="issue" key={k}><span className={`dot ${i.level === 'error' ? 'error' : 'warn'}`} /><span>{i.message}</span></div>)}
            </div>
          ))}
        </>
      )}
    </div>
  )
}
