import { useEffect, useRef, useState } from 'react'
import { ArrowRight, Check, ClipboardCheck, FileCheck2, FileText, FileUp, Info, LoaderCircle, Play, ReceiptText, ShieldCheck, X } from 'lucide-react'
import { money } from './format'
import './pdf-preview.css'

const roles = [
  ['policy', 'Insurance policy', ShieldCheck],
  ['bill', 'Hospital bill', ReceiptText],
  ['settlement', 'Settlement letter', FileText],
]

function FileSlot({ name, label, Icon, file, onChange }) {
  const [dragging, setDragging] = useState(false)
  const input = useRef()
  return <div className={'slot' + (dragging ? ' dragging' : '') + (file ? ' ready' : '')}
    onDragOver={e => { e.preventDefault(); setDragging(true) }}
    onDragLeave={() => setDragging(false)}
    onDrop={e => { e.preventDefault(); setDragging(false); onChange(e.dataTransfer.files) }}>
    <i className={'tile ' + (file ? 'green' : 'purple')}>{file ? <FileCheck2 /> : <Icon />}</i>
    <div><strong>{label}</strong><span>{file ? file.name : 'Drop a PDF here or select a file'}</span></div>
    <input hidden type="file" accept=".pdf,application/pdf" name={name} ref={input}
      aria-label={label} onChange={e => { onChange(e.target.files); e.target.value = '' }} />
    <button type="button" className="btn small" onClick={() => input.current.click()}
      aria-label={(file ? 'Replace ' : 'Choose ') + label.toLowerCase()}>
      {file ? 'Replace' : <><FileUp />Choose PDF</>}
    </button>
    {file && <button className="icon-btn" type="button" aria-label={'Remove ' + label.toLowerCase()}
      onClick={() => onChange(null)}><X /></button>}
  </div>
}

const labels = { policy: 'Policy', bill: 'Bill', settlement: 'Letter' }

function displayValue({ kind, value }) {
  if (kind === 'money') return money(value)
  if (kind === 'percent') return value + '%'
  if (kind === 'days') return value + (value === '1' ? ' day' : ' days')
  return value
}

function PdfPreview({ documents }) {
  const [tab, setTab] = useState('policy')
  const panel = useRef(null)
  useEffect(() => {
    if (window.matchMedia('(max-width: 900px)').matches) {
      panel.current.scrollIntoView({ block: 'nearest' })
    }
  }, [])
  const current = documents.find(doc => doc.role === tab)
  const count = documents.reduce((total, doc) => total + doc.pages, 0)
  return <aside ref={panel} className="panel pdf-preview" aria-label="Extracted values">
    <div className="panel-head">
      <h2><ClipboardCheck />Extracted values</h2>
      <span className="badge green"><Check />{count} pages</span>
    </div>
    <div className="pdf-tabs" role="group" aria-label="Preview document">
      {documents.map(({ role }) => <button type="button" key={role}
        onClick={() => setTab(role)} aria-pressed={tab === role}>{labels[role]}</button>)}
    </div>
    <dl aria-live="polite">
      {current.fields.map(item => <div key={item.label}>
        <dt>{item.label}</dt>
        <dd>{displayValue(item)}</dd>
        <dd className="page-number" aria-label={'Page ' + item.page}>p. {item.page}</dd>
      </div>)}
    </dl>
    <p><Info />Compare the values with the pages shown before running the audit. This preview stays out of history.</p>
  </aside>
}

export default function Intake({ onRun, onPreview, running, onCancel }) {
  const [files, setFiles] = useState({})
  const [error, setError] = useState('')
  const [preview, setPreview] = useState(null)
  const [checking, setChecking] = useState(false)
  const request = useRef(null)
  const busy = running || checking
  const ready = roles.every(([name]) => files[name])
  useEffect(() => () => request.current?.abort(), [])

  async function previewFiles() {
    if (busy || !ready) return
    const controller = new AbortController()
    request.current = controller
    setError('')
    setChecking(true)
    try {
      const result = await onPreview(files, controller.signal)
      if (!controller.signal.aborted) setPreview(result.documents)
    } catch (err) {
      if (!controller.signal.aborted) setError(err.message)
    } finally {
      if (!controller.signal.aborted) setChecking(false)
    }
  }

  function choose(name, list) {
    setPreview(null)
    const file = list?.[0]
    let message = ''
    if (list && list.length !== 1) message = 'Choose one PDF per document.'
    else if (file && !/\.pdf$/i.test(file.name)) message = 'Choose a PDF file.'
    else if (file && (file.size === 0 || file.size > 2 * 1024 * 1024)) message = 'Choose a non-empty PDF up to 2 MiB.'
    setFiles(prev => ({ ...prev, [name]: message ? null : file }))
    setError(message)
  }

  async function run(selectedFiles) {
    if (busy) return
    setError('')
    try { await onRun(selectedFiles) }
    catch (err) { setError(err.message) }
  }

  return <>
    <div className="page-head">
      <div><h1>New audit</h1><p>Compare a settlement letter against a policy and hospital bill.</p></div>
      {onCancel && <button className="btn" disabled={busy} onClick={onCancel}>Back to report</button>}
    </div>
    {error && <div className="notice warn" role="alert"><Info />{error}</div>}
    {running && <div className="notice busy" role="status">
      <LoaderCircle className="spin" />Auditing the claim locally. Keep this tab open while ClaimLens checks the policy evidence.
    </div>}
    <div className="analysis-grid intake">
      <form className="panel uploads" onSubmit={e => { e.preventDefault(); if (ready) run(files) }}>
        <h2>Claim documents</h2>
        <p>Choose synthetic PDFs with the same policy number. Each file can contain 1–8 text pages and must be 2 MiB or smaller. Scans are unsupported.</p>
        <fieldset disabled={busy}>
          {roles.map(([name, label, Icon]) =>
            <FileSlot key={name} name={name} label={label} Icon={Icon} file={files[name]}
              onChange={list => { if (!busy) choose(name, list) }} />)}
        </fieldset>
        <div className="form-actions pdf-actions">
          <span>{roles.filter(([name]) => files[name]).length} of 3 selected</span>
          <button type="button" className="btn" disabled={busy || !ready || !!preview} onClick={previewFiles}>
            {checking ? <><LoaderCircle className="spin" />Checking…</> :
              preview ? <><Check />Checked</> : <><ClipboardCheck />Check PDFs</>}
          </button>
          <button className="btn primary" disabled={!ready || busy}>Run audit<ArrowRight /></button>
        </div>
      </form>
      {preview ? <PdfPreview documents={preview} /> : <aside className="panel demo">
        <div className="illustration" aria-hidden="true">
          <div><ReceiptText /></div><div><FileText /></div><div><ShieldCheck /></div>
        </div>
        <div className="demo-copy">
          <h2>Try the demo</h2>
          <p>Run the built-in synthetic claim to see how a room rent adjustment changes the copayment. No file selection needed.</p>
          <button className="btn" disabled={busy} onClick={() => run(null)}><Play />Run demo</button>
          <p className="hint">Each run creates a new history entry when MongoDB is available.</p>
        </div>
      </aside>}
    </div>
  </>
}
