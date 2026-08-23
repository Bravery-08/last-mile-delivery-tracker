<script setup>
import { ref } from 'vue'
import { useRouter } from 'vue-router'
import { authApi } from '@/api/auth'
import { useToast } from '@/composables/useToast'

const name = ref('')
const email = ref('')
const phone = ref('')
const password = ref('')
const error = ref(null)
const loading = ref(false)

const router = useRouter()
const toast = useToast()

async function submit() {
  error.value = null
  loading.value = true
  try {
    await authApi.register({
      name: name.value,
      email: email.value,
      phone: phone.value,
      password: password.value,
    })
    toast.success('Account created — log in to continue.')
    router.push('/login')
  } catch (err) {
    error.value = err.response?.data?.error ?? 'Could not create your account.'
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <div class="d-flex justify-content-center align-items-center min-vh-100">
    <div class="card shadow-sm" style="width: 24rem">
      <div class="card-body">
        <h1 class="h4 mb-3 text-center">Create your account</h1>
        <form @submit.prevent="submit">
          <div class="mb-3">
            <label class="form-label">Name</label>
            <input v-model="name" type="text" class="form-control" required autofocus />
          </div>
          <div class="mb-3">
            <label class="form-label">Email</label>
            <input v-model="email" type="email" class="form-control" required />
          </div>
          <div class="mb-3">
            <label class="form-label">Phone</label>
            <input v-model="phone" type="tel" class="form-control" />
          </div>
          <div class="mb-3">
            <label class="form-label">Password</label>
            <input v-model="password" type="password" class="form-control" minlength="8" required />
            <div class="form-text">At least 8 characters.</div>
          </div>
          <div v-if="error" class="alert alert-danger py-2">{{ error }}</div>
          <button type="submit" class="btn btn-primary w-100" :disabled="loading">
            {{ loading ? 'Creating…' : 'Create account' }}
          </button>
        </form>
        <p class="text-center small mt-3 mb-0">
          Already have an account? <RouterLink to="/login">Log in</RouterLink>
        </p>
      </div>
    </div>
  </div>
</template>
