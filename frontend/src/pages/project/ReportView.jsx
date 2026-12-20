import { useEffect, useState } from 'react'
import { Link, useParams } from 'react-router-dom'
import { api, fmtDate, label } from '../../api'
import { Err, JobWatcher, Pill, useLoad } from '../../components/ui'
import { can, useMe } from '../../App'
import { GateTrack } from './Reports'

/** The review desk: contents | the section as it will print | facts, checks and the review trail. */
export default function ReportView({ p }) {
  const { rid } = useParams()
  const { me, refreshInbox } = useMe()
  const [r, reload, err] = useLoad(() => api.get(`/reports/${rid}`), [rid])
  const [cur, setCur] = useState(null)
  const [job, setJob] = useState(null)
  const [e2, setE2] = useState('')
  const [msg, setMsg] = useState('')
  const [panel, setPanel] = useState(null)   // 'submit' | 'client' | 'dgm_back'

  useEffect(() => { if (r?.running_job) setJob(r.running_job) }, [r?.running_job])
  useEffect(() => { if (r && !cur && r.drafts.length) setCur((r.drafts.find((d) => d.status !== 'approved') || r.drafts[0]).id) }, [r, cur])
  if (err) return <Err e={err} />
  if (!r) return <div className="muted">Loading...</div>

  const act = async (fn, ok) => { setE2(''); setMsg(''); try { const x = await fn(); if (ok) setMsg(typeof ok === 'function' ? ok(x) : ok); reload(); refreshInbox?.() } catch (x) { setE2(x.message) } }
  const pending = r.drafts.filter((d) => d.status !== 'approved').length
  const idx = r.drafts.findIndex((d) => d.id === cur)
  const next = () => { const n = r.drafts.slice(idx + 1).find((d) => d.status !== 'approved') || r.drafts[idx + 1]; if (n) setCur(n.id) }

  return (
    <div className="stack">
      <div className="row">
        <Link to={`/projects/${p.id}/reports`}>Reports</Link>
        <h2 style={{ margin: 0 }}>{r.report_type === 'qap' ? 'Quality assurance plan' : 'Inception report'} {r.revision}</h2>
        <GateTrack status={r.status} />
        <span className="spacer" />
        <span className="small muted">{r.drafts.length - pending} of {r.drafts.length} sections approved</span>
        <button onClick={() => act(async () => { const j = await api.post(`/reports/${rid}/build`); setJob(j.job_id) })}>Assemble Word file</button>
        {r.has_docx && <a className="btn" href={`/api/reports/${rid}/docx`}>Download</a>}
        {r.status === 'in_review' && <button className="primary" disabled={pending > 0} title={pending ? 'Approve every section first' : ''} onClick={() => act(() => api.post(`/reports/${rid}/to-dgm`), 'Sent to the DGM. The Word file is being assembled.')}>Send to DGM</button>}
        {r.status === 'dgm_review' && can(me, 'dgm') && <>
          <button onClick={() => setPanel('dgm_back')}>Send back</button>
          <button className="go" onClick={() => act(() => api.post(`/reports/${rid}/dgm`, { decision: 'approve' }), 'Approved by DGM. A person can now submit it and record the letter.')}>Approve report</button>
        </>}
        {r.status === 'approved' && can(me, 'pm') && <button className="primary" onClick={() => setPanel('submit')}>Record submission</button>}
        {r.status === 'submitted' && can(me, 'pm') && <button onClick={() => setPanel('client')}>Log client comments</button>}
      </div>
      <JobWatcher jobId={job} onDone={() => { reload() }} />
      {msg && <div className="banner ok">{msg}</div>}
      <Err e={e2} />
      {r.status === 'submitted' && <div className="banner info">Submitted under letter {r.letter_no} on {fmtDate(r.letter_date)}.</div>}
      {panel === 'submit' && <SubmitPanel onCancel={() => setPanel(null)} onSave={(b) => act(() => api.post(`/reports/${rid}/submitted`, b), 'Submission recorded.').then(() => setPanel(null))} />}
      {panel === 'dgm_back' && <DgmBack onCancel={() => setPanel(null)} onSave={(comment) => act(() => api.post(`/reports/${rid}/dgm`, { decision: 'send_back', comment }), 'Sent back to the team.').then(() => setPanel(null))} />}
      {panel === 'client' && <ClientPanel drafts={r.drafts} onCancel={() => setPanel(null)} onSave={(items) => act(() => api.post(`/reports/${rid}/client-comments`, items), (x) => `Revision ${x.revision} started; ${x.sections.length} section(s) are being rewritten.`).then(() => setPanel(null))} />}
      {r.gate_reviews.length > 0 && (
        <details className="panel"><summary className="small">Report decisions ({r.gate_reviews.length})</summary>
          {r.gate_reviews.map((g, i) => <div className="trail" key={i}><b>{g.user}</b> {g.gate}: {label(g.decision)} <span className="muted">{fmtDate(g.at)}</span>{g.comment && <div>{g.comment}</div>}</div>)}
        </details>
      )}
      {r.drafts.length === 0 ? <div className="empty">The agent is writing the first draft. Sections appear here as they are written.</div> : (
        <div className="review">
          <Toc drafts={r.drafts} cur={cur} setCur={setCur} />
          {cur && <Section key={cur} did={cur} report={r} onChanged={() => reload()} onNext={next} setJob={setJob} />}
        </div>
      )}
    </div>
  )
}

