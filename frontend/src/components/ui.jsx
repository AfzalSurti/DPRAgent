import { useEffect, useRef, useState } from 'react'
import { api, fmtKm, label } from '../api'

export function Pill({ s, children }) {
  return <span className={`pill ${s || ''}`}>{children ?? label(s)}</span>
}

export function useLoad(fn, deps = []) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [tick, setTick] = useState(0)
  useEffect(() => {
    let live = true
    setError(null)
    fn().then((d) => live && setData(d)).catch((e) => live && setError(e.message))
    return () => { live = false }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [...deps, tick])
  return [data, () => setTick((t) => t + 1), error, setData]
}

export function Err({ e }) {
  return e ? <div className="banner err">{e}</div> : null
}

/** Watches a background job (agent work) and shows its log until it ends. */
export function JobWatcher({ jobId, onDone, title = 'Agent at work' }) {
  const [job, setJob] = useState(null)
  const done = useRef(false)
  useEffect(() => {
    if (!jobId) return
    done.current = false
    let t
    const poll = async () => {
      try {
        const j = await api.get(`/jobs/${jobId}`)
        setJob(j)
        if (j.status === 'done' || j.status === 'failed') {
          if (!done.current) { done.current = true; onDone && onDone(j) }
          return
        }
      } catch { /* keep polling */ }
      t = setTimeout(poll, 2000)
    }
    poll()
    return () => clearTimeout(t)
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [jobId])
  if (!jobId || !job) return null
  return (
    <div className="panel" style={{ marginBottom: 16 }}>
      <div className="row" style={{ marginBottom: 8 }}>
        <h3 style={{ margin: 0 }}>{title}</h3>
        <Pill s={job.status} />
        {job.status === 'failed' && <span className="small" style={{ color: 'var(--poor)' }}>{job.error}</span>}
      </div>
      <div className="log">{job.log || (job.status === 'queued' ? 'Waiting for the agent worker to pick this up...' : 'Starting...')}</div>
    </div>
  )
}

/**
 * The chainage strip: the road drawn as a line from start to end chainage,
 * with one lane per data form showing what the rows cover. Gaps show as hatching.
 */
export function ChainageStrip({ start, end, lanes = [], legend = true }) {
  if (start === null || start === undefined || end === null || end === undefined || end <= start) {
    return <div className="strip muted small">Set the start and end chainage on the Project page to see the road strip.</div>
  }
  const L = end - start
  const pos = (x) => `${Math.max(0, Math.min(100, ((x - start) / L) * 100))}%`
  const step = L <= 12 ? 1 : L <= 30 ? 2 : L <= 60 ? 5 : L <= 150 ? 10 : 25
  const ticks = []
  for (let k = Math.ceil(start / step) * step; k <= end + 1e-9; k += step) ticks.push(k)
  return (
    <div className="strip">
      <div className="row small muted">
        <span className="ch">{fmtKm(start)}</span><span className="spacer" />
        <span>{L.toFixed(3)} km</span><span className="spacer" /><span className="ch">{fmtKm(end)}</span>
      </div>
      <div style={{ marginLeft: 160, marginRight: 80, position: 'relative' }}>
        <div className="strip-road">
          {ticks.filter((k) => (k - start) % (step * 2) === 0).map((k) => <span key={k} className="km-stone" style={{ left: pos(k) }} title={`km ${k}`} />)}
        </div>
      </div>
      <div className="strip-lanes">
        {lanes.map((ln) => {
          const covered = ln.segments ? coverage(ln.segments, start, end) : null
          return (
            <div className="strip-lane" key={ln.label}>
              <span title={ln.label} style={{ whiteSpace: 'nowrap', overflow: 'hidden', textOverflow: 'ellipsis' }}>{ln.label}</span>
              <div className="bar">
                {(ln.segments || []).map((s, i) => (
                  <span key={i} className={`seg ${s.cls || ''}`} style={{ left: pos(Math.min(s.from, s.to)), width: `${(Math.abs(s.to - s.from) / L) * 100}%` }} title={`${fmtKm(s.from)} to ${fmtKm(s.to)}${s.cls ? ' ' + s.cls : ''}`} />
                ))}
                {(ln.points || []).map((p, i) => <span key={'p' + i} className="pt" style={{ left: pos(p) }} title={fmtKm(p)} />)}
              </div>
              <span className="small num muted">{covered !== null ? `${covered.toFixed(0)}%` : `${(ln.points || []).length} nos`}</span>
            </div>
          )
        })}
      </div>
      <div className="strip-axis">{ticks.map((k) => <span key={k} style={{ left: pos(k) }}>{k}</span>)}</div>
      {legend && (
        <div className="strip-legend">
          <span><i style={{ background: 'var(--blue)' }} />Covered</span>
          <span><i style={{ background: 'var(--good)' }} />Good</span>
          <span><i style={{ background: 'var(--fair)' }} />Fair</span>
          <span><i style={{ background: 'var(--poor)' }} />Poor</span>
          <span><i style={{ background: 'repeating-linear-gradient(135deg, var(--poor-soft) 0 3px, #fff 3px 6px)', border: '1px solid var(--rule)' }} />Gap: not covered</span>
          <span><i style={{ background: 'var(--asphalt)', width: 3 }} />Point item</span>
        </div>
      )}
    </div>
  )
}

function coverage(segs, start, end) {
  const s = segs.map((x) => [Math.max(start, Math.min(x.from, x.to)), Math.min(end, Math.max(x.from, x.to))]).sort((a, b) => a[0] - b[0])
  let cov = 0, cur = start
  for (const [a, b] of s) { if (b <= cur) continue; cov += b - Math.max(a, cur); cur = Math.max(cur, b) }
  return (cov / (end - start)) * 100
}

/** Spreadsheet-like editor for one data form. */
export function GridEditor({ spec, rows, setRows, errors = {} }) {
  const cols = []
  if (spec.chainage === 'range') cols.push({ key: 'ch_from', label: 'From (km)', type: 'km' }, { key: 'ch_to', label: 'To (km)', type: 'km' })
  if (spec.chainage === 'point') cols.push({ key: 'ch', label: 'Chainage (km)', type: 'km' })
  spec.columns.forEach((c) => cols.push(c))
  const upd = (i, k, v) => setRows(rows.map((r, j) => (j === i ? { ...r, values: { ...r.values, [k]: v } } : r)))
  const onPaste = (e, i, ci) => {
    const text = e.clipboardData.getData('text')
    if (!text.includes('\t') && !text.includes('\n')) return
    e.preventDefault()
    const lines = text.replace(/\r/g, '').split('\n').filter((l) => l.length)
    const next = [...rows]
    lines.forEach((line, li) => {
      const cells = line.split('\t')
      const ri = i + li
      if (!next[ri]) next[ri] = { values: {} }
      const vals = { ...next[ri].values }
      cells.forEach((cell, cj) => { const col = cols[ci + cj]; if (col && !col.computed) vals[col.key] = cell.trim() })
      next[ri] = { ...next[ri], values: vals }
    })
    setRows(next)
  }
  return (
    <div className="tablewrap" style={{ maxHeight: '62vh' }}>
      <table className="grid">
        <thead>
          <tr>
            <th style={{ minWidth: 36 }}>#</th>
            {cols.map((c) => <th key={c.key} title={c.codes ? Object.entries(c.codes).map(([k, v]) => `${k} = ${v}`).join('\n') : ''}>{c.label}{c.required ? ' *' : ''}</th>)}
            {spec.needs_confirmation && <th>Confirmed</th>}
            <th />
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={r.id || 'n' + i} className={errors[i] ? 'bad' : ''} title={errors[i] ? errors[i].join('\n') : ''}>
              <td className="idx">{i + 1}</td>
              {cols.map((c, ci) => (
                <td key={c.key}>
                  {c.type === 'code' ? (
                    <select value={r.values[c.key] ?? ''} disabled={c.computed} onChange={(e) => upd(i, c.key, e.target.value)}>
                      <option value="">{c.computed ? 'auto' : ''}</option>
                      {Object.entries(c.codes).map(([k, v]) => <option key={k} value={k}>{k} {v !== k ? `- ${v}` : ''}</option>)}
                    </select>
                  ) : c.type === 'long' ? (
                    <input style={{ minWidth: 320 }} value={r.values[c.key] ?? ''} onChange={(e) => upd(i, c.key, e.target.value)} onPaste={(e) => onPaste(e, i, ci)} />
                  ) : (
                    <input type={c.type === 'date' ? 'date' : 'text'} className={c.type === 'km' || c.type === 'number' ? 'num' : ''}
                      readOnly={c.computed} placeholder={c.computed ? 'auto' : undefined}
                      style={c.type === 'km' ? { width: 100, minWidth: 100 } : undefined}
                      value={r.values[c.key] ?? ''} onChange={(e) => upd(i, c.key, e.target.value)} onPaste={(e) => onPaste(e, i, ci)} />
                  )}
                </td>
              ))}
              {spec.needs_confirmation && (
                <td style={{ textAlign: 'center' }}><input type="checkbox" style={{ width: 'auto' }} checked={!!r.confirmed} onChange={(e) => setRows(rows.map((x, j) => (j === i ? { ...x, confirmed: e.target.checked } : x)))} /></td>
              )}
              <td className="x"><button title="Delete row" onClick={() => setRows(rows.filter((_, j) => j !== i))}>✕</button></td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  )
}

/** The reports the agent can draft (backend specs/reports.yaml), fetched once per page load. */
let reportTypesCache = null
export function useReportTypes() {
  const [list, setList] = useState(reportTypesCache || [])
  useEffect(() => {
    if (reportTypesCache) return
    api.get('/report-types').then((d) => { reportTypesCache = d; setList(d) }).catch(() => {})
  }, [])
  return list
}

export function reportName(types, key) {
  return types.find((t) => t.key === key)?.title || key
}
