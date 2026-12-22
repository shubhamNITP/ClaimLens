// FastAPI returns decimal strings. Keep integer paise for formatting and the
// waterfall positions. All coverage rules and payout decisions stay in Python.
export function paise(value) {
  const match = /^(-?)(\d+)(?:\.(\d{1,2}))?$/.exec(String(value))
  if (!match) throw new Error('Invalid rupee amount')
  const [, sign, rupees, fraction = ''] = match
  return (sign ? -1n : 1n) * (BigInt(rupees) * 100n + BigInt(fraction.padEnd(2, '0')))
}

export function money(value, signed = false) {
  const amount = typeof value === 'bigint' ? value : paise(value)
  const absolute = amount < 0n ? -amount : amount
  const remainder = absolute % 100n
  const suffix = remainder ? '.' + String(remainder).padStart(2, '0') : ''
  const prefix = amount < 0n ? '−' : signed && amount > 0n ? '+' : ''
  return prefix + '₹' + (absolute / 100n).toLocaleString('en-IN') + suffix
}

export function timestamp(value) {
  return new Intl.DateTimeFormat('en-IN', {
    day: 'numeric', month: 'short', year: 'numeric', hour: 'numeric', minute: '2-digit',
  }).format(new Date(value))
}

export function chartSteps(report, side) {
  const bill = paise(report.total_bill)
  const paid = side === 'letter' ? report.settled_amount : report.expected_settlement
  const steps = [{ name: 'Hospital bill', base: 0n, height: bill, kind: 'bill' }]
  let level = bill
  for (const item of report.deductions) {
    const value = paise(item[side])
    if (value === 0n) continue
    level -= value
    steps.push({ name: item.category, base: level, height: value, kind: 'deduction' })
  }
  if (level !== paise(paid) || level < 0n) return []
  steps.push({ name: side === 'letter' ? 'Settled' : 'Expected', base: 0n, height: level, kind: 'payout' })
  return steps
}
