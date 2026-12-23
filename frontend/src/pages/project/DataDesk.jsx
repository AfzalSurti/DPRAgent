import { useEffect, useState } from 'react'
import { useSearchParams } from 'react-router-dom'
import { api } from '../../api'
import { Err, GridEditor, JobWatcher, useLoad } from '../../components/ui'

// Grouped in the order the work happens: inception inputs first, then the stage 2-8 inputs.
const GROUPS = ['Project', 'Reconnaissance', 'Area', 'Standards', 'QAP', 'Traffic & pavement', 'Alignment & design',
  'Cost & economics', 'Land acquisition', 'Utilities & clearances']

export default function DataDesk({ p }) {
  const [forms] = useLoad(() => api.get('/forms'))
  const [sum, reloadSum] = useLoad(() => api.get(`/projects/${p.id}/data`), [p.id])
  const [sp, setSp] = useSearchParams()
  const cur = sp.get('form') || 'SITEVISIT'
  const setCur = (f) => setSp(typeof f === 'function' ? sp : { form: f }, { replace: true })
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  if (!forms || !sum) return <div className="muted">Loading...</div>

  const importBook = async (f) => {
    setErr(''); setMsg('')
    try {
      const r = await api.upload(`/projects/${p.id}/workbook`, { file: f })
      const parts = Object.entries(r.imported).map(([k, v]) => `${k}: ${v.rows} rows${v.rows_with_errors ? ` (${v.rows_with_errors} with errors)` : ''}`)
      setMsg(parts.length ? `Imported ${parts.join(', ')}.` : 'No sheet in that file had rows.')
      reloadSum(); setCur((c) => c)
    } catch (x) { setErr(x.message) }
  }

  return (
    <div className="stack">
      <div className="row">
        <span className="small muted">Every number in the reports comes from these tables. Type, paste from Excel, or fill the workbook offline and import it.</span>
        <span className="spacer" />
        <a className="btn" href={`/api/projects/${p.id}/workbook`}>Download Excel workbook</a>
        <label className="btn">Import workbook<input type="file" accept=".xlsx" hidden onChange={(e) => e.target.files[0] && importBook(e.target.files[0])} /></label>
      </div>
      {msg && <div className="banner ok">{msg}</div>}
      <Err e={err} />
      <div className="desk">
        <div className="formlist">
          {GROUPS.map((g) => (
            <div key={g}>
              <div className="grp">{g}</div>
              {Object.values(forms).filter((f) => f.group === g).map((f) => (
                <button key={f.key} className={cur === f.key ? 'active' : ''} onClick={() => setCur(f.key)}>
                  <span>{f.title}</span>
                  <span className="small num muted">{sum.counts[f.key] || (sum.none_at_site.includes(f.key) ? 'none' : '')}</span>
                </button>
              ))}
            </div>
          ))}
          <div className="grp">Site</div>
          <button className={cur === 'PHOTOS' ? 'active' : ''} onClick={() => setCur('PHOTOS')}><span>Photos</span><span className="small num muted">{sum.photos || ''}</span></button>
        </div>
        <div>
          {cur === 'PHOTOS' ? <Photos p={p} onChange={reloadSum} /> : <FormTable key={cur + (msg || '')} p={p} spec={forms[cur]} onSaved={reloadSum} />}
        </div>
      </div>
    </div>
  )
}

