import { useEffect, useRef, useState } from 'react'
import {
  ArrowLeftRight, BedDouble, BookOpenText, CalendarDays, Check, ChevronDown, ChevronRight,
  CircleAlert, CircleCheck, Database, Download, FileJson, FileText, Info, Landmark,
  Lightbulb, Percent, Printer, ReceiptText, ShieldCheck, Wallet,
} from 'lucide-react'
import { chartSteps, money, paise, timestamp } from './format'

const badges = {
  MATCH: ['green', 'Match'],
  REVIEW: ['orange', 'Review'],
  BASE_CHANGED: ['purple', 'Base changed'],
}
const icons = { 'Room rent': BedDouble, Copayment: Percent, Deductible: Wallet, 'Sum insured limit': ShieldCheck }

export function Status({ value, overall = false }) {
  const [color, text] = badges[value]
  const Icon = value === 'MATCH' ? CircleCheck : value === 'REVIEW' ? CircleAlert : ArrowLeftRight
  return <span className={'badge ' + color}><Icon />{overall && value === 'REVIEW' ? 'Needs review' : text}</span>
}

function ExportReport({ report }) {
  const box = useRef()
  const [open, setOpen] = useState(false)
  useEffect(() => {
    if (!open) return
    function close(e) {
      if (!box.current.contains(e.target) || e.key === 'Escape') setOpen(false)
    }
    document.addEventListener('pointerdown', close)
    document.addEventListener('focusin', close)
    document.addEventListener('keydown', close)
    return () => {
      document.removeEventListener('pointerdown', close)
      document.removeEventListener('focusin', close)
      document.removeEventListener('keydown', close)
    }
  }, [open])

  function saveJson() {
    const blob = new Blob([JSON.stringify(report, null, 2)], { type: 'application/json' })
    const link = document.createElement('a')
    link.href = URL.createObjectURL(blob)
    link.download = 'ClaimLens-' + report.claim_number.replace(/[^a-z0-9_-]/gi, '_') + '.json'
    link.click()
    setTimeout(() => URL.revokeObjectURL(link.href), 1000)
    setOpen(false)
  }

  return <div className="export" ref={box}>
    <button className="btn" onClick={() => setOpen(!open)} aria-expanded={open}>
      <Download />Export<span className="wide"> report</span><ChevronDown size={15} />
    </button>
    {open && <div className="menu">
      <button onClick={() => { setOpen(false); window.print() }}><Printer />Print / Save as PDF</button>
      <button onClick={saveJson}><FileJson />Download JSON</button>
    </div>}
  </div>
}

// These curves decorate the summary. They never encode financial values.
function Waves() {
  return <svg className="waves" viewBox="0 0 330 140" aria-hidden="true" preserveAspectRatio="none">
    {Array.from({ length: 29 }, (_, i) =>
      <path key={i} d={'M 0 ' + (140 + i * 2) + ' C 155 ' + (185 - i * 5) + ', 190 ' + (160 + i * 2) + ', 350 ' + (-22 + i * 5)} />)}
  </svg>
}

function Summary({ report }) {
  const gap = paise(report.payout_gap)
  const stats = [
    ['Hospital bill', report.total_bill, ReceiptText, 'blue'],
    ['Expected payout', report.expected_settlement, ShieldCheck, 'green'],
    ['Settled amount', report.settled_amount, Landmark, 'purple'],
  ]
  return <section className="panel summary" aria-label="Settlement amounts">
    <div className="gap-block">
      <Waves />
      <span><ArrowLeftRight />Payout gap</span>
      <strong>{money(gap < 0n ? -gap : gap)}</strong>
      <small>{gap === 0n ? 'Payouts are equal' : gap > 0n ? 'Below expected payout' : 'Above expected payout'}</small>
    </div>
    <div className="metrics">
      {stats.map(([name, amount, Icon, color]) => <div className="metric" key={name}>
        <span><i className={'tile ' + color}><Icon /></i>{name}</span>
        <strong>{money(amount)}</strong>
      </div>)}
    </div>
  </section>
}

function describeGap(report) {
  const changes = report.deductions.filter(row => paise(row.difference) !== 0n)
  if (report.status === 'MATCH') return 'All deductions and the final payout match the policy calculation.'
  if (!changes.length) return 'The payout matches, but a deduction still needs review.'
  const parts = changes.map(row => {
    const delta = paise(row.difference)
    return money(delta < 0n ? -delta : delta) + (delta > 0n ? ' more for ' : ' less for ') + row.category.toLowerCase()
  })
  return 'The letter deducts ' + new Intl.ListFormat('en-IN').format(parts) + ' than expected.'
}

function Waterfall({ report }) {
  const [side, setSide] = useState('engine')
  const steps = chartSteps(report, side)
  const total = paise(report.total_bill)
  // Convert ratios to screen coordinates only. The values shown are exact paise.
  function position(value) {
    return (total ? Number((value * 10000n) / total) / 100 : 0) + '%'
  }
  return <section className="panel waterfall">
    <div className="panel-head">
      <h2>Payout breakdown</h2>
      <div className="segmented" role="group" aria-label="Payout basis">
        <button aria-pressed={side === 'engine'} onClick={() => setSide('engine')}>Expected</button>
        <button aria-pressed={side === 'letter'} onClick={() => setSide('letter')}>Letter</button>
      </div>
      <small className="print-only">{side === 'engine' ? 'Policy calculation' : 'Settlement letter'}</small>
    </div>
    {steps.length ? <div className="chart-scroll">
      <ol className="chart" style={{ '--count': steps.length }} aria-label="Bill to payout" aria-live="polite">
        {steps.map(({ name, base, height, kind }) => <li key={name} className={kind}>
          <div className="step" style={{ bottom: position(base), height: position(height) }}>
            <b>{money(kind === 'deduction' ? -height : height)}</b>
            <div className="bar" />
          </div>
          <span>{name}</span>
        </li>)}
      </ol>
    </div> : <p className="notice warn">Amounts do not reconcile. Check the table below.</p>}
    <div className="insight"><Lightbulb /> <span>{describeGap(report)}</span></div>
  </section>
}

