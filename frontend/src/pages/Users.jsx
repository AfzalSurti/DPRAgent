import { useState } from 'react'
import { api } from '../api'
import { Err, Pill, useLoad } from '../components/ui'
import { can, useMe } from '../App'

const ACCESS = { admin: 'Admin', dgm: 'DGM', pm: 'Project manager', member: 'Team member', field: 'Field staff' }

export default function Users() {
  const { me } = useMe()
  const [list, reload, err] = useLoad(() => api.get('/users'))
  const [add, setAdd] = useState(null)
  const [e2, setE2] = useState('')
  const [msg, setMsg] = useState('')
  if (!can(me, 'admin')) return <div className="page"><div className="banner err">Only an admin can manage people.</div></div>
  const patch = async (u, body, note) => { setE2(''); setMsg(''); try { await api.patch(`/users/${u.id}`, body); if (note) setMsg(note); reload() } catch (x) { setE2(x.message) } }
  const reset = (u) => {
    const pw = window.prompt(`New password for ${u.name} (at least 8 characters). Tell them to change it after signing in.`)
    if (pw) patch(u, { password: pw, active: true }, `Password set for ${u.name}. Their account is active.`)
  }
  const create = async (e) => { e.preventDefault(); setE2(''); try { await api.post('/users', add); setAdd(null); reload() } catch (x) { setE2(x.message) } }
  return (
    <div className="page">
      <div className="pagehead">
        <div><h1>People</h1><div className="sub">Everyone signs in with their own account. People without a password cannot sign in yet: set one to let them in.</div></div>
        <span className="spacer" />
        <button className="primary" onClick={() => setAdd({ name: '', email: '', access: 'member', password: '' })}>Add a person</button>
      </div>
      {msg && <div className="banner ok">{msg}</div>}
      <Err e={err || e2} />
      {add && (
        <form className="panel" onSubmit={create} style={{ marginBottom: 16 }}>
          <div className="fields">
            <label className="f"><span>Name</span><input value={add.name} onChange={(e) => setAdd({ ...add, name: e.target.value })} required /></label>
            <label className="f"><span>Email</span><input type="email" value={add.email} onChange={(e) => setAdd({ ...add, email: e.target.value })} required /></label>
            <label className="f"><span>Access</span><select value={add.access} onChange={(e) => setAdd({ ...add, access: e.target.value })}>{Object.entries(ACCESS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></label>
            <label className="f"><span>First password</span><input value={add.password} onChange={(e) => setAdd({ ...add, password: e.target.value })} minLength={8} required /></label>
          </div>
          <div className="row" style={{ marginTop: 12 }}><button className="primary">Create account</button><button type="button" onClick={() => setAdd(null)}>Cancel</button></div>
        </form>
      )}
      <div className="tablewrap"><table className="t">
        <thead><tr><th>Name</th><th>Email</th><th>Access</th><th>Roles</th><th>Sign-in</th><th /></tr></thead>
        <tbody>{(list || []).map((u) => (
          <tr key={u.id} className={u.active ? '' : 'na'}>
            <td className="name">{u.name}</td>
            <td className="small">{u.email}</td>
            <td><select value={u.access} disabled={u.id === me.id} onChange={(e) => patch(u, { access: e.target.value })} style={{ width: 'auto' }}>{Object.entries(ACCESS).map(([k, v]) => <option key={k} value={k}>{v}</option>)}</select></td>
            <td className="small">{(u.roles || []).join(', ')}</td>
            <td>{!u.has_password ? <Pill s="pending">No password</Pill> : u.active ? <Pill s="ok">Active</Pill> : <Pill s="rejected">Off</Pill>}</td>
            <td className="row" style={{ flexWrap: 'nowrap' }}>
              <button className="link" onClick={() => reset(u)}>{u.has_password ? 'Reset password' : 'Set password'}</button>
              {u.id !== me.id && u.has_password && <button className="link" onClick={() => patch(u, { active: !u.active })}>{u.active ? 'Turn off' : 'Turn on'}</button>}
            </td>
          </tr>))}</tbody>
      </table></div>
    </div>
  )
}
