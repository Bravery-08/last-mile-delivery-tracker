import client from './client'

export const adminApi = {
  // zones
  listZones: () => client.get('/admin/zones').then((r) => r.data),
  createZone: (payload) => client.post('/admin/zones', payload).then((r) => r.data),
  updateZone: (id, payload) => client.patch(`/admin/zones/${id}`, payload).then((r) => r.data),
  listZoneAreas: (zoneId) => client.get(`/admin/zones/${zoneId}/areas`).then((r) => r.data),
  addZoneArea: (zoneId, payload) =>
    client.post(`/admin/zones/${zoneId}/areas`, payload).then((r) => r.data),
  removeZoneArea: (zoneId, areaId) =>
    client.delete(`/admin/zones/${zoneId}/areas/${areaId}`).then((r) => r.data),

  // rate cards
  listRateCards: () => client.get('/admin/rate-cards').then((r) => r.data),
  updateRateCard: (id, payload) => client.put(`/admin/rate-cards/${id}`, payload).then((r) => r.data),

  // COD surcharge config
  listCodConfig: () => client.get('/admin/cod-surcharge').then((r) => r.data),
  updateCodConfig: (orderType, payload) =>
    client.put(`/admin/cod-surcharge/${orderType}`, payload).then((r) => r.data),

  // orders
  listOrders: (params = {}) => client.get('/admin/orders', { params }).then((r) => r.data),
  createOrderForCustomer: (payload) => client.post('/admin/orders', payload).then((r) => r.data),
  assignOrder: (orderId, payload) =>
    client.patch(`/admin/orders/${orderId}/assign`, payload).then((r) => r.data),
  autoAssignOrder: (orderId) => client.post(`/admin/orders/${orderId}/auto-assign`).then((r) => r.data),
  overrideStatus: (orderId, payload) =>
    client.patch(`/admin/orders/${orderId}/override-status`, payload).then((r) => r.data),

  // pickers (agents already existed; customers is the phase-8 addition)
  listAgents: (params = {}) => client.get('/admin/agents', { params }).then((r) => r.data),
  listCustomers: (params = {}) => client.get('/admin/customers', { params }).then((r) => r.data),

  // staff accounts (agents/admins) -- there's no self-signup for either role
  createStaffUser: (payload) => client.post('/admin/users', payload).then((r) => r.data),
  updateAgent: (agentId, payload) => client.patch(`/admin/agents/${agentId}`, payload).then((r) => r.data),
}
