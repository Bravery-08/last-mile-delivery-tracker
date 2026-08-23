<script setup>
import { ref, onMounted } from 'vue'
import { adminApi } from '@/api/admin'
import { useToast } from '@/composables/useToast'

const toast = useToast()
const rows = ref([])
const loading = ref(true)
const saving = ref({})

async function load() {
  loading.value = true
  rows.value = await adminApi.listCodConfig()
  loading.value = false
}
onMounted(load)

async function save(row) {
  saving.value = { ...saving.value, [row.order_type]: true }
  try {
    const updated = await adminApi.updateCodConfig(row.order_type, {
      surcharge_type: row.surcharge_type,
      value: row.value,
    })
    Object.assign(row, updated)
    toast.success('COD surcharge updated.')
  } catch (err) {
    toast.error(err.response?.data?.error ?? 'Could not save that surcharge.')
  } finally {
    saving.value = { ...saving.value, [row.order_type]: false }
  }
}
</script>

<template>
  <h1 class="h4 mb-3">COD Surcharge</h1>
  <div v-if="loading" class="text-muted">Loading…</div>
  <div v-else class="row g-3">
    <div v-for="row in rows" :key="row.order_type" class="col-md-6">
      <div class="card">
        <div class="card-body">
          <h2 class="h6">{{ row.order_type }}</h2>
          <div class="mb-2">
            <label class="form-label small">Surcharge type</label>
            <select v-model="row.surcharge_type" class="form-select form-select-sm">
              <option value="flat">Flat (₹)</option>
              <option value="percentage">Percentage of base charge</option>
            </select>
          </div>
          <div class="mb-3">
            <label class="form-label small">Value</label>
            <input
              v-model.number="row.value"
              type="number"
              min="0"
              :max="row.surcharge_type === 'percentage' ? 100 : undefined"
              step="0.01"
              class="form-control form-control-sm"
            />
          </div>
          <button class="btn btn-sm btn-primary" :disabled="saving[row.order_type]" @click="save(row)">
            {{ saving[row.order_type] ? 'Saving…' : 'Save' }}
          </button>
        </div>
      </div>
    </div>
  </div>
</template>
