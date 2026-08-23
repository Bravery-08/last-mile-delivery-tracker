<script setup>
import { ref, onMounted } from 'vue'
import { adminApi } from '@/api/admin'
import { useToast } from '@/composables/useToast'

const toast = useToast()
const cards = ref([])
const loading = ref(true)
const saving = ref({})

async function load() {
  loading.value = true
  cards.value = await adminApi.listRateCards()
  loading.value = false
}
onMounted(load)

async function save(card) {
  saving.value = { ...saving.value, [card.id]: true }
  try {
    const updated = await adminApi.updateRateCard(card.id, {
      base_charge: card.base_charge,
      rate_per_kg: card.rate_per_kg,
    })
    Object.assign(card, updated)
    toast.success('Rate card updated.')
  } catch (err) {
    toast.error(err.response?.data?.error ?? 'Could not save that rate card.')
  } finally {
    saving.value = { ...saving.value, [card.id]: false }
  }
}
</script>

<template>
  <h1 class="h4 mb-3">Rate Cards</h1>
  <div v-if="loading" class="text-muted">Loading…</div>
  <div v-else class="table-responsive">
    <table class="table align-middle">
      <thead>
        <tr>
          <th>Order type</th>
          <th>Zone relation</th>
          <th>Base charge (₹)</th>
          <th>Rate per kg (₹)</th>
          <th></th>
        </tr>
      </thead>
      <tbody>
        <tr v-for="card in cards" :key="card.id">
          <td>{{ card.order_type }}</td>
          <td>{{ card.zone_relation }}</td>
          <td style="max-width: 10rem">
            <input
              v-model.number="card.base_charge"
              type="number"
              min="0"
              step="0.01"
              class="form-control form-control-sm"
            />
          </td>
          <td style="max-width: 10rem">
            <input
              v-model.number="card.rate_per_kg"
              type="number"
              min="0"
              step="0.01"
              class="form-control form-control-sm"
            />
          </td>
          <td>
            <button class="btn btn-sm btn-primary" :disabled="saving[card.id]" @click="save(card)">
              {{ saving[card.id] ? 'Saving…' : 'Save' }}
            </button>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
