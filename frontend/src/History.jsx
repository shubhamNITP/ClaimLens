import { useEffect, useState } from 'react'
import { ArrowRight, ChevronLeft, ChevronRight, FolderOpen, LoaderCircle, RotateCw, Search } from 'lucide-react'
import { listAudits, readAudit } from './api'
import { money, timestamp } from './format'
import { Status } from './Report'

const PAGE = 10
const empty = { claim: '', status: '', skip: 0 }

export default function History({ filters, setFilters, onOpen, onNew }) {
  const [query, setQuery] = useState(filters.claim)
  const [rows, setRows] = useState([])
  const [loading, setLoading] = useState(true)
  const [reading, setReading] = useState('')
  const [error, setError] = useState('')
  const { claim, status, skip } = filters

  useEffect(() => {
    const controller = new AbortController()
    // Fetch one extra record to know whether Next should be enabled.
    const params = { skip, limit: PAGE + 1 }
    if (claim) params.claim_number = claim
    if (status) params.status = status
    setLoading(true)
    setError('')
    setRows([])
    listAudits(params, controller.signal)
      .then(data => { if (!controller.signal.aborted) setRows(data) })
      .catch(err => { if (!controller.signal.aborted) setError(err.message) })
      .finally(() => { if (!controller.signal.aborted) setLoading(false) })
    return () => controller.abort()
  }, [filters])

  // Cancel the previous read on navigation so a late response can't replace another screen.
  useEffect(() => {
    if (!reading) return
    const controller = new AbortController()
    readAudit(reading, controller.signal)
      .then(result => { if (!controller.signal.aborted) onOpen(result) })
      .catch(err => {
        if (!controller.signal.aborted) { setError(err.message); setReading('') }
      })
    return () => controller.abort()
  }, [reading, onOpen])

  function reset() { setQuery(''); setFilters({ ...empty }) }
  const filtered = !!(claim || status || skip)
  return <>
    <div className="page-head">
      <div><h1>Audit history</h1><p>Reopen a saved report without running a new audit.</p></div>
      <button disabled={!!reading || loading} className="btn" onClick={() => setFilters({ ...filters })}><RotateCw />Refresh</button>
    </div>
    <div className="panel history">
      <form className="filters" onSubmit={e => {
        e.preventDefault()
        setFilters({ claim: query.trim(), status, skip: 0 })
      }}>
        <div className="search"><Search />
          <input type="search" placeholder="Exact claim number" aria-label="Exact claim number"
            value={query} maxLength={128} onChange={e => setQuery(e.target.value)} />
        </div>
        <select aria-label="Audit status" value={status}
          onChange={e => setFilters({ claim: query.trim(), status: e.target.value, skip: 0 })}>
          <option value="">All statuses</option>
          <option value="REVIEW">Needs review</option>
          <option value="MATCH">Match</option>
        </select>
        <button className="btn primary" disabled={!!reading}>Search</button>
        {(filtered || query) && <button className="text-btn" type="button" onClick={reset}>Reset</button>}
      </form>
      {error && <div className="notice warn" role="alert">{error}</div>}
      {loading ? <p className="loading" role="status"><LoaderCircle className="spin" />Loading saved audits…</p>
        : rows.length ? <>
          <div className="table-scroll"><table>
            <thead><tr>
              <th>Claim number</th><th>Saved on</th><th>Source</th><th>Status</th><th>Gap</th><th>Report</th>
            </tr></thead>
            <tbody>{rows.slice(0, PAGE).map(row => <tr key={row.audit_id}>
              <th scope="row">{row.claim_number}<small title={row.audit_id}>ID …{row.audit_id.slice(-8)}</small></th>
              <td>{timestamp(row.created_at)}</td>
              <td>{row.source === 'demo' ? 'Demo' : 'Upload'}</td>
              <td><Status value={row.status} overall /></td>
              <td>{money(row.payout_gap, true)}</td>
              <td><button className="text-btn" disabled={!!reading} onClick={() => setReading(row.audit_id)}
                aria-label={'Open ' + row.claim_number + ' audit ' + row.audit_id}>
                {reading === row.audit_id ? 'Opening…' : 'Open'}<ArrowRight /></button></td>
            </tr>)}</tbody>
          </table></div>
          <div className="pager">
            <span>Showing {skip + 1}–{skip + Math.min(rows.length, PAGE)} · Newest first</span>
            <button className="btn small" disabled={!skip || !!reading}
              onClick={() => setFilters({ ...filters, skip: skip - PAGE })}><ChevronLeft />Previous</button>
            <button className="btn small" disabled={rows.length <= PAGE || !!reading || skip + PAGE > 100000}
              onClick={() => setFilters({ ...filters, skip: skip + PAGE })}>Next<ChevronRight /></button>
          </div>
        </> : !error && <div className="empty">
          <FolderOpen />
          <h2>{filtered ? 'No matching audits' : 'No saved audits yet'}</h2>
          {filtered ? <button className="text-btn" onClick={reset}>Clear filters</button> :
            <button className="text-btn" onClick={onNew}>Start your first audit<ArrowRight /></button>}
        </div>}
    </div>
  </>
}
