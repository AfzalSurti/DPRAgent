import { useEffect, useState } from 'react'
import { NavLink, Route, Routes, useParams } from 'react-router-dom'
import { api, fmtKm } from '../api'
import { ChainageStrip, Err, Pill, useLoad } from '../components/ui'
import { can, useMe } from '../App'
import Scope from './project/Scope'
import Activities from './project/Activities'
import DataDesk from './project/DataDesk'
import Checks from './project/Checks'
import Reports from './project/Reports'
import ReportView from './project/ReportView'
import Excess from './project/Excess'
import Team from './project/Team'

export default function Project() {
  const { pid } = useParams()
  const [p, reload, err] = useLoad(() => api.get(`/projects/${pid}`), [pid])
  if (err) return <div className="page"><Err e={err} /></div>
  if (!p) return <div className="page muted">Loading...</div>
  const base = `/projects/${pid}`
  return (
    <div className="page">
      <div className="pagehead" style={{ marginBottom: 0 }}>
        <div>
          <div className="row"><h1>{p.short_name || p.road_no || 'Project'}</h1><Pill s={p.status} /></div>
          <div className="sub">{p.name}</div>
        </div>
      </div>
      <nav className="tabs">
        <NavLink to={base} end>Overview</NavLink>
        <NavLink to={`${base}/scope`}>RFP &amp; scope</NavLink>
        <NavLink to={`${base}/activities`}>Activities</NavLink>
        <NavLink to={`${base}/data`}>Data desk</NavLink>
        <NavLink to={`${base}/checks`}>Checks</NavLink>
        <NavLink to={`${base}/reports`}>Reports</NavLink>
        <NavLink to={`${base}/excess`}>Excess</NavLink>
        <NavLink to={`${base}/team`}>Team</NavLink>
      </nav>
      <Routes>
        <Route index element={<Overview p={p} reload={reload} />} />
        <Route path="scope" element={<Scope p={p} reloadProject={reload} />} />
        <Route path="activities" element={<Activities p={p} />} />
        <Route path="data" element={<DataDesk p={p} />} />
        <Route path="checks" element={<Checks p={p} />} />
        <Route path="reports" element={<Reports p={p} />} />
        <Route path="reports/:rid" element={<ReportView p={p} />} />
        <Route path="excess" element={<Excess p={p} />} />
        <Route path="team" element={<Team p={p} />} />
      </Routes>
    </div>
  )
}

const FIELDS = [
  ['name', 'Name of work', 'wide'], ['short_name', 'Short name'], ['job_no', 'Job number'], ['road_no', 'Road number'],
  ['client', 'Client'], ['client_office', 'Client office / division officer'], ['division', 'Division'],
  ['state', 'State'], ['districts', 'Districts'], ['start_point', 'Start point'], ['end_point', 'End point'],
  ['start_ch', 'Start chainage (km)', 'km'], ['end_ch', 'End chainage (km)', 'km'],
  ['configuration', 'Proposed configuration'], ['mode', 'Mode (EPC / HAM / BOT)'],
  ['loa_date', 'LOA date', 'date'], ['agreement_date', 'Agreement date', 'date'], ['start_date', 'Date of commencement', 'date'],
  ['duration_days', 'Duration (days)'], ['site_office', 'Site office'], ['design_office', 'Design office'],
]

function Overview({ p, reload }) {
  const { me } = useMe()
  const [form, setForm] = useState(null)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const [users] = useLoad(() => api.get('/users'))
  const [strip] = useLoad(() => api.get(`/projects/${p.id}/strip`), [p.id])
  useEffect(() => {
    const f = {}
    FIELDS.forEach(([k, , t]) => { f[k] = t === 'km' ? fmtKm(p[k]) : (p[k] ?? '') })
    f.pm_user_id = p.pm_user_id ?? ''
    setForm(f)
  }, [p])
  if (!form) return null
  const save = async (e) => {
    e.preventDefault(); setErr(''); setMsg('')
    try { await api.patch(`/projects/${p.id}`, form); setMsg('Saved.'); reload() } catch (x) { setErr(x.message) }
  }
  const editable = can(me, 'pm')
  return (
    <div className="stack">
      <ChainageStrip start={p.start_ch} end={p.end_ch} lanes={strip?.lanes || []} />
      <form className="panel" onSubmit={save}>
        <div className="row" style={{ marginBottom: 12 }}>
          <h3 style={{ margin: 0 }}>Project details</h3><span className="spacer" />
          {msg && <span className="small" style={{ color: 'var(--good)' }}>{msg}</span>}
          {editable && <button className="primary">Save details</button>}
        </div>
        <Err e={err} />
        <div className="fields">
          {FIELDS.map(([k, lbl, t]) => (
            <label key={k} className={`f ${t === 'wide' ? 'wide' : ''}`}>
              <span>{lbl}</span>
              {t === 'wide'
                ? <textarea style={{ minHeight: 60 }} value={form[k]} disabled={!editable} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />
                : <input type={t === 'date' ? 'date' : 'text'} className={t === 'km' ? 'num' : ''} placeholder={t === 'km' ? '0+000' : ''}
                    value={form[k] ?? ''} disabled={!editable} onChange={(e) => setForm({ ...form, [k]: e.target.value })} />}
            </label>
          ))}
          <label className="f"><span>Project manager</span>
            <select value={form.pm_user_id} disabled={!editable} onChange={(e) => setForm({ ...form, pm_user_id: e.target.value })}>
              <option value="">-</option>
              {(users || []).filter((u) => u.active || !u.has_password).map((u) => <option key={u.id} value={u.id}>{u.name}</option>)}
            </select>
          </label>
        </div>
        {p.length_km != null && <p className="small muted" style={{ marginTop: 12 }}>Length worked out from the chainages: <b className="num">{p.length_km} km</b>. Changing the commencement date moves every due date.</p>}
      </form>
    </div>
  )
}
