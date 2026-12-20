import { useState } from 'react'
import { api, fmtDate } from '../../api'
import { Err, useLoad } from '../../components/ui'
import { can, useMe } from '../../App'

export default function Team({ p }) {
  const { me } = useMe()
  const [roles] = useLoad(() => api.get('/roles'))
  const [users] = useLoad(() => api.get('/users'))
  const [ov, reload] = useLoad(() => api.get(`/projects/${p.id}/role-overrides`), [p.id])
  const [log] = useLoad(() => (can(me, 'pm') ? api.get(`/admin/audit?project_id=${p.id}&limit=150`) : Promise.resolve([])), [p.id])
  const [err, setErr] = useState('')
  const set = async (role_code, user_id) => { setErr(''); try { await api.put(`/projects/${p.id}/role-overrides`, { role_code, user_id: user_id ? Number(user_id) : null }); reload() } catch (x) { setErr(x.message) } }
  const ovBy = Object.fromEntries((ov || []).map((o) => [o.role_code, o]))
  return (
    <div className="split">
      <div className="stack">
        <div><h2 style={{ margin: 0 }}>Who does what on this project</h2><div className="small muted">By default each role's company holder works on every project. Pick someone else here for this project only.</div></div>
        <Err e={err} />
        <div className="tablewrap"><table className="t">
          <thead><tr><th>Role</th><th>Company holder</th><th>On this project</th></tr></thead>
          <tbody>{(roles || []).map((r) => (
            <tr key={r.code}>
              <td>{r.name}</td>
              <td className="small">{r.holder?.name || <span className="muted">nobody</span>}</td>
              <td>{can(me, 'pm') ? (
                <select value={ovBy[r.code]?.user_id || ''} onChange={(e) => set(r.code, e.target.value)} style={{ width: 'auto', maxWidth: 220 }}>
                  <option value="">Same as company</option>{(users || []).filter((u) => u.active || !u.has_password).map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
                </select>) : (ovBy[r.code]?.user || '')}</td>
            </tr>))}</tbody>
        </table></div>
      </div>
      {can(me, 'pm') && (
        <div className="stack">
          <h3 style={{ margin: 0 }}>Project log</h3>
          <div className="panel" style={{ maxHeight: '70vh', overflow: 'auto' }}>
            {(log || []).length === 0 && <div className="small muted">Nothing logged yet.</div>}
            {(log || []).map((a) => (
              <div className="trail" key={a.id}><b>{a.user}</b> {a.action.replace(/_/g, ' ')} <span className="muted">{fmtDate(a.at)} {a.at?.slice(11, 16)}</span>
                {a.detail && Object.keys(a.detail).length > 0 && <div className="small muted">{Object.entries(a.detail).map(([k, v]) => `${k}: ${typeof v === 'object' ? JSON.stringify(v) : v}`).join('; ').slice(0, 200)}</div>}
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  )
}
