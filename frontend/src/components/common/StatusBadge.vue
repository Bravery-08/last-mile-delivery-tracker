<script setup>
import { STATUS_LABELS, STATUS_VARIANTS } from '@/constants/orderStatus'

defineProps({
  status: { type: String, required: true },
})
</script>

<template>
  <span class="badge" :class="`text-bg-${STATUS_VARIANTS[status] ?? 'secondary'}`">
    {{ STATUS_LABELS[status] ?? status }}
  </span>
</template>
