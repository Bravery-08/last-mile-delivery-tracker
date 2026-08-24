import { createRouter, createWebHistory } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

import LoginView from '@/views/auth/LoginView.vue'
import RegisterView from '@/views/auth/RegisterView.vue'

import MyOrdersView from '@/views/customer/MyOrdersView.vue'
import NewOrderView from '@/views/customer/NewOrderView.vue'
import OrderDetailView from '@/views/customer/OrderDetailView.vue'

import AssignedOrdersView from '@/views/agent/AssignedOrdersView.vue'

import ZonesView from '@/views/admin/ZonesView.vue'
import RateCardsView from '@/views/admin/RateCardsView.vue'
import CodConfigView from '@/views/admin/CodConfigView.vue'
import AllOrdersView from '@/views/admin/AllOrdersView.vue'
import CreateOrderView from '@/views/admin/CreateOrderView.vue'
import StaffView from '@/views/admin/StaffView.vue'

import ForbiddenView from '@/views/ForbiddenView.vue'
import NotFoundView from '@/views/NotFoundView.vue'

const routes = [
  { path: '/', redirect: '/login' },
  { path: '/login', name: 'login', component: LoginView, meta: { public: true } },
  { path: '/register', name: 'register', component: RegisterView, meta: { public: true } },

  { path: '/orders', name: 'my-orders', component: MyOrdersView, meta: { role: 'customer' } },
  { path: '/orders/new', name: 'new-order', component: NewOrderView, meta: { role: 'customer' } },
  {
    path: '/orders/:id',
    name: 'order-detail',
    component: OrderDetailView,
    // Visible to the order's own customer and any admin -- matches
    // GET /api/orders/<id>'s own visibility rule (customer/agent/admin).
    // Agents don't get a route here; they work the order from
    // /agent/orders instead, which is where the status-update UI lives.
    meta: { roles: ['customer', 'admin'] },
  },

  { path: '/agent/orders', name: 'agent-orders', component: AssignedOrdersView, meta: { role: 'agent' } },

  { path: '/admin/zones', name: 'admin-zones', component: ZonesView, meta: { role: 'admin' } },
  { path: '/admin/rate-cards', name: 'admin-rate-cards', component: RateCardsView, meta: { role: 'admin' } },
  { path: '/admin/cod-config', name: 'admin-cod-config', component: CodConfigView, meta: { role: 'admin' } },
  { path: '/admin/orders', name: 'admin-orders', component: AllOrdersView, meta: { role: 'admin' } },
  { path: '/admin/orders/new', name: 'admin-new-order', component: CreateOrderView, meta: { role: 'admin' } },
  { path: '/admin/staff', name: 'admin-staff', component: StaffView, meta: { role: 'admin' } },

  { path: '/403', name: 'forbidden', component: ForbiddenView },
  { path: '/:pathMatch(.*)*', name: 'not-found', component: NotFoundView },
]

const router = createRouter({
  history: createWebHistory(),
  routes,
})

const HOME_BY_ROLE = {
  customer: '/orders',
  agent: '/agent/orders',
  admin: '/admin/orders',
}

router.beforeEach((to) => {
  const auth = useAuthStore()

  // Error pages are reachable regardless of auth state -- a bad URL should
  // show 404, not force a login redirect first.
  if (to.name === 'forbidden' || to.name === 'not-found') {
    return true
  }

  if (to.meta.public) {
    // Bounce an already-logged-in user away from login/register straight
    // to their role's home, rather than letting them re-see the form.
    if (auth.isAuthenticated && (to.name === 'login' || to.name === 'register')) {
      return HOME_BY_ROLE[auth.role] ?? '/login'
    }
    return true
  }

  if (!auth.isAuthenticated) {
    return { name: 'login' }
  }

  const allowedRoles = to.meta.roles ?? (to.meta.role ? [to.meta.role] : null)
  if (allowedRoles && !allowedRoles.includes(auth.role)) {
    return { name: 'forbidden' }
  }

  return true
})

export default router
