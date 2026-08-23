import { defineStore } from 'pinia'
import client from '@/api/client'

function loadStoredUser() {
  try {
    return JSON.parse(localStorage.getItem('user') || 'null')
  } catch {
    return null
  }
}

export const useAuthStore = defineStore('auth', {
  state: () => ({
    token: localStorage.getItem('token') || null,
    // Stored alongside the token (not decoded from the JWT) because
    // POST /api/auth/login already returns the full user object
    // (User.to_public_dict()) right next to access_token -- no reason to
    // duplicate that by parsing the token's claims separately.
    user: loadStoredUser(),
  }),
  getters: {
    role: (state) => state.user?.role ?? null,
    isAuthenticated: (state) => !!state.token,
  },
  actions: {
    async login(email, password) {
      const { data } = await client.post('/auth/login', { email, password })
      this.token = data.access_token
      this.user = data.user
      localStorage.setItem('token', this.token)
      localStorage.setItem('user', JSON.stringify(this.user))
    },
    async register(payload) {
      await client.post('/auth/register', payload)
    },
    logout() {
      this.token = null
      this.user = null
      localStorage.removeItem('token')
      localStorage.removeItem('user')
    },
  },
})
