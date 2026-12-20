import { Link } from 'react-router-dom'
import { api } from '../api'
import { Err, useLoad } from '../components/ui'
import { GateTrack } from './project/Reports'

export default function ReviewQueue() {
  const [list, , err] = useLoad(() => api.get('/review-queue'))
  return (
    <div className="page">
      <div className="pagehead"><div><h1>Review queue</h1><div className="sub">Reports waiting on a person: sections to check, and reports at the DGM gate.</div></div></div>
      <Err e={err} />
      {list && list.length === 0 && <div className="empty">Nothing waiting for review.</div>}
      {list && list.length > 0 && (
        <div className="tablewrap"><table className="t">
          <thead><tr><th>Project</th><th>Report</th><th>Where it is</th><th>Sections to check</th></tr></thead>
          <tbody>{list.map((r) => (
            <tr key={r.id}>
              <td>{r.project}</td>
              <td><Link to={`/projects/${r.project_id}/reports/${r.id}`} style={{ fontWeight: 600 }}>{r.type === 'qap' ? 'QAP' : 'Inception report'} {r.revision}</Link></td>
              <td><GateTrack status={r.status} /></td>
              <td className="num">{r.pending_sections || ''}</td>
            </tr>))}</tbody>
        </table></div>
      )}
    </div>
  )
}
