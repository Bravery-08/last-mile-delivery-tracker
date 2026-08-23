import { test } from 'node:test'
import assert from 'node:assert/strict'
import { QUOTE_FIELDS, isQuoteReady } from '../src/composables/quoteFields.js'

const FULL_FORM = {
  order_type: 'B2C',
  payment_type: 'prepaid',
  pickup_address: '', // deliberately blank -- address fields aren't in QUOTE_FIELDS
  pickup_area_code: '600001',
  drop_address: '',
  drop_area_code: '600002',
  length_cm: 30,
  breadth_cm: 20,
  height_cm: 15,
  actual_weight_kg: 2,
}

test('isQuoteReady: true once every pricing field is filled, even with blank addresses', () => {
  assert.equal(isQuoteReady(FULL_FORM), true)
})

test('isQuoteReady: false when a pricing field is an empty string', () => {
  for (const field of QUOTE_FIELDS) {
    const form = { ...FULL_FORM, [field]: '' }
    assert.equal(isQuoteReady(form), false, `expected not-ready with ${field} === ''`)
  }
})

test('isQuoteReady: false when a pricing field is null or undefined', () => {
  assert.equal(isQuoteReady({ ...FULL_FORM, actual_weight_kg: null }), false)
  assert.equal(isQuoteReady({ ...FULL_FORM, length_cm: undefined }), false)
})

test('isQuoteReady: false when a pricing field is simply missing from the object', () => {
  const { actual_weight_kg, ...rest } = FULL_FORM
  assert.equal(isQuoteReady(rest), false)
})

test('isQuoteReady: 0 is a valid value (falsy but present) -- only blank/null/undefined disqualify', () => {
  // Not a realistic weight, but the readiness check itself should not treat
  // 0 as "unset" -- that's what the backend's own > 0 validation is for.
  assert.equal(isQuoteReady({ ...FULL_FORM, actual_weight_kg: 0 }), true)
})

test('QUOTE_FIELDS excludes the address text fields', () => {
  assert.equal(QUOTE_FIELDS.includes('pickup_address'), false)
  assert.equal(QUOTE_FIELDS.includes('drop_address'), false)
})

test('QUOTE_FIELDS matches app/orders/validation.py:REQUIRED_FIELDS minus the two address fields', () => {
  const expected = [
    'order_type',
    'payment_type',
    'pickup_area_code',
    'drop_area_code',
    'length_cm',
    'breadth_cm',
    'height_cm',
    'actual_weight_kg',
  ]
  assert.deepEqual([...QUOTE_FIELDS].sort(), [...expected].sort())
})
