const TOKEN_KEY = 'duty_admin_token'
const BASE = '/api'

export const auth = {
  get token() {
    return localStorage.getItem(TOKEN_KEY) || ''
  },
  set token(v) {
    if (v) localStorage.setItem(TOKEN_KEY, v)
    else localStorage.removeItem(TOKEN_KEY)
  },
  clear() {
    localStorage.removeItem(TOKEN_KEY)
  },
}

function headers(extra = {}) {
  const h = { ...extra }
  if (auth.token) h['x-admin-token'] = auth.token
  return h
}

async function parseError(res) {
  let msg = `请求失败（${res.status}）`
  try {
    const data = await res.json()
    if (typeof data.detail === 'string') msg = data.detail
    else if (Array.isArray(data.detail) && data.detail[0]?.msg) msg = data.detail[0].msg
    else if (data.error) msg = data.error
  } catch (e) {
    /* ignore */
  }
  if (res.status === 401) msg = '登录已失效，请重新登录'
  const err = new Error(msg)
  err.status = res.status
  return err
}

export async function get(path) {
  const res = await fetch(`${BASE}${path}`, { headers: headers() })
  if (!res.ok) throw await parseError(res)
  return res.json()
}

export async function post(path, body) {
  const res = await fetch(`${BASE}${path}`, {
    method: 'POST',
    headers: headers({ 'Content-Type': 'application/json' }),
    body: JSON.stringify(body || {}),
  })
  if (!res.ok) throw await parseError(res)
  return res.json()
}

export async function upload(path, file) {
  const fd = new FormData()
  fd.append('file', file)
  const res = await fetch(`${BASE}${path}`, { method: 'POST', headers: headers(), body: fd })
  if (!res.ok) throw await parseError(res)
  return res.json()
}

export async function download(path, filename) {
  const res = await fetch(`${BASE}${path}`, { headers: headers() })
  if (!res.ok) throw await parseError(res)
  const blob = await res.blob()
  const url = URL.createObjectURL(blob)
  const a = document.createElement('a')
  a.href = url
  a.download = filename || 'download'
  document.body.appendChild(a)
  a.click()
  a.remove()
  setTimeout(() => URL.revokeObjectURL(url), 4000)
}