function Toc({ drafts, cur, setCur }) {
  const [only, setOnly] = useState(false)
  const list = only ? drafts.filter((d) => d.status !== 'approved' || d.level === 1) : drafts
  return (
    <nav className="toc" aria-label="Sections">
      <label className="small row" style={{ padding: '4px 8px', gap: 6 }}><input type="checkbox" style={{ width: 'auto' }} checked={only} onChange={(e) => setOnly(e.target.checked)} />Only sections still to check</label>
      {list.map((d) => (
        <button key={d.id} className={`${d.level === 1 ? 'l1' : ''} ${cur === d.id ? 'active' : ''}`} style={{ paddingLeft: 8 + (d.level - 1) * 12 }} onClick={() => setCur(d.id)}>
          <span>{d.title}</span><span className={`st ${d.status}`} title={label(d.status)} />
        </button>
      ))}
    </nav>
  )
}

function Section({ did, report, onChanged, onNext, setJob }) {
  const { me } = useMe()
  const [d, reload, err, setD] = useLoad(() => api.get(`/drafts/${did}`), [did])
  const [editing, setEditing] = useState(false)
  const [text, setText] = useState('')
  const [comment, setComment] = useState('')
  const [e2, setE2] = useState('')
  const [busy, setBusy] = useState(false)
  useEffect(() => () => { if (editing) api.post(`/drafts/${did}/unlock`).catch(() => {}) }, [editing, did])
  if (err) return <Err e={err} />
  if (!d) return <div className="muted">Loading...</div>

  const run = async (fn) => { setE2(''); setBusy(true); try { await fn() } catch (x) { setE2(x.message) } finally { setBusy(false) } }
  const startEdit = () => run(async () => { await api.post(`/drafts/${did}/lock`); setText(d.text || ''); setEditing(true) })
  const saveEdit = () => run(async () => { const x = await api.put(`/drafts/${did}`, { text }); setD(x); setEditing(false); onChanged() })
  const cancel = () => run(async () => { await api.post(`/drafts/${did}/unlock`); setEditing(false) })
  const decide = (decision) => run(async () => {
    const x = await api.post(`/drafts/${did}/review`, { decision, comment })
    setD(x); setComment(''); onChanged()
    if (decision === 'approve') onNext()
  })
  const regen = () => run(async () => { const j = await api.post(`/drafts/${did}/regenerate`); setJob(j.job_id) })
  const v = d.validation || {}
  const locked = d.locked_by && d.locked_by.id !== me.id
  const open = ['in_review', 'generating'].includes(report.status)

  return (
    <>
      <article className="sheet">
        <div className="row" style={{ fontFamily: 'var(--sans)', marginBottom: 10 }}>
          <Pill s={d.status} />
          <span className="small muted">{d.kind === 'ai' ? `Written by the agent${d.model ? ` (${d.model})` : ''}` : d.kind === 'fixed' ? 'Company standard text' : d.kind === 'code' ? 'Built from the data by code' : 'Heading'}, version {d.version}</span>
          <span className="spacer" />
          {locked && <span className="small" style={{ color: 'var(--fair)' }}>{d.locked_by.name} is editing</span>}
          {!editing && open && d.kind !== 'heading' && <button disabled={busy || locked} onClick={startEdit}>Edit text</button>}
        </div>
        <h2>{d.title}</h2>
        {editing ? (
          <div className="stack" style={{ fontFamily: 'var(--sans)' }}>
            <textarea value={text} onChange={(e) => setText(e.target.value)} style={{ minHeight: 320, fontFamily: 'Cambria, Georgia, serif', fontSize: 15, lineHeight: 1.6 }} />
            <div className="small muted">Leave a blank line between paragraphs. Numbers you type are checked against the facts again on save.</div>
            <div className="row"><button className="primary" disabled={busy} onClick={saveEdit}>Save text</button><button onClick={cancel}>Cancel</button></div>
          </div>
        ) : (
          <>
            {(d.text || '').split('\n\n').filter((x) => x.trim()).map((para, i) => <p key={i}>{para}</p>)}
            {!d.text && !(d.blocks || []).length && <p className="muted">{d.status === 'failed' ? 'The agent could not write a text that passes the checks. Edit it yourself or ask for a rewrite.' : 'No text in this section.'}</p>}
          </>
        )}
        <Blocks blocks={d.blocks} />
      </article>

      <aside className="facts stack">
        <Err e={e2} />
        {open && d.kind !== 'heading' && (
          <div className="panel">
            <h3>Your decision</h3>
            <textarea value={comment} onChange={(e) => setComment(e.target.value)} placeholder="What is wrong, or a note for the trail. A send-back needs a comment: the agent rewrites with it and proposes a lesson." style={{ minHeight: 76 }} />
            <div className="row" style={{ marginTop: 8 }}>
              <button className="primary" disabled={busy || editing || (d.kind === 'ai' && (v.problems || []).length > 0)} onClick={() => decide('approve')}>Approve</button>
              <button disabled={busy || !comment.trim()} onClick={() => decide('send_back')}>Send back</button>
              {d.kind === 'ai' && <button className="link" disabled={busy} onClick={regen}>Rewrite</button>}
            </div>
            {d.kind === 'ai' && (v.problems || []).length > 0 && <div className="small" style={{ color: 'var(--poor)', marginTop: 6 }}>Approve is off until the problems below are fixed.</div>}
          </div>
        )}
        {d.kind === 'ai' && (
          <div className="panel">
            <h3>Checks on this text</h3>
            {(v.problems || []).length === 0 ? <div className="issue"><span className="dot" style={{ background: 'var(--good)' }} /><span>Every number is in the facts and no old-project words were found.</span></div>
              : v.problems.map((x, i) => <div className="issue" key={i}><span className="dot error" /><span>{x}</span></div>)}
            {(v.warnings || []).map((x, i) => <div className="issue" key={'w' + i}><span className="dot warn" /><span>{x}</span></div>)}
            {v.edited_by_person && <div className="small muted">Edited by a person.</div>}
          </div>
        )}
        {d.kind !== 'ai' && (v.warnings || []).length > 0 && (
          <div className="panel"><h3>Notes</h3>{v.warnings.map((x, i) => <div className="issue" key={i}><span className="dot warn" /><span>{x}</span></div>)}</div>
        )}
        {Object.keys(d.facts || {}).length > 0 && (
          <div className="panel">
            <h3>Facts the agent was given</h3>
            <pre>{JSON.stringify(d.facts, null, 1)}</pre>
          </div>
        )}
        {(d.reviews || []).length > 0 && (
          <div className="panel">
            <h3>Review trail</h3>
            {d.reviews.map((x) => <div className="trail" key={x.id}><b>{x.user}</b> {x.gate !== 'person' ? `(${x.gate}) ` : ''}{label(x.decision)} <span className="muted">{fmtDate(x.at)}</span>{x.comment && <div>{x.comment}</div>}</div>)}
          </div>
        )}
      </aside>
    </>
  )
}

