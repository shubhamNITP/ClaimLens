import test from 'node:test'
import assert from 'node:assert/strict'
import { chartSteps, money, paise } from '../src/format.js'

// Small synthetic API fixture for the display helpers. Only tests use these amounts.
const report = {
  total_bill: '100000.00', expected_settlement: '80100.00', settled_amount: '77400.00',
  deductions: [
    { category: 'Room rent', engine: '9000.00', letter: '12000.00' },
    { category: 'Deductible', engine: '2000.00', letter: '2000.00' },
    { category: 'Copayment', engine: '8900.00', letter: '8600.00' },
    { category: 'Sum insured limit', engine: '0.00', letter: '0.00' },
  ],
}

test('uses Indian grouping, preserves paise and distinguishes the signs', () => {
  assert.equal(money('100000.00'), '₹1,00,000')
  assert.equal(money('-300.00', true), '−₹300')
  assert.equal(money('0.10', true), '+₹0.10')
  assert.equal(money('0.00', true), '₹0')
  assert.equal(paise('90071992547409.93'), 9007199254740993n)
  assert.throws(() => paise('0.001'))
})

test('the two waterfalls use different deductions for the same bill', () => {
  const engine = chartSteps(report, 'engine')
  const letter = chartSteps(report, 'letter')
  assert.equal(engine[1].height, 900000n)
  assert.equal(letter[1].height, 1200000n)
  assert.equal(engine.at(-1).height, 8010000n)
  assert.equal(letter.at(-1).height, 7740000n)
  assert.equal(engine.length, 5) // The zero cap deduction stays in the table.
})

test('the waterfall includes a non-zero cap in the returned order', () => {
  const capped = { ...report, expected_settlement: '80000.00',
    deductions: [...report.deductions.slice(0, 3), { category: 'Sum insured limit', engine: '100.00' }] }
  const steps = chartSteps(capped, 'engine')
  assert.equal(steps.at(-2).name, 'Sum insured limit')
  assert.equal(steps.at(-2).base, steps.at(-1).height)
})

test('inconsistent amounts cannot draw a misleading chart', () => {
  assert.deepEqual(chartSteps({ ...report, settled_amount: '999.90' }, 'letter'), [])
})
