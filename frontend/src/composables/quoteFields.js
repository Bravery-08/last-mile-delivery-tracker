// Matches app/orders/validation.py:REQUIRED_FIELDS exactly (minus the address
// text fields, which don't affect price) -- only these should trigger a
// re-quote. Typing into pickup_address/drop_address should not fire a
// network call on every keystroke.
export const QUOTE_FIELDS = [
  'order_type',
  'payment_type',
  'pickup_area_code',
  'drop_area_code',
  'length_cm',
  'breadth_cm',
  'height_cm',
  'actual_weight_kg',
]

export function isQuoteReady(form) {
  return QUOTE_FIELDS.every((field) => {
    const value = form[field]
    return value !== '' && value !== null && value !== undefined
  })
}
