import { Link, useNavigate } from 'react-router-dom'
import { api, fmtDate, label } from '../api'
import { Err, Pill, useLoad } from '../components/ui'
import { useMe } from '../App'
import { useState } from 'react'

export default function Home() {
  const { me, refreshInbox } = useMe()
  const nav = useNavigate()
  const [showDone, setShowDone] = useState(false)
  const [items, reload, err] = useLoad(() => api.get(`/inbox?status=${showDone ? 'done' : 'open'}`), [showDone])
  const [work] = useLoad(() => api.get('/my/activities'))
  const [dash] = useLoad(() => api.get('/dashboard'))
  const done = async (id) => { await api.post(`/inbox/${id}/done`); reload(); refreshInbox() }
  const hour = new Date().getHours()
  const hello = hour < 12 ? 'Good morning' : hour < 17 ? 'Good afternoon' : 'Good evening'
  const overdueWork = (work?.activities || []).filter((a) => a.overdue).length
  return (
    <div className="page">
      <div className="pagehead">
        <div>
          <h1>{hello}, {me.name.split(' ')[0]}</h1>
          <div className="sub">
            {work?.roles?.length
              ? <>Your role bots ({work.roles.join(', ')}) check every project each morning and list here what they need from you.</>
              : <>You don't hold a discipline role yet. The DGM assigns roles on the Roles &amp; bots page.</>}
          </div>
        </div>
      </div>
      <div className="kpis">
        <div><b>{dash?.inbox_open ?? '-'}</b><span>open items</span></div>
        <div><b style={{ color: dash?.inbox_overdue ? 'var(--poor)' : undefined }}>{dash?.inbox_overdue ?? '-'}</b><span>past due</span></div>
        <div><b>{work?.activities?.length ?? '-'}</b><span>activities in your roles</span></div>
        <div><b style={{ color: overdueWork ? 'var(--poor)' : undefined }}>{overdueWork}</b><span>activities overdue</span></div>
        {dash?.month_spend_usd != null && <div><b>${dash.month_spend_usd.toFixed(2)}</b><span>model cost this month</span></div>}
      </div>
      <div className="split">
        <section className="panel">
          <div className="row" style={{ marginBottom: 6 }}>
            <h2>Inbox</h2><span className="spacer" />
            <button className="link" onClick={() => setShowDone(!showDone)}>{showDone ? 'Show open' : 'Show done'}</button>
          </div>
          <Err e={err} />
          {items && items.length === 0 && <div className="empty">{showDone ? 'Nothing done yet.' : 'Nothing waiting for you. New requests from your role bots appear here.'}</div>}
          {(items || []).map((i) => (
            <div className="inbox-item" key={i.id}>
              <div>
                <div className={`due ${i.overdue ? 'late' : ''}`}>{i.due_date ? fmtDate(i.due_date) : 'No date'}</div>
                <div className="kind">{i.kind === 'input' ? `${i.role_code || ''} bot asks` : i.kind === 'review' ? 'To review' : 'Note'}</div>
              </div>
              <div>
                <a href={i.link} onClick={(e) => { e.preventDefault(); nav(i.link) }} style={{ fontWeight: 600 }}>{i.title}</a>
                <div className="small muted">{i.project}{i.body ? ` - ${i.body}` : ''}</div>
              </div>
              {i.status === 'open' && <button onClick={() => done(i.id)}>Mark done</button>}
            </div>
          ))}
        </section>
        <section className="panel">
          <h2 style={{ marginBottom: 10 }}>Your activities</h2>
          {work && work.activities.length === 0 && <div className="empty">No open activities in your roles.</div>}
          <table className="t">
            <tbody>
              {(work?.activities || []).slice(0, 25).map((a) => (
                <tr key={a.id}>
                  <td className="num" style={{ width: 52 }}>{a.code}</td>
                  <td><Link to={`/projects/${a.project_id}/activities?a=${a.id}`}>{a.name}</Link><div className="small muted">{a.project}</div></td>
                  <td style={{ whiteSpace: 'nowrap' }} className={a.overdue ? '' : 'muted'}>{a.overdue ? <Pill s="overdue">Due {fmtDate(a.due_date)}</Pill> : fmtDate(a.due_date)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      </div>
      {dash?.reports_in_review?.length > 0 && (
        <section className="panel" style={{ marginTop: 18 }}>
          <h2 style={{ marginBottom: 8 }}>Reports in progress</h2>
          <table className="t"><tbody>
            {dash.reports_in_review.map((r) => (
              <tr key={r.id}><td><Link to={`/projects/${r.project_id}/reports/${r.id}`}>{r.title || r.type} {r.revision}</Link></td>
                <td>{dash.projects.find((p) => p.id === r.project_id)?.name}</td><td><Pill s={r.status}>{label(r.status)}</Pill></td></tr>
            ))}
          </tbody></table>
        </section>
      )}
    </div>
  )
}
