import { useState } from 'react'
import { Link, useNavigate, useSearchParams } from 'react-router-dom'
import { api } from '../../api'
import { ChainageStrip, Err, useLoad, useReportTypes } from '../../components/ui'

export default function Checks({ p }) {
  const nav = useNavigate()
  const [sp, setSp] = useSearchParams()
  const types = useReportTypes()
  const [forms] = useLoad(() => api.get('/forms'), [])
  const type = sp.get('type') || 'inception'
  const setType = (t) => setSp({ type: t }, { replace: true })
  const info = types.find((t) => t.key === type)
  const formName = (f) => (f === 'PROJECT' ? 'Project details' : forms?.[f]?.title || f)
  const [c, reload, err] = useLoad(() => api.get(`/projects/${p.id}/checks?report_type=${type}`), [p.id, type])
  const [strip, reloadStrip] = useLoad(() => api.get(`/projects/${p.id}/strip`), [p.id])
  const [e2, setE2] = useState('')
  const start = async () => {
    setE2('')
    try { const r = await api.post(`/projects/${p.id}/reports`, { report_type: type }); nav(`/projects/${p.id}/reports/${r.report_id}`) } catch (x) { setE2(x.message) }
  }
  const groups = {}
  for (const i of c?.issues || []) (groups[i.form] = groups[i.form] || []).push(i)

  return (
    <div className="stack">
      <div className="row">
        <div><h2 style={{ margin: 0 }}>Checks before the agent writes</h2><div className="small muted">Code checks the data, not the model. Errors block the report; warnings are for you to judge.</div></div>
        <span className="spacer" />
        <select value={type} onChange={(e) => setType(e.target.value)} style={{ width: 'auto' }} aria-label="Report to check">
          {types.map((t) => <option key={t.key} value={t.key}>Stage {t.stage}: {t.title}</option>)}
        </select>
        <button onClick={() => { reload(); reloadStrip() }}>Run checks again</button>
      </div>
      {info && (info.requires.length > 0 || info.recommends.length > 0) && (
        <div className="small muted">
          {info.requires.length > 0 && <>The {info.title} needs: {info.requires.map(formName).join(', ')}{info.recce ? ', and the 12 reconnaissance forms' : ''}. </>}
          {info.recommends.length > 0 && <>It also uses, if filled: {info.recommends.map(formName).join(', ')}.</>}
        </div>
      )}
      {(info?.recce || type === 'inception') && <ChainageStrip start={p.start_ch} end={p.end_ch} lanes={strip?.lanes || []} />}
      <Err e={err || e2} />
      {c && (
        <>
          <div className={`banner ${c.ok ? 'ok' : 'err'}`}>
            <div className="row">
              <span>{c.ok ? `Ready. No errors${c.warnings ? `, ${c.warnings} warning(s) to look at` : ''}.` : `${c.errors} error(s) to fix before the agent can write this report${c.warnings ? `, and ${c.warnings} warning(s)` : ''}.`}</span>
              <span className="spacer" />
              {c.ok && <button className="go" onClick={start}>Start the {info?.short || type}</button>}
            </div>
          </div>
          {Object.entries(groups).map(([form, list]) => (
            <div className="panel" key={form}>
              <div className="row"><h3 style={{ margin: 0 }}>{formName(form)}</h3><span className="spacer" />
                {form === 'PROJECT' ? <Link className="small" to={`/projects/${p.id}`}>Open the project details</Link>
                  : forms?.[form] && <Link className="small" to={`/projects/${p.id}/data?form=${form}`}>Open in the Data desk</Link>}</div>
              {list.map((i, k) => <div className="issue" key={k}><span className={`dot ${i.level === 'error' ? 'error' : 'warn'}`} /><span>{i.message}</span></div>)}
            </div>
          ))}
        </>
      )}
    </div>
  )
}
