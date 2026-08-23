<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { useAuthStore } from '@/stores/auth'

const email = ref('')
const password = ref('')
const error = ref(null)
const loading = ref(false)

const auth = useAuthStore()
const router = useRouter()

const HOME_BY_ROLE = {
  customer: '/orders',
  agent: '/agent/orders',
  admin: '/admin/orders',
}

async function submit() {
  error.value = null
  loading.value = true
  try {
    await auth.login(email.value, password.value)
    router.push(HOME_BY_ROLE[auth.role] ?? '/login')
  } catch (err) {
    error.value = err.response?.data?.error ?? 'Could not log in.'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="d-flex justify-content-center align-items-center min-vh-100">
    <div class="card shadow-sm" style="width: 24rem">
      <div class="card-body">
        <h1 class="h4 mb-3 text-center">Delivery Tracker</h1>
        <form @submit.prevent="submit">
          <div class="mb-3">
            <label class="form-label">Email</label>
            <input v-model="email" type="email" class="form-control" required autofocus />
          </div>
          <div class="mb-3">
            <label class="form-label">Password</label>
            <input v-model="password" type="password" class="form-control" required />
          </div>
          <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>
          <button type="submit" class="btn btn-primary w-100" :disabled="loading">
            {{ loading ? 'Logging in…' : 'Log in' }}
          </button>
        </form>
        <p class="text-center small mt-3 mb-0">
          New customer? <RouterLink to="/register">Create an account</RouterLink>
        </p>
      </div>
    </div>
  </div>
</template>
