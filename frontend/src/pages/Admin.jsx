import { useEffect, useState } from 'react'
import { api, fmtDate } from '../api'
import { Err, useLoad } from '../components/ui'
import { can, useMe } from '../App'

const usd = (v) => `$${Number(v || 0).toFixed(v >= 1 ? 2 : 4)}`

export default function Admin() {
  const { me } = useMe()
  const [s, reload, err] = useLoad(() => api.get('/admin/settings'))
  const [model, setModel] = useState('')
  const [limit, setLimit] = useState('')
  const [msg, setMsg] = useState('')
  const [e2, setE2] = useState('')
  useEffect(() => { if (s) { setModel(s.model); setLimit(s.monthly_limit_usd ?? '') } }, [s])
  if (!can(me, 'dgm')) return <div className="page"><div className="banner err">Only the DGM or an admin can see this page.</div></div>
  if (err) return <div className="page"><Err e={err} /></div>
  if (!s) return <div className="page muted">Loading...</div>
  const save = async () => {
    setE2(''); setMsg('')
    try { await api.put('/admin/settings', { model, monthly_limit_usd: limit === '' ? null : Number(limit) }); setMsg('Saved. New drafts use these settings.'); reload() } catch (x) { setE2(x.message) }
  }
  const pct = s.monthly_limit_usd ? Math.min(100, (s.month_spend_usd / s.monthly_limit_usd) * 100) : 0
  const months = Object.entries(s.by_month).sort()
  const maxM = Math.max(0.0001, ...months.map(([, v]) => v))
  return (
    <div className="page">
      <div className="pagehead"><div><h1>Model &amp; cost</h1><div className="sub">Which model writes the drafts, and what it costs. Calls go through OpenRouter.</div></div></div>
      {!s.api_key_configured && <div className="banner err">No OpenRouter API key is set on the server, so the agent cannot write. Add OPENROUTER_API_KEY to the server's .env file and restart.</div>}
      {msg && <div className="banner ok">{msg}</div>}
      <Err e={e2} />
      <div className="kpis">
        <div><b className="num">{usd(s.month_spend_usd)}</b><span>spent this month</span></div>
        <div><b className="num">{s.monthly_limit_usd != null ? usd(s.monthly_limit_usd) : 'none'}</b><span>monthly limit</span></div>
        <div><b className="num">{String(s.bot_hour).padStart(2, '0')}:00</b><span>role bots run daily</span></div>
      </div>
      {s.monthly_limit_usd ? (
        <div style={{ maxWidth: 520, marginBottom: 22 }}>
          <div style={{ height: 8, background: 'var(--rule-2)', borderRadius: 4 }}><div style={{ height: 8, width: `${pct}%`, borderRadius: 4, background: pct > 85 ? 'var(--poor)' : pct > 60 ? 'var(--fair)' : 'var(--good)' }} /></div>
          <div className="small muted" style={{ marginTop: 4 }}>{pct.toFixed(0)}% of the limit. At the limit the agent stops and says so; nothing is cut off silently.</div>
        </div>
      ) : null}
      <div className="split">
        <div className="stack">
          <div className="panel">
            <h3>Settings</h3>
            <div className="fields">
              <label className="f"><span>Model (OpenRouter id)</span><input list="models" value={model} onChange={(e) => setModel(e.target.value)} disabled={!can(me, 'admin')} />
                <datalist id="models">{s.suggested_models.map((m) => <option key={m} value={m} />)}</datalist></label>
              <label className="f"><span>Monthly limit (USD)</span><input className="num" value={limit} onChange={(e) => setLimit(e.target.value)} disabled={!can(me, 'admin')} /></label>
            </div>
            {can(me, 'admin') ? <div style={{ marginTop: 12 }}><button className="primary" onClick={save}>Save settings</button></div> : <p className="small muted">Only an admin can change these.</p>}
          </div>
          <div className="panel">
            <h3>Spend by month</h3>
            {months.length === 0 && <div className="small muted">No calls yet.</div>}
            {months.map(([m, v]) => (
              <div key={m} className="row small" style={{ flexWrap: 'nowrap', marginBottom: 4 }}>
                <span className="num" style={{ width: 64 }}>{m}</span>
                <span style={{ flex: 1, height: 10, background: 'var(--rule-2)', borderRadius: 2 }}><span style={{ display: 'block', height: 10, width: `${(v / maxM) * 100}%`, background: 'var(--blue)', borderRadius: 2 }} /></span>
                <span className="num" style={{ width: 70, textAlign: 'right' }}>{usd(v)}</span>
              </div>
            ))}
          </div>
        </div>
        <div className="stack">
          <CostTable title="By project" data={s.by_project} />
          <CostTable title="By kind of work" data={s.by_purpose} />
          <div className="panel">
            <h3>Recent failures</h3>
            {s.recent_failures.length === 0 && <div className="small muted">None.</div>}
            {s.recent_failures.map((f, i) => <div className="trail" key={i}><b>{f.purpose}</b> <span className="muted">{fmtDate(f.at)}</span><div className="small">{f.error}</div></div>)}
          </div>
        </div>
      </div>
    </div>
  )
}

function CostTable({ title, data }) {
  const rows = Object.entries(data).sort((a, b) => b[1].usd - a[1].usd)
  return (
    <div className="panel">
      <h3>{title}</h3>
      {rows.length === 0 ? <div className="small muted">No calls yet.</div> : (
        <table className="t"><thead><tr><th /><th>Calls</th><th>Cost</th></tr></thead>
          <tbody>{rows.map(([k, v]) => <tr key={k}><td>{k}</td><td className="num">{v.calls}</td><td className="num">{usd(v.usd)}</td></tr>)}</tbody></table>
      )}
    </div>
  )
}
