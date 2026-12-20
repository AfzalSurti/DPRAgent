import { useState } from 'react'
import { api, fmtDate } from '../../api'
import { Err, JobWatcher, Pill, useLoad } from '../../components/ui'
import { can, useMe } from '../../App'

export default function Scope({ p, reloadProject }) {
  const { me } = useMe()
  const [s, reload, err] = useLoad(() => api.get(`/projects/${p.id}/scope`), [p.id])
  const [roles] = useLoad(() => api.get('/roles'))
  const [job, setJob] = useState(null)
  const [busy, setBusy] = useState(false)
  const [e2, setE2] = useState('')
  const [msg, setMsg] = useState('')
  const [filter, setFilter] = useState('all')
  const [add, setAdd] = useState({ name: '', stage_no: 1, role_code: '', rfp_reference: '' })
  const pm = can(me, 'pm')

  const run = async (fn) => { setE2(''); setMsg(''); setBusy(true); try { await fn() } catch (x) { setE2(x.message) } finally { setBusy(false) } }
  const upload = (f) => run(async () => { const r = await api.upload(`/projects/${p.id}/rfp`, { file: f }); setJob(r.job_id) })
  const standard = () => run(async () => {
    if (s?.items?.length && !window.confirm('This replaces the current scope list with the full standard list. Go ahead?')) return
    await api.post(`/projects/${p.id}/scope/standard`); reload(); reloadProject()
  })
  const setStatus = (it, status) => run(async () => { await api.patch(`/projects/${p.id}/scope/${it.id}`, { status }); reload() })
  const setRole = (it, role_code) => run(async () => { await api.patch(`/projects/${p.id}/scope/${it.id}`, { role_code }); reload() })
  const confirm = () => run(async () => { const r = await api.post(`/projects/${p.id}/scope/confirm`); setMsg(`Scope confirmed. ${r.created} activities created with due dates; the role bots have been asked to check inputs.`); reload(); reloadProject() })
  const promote = (it) => run(async () => { const r = await api.post(`/projects/${p.id}/promote/${it.id}`); setMsg(`Added to the standard list as ${r.code}.`); reload() })
  const addItem = (e) => { e.preventDefault(); run(async () => { await api.post(`/projects/${p.id}/scope`, { ...add, stage_no: Number(add.stage_no), role_code: add.role_code || null }); setAdd({ ...add, name: '', rfp_reference: '' }); reload() }) }

  if (err) return <Err e={err} />
  if (!s) return <div className="muted">Loading...</div>
  const items = s.items.filter((i) => filter === 'all' || i.status === filter)
  const count = (st) => s.items.filter((i) => i.status === st).length
  const stages = [...new Set(items.map((i) => i.stage_no))].sort((a, b) => a - b)
  const rfpStages = Object.entries(s.rfp_stages || {})

  return (
    <div className="stack">
      <JobWatcher jobId={job} title="Agent reading the RFP" onDone={() => { reload(); reloadProject() }} />
      <Err e={e2} />
      {msg && <div className="banner ok">{msg}</div>}
      <div className="split">
        <div className="panel">
          <h3>The RFP decides the scope</h3>
          <p className="small muted">Upload the RFP PDF. The agent reads the Terms of Reference and marks each standard activity as in scope, not in scope, or added (asked for by this RFP but not in our standard list), with the RFP clause as the reason. You check and confirm. Anything the client asks for later that is not in the RFP is excess and goes in the Excess register.</p>
          {pm && (
            <div className="row" style={{ marginTop: 12 }}>
              <label className="btn primary">Upload RFP (PDF)<input type="file" accept=".pdf" hidden disabled={busy} onChange={(e) => e.target.files[0] && upload(e.target.files[0])} /></label>
              <button onClick={standard} disabled={busy}>Use the standard list (no RFP)</button>
            </div>
          )}
          {s.rfps.length > 0 && <p className="small" style={{ marginTop: 10 }}>Read so far: {s.rfps.map((r) => `${r.filename} (${fmtDate(r.uploaded_at)})`).join('; ')}</p>}
        </div>
        <div className="panel">
          <h3>What the RFP says about stages</h3>
          {rfpStages.length === 0 && <p className="small muted">Nothing read yet. Standard stage timings apply.</p>}
          {rfpStages.length > 0 && (
            <table className="t"><thead><tr><th>Stage</th><th>Draft day</th><th>Final day</th><th>Payment %</th></tr></thead>
              <tbody>{rfpStages.map(([k, v]) => <tr key={k}><td>{k}</td><td className="num">{v.draft_day ?? ''}</td><td className="num">{v.final_day ?? ''}</td><td className="num">{v.payment_pct ?? ''}</td></tr>)}</tbody></table>
          )}
          {(s.notes || []).length > 0 && <ul className="small" style={{ marginTop: 10 }}>{s.notes.map((n, i) => <li key={i}>{n}</li>)}</ul>}
        </div>
      </div>

      {s.items.length > 0 && (
        <>
          <div className="row">
            <h3 style={{ margin: 0 }}>Scope list</h3>
            {['all', 'in_scope', 'added', 'not_in_scope'].map((f) => (
              <button key={f} className={filter === f ? 'primary' : ''} onClick={() => setFilter(f)}>
                {f === 'all' ? `All ${s.items.length}` : <>{label(f)} {count(f)}</>}
              </button>
            ))}
            <span className="spacer" />
            {pm && <button className="go" disabled={busy} onClick={confirm}>{p.status === 'active' ? 'Re-confirm scope' : 'Confirm scope and create activities'}</button>}
          </div>
          <div className="tablewrap">
            <table className="t">
              <thead><tr><th>Code</th><th>Activity</th><th>Scope</th><th>Why (RFP reference)</th><th>Role</th>{can(me, 'dgm') && <th />}</tr></thead>
              <tbody>
                {stages.map((st) => (
                  <ScopeStage key={st} st={st} items={items.filter((i) => i.stage_no === st)} pm={pm} dgm={can(me, 'dgm')} roles={roles || []}
                    setStatus={setStatus} setRole={setRole} promote={promote} />
                ))}
              </tbody>
            </table>
          </div>
          {pm && (
            <form className="panel" onSubmit={addItem}>
              <h3>Add an activity the RFP asks for</h3>
              <div className="fields">
                <label className="f wide"><span>Activity</span><input value={add.name} onChange={(e) => setAdd({ ...add, name: e.target.value })} required /></label>
                <label className="f"><span>Stage</span><select value={add.stage_no} onChange={(e) => setAdd({ ...add, stage_no: e.target.value })}>{[0, 1, 2, 3, 4, 5, 6, 7, 8].map((n) => <option key={n}>{n}</option>)}</select></label>
                <label className="f"><span>Role</span><select value={add.role_code} onChange={(e) => setAdd({ ...add, role_code: e.target.value })}><option value="">-</option>{(roles || []).map((r) => <option key={r.code} value={r.code}>{r.name}</option>)}</select></label>
                <label className="f"><span>RFP clause</span><input value={add.rfp_reference} onChange={(e) => setAdd({ ...add, rfp_reference: e.target.value })} placeholder="e.g. ToR 3.4 (vi)" /></label>
              </div>
              <div style={{ marginTop: 12 }}><button className="primary" disabled={busy}>Add to scope</button></div>
            </form>
          )}
        </>
      )}
      {s.items.length === 0 && <div className="empty">No scope yet. Upload the RFP, or start from the standard list of 163 activities.</div>}
    </div>
  )
}