function Source({ item }) {
  if (!item.quote) return <p className="empty-note">{item.reason || 'No policy evidence was returned for this deduction.'}</p>
  // Format the API explanation for readability. Never edit the source quote.
  const explanation = item.explanation
    .replace(/INR ([0-9,]+)(?:\.00)?/g, '₹$1')
    .replace('Letter deduction: ', 'The letter deducts ')
    .replace('Engine deduction: ', 'ClaimLens calculates ')
  return <div className="citation">
    <div className="quote">
      <div><strong>Clause {item.clause}</strong><span>
        {item.end_page ? 'Pages ' + item.page + '–' + item.end_page : 'Page ' + item.page}
      </span></div>
      <blockquote>“{item.quote}”</blockquote>
    </div>
    <p>{explanation}</p>
    <div className="source"><FileText /><span>{item.source}</span><small>{item.method}</small></div>
  </div>
}

function Evidence({ report, selected, setSelected }) {
  const state = report.evidence_status
  const item = report.evidence.find(row => row.category === selected) || report.evidence[0]
  const labels = { COMPLETE: 'Complete', INCOMPLETE: 'Partial', NOT_NEEDED: 'Not needed', UNAVAILABLE: 'Unavailable' }
  return <section className="panel evidence" id="evidence" aria-label="Policy evidence" tabIndex={-1}>
    <div className="panel-head">
      <h2><BookOpenText />Policy evidence</h2>
      <span className={'evidence-state ' + state}>{state === 'COMPLETE' && <Check />}{labels[state]}</span>
    </div>
    {item ? <>
      <div className="evidence-buttons" role="group" aria-label="Evidence category">
        {report.evidence.map(row =>
          <button key={row.category} aria-pressed={item.category === row.category}
            onClick={() => setSelected(row.category)}>{row.category}</button>)}
      </div>
      <div className="current-evidence" aria-live="polite"><Source item={item} /></div>
      <div className="print-only">
        {report.evidence.map(row => <article key={row.category}><h3>{row.category}</h3><Source item={row} /></article>)}
      </div>
    </> : <div className="no-evidence">
      {state === 'NOT_NEEDED' ? <><CircleCheck /><h3>All deductions match</h3>
        <p>There are no flagged deductions to explain for this claim.</p></> :
        <><Info /><h3>Evidence unavailable</h3><p>The amounts are available. Check the policy directly before relying on them.</p></>}
    </div>}
  </section>
}

function Deductions({ report, openEvidence }) {
  return <section className="panel deductions">
    <div className="panel-head">
      <h2>Deduction comparison</h2>
      <span className="hint">Difference = letter − expected</span>
    </div>
    <div className="table-scroll">
      <table>
        <thead><tr>
          <th>Deduction</th><th>Letter</th><th>Expected</th><th>Difference</th><th>Finding</th><th>Evidence</th>
        </tr></thead>
        <tbody>{report.deductions.map(row => {
          const Icon = icons[row.category] || FileText
          const ref = report.evidence.find(item => item.category === row.category)
          const delta = paise(row.difference)
          return <tr key={row.category}>
            <th scope="row"><span className="category"><Icon />{row.category}</span></th>
            <td>{money(row.letter)}</td>
            <td>{money(row.engine)}</td>
            <td className={delta > 0n ? 'positive' : delta < 0n ? 'negative' : 'muted'}>{money(delta, true)}</td>
            <td><Status value={row.finding} /></td>
            <td>{ref?.quote ? <button className="text-btn" onClick={() => openEvidence(row.category)}>
              Clause {ref.clause}<ChevronRight /></button> : <span className="muted">{row.finding === 'MATCH' ? '—' : 'Unavailable'}</span>}</td>
          </tr>
        })}</tbody>
      </table>
    </div>
  </section>
}

export default function Report({ report }) {
  const [selected, setSelected] = useState(report.evidence[0]?.category)
  function openEvidence(category) {
    setSelected(category)
    const panel = document.getElementById('evidence')
    panel.focus({ preventScroll: true })
    panel.scrollIntoView({ block: 'nearest', behavior: 'smooth' })
  }
  return <>
    <div className="page-head">
      <div>
        <div className="title-row"><h1>Settlement audit</h1><Status value={report.status} overall /></div>
        <div className="metadata">
          <span><FileText />{report.claim_number}</span>
          <span><CalendarDays />{timestamp(report.created_at)}</span>
          <span title={report.audit_id || undefined}><Database />{report.saved ? 'Saved' : 'Save unconfirmed'}</span>
          <span>{report.source === 'demo' ? 'Demo' : 'Upload'}</span>
        </div>
      </div>
      <ExportReport report={report} />
    </div>
    {!report.saved && <div role="alert" className="notice warn"><Info />{report.storage_warning || 'Save was not confirmed. Export this report before leaving.'}</div>}
    {report.warning && <div role="alert" className="notice warn"><Info />{report.warning}</div>}
    <Summary report={report} />
    <div className="analysis-grid">
      <Waterfall report={report} />
      <Evidence report={report} selected={selected} setSelected={setSelected} />
    </div>
    <Deductions report={report} openEvidence={openEvidence} />
    <p className="print-only">Audit ID {report.audit_id || 'unavailable'}</p>
  </>
}
