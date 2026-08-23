// Mirrors app/models/enums.py:OrderStatusEnum -- the six values, in order.
export const STATUS_LABELS = {
  created: 'Created',
  picked_up: 'Picked Up',
  in_transit: 'In Transit',
  out_for_delivery: 'Out for Delivery',
  delivered: 'Delivered',
  failed: 'Failed',
}

// Bootstrap text-bg-* color for each status badge.
export const STATUS_VARIANTS = {
  created: 'secondary',
  picked_up: 'info',
  in_transit: 'primary',
  out_for_delivery: 'warning',
  delivered: 'success',
  failed: 'danger',
}

// Mirrors app/orders/status.py:ALLOWED_TRANSITIONS exactly -- only these
// moves are legal for an agent to make from a given status (PATCH
// /api/agent/orders/<id>/status), so the UI only ever offers a move the API
// will actually accept. failed -> picked_up (re-entry after a customer
// reschedules) is deliberately absent here too, same as the backend map --
// that move is system-triggered by the reschedule flow, not an agent action.
export const AGENT_NEXT_STATUS = {
  created: ['picked_up'],
  picked_up: ['in_transit'],
  in_transit: ['out_for_delivery'],
  out_for_delivery: ['delivered', 'failed'],
  delivered: [],
  failed: [],
}
