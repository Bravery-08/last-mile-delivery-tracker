<script setup>
import { ref, reactive, onMounted } from 'vue'
import { agentApi } from '@/api/agent'
import { useToast } from '@/composables/useToast'
import { AGENT_NEXT_STATUS, STATUS_LABELS } from '@/constants/orderStatus'
import DataTable from '@/components/common/DataTable.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'

const toast = useToast()

const orders = ref([])
const loading = ref(true)
const showHistory = ref(false)

const columns = [
  { key: 'id', label: 'Order' },
  { key: 'route', label: 'Route' },
  { key: 'status', label: 'Status' },
]

async function loadOrders() {
  loading.value = true
  orders.value = await agentApi.myOrders(showHistory.value ? { status: 'all' } : {})
  loading.value = false
}

// Per-row UI state for the optional "failed" reason note and per-row
// in-flight indicator, keyed by order id.
const noteDraft = reactive({})
const updating = reactive({})

async function advance(order, status) {
  updating[order.id] = true
  try {
    const note = status === 'failed' ? noteDraft[order.id] : undefined
    await agentApi.updateStatus(order.id, { status, note })
    toast.success(`Order #${order.id} moved to ${STATUS_LABELS[status] ?? status}.`)
    await loadOrders()
  } catch (err) {
    toast.error(err.response?.data?.error ?? 'Could not update that order.')
  } finally {
    updating[order.id] = false
  }
}

// -- availability ---------------------------------------------------------
const isAvailable = ref(false)
const locating = ref(false)

async function toggleAvailability() {
  // v-model has already flipped isAvailable.value by the time @change fires
  // -- send that value as-is, don't negate it again.
  const result = await agentApi.updateAvailability({ is_available: isAvailable.value })
  isAvailable.value = result.is_available
}

function updateLocation() {
  if (!navigator.geolocation) {
    toast.error('Location is not available in this browser.')
    return
  }
  locating.value = true
  navigator.geolocation.getCurrentPosition(
    async (pos) => {
      await agentApi.updateAvailability({
        is_available: isAvailable.value,
        current_lat: pos.coords.latitude,
        current_lng: pos.coords.longitude,
      })
      locating.value = false
      toast.success('Location updated.')
    },
    () => {
      locating.value = false
      toast.error('Could not read your location.')
    },
  )
}

onMounted(async () => {
  // Empty-body PATCH reads the current profile without changing anything --
  // see api/agent.js. Used here purely to seed isAvailable on page load,
  // since there's no dedicated GET for the agent's own profile.
  const profile = await agentApi.updateAvailability({})
  isAvailable.value = profile.is_available
  await loadOrders()
})
</script>

<template>
  <div class="d-flex justify-content-between align-items-center mb-3 flex-wrap gap-2">
    <h1 class="h4 mb-0">Assigned Orders</h1>
    <div class="d-flex align-items-center gap-3">
      <div class="form-check form-switch mb-0">
        <input
          id="availability-toggle"
          v-model="isAvailable"
          class="form-check-input"
          type="checkbox"
          role="switch"
          @change="toggleAvailability"
        />
        <label class="form-check-label" for="availability-toggle">
          {{ isAvailable ? 'Available' : 'Unavailable' }}
        </label>
      </div>
      <button class="btn btn-outline-secondary btn-sm" :disabled="locating" @click="updateLocation">
        {{ locating ? 'Locating…' : 'Update my location' }}
      </button>
      <div class="form-check mb-0">
        <input id="show-history" v-model="showHistory" class="form-check-input" type="checkbox" @change="loadOrders" />
        <label class="form-check-label small" for="show-history">Show history</label>
      </div>
    </div>
  </div>

  <div v-if="loading" class="text-muted">Loading…</div>
  <DataTable v-else :items="orders" :columns="columns" empty-text="No orders assigned right now.">
    <template #id="{ item }">#{{ item.id }}</template>
    <template #route="{ item }">{{ item.pickup_area_code }} → {{ item.drop_area_code }}</template>
    <template #status="{ item }"><StatusBadge :status="item.status" /></template>
    <template #actions="{ item }">
      <div v-if="AGENT_NEXT_STATUS[item.status]?.length" class="d-flex gap-1 justify-content-end align-items-center">
        <input
          v-if="AGENT_NEXT_STATUS[item.status].includes('failed')"
          v-model="noteDraft[item.id]"
          type="text"
          class="form-control form-control-sm"
          placeholder="Reason (optional)"
          style="width: 10rem"
        />
        <button
          v-for="next in AGENT_NEXT_STATUS[item.status]"
          :key="next"
          class="btn btn-sm"
          :class="next === 'failed' ? 'btn-outline-danger' : 'btn-outline-primary'"
          :disabled="updating[item.id]"
          @click="advance(item, next)"
        >
          {{ STATUS_LABELS[next] }}
        </button>
      </div>
    </template>
  </DataTable>
</template>
