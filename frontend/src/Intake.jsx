import { useRef, useState } from 'react'
import { ArrowRight, FileCheck2, FileText, FileUp, Info, LoaderCircle, Play, ReceiptText, ShieldCheck, X } from 'lucide-react'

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

export default function Intake({ onRun, running, onCancel }) {
  const [files, setFiles] = useState({})
  const [error, setError] = useState('')
  const ready = roles.every(([name]) => files[name])

  function choose(name, list) {
    const file = list?.[0]
    let message = ''
    if (list && list.length !== 1) message = 'Choose one PDF per document.'
    else if (file && !/\.pdf$/i.test(file.name)) message = 'Choose a PDF file.'
    else if (file && (file.size === 0 || file.size > 2 * 1024 * 1024)) message = 'Choose a non-empty PDF up to 2 MiB.'
    setFiles(prev => ({ ...prev, [name]: message ? null : file }))
    setError(message)
  }

  async function run(selectedFiles) {
    if (running) return
    setError('')
    try { await onRun(selectedFiles) }
    catch (err) { setError(err.message) }
  }

  return <>
    <div className="page-head">
      <div><h1>New audit</h1><p>Compare a settlement letter against a policy and hospital bill.</p></div>
      {onCancel && <button className="btn" disabled={running} onClick={onCancel}>Back to report</button>}
    </div>
    {error && <div className="notice warn" role="alert"><Info />{error}</div>}
    {running && <div className="notice busy" role="status">
      <LoaderCircle className="spin" />Auditing the claim locally. Keep this tab open while Ollama processes the documents.
    </div>}
    <div className="analysis-grid intake">
      <form className="panel uploads" onSubmit={e => { e.preventDefault(); if (ready) run(files) }}>
        <h2>Claim documents</h2>
        <p>Use the ClaimLens synthetic template with the same policy number on all three PDFs. Each file must be a single text page up to 2 MiB.</p>
        <fieldset disabled={running}>
          {roles.map(([name, label, Icon]) =>
            <FileSlot key={name} name={name} label={label} Icon={Icon} file={files[name]}
              onChange={list => { if (!running) choose(name, list) }} />)}
        </fieldset>
        <div className="form-actions">
          <span>{roles.filter(([name]) => files[name]).length} of 3 selected</span>
          <button className="btn primary" disabled={!ready || running}>Run audit<ArrowRight /></button>
        </div>
      </form>
      <aside className="panel demo">
        <div className="illustration" aria-hidden="true">
          <div><ReceiptText /></div><div><FileText /></div><div><ShieldCheck /></div>
        </div>
        <div className="demo-copy">
          <h2>Try the demo</h2>
          <p>Run the built-in synthetic claim to see how a room rent adjustment changes the copayment. No file selection needed.</p>
          <button className="btn" disabled={running} onClick={() => run(null)}><Play />Run demo</button>
          <p className="hint">Each run creates a new history entry when MongoDB is available.</p>
        </div>
      </aside>
    </div>
  </>
}
