import { useState } from 'react'
import { api } from '../../api'
import { Err, Pill, useLoad } from '../../components/ui'
import { can, useMe } from '../../App'

const BLANK = { title: '', request_letter: '', request_date: '', decision: 'pending', work_done: '', claim_amount: '', claim_status: '' }

export default function Excess({ p }) {
  const { me } = useMe()
  const [list, reload, err] = useLoad(() => api.get(`/projects/${p.id}/excess`), [p.id])
  const [form, setForm] = useState(null)
  const [e2, setE2] = useState('')
  const pm = can(me, 'pm')
  const save = async (e) => {
    e.preventDefault(); setE2('')
    const body = { ...form, request_date: form.request_date || null, claim_amount: form.claim_amount === '' ? null : Number(form.claim_amount) }
    try { form.id ? await api.patch(`/excess/${form.id}`, body) : await api.post(`/projects/${p.id}/excess`, body); setForm(null); reload() } catch (x) { setE2(x.message) }
  }
  return (
    <div className="stack">
      <div className="row">
        <div><h2 style={{ margin: 0 }}>Excess register</h2><div className="small muted">Work the client asks for that the RFP does not cover. Excess is always measured against the RFP. Once accepted, it becomes a tracked activity (X.n) so the work and the claim are not lost.</div></div>
        <span className="spacer" />
        {pm && <button className="primary" onClick={() => setForm({ ...BLANK })}>Log a request</button>}
      </div>
      <Err e={err || e2} />
      {form && (
        <form className="panel" onSubmit={save}>
          <div className="fields">
            <label className="f wide"><span>What the client asked for</span><input value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} required /></label>
            <label className="f"><span>Their letter / email ref.</span><input value={form.request_letter} onChange={(e) => setForm({ ...form, request_letter: e.target.value })} /></label>
            <label className="f"><span>Request date</span><input type="date" value={form.request_date || ''} onChange={(e) => setForm({ ...form, request_date: e.target.value })} /></label>
            <label className="f"><span>Our decision</span><select value={form.decision} onChange={(e) => setForm({ ...form, decision: e.target.value })}><option value="pending">Pending</option><option value="accepted">Accepted</option><option value="declined">Declined</option></select></label>
            <label className="f wide"><span>Work done</span><input value={form.work_done} onChange={(e) => setForm({ ...form, work_done: e.target.value })} /></label>
            <label className="f"><span>Claim amount (Rs)</span><input className="num" value={form.claim_amount ?? ''} onChange={(e) => setForm({ ...form, claim_amount: e.target.value })} /></label>
            <label className="f"><span>Claim status</span><input value={form.claim_status} onChange={(e) => setForm({ ...form, claim_status: e.target.value })} placeholder="e.g. raised in bill 3" /></label>
          </div>
          <div className="row" style={{ marginTop: 12 }}><button className="primary">Save</button><button type="button" onClick={() => setForm(null)}>Cancel</button></div>
        </form>
      )}
      {list && list.length === 0 && !form && <div className="empty">No excess requests logged.</div>}
      {list && list.length > 0 && (
        <div className="tablewrap"><table className="t">
          <thead><tr><th>Request</th><th>Letter</th><th>Decision</th><th>Work done</th><th>Claim</th><th /></tr></thead>
          <tbody>{list.map((x) => (
            <tr key={x.id}>
              <td>{x.title}{x.activity_id && <div className="small muted">Tracked as activity X.{x.id}</div>}</td>
              <td className="small">{x.request_letter}{x.request_date && <div className="muted">{x.request_date}</div>}</td>
              <td><Pill s={x.decision} /></td>
              <td className="small">{x.work_done}</td>
              <td className="small num">{x.claim_amount != null ? `Rs ${Number(x.claim_amount).toLocaleString('en-IN')}` : ''}<div className="muted">{x.claim_status}</div></td>
              <td>{pm && <button className="link" onClick={() => setForm({ ...x, request_date: x.request_date || '', claim_amount: x.claim_amount ?? '' })}>Edit</button>}</td>
            </tr>))}</tbody>
        </table></div>
      )}
    </div>
  )
}