function FormTable({ p, spec, onSaved }) {
  const [rows, setRows] = useState(null)
  const [none, setNone] = useState(false)
  const [errors, setErrors] = useState({})
  const [dirty, setDirty] = useState(false)
  const [busy, setBusy] = useState(false)
  const [msg, setMsg] = useState('')
  const [err, setErr] = useState('')
  const [job, setJob] = useState(null)
  const load = () => api.get(`/projects/${p.id}/data/${spec.key}`).then((d) => { setRows(d.rows.length ? d.rows : [{ values: {} }]); setNone(d.none_at_site); setDirty(false); setErrors({}) }).catch((x) => setErr(x.message))
  useEffect(() => { load() // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [spec.key])
  useEffect(() => {
    const warn = (e) => { if (dirty) { e.preventDefault(); e.returnValue = '' } }
    window.addEventListener('beforeunload', warn)
    return () => window.removeEventListener('beforeunload', warn)
  }, [dirty])
  if (!rows) return <Err e={err} />

  const set = (r) => { setRows(r); setDirty(true); setMsg('') }
  const save = async () => {
    setBusy(true); setErr(''); setMsg('')
    try {
      const filled = rows.filter((x) => Object.values(x.values).some((v) => v !== null && v !== undefined && String(v).trim()))
      const r = await api.put(`/projects/${p.id}/data/${spec.key}`, { rows: filled })
      const n = Object.keys(r.errors).length
      setMsg(n ? '' : `Saved ${r.saved} rows.`)
      if (n) setErr(`Saved ${r.saved} rows. ${n} row(s) have problems: hover the red rows to see what is wrong.`)
      const fresh = await api.get(`/projects/${p.id}/data/${spec.key}`)
      // keep the error markers aligned with the saved (non-blank) rows
      setRows(fresh.rows.length ? fresh.rows : [{ values: {} }]); setErrors(r.errors); setDirty(false); setNone(fresh.none_at_site)
      onSaved()
    } catch (x) { setErr(x.message) } finally { setBusy(false) }
  }
  const markNone = async () => { try { await api.post(`/projects/${p.id}/data/${spec.key}/none`); setNone(true); onSaved() } catch (x) { setErr(x.message) } }
  const undoNone = async () => { await api.del(`/projects/${p.id}/data/${spec.key}/none`); setNone(false); onSaved() }
  const fill = async () => {
    if (rows.some((r) => Object.values(r.values).some((v) => v)) && !window.confirm('This replaces the programme rows with the stage timings from the RFP. Go ahead?')) return
    await api.post(`/projects/${p.id}/data/PROGRAMME/fill`); load(); onSaved()
  }
  const draft = async () => { setErr(''); try { const r = await api.post(`/projects/${p.id}/area/draft`); setJob(r.job_id) } catch (x) { setErr(x.message) } }
  const empty = rows.every((r) => !Object.values(r.values).some((v) => v))
  const isRecce = spec.group === 'Reconnaissance'

  return (
    <div className="stack">
      <div className="row">
        <div><h2 style={{ margin: 0 }}>{spec.title}</h2>{spec.help && <div className="small muted">{spec.help}</div>}</div>
        <span className="spacer" />
        {spec.key === 'PROGRAMME' && <button onClick={fill}>Fill from stage timings</button>}
        {spec.key === 'AREA' && <button className="go" onClick={draft}>Draft with the agent</button>}
        <button onClick={() => set([...rows, { values: {} }])}>Add row</button>
        <button className="primary" disabled={busy || !dirty} onClick={save}>{dirty ? 'Save table' : 'Saved'}</button>
      </div>
      <JobWatcher jobId={job} title="Agent drafting the area context" onDone={load} />
      {spec.needs_confirmation && <div className="banner remain">Rows drafted by the agent are not used in any report until a person ticks Confirmed. Check every fact against a source first.</div>}
      {msg && <div className="banner ok">{msg}</div>}
      <Err e={err} />
      {none ? (
        <div className="empty">Confirmed: {isRecce ? 'none at site' : 'not applicable to this project'}. <button className="link" onClick={undoNone}>Undo</button></div>
      ) : (
        <>
          <GridEditor spec={spec} rows={rows} setRows={set} errors={errors} />
          {empty && !dirty && !spec.coverage && spec.group !== 'Project' && (
            <div className="small muted">{isRecce ? 'Nothing of this kind on the road?' : 'Not applicable to this project?'} <button className="link" onClick={markNone}>{isRecce ? 'Confirm none at site' : 'Confirm not applicable'}</button> so the checks know the table is empty on purpose.</div>
          )}
          <div className="small muted">Tip: copy a block of cells in Excel and paste it into the first cell; rows are added as needed.</div>
        </>
      )}
    </div>
  )
}

const TOPICS = ['general', 'location', 'carriageway', 'pavement', 'terrain', 'structures', 'cross_section', 'junctions', 'utilities', 'built_up']

function Photos({ p, onChange }) {
  const [list, reload, err] = useLoad(() => api.get(`/projects/${p.id}/photos`), [p.id])
  const [meta, setMeta] = useState({ chainage: '', side: '', topic: 'general', caption: '' })
  const [e2, setE2] = useState('')
  const [busy, setBusy] = useState(false)
  const upload = async (files) => {
    setE2(''); setBusy(true)
    try { for (const f of files) await api.upload(`/projects/${p.id}/photos`, { ...meta, file: f }); reload(); onChange() } catch (x) { setE2(x.message) } finally { setBusy(false) }
  }
  const patch = async (ph, k, v) => { try { await api.patch(`/photos/${ph.id}`, { [k]: v }) } catch (x) { setE2(x.message) } }
  const del = async (ph) => { if (!window.confirm('Delete this photo?')) return; await api.del(`/photos/${ph.id}`); reload(); onChange() }
  return (
    <div className="stack">
      <div><h2 style={{ margin: 0 }}>Photos</h2><div className="small muted">Site photographs go into the report sections of their topic, with the chainage as caption.</div></div>
      <div className="panel">
        <div className="fields">
          <label className="f"><span>Chainage</span><input className="num" value={meta.chainage} onChange={(e) => setMeta({ ...meta, chainage: e.target.value })} placeholder="12+500" /></label>
          <label className="f"><span>Side</span><select value={meta.side} onChange={(e) => setMeta({ ...meta, side: e.target.value })}><option value="">-</option><option>LHS</option><option>RHS</option></select></label>
          <label className="f"><span>Topic</span><select value={meta.topic} onChange={(e) => setMeta({ ...meta, topic: e.target.value })}>{TOPICS.map((t) => <option key={t}>{t}</option>)}</select></label>
          <label className="f"><span>Caption</span><input value={meta.caption} onChange={(e) => setMeta({ ...meta, caption: e.target.value })} /></label>
        </div>
        <div style={{ marginTop: 12 }}><label className="btn primary">{busy ? 'Uploading...' : 'Upload photos'}<input type="file" accept=".jpg,.jpeg,.png" multiple hidden disabled={busy} onChange={(e) => e.target.files.length && upload([...e.target.files])} /></label></div>
      </div>
      <Err e={err || e2} />
      {list && list.length === 0 && <div className="empty">No photos yet.</div>}
      <div className="photos">
        {(list || []).map((ph) => (
          <div className="photo" key={ph.id}>
            <img src={`/api/photos/${ph.id}`} alt={ph.caption || ph.filename} loading="lazy" />
            <div className="stack" style={{ gap: 6 }}>
              <div className="row"><input className="num" defaultValue={ph.chainage} placeholder="Chainage" onBlur={(e) => patch(ph, 'chainage', e.target.value)} style={{ width: 90 }} />
                <select defaultValue={ph.topic} onChange={(e) => patch(ph, 'topic', e.target.value)}>{TOPICS.map((t) => <option key={t}>{t}</option>)}</select></div>
              <input defaultValue={ph.caption} placeholder="Caption" onBlur={(e) => patch(ph, 'caption', e.target.value)} />
              <button className="link danger" onClick={() => del(ph)} style={{ alignSelf: 'start' }}>Delete</button>
            </div>
          </div>
        ))}
      </div>
    </div>
  )
}
