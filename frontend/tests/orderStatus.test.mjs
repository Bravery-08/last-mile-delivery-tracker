import { test } from 'node:test'
import assert from 'node:assert/strict'
import { AGENT_NEXT_STATUS, STATUS_LABELS, STATUS_VARIANTS } from '../src/constants/orderStatus.js'

// The six OrderStatusEnum values from backend/app/models/enums.py, in the
// order the lifecycle diagram documents them.
const ALL_STATUSES = ['created', 'picked_up', 'in_transit', 'out_for_delivery', 'delivered', 'failed']

test('AGENT_NEXT_STATUS has an entry for every status', () => {
  for (const status of ALL_STATUSES) {
    assert.ok(status in AGENT_NEXT_STATUS, `missing entry for '${status}'`)
  }
})

test('AGENT_NEXT_STATUS matches backend/app/orders/status.py:ALLOWED_TRANSITIONS exactly', () => {
  const expected = {
    created: ['picked_up'],
    picked_up: ['in_transit'],
    in_transit: ['out_for_delivery'],
    out_for_delivery: ['delivered', 'failed'],
    delivered: [],
    failed: [],
  }
  for (const status of ALL_STATUSES) {
    assert.deepEqual(
      [...AGENT_NEXT_STATUS[status]].sort(),
      [...expected[status]].sort(),
      `transitions for '${status}' diverge from the backend`,
    )
  }
})

test('delivered and failed are terminal -- no agent-selectable next status', () => {
  assert.deepEqual(AGENT_NEXT_STATUS.delivered, [])
  assert.deepEqual(AGENT_NEXT_STATUS.failed, [])
})

test('out_for_delivery is the only status that can move to failed', () => {
  for (const status of ALL_STATUSES) {
    const canFail = AGENT_NEXT_STATUS[status].includes('failed')
    assert.equal(canFail, status === 'out_for_delivery', `unexpected 'failed' reachability from '${status}'`)
  }
})

test('every transition target is itself a real status', () => {
  for (const status of ALL_STATUSES) {
    for (const next of AGENT_NEXT_STATUS[status]) {
      assert.ok(ALL_STATUSES.includes(next), `'${next}' (from '${status}') is not a real status`)
    }
  }
})

test('STATUS_LABELS and STATUS_VARIANTS cover every status with no extras', () => {
  assert.deepEqual([...Object.keys(STATUS_LABELS)].sort(), [...ALL_STATUSES].sort())
  assert.deepEqual([...Object.keys(STATUS_VARIANTS)].sort(), [...ALL_STATUSES].sort())
})
