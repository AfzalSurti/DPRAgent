import { useState } from 'react'
import { api } from '../api'
import { Err } from '../components/ui'
import { useMe } from '../App'

export default function Account() {
  const { me } = useMe()
  const [f, setF] = useState({ current: '', new: '', again: '' })
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const save = async (e) => {
    e.preventDefault(); setErr(''); setMsg('')
    if (f.new !== f.again) return setErr('The two new passwords are not the same')
    try { await api.post('/auth/password', { current: f.current, new: f.new }); setMsg('Password changed.'); setF({ current: '', new: '', again: '' }) } catch (x) { setErr(x.message) }
  }
  return (
    <div className="page">
      <div className="pagehead"><div><h1>Your account</h1><div className="sub">{me.name}, {me.email}</div></div></div>
      <form className="panel" onSubmit={save} style={{ maxWidth: 460 }}>
        <h3>Change password</h3>
        {msg && <div className="banner ok">{msg}</div>}
        <Err e={err} />
        <div className="stack">
          <label className="f"><span>Current password</span><input type="password" autoComplete="current-password" value={f.current} onChange={(e) => setF({ ...f, current: e.target.value })} required /></label>
          <label className="f"><span>New password (at least 8 characters)</span><input type="password" autoComplete="new-password" minLength={8} value={f.new} onChange={(e) => setF({ ...f, new: e.target.value })} required /></label>
          <label className="f"><span>New password again</span><input type="password" autoComplete="new-password" value={f.again} onChange={(e) => setF({ ...f, again: e.target.value })} required /></label>
          <div><button className="primary">Change password</button></div>
        </div>
      </form>
    </div>
  )
}
