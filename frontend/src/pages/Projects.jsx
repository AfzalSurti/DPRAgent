import { useState } from 'react'
import { Link, useNavigate } from 'react-router-dom'
import { api, fmtDate } from '../api'
import { Err, Pill, useLoad } from '../components/ui'
import { can, useMe } from '../App'

export default function Projects() {
  const { me } = useMe()
  const nav = useNavigate()
  const [list, , err] = useLoad(() => api.get('/projects'))
  const [creating, setCreating] = useState(false)
  const [name, setName] = useState('')
  const [short, setShort] = useState('')
  const [e2, setE2] = useState('')
  const create = async (e) => {
    e.preventDefault()
    try { const p = await api.post('/projects', { name, short_name: short }); nav(`/projects/${p.id}`) } catch (x) { setE2(x.message) }
  }
  return (
    <div className="page">
      <div className="pagehead">
        <div><h1>Projects</h1><div className="sub">A project starts from its RFP: the RFP decides which activities, reports and bills exist.</div></div>
        <span className="spacer" />
        {can(me, 'pm') && <button className="go" onClick={() => setCreating(!creating)}>New project</button>}
      </div>
      {creating && (
        <form className="panel" onSubmit={create} style={{ marginBottom: 18 }}>
          <Err e={e2} />
          <div className="fields">
            <label className="f wide"><span>Name of work (as in the RFP)</span><input value={name} onChange={(e) => setName(e.target.value)} required autoFocus /></label>
            <label className="f"><span>Short name</span><input value={short} onChange={(e) => setShort(e.target.value)} placeholder="e.g. NH-848 Pardi-Kaprada" /></label>
          </div>
          <div className="row" style={{ marginTop: 14 }}><button className="primary">Create project</button><span className="small muted">Next you fill the project details and upload the RFP.</span></div>
        </form>
      )}
      <Err e={err} />
      {list && list.length === 0 && <div className="empty">No projects yet.{can(me, 'pm') ? ' Create the first one with New project.' : ''}</div>}
      {list && list.length > 0 && (
        <div className="tablewrap">
          <table className="t">
            <thead><tr><th>Project</th><th>Road</th><th>Client</th><th>Length</th><th>Commenced</th><th>Progress</th><th>Overdue</th><th>Status</th></tr></thead>
            <tbody>
              {list.map((p) => (
                <tr key={p.id}>
                  <td><Link to={`/projects/${p.id}`} style={{ fontWeight: 600 }}>{p.short_name || p.name.slice(0, 70)}</Link>{p.short_name && <div className="small muted">{p.name.slice(0, 110)}</div>}</td>
                  <td className="num">{p.road_no}</td>
                  <td className="small">{p.client}</td>
                  <td className="num">{p.length_km != null ? `${p.length_km} km` : ''}</td>
                  <td className="small">{fmtDate(p.start_date)}</td>
                  <td className="num">{p.counts.activities ? `${p.counts.submitted} / ${p.counts.activities}` : ''}</td>
                  <td>{p.counts.overdue > 0 ? <Pill s="overdue">{p.counts.overdue}</Pill> : ''}</td>
                  <td><Pill s={p.status} /></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  )
}
