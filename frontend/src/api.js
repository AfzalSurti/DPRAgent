// Every call to the server goes through here. The session is an httpOnly cookie.
async function req(method, url, body, isForm) {
  const opts = { method, credentials: 'include', headers: {} }
  if (body !== undefined) {
    if (isForm) opts.body = body
    else { opts.headers['Content-Type'] = 'application/json'; opts.body = JSON.stringify(body) }
  }
  const r = await fetch(url, opts)
  if (r.status === 401 && !url.endsWith('/auth/login') && !url.endsWith('/auth/me')) {
    window.location.href = '/login'
    throw new Error('Signed out')
  }
  const ct = r.headers.get('content-type') || ''
  const data = ct.includes('json') ? await r.json() : await r.text()
  if (!r.ok) throw new Error(typeof data === 'object' ? (typeof data.detail === 'string' ? data.detail : JSON.stringify(data.detail)) : data)
  return data
}

export const api = {
  get: (u) => req('GET', '/api' + u),
  post: (u, b) => req('POST', '/api' + u, b ?? {}),
  put: (u, b) => req('PUT', '/api' + u, b),
  patch: (u, b) => req('PATCH', '/api' + u, b),
  del: (u) => req('DELETE', '/api' + u),
  upload: (u, fields) => {
    const fd = new FormData()
    Object.entries(fields).forEach(([k, v]) => fd.append(k, v))
    return req('POST', '/api' + u, fd, true)
  },
}

export const fmtDate = (iso) => {
  if (!iso) return ''
  const d = new Date(iso.length <= 10 ? iso + 'T00:00:00' : iso)
  return d.toLocaleDateString('en-GB', { day: '2-digit', month: 'short', year: 'numeric' })
}

export const fmtKm = (v) => {
  if (v === null || v === undefined || v === '') return ''
  const km = Math.floor(v + 1e-9)
  const m = Math.round((v - km) * 1000)
  return `${km}+${String(m).padStart(3, '0')}`
}

export const parseKm = (s) => {
  if (s === null || s === undefined || s === '') return null
  if (typeof s === 'number') return s
  const t = String(s).trim()
  if (t.includes('+')) { const [a, b] = t.split('+'); return Number(a || 0) + Number(b || 0) / 1000 }
  const n = Number(t)
  return Number.isNaN(n) ? null : n
}

export const STATUS_LABEL = {
  not_started: 'Not started', in_progress: 'In progress', review: 'Review', compliance: 'Compliance', submitted: 'Submitted', na: 'N/A',
  in_scope: 'In scope', added: 'Added from RFP', not_in_scope: 'Not in scope', excess: 'Excess',
  generating: 'Agent writing', in_review: 'In review', dgm_review: 'With DGM', approved: 'Approved', client_comments: 'Client comments',
  draft: 'To check', failed: 'Check failed', sent_back: 'Sent back', setup: 'Setting up', scope_review: 'Scope to confirm', active: 'Active',
  queued: 'Queued', running: 'Running', done: 'Done', proposed: 'Proposed', rejected: 'Rejected', pending: 'Pending', declined: 'Declined', accepted: 'Accepted',
}
export const label = (s) => STATUS_LABEL[s] || s
