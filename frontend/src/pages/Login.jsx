import { useState } from 'react'
import { api } from '../api'

export default function Login({ onLogin }) {
  const [email, setEmail] = useState('')
  const [password, setPassword] = useState('')
  const [err, setErr] = useState('')
  const [busy, setBusy] = useState(false)
  const submit = async (e) => {
    e.preventDefault()
    setBusy(true); setErr('')
    try { onLogin(await api.post('/auth/login', { email, password })) } catch (x) { setErr(x.message) } finally { setBusy(false) }
  }
  return (
    <div className="login">
      <div className="login-art">
        <div className="row"><span className="stone" aria-hidden /><b style={{ fontFamily: 'var(--cond)', fontSize: 20 }}>DPR Studio</b></div>
        <div>
          <h1>Every DPR, from RFP to final report.</h1>
          <p>Fill the site data once. The agent drafts each report in GDRPL's own format, and nothing reaches a client until the engineer and the DGM approve it.</p>
        </div>
        <div className="login-stones" aria-hidden>
          {['RFP', 'Inception', 'Feasibility', 'LA & Clearance', 'DPR', 'Bid'].map((s, i) => <div key={s}><i />{s}<br /><span className="num">Stage {i}</span></div>)}
        </div>
        <div className="login-road" aria-hidden />
        <span className="small" style={{ color: '#7F8892' }}>Geo Designs &amp; Research Pvt. Ltd., Vadodara</span>
      </div>
      <div className="login-form">
        <form onSubmit={submit}>
          <h2>Sign in</h2>
          {err && <div className="banner err">{err}</div>}
          <label className="f"><span>Email</span><input autoFocus type="email" autoComplete="username" value={email} onChange={(e) => setEmail(e.target.value)} required /></label>
          <label className="f" style={{ marginTop: 14 }}><span>Password</span><input type="password" autoComplete="current-password" value={password} onChange={(e) => setPassword(e.target.value)} required /></label>
          <button className="primary" style={{ marginTop: 20, width: '100%', justifyContent: 'center', padding: '10px' }} disabled={busy}>{busy ? 'Signing in...' : 'Sign in'}</button>
          <p className="small muted" style={{ marginTop: 16 }}>Each person has their own login. Ask the administrator if you don't have one yet.</p>
        </form>
      </div>
    </div>
  )
}
