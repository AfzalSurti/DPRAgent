import { Fragment, useState } from 'react'
import { api, fmtDate, label } from '../../api'
import { Err, Pill, useLoad } from '../../components/ui'
import { can, useMe } from '../../App'

const STATUSES = ['not_started', 'in_progress', 'review', 'compliance', 'submitted', 'na']

export default function Activities({ p }) {
  const { me } = useMe()
  const [d, reload, err] = useLoad(() => api.get(`/projects/${p.id}/activities`), [p.id])
  const [roles] = useLoad(() => api.get('/roles'))
  const [show, setShow] = useState('open')
  const [open, setOpen] = useState(null)
  const [e2, setE2] = useState('')
  if (err) return <Err e={err} />
  if (!d) return <div className="muted">Loading...</div>
  if (!d.activities.length) return <div className="empty">No activities yet. Confirm the scope on the RFP &amp; scope tab and the activities are created with due dates from the stage programme.</div>

  const mine = (a) => a.holder_id === me.id
  const edit = (a) => can(me, 'pm') || mine(a)
  const vis = d.activities.filter((a) => a.scope !== 'not_in_scope').filter((a) =>
    show === 'all' ? true : show === 'mine' ? mine(a) : show === 'overdue' ? a.overdue : !['submitted', 'na'].includes(a.status))
  const patch = async (a, body) => { setE2(''); try { await api.patch(`/activities/${a.id}`, body); reload() } catch (x) { setE2(x.message) } }
  const total = d.activities.filter((a) => a.scope !== 'not_in_scope' && !a.clerical)
  const done = total.filter((a) => a.status === 'submitted').length

  return (
    <div className="stack">
      <div className="kpis">
        <div><b className="num">{done} / {total.length}</b><span>technical activities submitted</span></div>
        <div><b className="num">{d.activities.filter((a) => a.overdue).length}</b><span>overdue</span></div>
        <div><b className="num">{d.activities.filter((a) => mine(a) && !['submitted', 'na'].includes(a.status)).length}</b><span>open with you</span></div>
      </div>
      <div className="row">
        {[['open', 'Open'], ['mine', 'Mine'], ['overdue', 'Overdue'], ['all', 'All']].map(([k, l]) => <button key={k} className={show === k ? 'primary' : ''} onClick={() => setShow(k)}>{l}</button>)}
        <span className="spacer" />
        <button onClick={async () => { await api.post(`/admin/bots/run?project_id=${p.id}`); alert('The role bots are checking this project now. New requests will land in people\'s inboxes.') }}>Run the role bots now</button>
      </div>
      <Err e={e2} />
      <div className="tablewrap">
        <table className="t">
          <thead><tr><th>Code</th><th>Activity</th><th>Role / holder</th><th>Due</th><th>Status</th><th>Inputs</th></tr></thead>
          <tbody>
            {d.stages.map((st) => {
              const rows = vis.filter((a) => a.stage_no === st.no)
              if (!rows.length) return null
              return (
                <Fragment key={st.no}>
                  <tr className="stagehead"><td colSpan={6}>Stage {st.no}: {st.name}{st.final_day ? <span className="small muted" style={{ fontFamily: 'var(--sans)', fontWeight: 400 }}> &nbsp;final by day {st.final_day}{st.payment_pct ? `, ${st.payment_pct}% payment` : ''}</span> : null}</td></tr>
                  {rows.map((a) => (
                    <Fragment key={a.id}>
                      <tr className={a.status === 'na' ? 'na' : ''}>
                        <td className="num">{a.code}</td>
                        <td className="name">{a.name} {a.scope === 'added' && <Pill s="added">RFP</Pill>} {a.scope === 'excess' && <Pill s="excess" />} {a.report_type && <Pill s="remain">report</Pill>}</td>
                        <td className="small">{can(me, 'pm') ? (
                          <select value={a.role_code || ''} onChange={(e) => patch(a, { role_code: e.target.value })} style={{ width: 'auto', maxWidth: 160 }}>
                            <option value="">-</option>{(roles || []).map((r) => <option key={r.code} value={r.code}>{r.name}</option>)}
                          </select>) : a.role_code}<div className="muted">{a.holder || 'no holder'}</div></td>
                        <td className="small">{a.overdue ? <Pill s="overdue">{fmtDate(a.due_date)}</Pill> : fmtDate(a.due_date)}{a.submitted_date && <div className="muted">sent {fmtDate(a.submitted_date)}</div>}</td>
                        <td>{edit(a) ? (
                          <select value={a.status} onChange={(e) => patch(a, { status: e.target.value })} style={{ width: 'auto' }}>
                            {STATUSES.map((s) => <option key={s} value={s}>{label(s)}</option>)}
                          </select>) : <Pill s={a.status} />}</td>
                        <td><button className="link" onClick={() => setOpen(open === a.id ? null : a.id)}>{(a.inputs || []).length} inputs, {a.files.length} files</button></td>
                      </tr>
                      {open === a.id && <tr><td /><td colSpan={5}><ActivityDetail a={a} canEdit={edit(a)} patch={patch} reload={reload} /></td></tr>}
                    </Fragment>
                  ))}
                </Fragment>
              )
            })}
          </tbody>
        </table>
      </div>
    </div>
  )
}

