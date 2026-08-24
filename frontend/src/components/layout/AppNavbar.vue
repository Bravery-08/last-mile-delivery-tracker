<script setup>
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const auth = useAuthStore()
const router = useRouter()

function logout() {
  auth.logout()
  router.push({ name: 'login' })
}
</script>

<template>
  <nav class="navbar navbar-expand-lg navbar-dark bg-dark">
    <div class="container">
      <span class="navbar-brand">Delivery Tracker</span>

      <div class="navbar-nav me-auto">
        <template v-if="auth.role === 'customer'">
          <RouterLink class="nav-link" to="/orders">My Orders</RouterLink>
          <RouterLink class="nav-link" to="/orders/new">New Order</RouterLink>
        </template>
        <template v-else-if="auth.role === 'agent'">
          <RouterLink class="nav-link" to="/agent/orders">Assigned Orders</RouterLink>
        </template>
        <template v-else-if="auth.role === 'admin'">
          <RouterLink class="nav-link" to="/admin/orders">All Orders</RouterLink>
          <RouterLink class="nav-link" to="/admin/staff">Staff</RouterLink>
          <RouterLink class="nav-link" to="/admin/zones">Zones</RouterLink>
          <RouterLink class="nav-link" to="/admin/rate-cards">Rate Cards</RouterLink>
          <RouterLink class="nav-link" to="/admin/cod-config">COD Config</RouterLink>
        </template>
      </div>

      <div class="d-flex align-items-center">
        <span class="text-light small me-3">{{ auth.user?.name }} ({{ auth.role }})</span>
        <button class="btn btn-outline-light btn-sm" @click="logout">Log out</button>
      </div>
    </div>
  </nav>
</template>