function Blocks({ blocks }) {
  if (!blocks?.length) return null
  let t = 0
  return blocks.map((b, i) => {
    if (b.type === 'h') return <div key={i} className="blk-h">{b.text}</div>
    if (b.type === 'p') return <p key={i}>{b.text}</p>
    if (b.type === 'li') return <ul key={i} style={{ margin: 0 }}><li>{b.text}</li></ul>
    if (b.type === 'table') {
      t += 1
      return (
        <div key={i}>
          {b.caption && <div className="cap">Table {t}: {b.caption}</div>}
          <div style={{ overflowX: 'auto' }}><table><thead><tr>{(b.columns || []).map((c, j) => <th key={j}>{c}</th>)}</tr></thead>
            <tbody>{(b.rows || []).map((row, j) => <tr key={j}>{row.map((c, k) => <td key={k}>{c}</td>)}</tr>)}</tbody></table></div>
        </div>
      )
    }
    if (b.type === 'photos') return <div key={i} className="cap">[Site photographs: {b.topic}]</div>
    return null
  })
}

function SubmitPanel({ onSave, onCancel }) {
  const [b, setB] = useState({ letter_no: '', letter_date: new Date().toISOString().slice(0, 10) })
  return (
    <div className="panel">
      <h3>Record the submission</h3>
      <p className="small muted">Submit the report to the client as usual (letter, email or portal), then record it here. This marks the activity submitted.</p>
      <div className="fields">
        <label className="f"><span>Letter number</span><input value={b.letter_no} onChange={(e) => setB({ ...b, letter_no: e.target.value })} /></label>
        <label className="f"><span>Letter date</span><input type="date" value={b.letter_date} onChange={(e) => setB({ ...b, letter_date: e.target.value })} /></label>
      </div>
      <div className="row" style={{ marginTop: 12 }}><button className="primary" disabled={!b.letter_no.trim()} onClick={() => onSave(b)}>Record submission</button><button onClick={onCancel}>Cancel</button></div>
    </div>
  )
}