const INPUT_HINT = { form: 'Filled on the Data desk', field: 'Set on the Overview tab', photos: 'Uploaded on the Data desk, Photos', upstream: 'Another activity must be done first' }

function ActivityDetail({ a, canEdit, patch, reload }) {
  const [err, setErr] = useState('')
  const [remark, setRemark] = useState(a.remark || '')
  const [pending, setPending] = useState(a.pending_with || '')
  const up = async (key, f) => { setErr(''); try { await api.upload(`/activities/${a.id}/files`, { input_key: key, file: f }); reload() } catch (x) { setErr(x.message) } }
  const del = async (f) => { if (!window.confirm(`Remove ${f.filename}?`)) return; try { await api.del(`/files/${f.id}`); reload() } catch (x) { setErr(x.message) } }
  return (
    <div style={{ padding: '6px 0 12px' }}>
      <Err e={err} />
      <div className="small muted" style={{ marginBottom: 6 }}>The role bot checks these inputs every morning and asks the holder for anything missing.</div>
      {(a.inputs || []).map((inp) => {
        const files = a.files.filter((f) => f.input_key === inp.key)
        return (
          <div key={inp.key} className="issue">
            <span className={`dot ${inp.type === 'file' && !files.length ? 'warn' : ''}`} style={inp.type === 'file' && files.length ? { background: 'var(--good)' } : undefined} />
            <div style={{ flex: 1 }}>
              <b>{inp.label}</b> <span className="small muted">{INPUT_HINT[inp.type] || ''}{inp.form ? ` (${inp.form})` : ''}</span>
              {files.map((f) => <div key={f.id} className="small"><a href={`/api/files/${f.id}`}>{f.filename}</a> <button className="link danger" onClick={() => del(f)}>remove</button></div>)}
            </div>
            {inp.type === 'file' && <label className="btn">Upload<input type="file" hidden onChange={(e) => e.target.files[0] && up(inp.key, e.target.files[0])} /></label>}
          </div>
        )
      })}
      <div className="issue">
        <span className="dot" />
        <div style={{ flex: 1 }}><b>Other files</b>{a.files.filter((f) => !(a.inputs || []).some((i) => i.key === f.input_key)).map((f) => <div key={f.id} className="small"><a href={`/api/files/${f.id}`}>{f.filename}</a> <button className="link danger" onClick={() => del(f)}>remove</button></div>)}</div>
        <label className="btn">Upload<input type="file" hidden onChange={(e) => e.target.files[0] && up('other', e.target.files[0])} /></label>
      </div>
      {canEdit && (
        <div className="fields" style={{ marginTop: 10 }}>
          <label className="f"><span>Pending with</span><input value={pending} onChange={(e) => setPending(e.target.value)} onBlur={() => pending !== (a.pending_with || '') && patch(a, { pending_with: pending })} placeholder="e.g. client, PWD division" /></label>
          <label className="f"><span>Due date</span><input type="date" defaultValue={a.due_date || ''} onBlur={(e) => e.target.value !== (a.due_date || '') && patch(a, { due_date: e.target.value })} /></label>
          <label className="f wide"><span>Remark</span><input value={remark} onChange={(e) => setRemark(e.target.value)} onBlur={() => remark !== (a.remark || '') && patch(a, { remark })} /></label>
        </div>
      )}
    </div>
  )
}
