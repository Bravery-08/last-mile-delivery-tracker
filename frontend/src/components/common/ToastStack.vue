<script setup>
import { useToast } from '@/composables/useToast'

const { toasts, remove } = useToast()
</script>

<template>
  <div class="toast-stack position-fixed top-0 end-0 p-3" style="z-index: 1080">
    <div
      v-for="toast in toasts"
      :key="toast.id"
      class="toast show border-0 mb-2"
      :class="`text-bg-${toast.variant}`"
      role="alert"
    >
      <div class="d-flex">
        <div class="toast-body">{{ toast.message }}</div>
        <button
          type="button"
          class="btn-close btn-close-white me-2 m-auto"
          @click="remove(toast.id)"
        ></button>
      </div>
    </div>
  </div>
</template>
