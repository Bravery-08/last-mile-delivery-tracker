<script setup>
import { ref, onMounted } from 'vue'
import { adminApi } from '@/api/admin'
import { useToast } from '@/composables/useToast'
import DataTable from '@/components/common/DataTable.vue'

const toast = useToast()

const agents = ref([])
const zones = ref([])
const loading = ref(true)

const columns = [
  { key: 'name', label: 'Name' },
  { key: 'email', label: 'Email' },
  { key: 'zone', label: 'Zone' },
  { key: 'available', label: 'Available' },
]

async function loadAgents() {
  loading.value = true
  const [agentList, zoneList] = await Promise.all([adminApi.listAgents(), adminApi.listZones()])
  agents.value = agentList
  zones.value = zoneList
  loading.value = false
}

onMounted(loadAgents)

async function setZone(agent, rawZoneId) {
  try {
    const updated = await adminApi.updateAgent(agent.id, {
      zone_id: rawZoneId ? Number(rawZoneId) : null,
    })
    Object.assign(agent, updated)
  } catch (err) {
    toast.error(err.response?.data?.error ?? "Could not update that agent's zone.")
  }
}

async function toggleAvailable(agent) {
  try {
    const updated = await adminApi.updateAgent(agent.id, { is_available: !agent.is_available })
    Object.assign(agent, updated)
  } catch (err) {
    toast.error(err.response?.data?.error ?? 'Could not update availability.')
  }
}

// -- create staff account -----------------------------------------------
const form = ref({ role: 'agent', name: '', email: '', phone: '', password: '' })
const creating = ref(false)
const formError = ref(null)

async function createStaff() {
  formError.value = null
  creating.value = true
  try {
    await adminApi.createStaffUser({
      role: form.value.role,
      name: form.value.name.trim(),
      email: form.value.email.trim(),
      phone: form.value.phone || null,
      password: form.value.password,
    })
    toast.success(
      form.value.role === 'agent'
        ? 'Agent created — set their zone below before assigning them any orders.'
        : 'Admin account created.',
    )
    const role = form.value.role
    form.value = { role, name: '', email: '', phone: '', password: '' }
    await loadAgents() // no-op reload if the new account was an admin, not an agent
  } catch (err) {
    formError.value = err.response?.data?.error ?? 'Could not create that account.'
  } finally {
    creating.value = false
  }
}
</script>

<template>
  <h1 class="h4 mb-3">Staff</h1>

  <div class="row g-4">
    <div class="col-md-5">
      <div class="card">
        <div class="card-header">Create staff account</div>
        <div class="card-body">
          <form @submit.prevent="createStaff">
            <div class="mb-3">
              <label class="form-label">Role</label>
              <select v-model="form.role" class="form-select">
                <option value="agent">Delivery agent</option>
                <option value="admin">Admin</option>
              </select>
            </div>
            <div class="mb-3">
              <label class="form-label">Name</label>
              <input v-model="form.name" type="text" class="form-control" required />
            </div>
            <div class="mb-3">
              <label class="form-label">Email</label>
              <input v-model="form.email" type="email" class="form-control" required />
            </div>
            <div class="mb-3">
              <label class="form-label">Phone</label>
              <input v-model="form.phone" type="tel" class="form-control" />
            </div>
            <div class="mb-3">
              <label class="form-label">Password</label>
              <input v-model="form.password" type="password" class="form-control" minlength="8" required />
              <div class="form-text">
                At least 8 characters. Share this with them directly — there's no self-signup for staff accounts.
              </div>
            </div>
            <div v-if="formError" class="alert alert-danger py-2">{{ formError }}</div>
            <button type="submit" class="btn btn-primary w-100" :disabled="creating">
              {{ creating ? 'Creating…' : 'Create account' }}
            </button>
          </form>
        </div>
      </div>
    </div>

    <div class="col-md-7">
      <div class="card">
        <div class="card-header">Agents</div>
        <div v-if="loading" class="card-body text-muted">Loading…</div>
        <DataTable v-else :items="agents" :columns="columns" empty-text="No agents yet — create one on the left.">
          <template #zone="{ item }">
            <select
              class="form-select form-select-sm"
              style="min-width: 9rem"
              :value="item.zone_id ?? ''"
              @change="setZone(item, $event.target.value)"
            >
              <option value="">No zone</option>
              <option v-for="z in zones" :key="z.id" :value="z.id">{{ z.name }}</option>
            </select>
          </template>
          <template #available="{ item }">
            <button
              type="button"
              class="btn btn-sm"
              :class="item.is_available ? 'btn-success' : 'btn-outline-secondary'"
              @click="toggleAvailable(item)"
            >
              {{ item.is_available ? 'Available' : 'Off duty' }}
            </button>
          </template>
        </DataTable>
        <div v-if="!loading" class="card-body text-muted small border-top">
          A freshly created agent has no zone yet and won't receive auto-assigned orders until you set one here.
        </div>
      </div>
    </div>
  </div>
</template>
