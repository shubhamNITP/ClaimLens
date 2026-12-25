// Only this module knows the FastAPI URLs. Vite removes /api before forwarding.
async function request(path, options = {}) {
  let response
  try {
    response = await fetch('/api' + path, { cache: 'no-store', ...options })
  } catch (error) {
    if (error.name === 'AbortError') throw error
    throw new Error('Could not reach ClaimLens. Check that both local servers are running.')
  }
  const data = await response.json().catch(() => null)
  if (response.ok && data !== null) return data

  const why = data?.detail
  if (typeof why === 'string') throw new Error(why)
  if (Array.isArray(why)) {
    throw new Error(why.map(item => [item.loc?.at(-1), item.msg].join(' — ')).join('. '))
  }
  if (response.status === 404) throw new Error('This route is missing. Check the local API on port 8000.')
  throw new Error('Cannot reach the local API. Start FastAPI on 127.0.0.1:8000 and retry.')
}

export function checkHealth(signal) {
  return request('/health', { signal })
}

export function listAudits(filters = {}, signal) {
  return request('/audits?' + new URLSearchParams(filters), { signal })
}

export function readAudit(id, signal) {
  return request('/audits/' + encodeURIComponent(id), { signal })
}

export function runAudit(files) {
  if (!files) return request('/audit/demo', { method: 'POST' })
  return submitPdfs('/audit/upload', files)
}

export function checkPdfs(files, signal) {
  return submitPdfs('/audit/preview', files, signal)
}

function submitPdfs(path, files, signal) {
  const body = new FormData()
  for (const key of ['policy', 'bill', 'settlement']) body.append(key, files[key])
  // The browser adds the multipart boundary when given FormData.
  return request(path, { method: 'POST', body, signal })
}
