<script setup>
import { ref, reactive, onMounted, watch } from 'vue'
import { adminApi } from '@/api/admin'
import { useToast } from '@/composables/useToast'
import DataTable from '@/components/common/DataTable.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'
import Modal from '@/components/common/Modal.vue'

const toast = useToast()

const STATUS_OPTIONS = ['created', 'picked_up', 'in_transit', 'out_for_delivery', 'delivered', 'failed']

const orders = ref([])
const zones = ref([])
const agents = ref([])
const loading = ref(true)

const filters = reactive({ status: '', zone_id: '', agent_id: '' })

const columns = [
  { key: 'id', label: 'Order' },
  { key: 'route', label: 'Route' },
  { key: 'status', label: 'Status' },
  { key: 'agent', label: 'Agent' },
  { key: 'total_charge', label: 'Total' },
]

async function loadOrders() {
  loading.value = true
  const params = {}
  if (filters.status) params.status = filters.status
  if (filters.zone_id) params.zone_id = filters.zone_id
  if (filters.agent_id) params.agent_id = filters.agent_id
  orders.value = await adminApi.listOrders(params)
  loading.value = false
}

onMounted(async () => {
  zones.value = await adminApi.listZones()
  agents.value = await adminApi.listAgents()
  await loadOrders()
})

watch(filters, loadOrders)

function agentName(agentId) {
  if (!agentId) return '—'
  const agent = agents.value.find((a) => a.id === agentId)
  return agent ? agent.name : `#${agentId}`
}

function zoneName(zoneId) {
  const zone = zones.value.find((z) => z.id === zoneId)
  return zone ? zone.name : `#${zoneId}`
}

// -- assign modal -----------------------------------------------------
const showAssign = ref(false)
const assignTarget = ref(null)
const assignAgents = ref([])
const assignAgentId = ref('')
const assigning = ref(false)

async function openAssign(order) {
  assignTarget.value = order
  assignAgentId.value = ''
  showAssign.value = true
  assignAgents.value = await adminApi.listAgents({ zone_id: order.pickup_zone_id })
}

async function confirmAssign() {
  if (!assignAgentId.value) return
  assigning.value = true
  try {
    const result = await adminApi.assignOrder(assignTarget.value.id, { agent_id: assignAgentId.value })
    if (result.warnings?.length) {
      result.warnings.forEach((w) => toast.error(w))
    } else {
      toast.success('Agent assigned.')
    }
    showAssign.value = false
    await loadOrders()
  } catch (err) {
    toast.error(err.response?.data?.error ?? 'Could not assign that agent.')
  } finally {
    assigning.value = false
  }
}

async function autoAssign() {
  assigning.value = true
  try {
    const result = await adminApi.autoAssignOrder(assignTarget.value.id)
    if (result.assigned) {
      toast.success(`Assigned to agent #${result.agent_id}.`)
    } else {
      toast.error(result.message)
    }
    showAssign.value = false
    await loadOrders()
  } finally {
    assigning.value = false
  }
}

// -- override modal -----------------------------------------------------
const showOverride = ref(false)
const overrideTarget = ref(null)
const overrideStatus = ref('')
const overrideNote = ref('')
const overriding = ref(false)

function openOverride(order) {
  overrideTarget.value = order
  overrideStatus.value = order.status
  overrideNote.value = ''
  showOverride.value = true
}

async function confirmOverride() {
  if (!overrideNote.value.trim()) return
  // eslint-disable-next-line no-alert -- deliberate friction before a lifecycle-bypassing write
  if (!confirm('This bypasses the normal delivery lifecycle. Continue?')) return
  overriding.value = true
  try {
    await adminApi.overrideStatus(overrideTarget.value.id, {
      status: overrideStatus.value,
      note: overrideNote.value.trim(),
    })
    toast.success('Status overridden.')
    showOverride.value = false
    await loadOrders()
  } catch (err) {
    toast.error(err.response?.data?.error ?? 'Could not override that status.')
  } finally {
    overriding.value = false
  }
}
</script>

