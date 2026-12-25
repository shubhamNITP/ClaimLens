import { useEffect, useState } from 'react'
import { createRoot } from 'react-dom/client'
import { ClipboardCheck, History as HistoryIcon, Plus, RotateCw, LoaderCircle, LockKeyhole } from 'lucide-react'
import { checkHealth, checkPdfs, listAudits, readAudit, runAudit } from './api'
import Report from './Report'
import History from './History'
import Intake from './Intake'
import './styles.css'

function Connection() {
  const [status, setStatus] = useState('Checking API')
  const [attempt, retry] = useState(0)

  useEffect(() => {
    const controller = new AbortController()
    function check() {
      checkHealth(controller.signal)
        .then(data => setStatus(data.status === 'ok' ? 'API online' : 'API offline'))
        .catch(() => { if (!controller.signal.aborted) setStatus('API offline') })
    }
    check()
    const timer = setInterval(check, 30000)
    return () => { controller.abort(); clearInterval(timer) }
  }, [attempt])

  return <button className="connection" title="Recheck the local FastAPI server"
    onClick={() => { setStatus('Checking API'); retry(attempt + 1) }}>
    <span className={'dot ' + status.split(' ').at(-1)} />{status}
  </button>
}

function App() {
  const [page, setPage] = useState('report')
  const [report, setReport] = useState(null)
  const [opening, setOpening] = useState(true)
  const [loadError, setLoadError] = useState('')
  const [attempt, retry] = useState(0)
  const [running, setRunning] = useState(false)
  const [filters, setFilters] = useState({ claim: '', status: '', skip: 0 })

  // GET /audits returns summaries. Only the detail endpoint includes citations.
  useEffect(() => {
    const controller = new AbortController()
    const signal = controller.signal
    async function openLatest() {
      try {
        const [latest] = await listAudits({ limit: 1 }, signal)
        const result = latest ? await readAudit(latest.audit_id, signal) : null
        if (!signal.aborted) setReport(result)
      } catch (error) {
        if (!signal.aborted) setLoadError(error.message)
      } finally {
        if (!signal.aborted) setOpening(false)
      }
    }
    openLatest()
    return () => controller.abort()
  }, [attempt])

  function navigate(next) {
    setPage(next)
    window.scrollTo(0, 0)
  }

  function showReport(data) {
    setReport(data)
    setLoadError('')
    navigate('report')
  }

  async function startAudit(files) {
    window.scrollTo(0, 0)
    setRunning(true)
    try {
      const result = await runAudit(files)
      setFilters({ claim: '', status: '', skip: 0 })
      showReport(result)
    } finally {
      setRunning(false)
    }
  }

  const intake = page === 'new' || (page === 'report' && !report)
  return <>
    <header className="site-header">
      <div className="wrap topbar">
        <div className="brand"><img src="/mark.svg" width="38" height="38" alt="" />ClaimLens</div>
        <nav aria-label="Workspace">
          <button aria-current={!intake && page === 'report' ? 'page' : undefined}
            disabled={opening || running || !report} onClick={() => navigate('report')}>
            <ClipboardCheck />Audit report
          </button>
          <button aria-current={page === 'history' ? 'page' : undefined}
            disabled={opening || running} onClick={() => navigate('history')}>
            <HistoryIcon />History
          </button>
        </nav>
        <div className="top-actions">
          <Connection />
          <button className="btn primary" disabled={running || opening || intake}
            onClick={() => navigate('new')}><Plus />New audit</button>
        </div>
      </div>
    </header>
    <main className="wrap">
      {opening ? <p className="loading" role="status"><LoaderCircle className="spin" />Opening your latest audit…</p>
        : page === 'history' ? <History filters={filters} setFilters={setFilters} onOpen={showReport} onNew={() => navigate('new')} />
        : intake ? <>
          {loadError && <div role="alert" className="notice warn">
            <span>Could not open your latest report. {loadError}</span>
            <button className="text-btn" disabled={running} onClick={() => { setLoadError(''); setOpening(true); retry(attempt + 1) }}>
              <RotateCw />Retry
            </button>
          </div>}
          <Intake onRun={startAudit} onPreview={checkPdfs} running={running}
            onCancel={report ? () => navigate('report') : null} />
        </> : <Report report={report} />}
    </main>
    <footer className="wrap page-footer">
      <span><LockKeyhole />Synthetic documents only</span>
      <span>For review only. Check the original policy and settlement letter.</span>
    </footer>
  </>
}

createRoot(document.getElementById('root')).render(<App />)
