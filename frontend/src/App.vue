<script setup>
import { RouterView } from 'vue-router'
import { useAuthStore } from '@/stores/auth'
import AppLayout from '@/components/layout/AppLayout.vue'
import ToastStack from '@/components/common/ToastStack.vue'

const auth = useAuthStore()
</script>

<template>
  <AppLayout v-if="auth.isAuthenticated">
    <RouterView />
  </AppLayout>
  <RouterView v-else />
  <ToastStack />
</template>
