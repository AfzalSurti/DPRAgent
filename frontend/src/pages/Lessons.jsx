import { useState } from 'react'
import { api, fmtDate } from '../api'
import { Err, Pill, reportName, useLoad, useReportTypes } from '../components/ui'
import { can, useMe } from '../App'

export default function Lessons() {
  const { me } = useMe()
  const types = useReportTypes()
  const [list, reload, err] = useLoad(() => api.get('/lessons'))
  const [stats] = useLoad(() => api.get('/section-stats'))
  const [add, setAdd] = useState({ section_key: '', text: '', report_type: 'inception' })
  const [e2, setE2] = useState('')
  const pm = can(me, 'pm')
  const set = async (l, body) => { setE2(''); try { await api.patch(`/lessons/${l.id}`, body); reload() } catch (x) { setE2(x.message) } }
  const create = async (e) => { e.preventDefault(); setE2(''); try { await api.post('/lessons', add); setAdd({ ...add, text: '' }); reload() } catch (x) { setE2(x.message) } }
  const proposed = (list || []).filter((l) => l.status === 'proposed')
  return (
    <div className="page">
      <div className="pagehead"><div><h1>Lessons</h1><div className="sub">How the agent gets better. When a reviewer sends a section back, the agent proposes a lesson. Once a person approves it, it goes into the prompt for that section on every project.</div></div></div>
      <Err e={err || e2} />
      <div className="split">
        <div className="stack">
          {proposed.length > 0 && <h3 style={{ margin: 0 }}>Waiting for a decision ({proposed.length})</h3>}
          {(list || []).length === 0 && <div className="empty">No lessons yet. They appear after the first send-back.</div>}
          {(list || []).map((l) => <Lesson key={l.id} l={l} pm={pm} set={set} types={types} />)}
        </div>
        <div className="stack">
          {pm && (
            <form className="panel" onSubmit={create}>
              <h3>Write a lesson yourself</h3>
              <div className="fields">
                <label className="f"><span>Report</span><select value={add.report_type} onChange={(e) => setAdd({ ...add, report_type: e.target.value })}>{types.map((t) => <option key={t.key} value={t.key}>{t.title}</option>)}</select></label>
                <label className="f"><span>Section key</span><input value={add.section_key} onChange={(e) => setAdd({ ...add, section_key: e.target.value })} placeholder="e.g. s_pavement" required /></label>
                <label className="f wide"><span>Rule</span><textarea value={add.text} onChange={(e) => setAdd({ ...add, text: e.target.value })} required placeholder="e.g. State the carriageway width as a range, not an average." /></label>
              </div>
              <div style={{ marginTop: 10 }}><button className="primary">Add approved lesson</button></div>
            </form>
          )}
          <div className="panel">
            <h3>Sections sent back most</h3>
            <p className="small muted">A section that keeps coming back needs its facts or its prompt fixed, not more lessons.</p>
            {(stats || []).length === 0 && <div className="small muted">No send-backs yet.</div>}
            {(stats || []).slice(0, 15).map((s) => (
              <details key={s.key} className="issue" style={{ display: 'block' }}>
                <summary><b className="num">{s.sent_back}</b> &nbsp;{s.title} <span className="small muted">{s.key}</span></summary>
                <ul className="small">{s.comments.map((c, i) => <li key={i}>{c}</li>)}</ul>
              </details>
            ))}
          </div>
        </div>
      </div>
    </div>
  )
}

function Lesson({ l, pm, set, types }) {
  const [text, setText] = useState(l.text)
  return (
    <div className="panel">
      <div className="row small" style={{ marginBottom: 6 }}><Pill s={l.status} /><span className="muted">{reportName(types, l.report_type)}, {l.section_key}, {fmtDate(l.created_at)}{l.approved_by ? `, approved by ${l.approved_by}` : ''}</span></div>
      {pm && l.status === 'proposed' ? <textarea value={text} onChange={(e) => setText(e.target.value)} style={{ minHeight: 60 }} /> : <div>{l.text}</div>}
      {pm && (
        <div className="row" style={{ marginTop: 8 }}>
          {l.status !== 'approved' && <button className="primary" onClick={() => set(l, { status: 'approved', text })}>Approve</button>}
          {l.status !== 'rejected' && <button onClick={() => set(l, { status: 'rejected' })}>{l.status === 'approved' ? 'Retire' : 'Reject'}</button>}
        </div>
      )}
    </div>
  )
}