function DgmBack({ onSave, onCancel }) {
  const [c, setC] = useState('')
  return (
    <div className="panel">
      <h3>Send the report back</h3>
      <textarea value={c} onChange={(e) => setC(e.target.value)} placeholder="What needs to change" />
      <div className="row" style={{ marginTop: 10 }}><button className="primary" disabled={!c.trim()} onClick={() => onSave(c)}>Send back</button><button onClick={onCancel}>Cancel</button></div>
    </div>
  )
}

function ClientPanel({ drafts, onSave, onCancel }) {
  const [items, setItems] = useState([{ draft_id: '', comment: '', task_id: '' }])
  const set = (i, k, v) => setItems(items.map((x, j) => (j === i ? { ...x, [k]: v } : x)))
  const ok = items.filter((x) => x.draft_id && x.comment.trim())
  return (
    <div className="panel">
      <h3>Client comments</h3>
      <p className="small muted">Put each comment against the section it is about. Saving starts the next revision: those sections are rewritten with the comment, everything else carries over approved.</p>
      {items.map((x, i) => (
        <div className="fields" key={i} style={{ marginBottom: 10 }}>
          <label className="f"><span>Section</span><select value={x.draft_id} onChange={(e) => set(i, 'draft_id', Number(e.target.value))}><option value="">-</option>{drafts.filter((d) => d.kind !== 'heading').map((d) => <option key={d.id} value={d.id}>{d.title}</option>)}</select></label>
          <label className="f"><span>Client's ref.</span><input value={x.task_id} onChange={(e) => set(i, 'task_id', e.target.value)} placeholder="e.g. C-12" /></label>
          <label className="f wide"><span>Comment</span><textarea value={x.comment} onChange={(e) => set(i, 'comment', e.target.value)} style={{ minHeight: 56 }} /></label>
        </div>
      ))}
      <div className="row"><button onClick={() => setItems([...items, { draft_id: '', comment: '', task_id: '' }])}>Add comment</button><span className="spacer" />
        <button onClick={onCancel}>Cancel</button><button className="primary" disabled={!ok.length} onClick={() => onSave(ok)}>Start next revision</button></div>
    </div>
  )
}
