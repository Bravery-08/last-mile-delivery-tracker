import client from './client'

export const ordersApi = {
  quote: (payload) => client.post('/orders/quote', payload).then((r) => r.data),
  create: (payload) => client.post('/orders', payload).then((r) => r.data),
  list: () => client.get('/orders').then((r) => r.data),
  detail: (id) => client.get(`/orders/${id}`).then((r) => r.data),
  reschedule: (id, payload) => client.post(`/orders/${id}/reschedule`, payload).then((r) => r.data),
}
