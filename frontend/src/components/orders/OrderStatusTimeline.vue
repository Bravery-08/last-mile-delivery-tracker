<script setup>
import { STATUS_LABELS } from '@/constants/orderStatus'

defineProps({
  history: { type: Array, required: true },
})
</script>

<template>
  <ul v-if="history.length" class="list-group">
    <li v-for="(entry, i) in history" :key="i" class="list-group-item">
      <div class="d-flex justify-content-between align-items-start flex-wrap gap-2">
        <div>
          <div class="fw-semibold">{{ LABELS[entry.status] ?? entry.status }}</div>
          <div v-if="entry.note" class="small fst-italic text-muted">{{ entry.note }}</div>
        </div>
        <div class="text-sm-end small text-muted">
          <div>{{ new Date(entry.created_at).toLocaleString() }}</div>
          <div>by {{ entry.changed_by_role }}</div>
        </div>
      </div>
    </li>
  </ul>
  <p v-else class="text-muted">No history yet.</p>
</template>
