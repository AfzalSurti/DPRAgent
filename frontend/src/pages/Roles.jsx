import { useState } from 'react'
import { api, fmtDate } from '../api'
import { Err, JobWatcher, useLoad } from '../components/ui'
import { can, useMe } from '../App'

export default function Roles() {
  const { me } = useMe()
  const [roles, reload, err] = useLoad(() => api.get('/roles'))
  const [users] = useLoad(() => api.get('/users'))
  const [hand, setHand] = useState(null)
  const [job, setJob] = useState(null)
  const [msg, setMsg] = useState('')
  const [e2, setE2] = useState('')
  const doHand = async () => {
    setE2('')
    try { const r = await api.post(`/roles/${hand.code}/handover`, { user_id: Number(hand.user_id), note: hand.note || '' }); setMsg(`${r.role} handed over. ${r.moved_items || 0} open item(s) moved to the new holder.`); setHand(null); reload() } catch (x) { setE2(x.message) }
  }
  const runBot = async (code) => { const r = await api.post(`/admin/bots/run${code ? `?role_code=${code}` : ''}`); setJob(r.job_id) }
  return (
    <div className="page">
      <div className="pagehead">
        <div><h1>Roles &amp; bots</h1><div className="sub">Work belongs to a role, not a person. Each role has a bot that checks its activities' inputs every morning and asks the holder for what is missing. When someone leaves, hand the role over and the open work moves with it.</div></div>
        <span className="spacer" />
        <button onClick={() => runBot()}>Run all bots now</button>
      </div>
      <JobWatcher jobId={job} title="Role bots" onDone={reload} />
      {msg && <div className="banner ok">{msg}</div>}
      <Err e={err || e2} />
      {hand && (
        <div className="panel" style={{ marginBottom: 16 }}>
          <h3>Hand over: {hand.name}</h3>
          <div className="fields">
            <label className="f"><span>New holder</span><select value={hand.user_id} onChange={(e) => setHand({ ...hand, user_id: e.target.value })}><option value="">-</option>{(users || []).filter((u) => u.active || !u.has_password).map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}</select></label>
            <label className="f wide"><span>Note</span><input value={hand.note || ''} onChange={(e) => setHand({ ...hand, note: e.target.value })} placeholder="e.g. moved to another project" /></label>
          </div>
          <div className="row" style={{ marginTop: 12 }}><button className="primary" disabled={!hand.user_id} onClick={doHand}>Hand over today</button><button onClick={() => setHand(null)}>Cancel</button></div>
        </div>
      )}
      <div className="tablewrap"><table className="t">
        <thead><tr><th>Role</th><th>Holder</th><th>Open items</th><th>History</th><th /></tr></thead>
        <tbody>{(roles || []).map((r) => (
          <tr key={r.code}>
            <td><b>{r.name}</b><div className="small muted">{r.description}</div></td>
            <td>{r.holder ? <>{r.holder.name}<div className="small muted">since {fmtDate(r.since)}</div></> : <span className="muted">nobody</span>}</td>
            <td className="num">{r.open_items || ''}</td>
            <td className="small">{r.history.map((h, i) => <div key={i}>{h.user}, {fmtDate(h.from)} to {fmtDate(h.to)}</div>)}</td>
            <td className="row" style={{ flexWrap: 'nowrap' }}>
              {can(me, 'dgm') && <button onClick={() => setHand({ code: r.code, name: r.name, user_id: '' })}>Hand over</button>}
              <button className="link" onClick={() => runBot(r.code)}>Run bot</button>
            </td>
          </tr>))}</tbody>
      </table></div>
    </div>
  )
}