<template>
  <div class="d-flex justify-content-between align-items-center mb-3 flex-wrap gap-2">
    <h1 class="h4 mb-0">All Orders</h1>
    <RouterLink to="/admin/orders/new" class="btn btn-primary btn-sm">Create Order for Customer</RouterLink>
  </div>

  <div class="row g-2 mb-3">
    <div class="col-auto">
      <select v-model="filters.status" class="form-select form-select-sm">
        <option value="">All statuses</option>
        <option v-for="s in STATUS_OPTIONS" :key="s" :value="s">{{ s }}</option>
      </select>
    </div>
    <div class="col-auto">
      <select v-model="filters.zone_id" class="form-select form-select-sm">
        <option value="">All zones</option>
        <option v-for="z in zones" :key="z.id" :value="z.id">{{ z.name }}</option>
      </select>
    </div>
    <div class="col-auto">
      <select v-model="filters.agent_id" class="form-select form-select-sm">
        <option value="">All agents</option>
        <option v-for="a in agents" :key="a.id" :value="a.id">{{ a.name }}</option>
      </select>
    </div>
  </div>

  <div v-if="loading" class="text-muted">Loading…</div>
  <DataTable v-else :items="orders" :columns="columns" empty-text="No orders match these filters.">
    <template #id="{ item }">
      <RouterLink :to="{ name: 'order-detail', params: { id: item.id } }">#{{ item.id }}</RouterLink>
    </template>
    <template #route="{ item }">{{ item.pickup_area_code }} → {{ item.drop_area_code }}</template>
    <template #status="{ item }"><StatusBadge :status="item.status" /></template>
    <template #agent="{ item }">{{ agentName(item.assigned_agent_id) }}</template>
    <template #total_charge="{ item }">₹{{ item.total_charge.toFixed(2) }}</template>
    <template #actions="{ item }">
      <div class="d-flex gap-1 justify-content-end">
        <button
          class="btn btn-sm btn-outline-primary"
          :disabled="item.status === 'delivered'"
          @click="openAssign(item)"
        >
          Assign
        </button>
        <button class="btn btn-sm btn-outline-secondary" @click="openOverride(item)">Override</button>
      </div>
    </template>
  </DataTable>

  <Modal v-model="showAssign" title="Assign agent">
    <div v-if="assignTarget">
      <p class="small text-muted">
        Order #{{ assignTarget.id }} — pickup zone {{ zoneName(assignTarget.pickup_zone_id) }}
      </p>
      <select v-model="assignAgentId" class="form-select mb-2">
        <option value="" disabled>Select an agent</option>
        <option v-for="a in assignAgents" :key="a.id" :value="a.id">
          {{ a.name }} — {{ a.is_available ? 'available' : 'unavailable' }}
        </option>
      </select>
      <p v-if="assignAgents.length === 0" class="text-muted small">No agents found in this zone.</p>
    </div>
    <template #footer>
      <button class="btn btn-outline-primary" :disabled="assigning" @click="autoAssign">Auto-assign instead</button>
      <button class="btn btn-primary" :disabled="!assignAgentId || assigning" @click="confirmAssign">Assign</button>
    </template>
  </Modal>

  <Modal v-model="showOverride" title="Override status">
    <div v-if="overrideTarget">
      <p class="small text-muted">
        Order #{{ overrideTarget.id }} is currently <StatusBadge :status="overrideTarget.status" />
      </p>
      <div class="mb-2">
        <label class="form-label">New status</label>
        <select v-model="overrideStatus" class="form-select">
          <option v-for="s in STATUS_OPTIONS" :key="s" :value="s">{{ s }}</option>
        </select>
      </div>
      <div class="mb-2">
        <label class="form-label">Note (required)</label>
        <textarea v-model="overrideNote" class="form-control" rows="2" placeholder="Why are you overriding this?"></textarea>
      </div>
    </div>
    <template #footer>
      <button class="btn btn-secondary" @click="showOverride = false">Cancel</button>
      <button class="btn btn-danger" :disabled="!overrideNote.trim() || overriding" @click="confirmOverride">
        {{ overriding ? 'Saving…' : 'Force status' }}
      </button>
    </template>
  </Modal>
</template>
