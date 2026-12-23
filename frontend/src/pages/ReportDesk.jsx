import { useEffect, useState } from 'react'
import { Link, useNavigate, useParams, useSearchParams } from 'react-router-dom'
import { api, fmtDate } from '../api'
import { Err, Pill, useLoad, useReportTypes } from '../components/ui'

const LAST = 'dpr.lastProject'

/**
 * One report for one project: the documents it reads (direct inputs), the tables people type (manual inputs),
 * what is still remaining, and Start. Nothing blocks Start.
 */
export default function ReportDesk() {
  const { type } = useParams()
  const nav = useNavigate()
  const [sp, setSp] = useSearchParams()
  const types = useReportTypes()
  const info = types.find((t) => t.key === type)
  const [projects] = useLoad(() => api.get('/projects'))
  const pid = sp.get('project') || ''
  const setPid = (v) => { if (v) localStorage.setItem(LAST, v); setSp(v ? { project: v } : {}, { replace: true }) }
  useEffect(() => {
    if (pid || !projects) return
    const last = localStorage.getItem(LAST)
    if (last && projects.some((p) => String(p.id) === last)) setPid(last)
    else if (projects.length === 1) setPid(String(projects[0].id))
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projects, pid])
  const [desk, reload, err] = useLoad(() => (pid ? api.get(`/projects/${pid}/desk?report_type=${type}`) : Promise.resolve(null)), [pid, type])
  // while the agent is reading a document, refresh every few seconds
  useEffect(() => {
    if (!desk) return undefined
    const busy = desk.types.some((t) => t.docs.some((d) => d.status === 'queued' || d.status === 'running'))
    if (!busy) return undefined
    const t = setTimeout(reload, 3000)
    return () => clearTimeout(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [desk])
  const [e2, setE2] = useState('')
  const start = async (key) => {
    setE2('')
    try { const r = await api.post(`/projects/${pid}/reports`, { report_type: key }); nav(`/projects/${pid}/reports/${r.report_id}`) } catch (x) { setE2(x.message) }
  }

  return (
    <div className="page">
      <div className="small"><Link to="/reports">Reports</Link> /</div>
      <div className="pagehead">
        <div>
          <h1>{info ? `${info.menu ? `${info.menu}. ` : ''}${info.title}` : type}</h1>
          <div className="sub">Upload the documents and the agent fills the tables from them. Type in whatever is not in a document. Start whenever you are ready: sections whose data is still missing are left for you to write.</div>
        </div>
        <span className="spacer" />
        <label className="f" style={{ minWidth: 300 }}>
          <span className="small muted">Project</span>
          <select value={pid} onChange={(e) => setPid(e.target.value)} aria-label="Project">
            <option value="">Pick a project</option>
            {(projects || []).map((p) => <option key={p.id} value={p.id}>{p.short_name || p.road_no || p.name}</option>)}
          </select>
        </label>
      </div>
      <Err e={err || e2} />
      {!pid && <div className="empty">Pick the project above. New projects are added on the <Link to="/projects">Projects</Link> page.</div>}
      {pid && !desk && !err && <div className="muted">Loading...</div>}
      {desk && (
        <div className="stack">
          <StartPanel desk={desk} pid={pid} onStart={start} />
          <Documents desk={desk} pid={pid} type={type} reload={reload} />
          <Tables desk={desk} pid={pid} />
          <Remaining desk={desk} pid={pid} />
        </div>
      )}
    </div>
  )
}

function StartPanel({ desk, pid, onStart }) {
  const c = desk.checks
  const r = desk.report
  return (
    <div className={`banner ${c.ok ? 'ok' : 'remain'}`} style={{ marginBottom: 0 }}>
      <div className="row">
        <span>
          {c.ok ? 'Everything this report reads is in. ' : `${c.missing} item(s) still remaining${c.warnings ? `, ${c.warnings} to check` : ''}. `}
          You can start now and fill the rest later, then rewrite those sections.
        </span>
        <span className="spacer" />
        <button className="go" onClick={() => onStart(r.key)}>Start the {r.short}</button>
        {r.parts.map((x) => <button key={x.key} onClick={() => onStart(x.key)}>Start the {x.short}</button>)}
      </div>
      {desk.reports.length > 0 && (
        <div className="row small" style={{ marginTop: 8 }}>
          <span>Already made:</span>
          {desk.reports.map((x) => (
            <Link key={x.id} to={`/projects/${pid}/reports/${x.id}`}>
              {x.report_type === r.key ? r.short : (r.parts.find((p) => p.key === x.report_type)?.short || x.report_type)} {x.revision} ({fmtDate(x.created_at)})
            </Link>
          ))}
        </div>
      )}
    </div>
  )
}

/* ---------------- direct inputs ---------------- */

function Documents({ desk, pid, type, reload }) {
  const [adding, setAdding] = useState(false)
  const [e, setE] = useState('')
  const run = async (fn) => { setE(''); try { await fn(); reload() } catch (x) { setE(x.message) } }
  return (
    <div className="panel">
      <div className="row">
        <div>
          <h3 style={{ margin: 0 }}>1. Documents (direct inputs)</h3>
          <div className="small muted">The agent copies what is written in each document into the tables. It does not guess: anything not in the document stays empty and shows as remaining. You can upload more than one file for a type, and add a new type of document.</div>
        </div>
        <span className="spacer" />
        <button onClick={() => setAdding(!adding)}>{adding ? 'Close' : 'Add a document type'}</button>
      </div>
      <Err e={e} />
      {adding && <AddType desk={desk} pid={pid} type={type} onDone={() => { setAdding(false); reload() }} />}
      {desk.types.map((t) => <DocType key={t.key} t={t} desk={desk} pid={pid} type={type} run={run} />)}
      {desk.types.length === 0 && <div className="empty">No document types for this report yet. Add one.</div>}
      {desk.hidden_types.length > 0 && (
        <div className="row small" style={{ marginTop: 10 }}>
          <span className="muted">Hidden for this project:</span>
          {desk.hidden_types.map((h) => (
            <button key={h.key} className="link" onClick={() => run(() => api.patch(`/projects/${pid}/source-types/${type}/${h.key}`, { hidden: false }))}>Show {h.name}</button>
          ))}
        </div>
      )}
    </div>
  )
}

function DocType({ t, desk, pid, type, run }) {
  const [editing, setEditing] = useState(false)
  const [busy, setBusy] = useState(false)
  const upload = async (files) => {
    setBusy(true)
    try { await run(async () => { for (const f of files) await api.upload(`/projects/${pid}/sources`, { report_type: type, doc_key: t.key, file: f }) }) } finally { setBusy(false) }
  }
  const remove = () => {
    if (!window.confirm(t.custom ? `Remove the document type "${t.name}" from this project?` : `Hide "${t.name}" for this project? You can show it again.`)) return
    run(() => api.del(`/projects/${pid}/source-types/${type}/${t.key}`))
  }
  return (
    <div className="doctype">
      <div className="row" style={{ alignItems: 'flex-start' }}>
        <div style={{ flex: 1, minWidth: 260 }}>
          <b>{t.name}</b>{t.custom && <span className="pill" style={{ marginLeft: 8 }}>Added</span>}
          {t.hint && <div className="small muted">{t.hint}</div>}
          <div className="small" style={{ marginTop: 4 }}>
            Fills: {t.any_table ? 'any table this report uses' : (t.forms.map((f) => f.title).join(', ') || 'no tables')}
            {t.project.length > 0 && <span className="muted"> · project details: {t.project.join(', ')}</span>}
            {t.rfp && <span className="muted"> · also read for the scope</span>}
          </div>
        </div>
        <label className={`btn ${t.docs.length ? '' : 'primary'}`}>{busy ? 'Uploading...' : t.docs.length ? 'Upload another' : 'Upload'}
          <input type="file" accept={t.accept || undefined} multiple hidden disabled={busy} onChange={(e) => { const f = [...e.target.files]; e.target.value = ''; f.length && upload(f) }} />
        </label>
        <button className="ghost small" onClick={() => setEditing(!editing)} title="Change which tables this document fills">Tables</button>
        <button className="ghost small" onClick={remove} title={t.custom ? 'Remove this document type' : 'Hide for this project'}>{t.custom ? 'Remove' : 'Hide'}</button>
      </div>
      {editing && <PickTables all={desk.all_forms} value={t.any_table ? [] : t.forms.map((f) => f.key)}
        onSave={(forms) => run(async () => { await api.patch(`/projects/${pid}/source-types/${type}/${t.key}`, { forms }); setEditing(false) })} />}
      {t.docs.map((d) => <DocFile key={d.id} d={d} run={run} />)}
    </div>
  )
}

function DocFile({ d, run }) {
  const filled = Object.entries(d.filled).map(([f, n]) => `${f} ${n} row${n === 1 ? '' : 's'}`)
  const proj = Object.keys(d.project)
  const remove = () => {
    if (!window.confirm(`Remove ${d.filename}?`)) return
    const rows = Object.keys(d.filled).length > 0 && window.confirm('Also delete the table rows the agent filled from it? (Rows typed by people are never deleted.)\nOK = delete them, Cancel = keep them')
    run(() => api.del(`/sources/${d.id}?remove_rows=${rows}`))
  }
  return (
    <div className="docfile">
      <div className="row">
        <a href={`/api/sources/${d.id}/file`}>{d.filename}</a>
        <Pill s={d.status} />
        {d.status === 'done' && <span className="small">{filled.length ? `Filled ${filled.join(', ')}` : 'No table rows found'}{proj.length ? `; project details: ${proj.join(', ')}` : ''}</span>}
        {(d.status === 'queued' || d.status === 'running') && <span className="small muted">The agent is reading it...</span>}
        {d.status === 'failed' && <span className="small" style={{ color: 'var(--poor)' }}>{d.error}</span>}
        <span className="spacer" />
        <button className="link small" onClick={() => run(() => api.post(`/sources/${d.id}/read`))} disabled={d.status === 'queued' || d.status === 'running'}>Read again</button>
        <button className="link small" style={{ color: 'var(--poor)' }} onClick={remove}>Remove</button>
      </div>
      {(d.not_found.length > 0 || d.problems.length > 0 || d.notes.length > 0 || d.kept.length > 0) && (
        <details style={{ marginTop: 6 }}>
          <summary className="small">
            {[d.not_found.length && `${d.not_found.length} not in the document`, d.problems.length && `${d.problems.length} to check`, d.notes.length && `${d.notes.length} note(s)`].filter(Boolean).join(' · ') || 'Details'}
          </summary>
          {d.not_found.length > 0 && <List title="Not in the document (remaining: type it in if you have it)" items={d.not_found} />}
          {d.problems.length > 0 && <List title="To check in the tables" items={d.problems} />}
          {d.kept.length > 0 && <List title="Already filled by a person, so left as it was" items={d.kept} />}
          {d.notes.length > 0 && <List title="Notes" items={d.notes} />}
        </details>
      )}
    </div>
  )
}

function List({ title, items }) {
  return (
    <div className="small" style={{ marginTop: 6 }}>
      <b>{title}</b>
      <ul style={{ margin: '4px 0 0 18px', padding: 0 }}>{items.map((x, i) => <li key={i}>{x}</li>)}</ul>
    </div>
  )
}

function PickTables({ all, value, onSave }) {
  const [sel, setSel] = useState(value)
  const groups = [...new Set(all.map((f) => f.group))]
  const toggle = (k) => setSel(sel.includes(k) ? sel.filter((x) => x !== k) : [...sel, k])
  return (
    <div className="picker">
      <div className="small muted">Tick the tables this document can fill. Leave all unticked on an added type to let the agent use any table of this report.</div>
      {groups.map((g) => (
        <div key={g} className="picker-group">
          <span className="small muted">{g}</span>
          {all.filter((f) => f.group === g).map((f) => (
            <label key={f.key} className="small check"><input type="checkbox" checked={sel.includes(f.key)} onChange={() => toggle(f.key)} />{f.title}</label>
          ))}
        </div>
      ))}
      <div className="row"><button className="primary" onClick={() => onSave(sel)}>Save tables</button></div>
    </div>
  )
}

function AddType({ desk, pid, type, onDone }) {
  const [name, setName] = useState('')
  const [hint, setHint] = useState('')
  const [kmz, setKmz] = useState(false)
  const [forms, setForms] = useState([])
  const [file, setFile] = useState(null)
  const [pick, setPick] = useState(false)
  const [e, setE] = useState('')
  const save = async () => {
    setE('')
    try {
      const t = await api.post(`/projects/${pid}/source-types`, { report_type: type, name, hint, forms, reader: kmz ? 'kmz' : 'text' })
      if (file) await api.upload(`/projects/${pid}/sources`, { report_type: type, doc_key: t.key, file })
      onDone()
    } catch (x) { setE(x.message) }
  }
  return (
    <div className="picker">
      <Err e={e} />
      <div className="fields">
        <label className="f"><span>Document name</span><input value={name} onChange={(x) => setName(x.target.value)} placeholder="e.g. Strip plan, DPR checklist, Bridge inventory" /></label>
        <label className="f"><span>What is it (optional)</span><input value={hint} onChange={(x) => setHint(x.target.value)} /></label>
        <label className="f"><span>File (optional, can upload later)</span><input type="file" onChange={(x) => setFile(x.target.files[0] || null)} /></label>
      </div>
      <label className="small check"><input type="checkbox" checked={kmz} onChange={(x) => setKmz(x.target.checked)} />It is a KMZ / KML map: work out chainages from the coordinates</label>
      <div className="small">
        Tables it fills: {forms.length ? forms.map((k) => desk.all_forms.find((f) => f.key === k)?.title || k).join(', ') : 'any table this report uses (the agent decides)'}
        {' '}<button className="link small" onClick={() => setPick(!pick)}>{pick ? 'Done' : 'Choose tables'}</button>
      </div>
      {pick && <PickTables all={desk.all_forms} value={forms} onSave={(f) => { setForms(f); setPick(false) }} />}
      <div className="row"><button className="primary" disabled={!name.trim()} onClick={save}>{file ? 'Add and read it' : 'Add the document type'}</button></div>
    </div>
  )
}

/* ---------------- manual inputs and status ---------------- */

function Tables({ desk, pid }) {
  return (
    <div className="panel">
      <h3 style={{ margin: 0 }}>2. Tables (filled from documents or typed in)</h3>
      <div className="small muted" style={{ marginBottom: 10 }}>Every number in the report comes from these tables. Open one to check what the agent filled, or to type, paste from Excel, or mark "none at site".</div>
      <div className="tablewrap" style={{ maxHeight: 'none' }}>
        <table className="t">
          <thead><tr><th>Table</th><th>From documents</th><th>Typed</th><th>Status</th><th /></tr></thead>
          <tbody>
            {desk.forms.map((f) => (
              <tr key={f.key}>
                <td><b>{f.title}</b>{f.direct.length > 0 ? <div className="small muted">Can be filled from: {f.direct.join(', ')}</div> : <div className="small muted">Typed in (manual input)</div>}</td>
                <td className="num">{f.from_documents || ''}</td>
                <td className="num">{f.typed || ''}</td>
                <td><span className={`pill ${f.status === 'filled' ? 'done' : f.status === 'none' ? 'na' : 'remain'}`}>{f.status === 'filled' ? `${f.rows} row${f.rows === 1 ? '' : 's'}` : f.status === 'none' ? 'None at site' : 'Remaining'}</span></td>
                <td><Link className="small" to={`/projects/${pid}/data?form=${f.key}`}>Open</Link></td>
              </tr>
            ))}
            <tr>
              <td><b>Site photos</b><div className="small muted">Typed in (manual input)</div></td><td /><td className="num">{desk.photos || ''}</td>
              <td><span className={`pill ${desk.photos ? 'done' : 'remain'}`}>{desk.photos ? `${desk.photos} photo${desk.photos === 1 ? '' : 's'}` : 'Remaining'}</span></td>
              <td><Link className="small" to={`/projects/${pid}/data?form=PHOTOS`}>Open</Link></td>
            </tr>
          </tbody>
        </table>
      </div>
    </div>
  )
}

const LEVEL = { missing: 'Remaining', warn: 'To check', optional: 'Optional' }

function Remaining({ desk, pid }) {
  const issues = desk.checks.issues
  const formName = (f) => (f === 'PROJECT' ? 'Project details' : desk.all_forms.find((x) => x.key === f)?.title || f)
  const groups = {}
  for (const i of issues) (groups[i.form] = groups[i.form] || []).push(i)
  return (
    <div className="panel">
      <h3 style={{ margin: 0 }}>3. Still remaining</h3>
      <div className="small muted" style={{ marginBottom: 6 }}>Nothing here stops the report. <i className="dot missing inline" /> remaining <i className="dot warn inline" /> looks wrong, check it <i className="dot optional inline" /> optional</div>
      {issues.length === 0 && <div className="small">Nothing remaining.</div>}
      {Object.entries(groups).map(([form, list]) => (
        <details key={form} className="remaining" open={list.some((i) => i.level !== 'optional') && Object.keys(groups).length <= 6}>
          <summary>
            <b>{formName(form)}</b>
            <span className="small muted"> {Object.entries(LEVEL).map(([lv, lbl]) => { const n = list.filter((i) => i.level === lv).length; return n ? `${n} ${lbl.toLowerCase()}` : null }).filter(Boolean).join(', ')}</span>
            <span className="spacer" />
            <Link className="small" to={form === 'PROJECT' ? `/projects/${pid}` : `/projects/${pid}/data?form=${form}`}>{form === 'PROJECT' ? 'Open the project details' : 'Open the table'}</Link>
          </summary>
          {list.map((i, k) => <div className="issue" key={k}><span className={`dot ${i.level}`} /><span>{i.message}</span></div>)}
        </details>
      ))}
    </div>
  )
}
