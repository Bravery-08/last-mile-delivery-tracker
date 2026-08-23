import client from './client'

export const agentApi = {
  myOrders: (params = {}) => client.get('/agent/orders', { params }).then((r) => r.data),
  updateStatus: (orderId, payload) =>
    client.patch(`/agent/orders/${orderId}/status`, payload).then((r) => r.data),
  // Also doubles as a read-only "what's my current availability" call when
  // called with {} -- the backend only touches the fields present in the
  // body (see app/agent/routes.py:update_availability), so an empty body
  // is a safe way to fetch the agent's own profile without a dedicated
  // GET endpoint for it.
  updateAvailability: (payload = {}) => client.patch('/agent/availability', payload).then((r) => r.data),
}