const label = (s) => ({ in_scope: 'In scope', added: 'Added', not_in_scope: 'Not in scope' }[s] || s)

function ScopeStage({ st, items, pm, dgm, roles, setStatus, setRole, promote }) {
  return (
    <>
      <tr className="stagehead"><td colSpan={dgm ? 6 : 5}>Stage {st}</td></tr>
      {items.map((it) => (
        <tr key={it.id} className={it.status === 'not_in_scope' ? 'na' : ''}>
          <td className="num">{it.code}</td>
          <td className="name">{it.name}</td>
          <td>{pm ? (
            <select value={it.status} onChange={(e) => setStatus(it, e.target.value)} style={{ width: 'auto' }}>
              <option value="in_scope">In scope</option><option value="added">Added</option><option value="not_in_scope">Not in scope</option>
            </select>) : <Pill s={it.status} />}</td>
          <td className="small">{[it.reason, it.rfp_reference].filter(Boolean).join(' / ')}</td>
          <td>{pm ? (
            <select value={it.role_code || ''} onChange={(e) => setRole(it, e.target.value)} style={{ width: 'auto', maxWidth: 170 }}>
              <option value="">-</option>{roles.map((r) => <option key={r.code} value={r.code}>{r.name}</option>)}
            </select>) : it.role_code}</td>
          {dgm && <td>{!it.standard && <button className="link" onClick={() => promote(it)} title="This keeps coming up: make it part of the standard list">Add to standard list</button>}</td>}
        </tr>
      ))}
    </>
  )
}
