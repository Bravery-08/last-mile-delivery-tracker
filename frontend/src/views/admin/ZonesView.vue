<script setup>
import { ref, onMounted } from 'vue'
import { adminApi } from '@/api/admin'
import { useToast } from '@/composables/useToast'

const toast = useToast()

const zones = ref([])
const loading = ref(true)
const selectedZone = ref(null)
const areas = ref([])
const areasLoading = ref(false)

const newZoneName = ref('')
const creatingZone = ref(false)

const editingZoneId = ref(null)
const editingZoneName = ref('')

const newAreaCode = ref('')
const addingArea = ref(false)

async function loadZones() {
  loading.value = true
  zones.value = await adminApi.listZones()
  loading.value = false
}

onMounted(loadZones)

async function createZone() {
  if (!newZoneName.value.trim()) return
  creatingZone.value = true
  try {
    await adminApi.createZone({ name: newZoneName.value.trim() })
    newZoneName.value = ''
    await loadZones()
  } catch (err) {
    toast.error(err.response?.data?.error ?? 'Could not create that zone.')
  } finally {
    creatingZone.value = false
  }
}

function startRename(zone) {
  editingZoneId.value = zone.id
  editingZoneName.value = zone.name
}

async function saveRename(zone) {
  try {
    await adminApi.updateZone(zone.id, { name: editingZoneName.value.trim() })
    editingZoneId.value = null
    await loadZones()
  } catch (err) {
    toast.error(err.response?.data?.error ?? 'Could not rename that zone.')
  }
}

async function selectZone(zone) {
  selectedZone.value = zone
  areasLoading.value = true
  areas.value = await adminApi.listZoneAreas(zone.id)
  areasLoading.value = false
}

async function addArea() {
  if (!newAreaCode.value.trim() || !selectedZone.value) return
  addingArea.value = true
  try {
    await adminApi.addZoneArea(selectedZone.value.id, { area_code: newAreaCode.value.trim() })
    newAreaCode.value = ''
    areas.value = await adminApi.listZoneAreas(selectedZone.value.id)
  } catch (err) {
    toast.error(err.response?.data?.error ?? 'Could not map that area code.')
  } finally {
    addingArea.value = false
  }
}

async function removeArea(area) {
  await adminApi.removeZoneArea(selectedZone.value.id, area.id)
  areas.value = areas.value.filter((a) => a.id !== area.id)
}
</script>

<template>
  <h1 class="h4 mb-3">Zones</h1>
  <div class="row g-4">
    <div class="col-md-5">
      <div class="card">
        <div class="card-header">Zones</div>
        <ul class="list-group list-group-flush">
          <li
            v-for="zone in zones"
            :key="zone.id"
            class="list-group-item d-flex justify-content-between align-items-center gap-2"
            :class="{ 'list-group-item-primary': selectedZone?.id === zone.id }"
          >
            <template v-if="editingZoneId === zone.id">
              <input
                v-model="editingZoneName"
                class="form-control form-control-sm me-2"
                @keyup.enter="saveRename(zone)"
              />
              <div class="d-flex gap-1">
                <button class="btn btn-sm btn-primary" @click="saveRename(zone)">Save</button>
                <button class="btn btn-sm btn-outline-secondary" @click="editingZoneId = null">Cancel</button>
              </div>
            </template>
            <template v-else>
              <span class="flex-grow-1" style="cursor: pointer" @click="selectZone(zone)">{{ zone.name }}</span>
              <button class="btn btn-sm btn-outline-secondary" @click="startRename(zone)">Rename</button>
            </template>
          </li>
          <li v-if="!loading && zones.length === 0" class="list-group-item text-muted">No zones yet.</li>
        </ul>
        <div class="card-body">
          <div class="input-group">
            <input
              v-model="newZoneName"
              type="text"
              class="form-control"
              placeholder="New zone name"
              @keyup.enter="createZone"
            />
            <button class="btn btn-primary" :disabled="creatingZone" @click="createZone">Add</button>
          </div>
        </div>
      </div>
    </div>

    <div class="col-md-7">
      <div class="card">
        <div class="card-header">
          Area codes <span v-if="selectedZone">— {{ selectedZone.name }}</span>
        </div>
        <div v-if="!selectedZone" class="card-body text-muted">Select a zone to manage its area codes.</div>
        <template v-else>
          <ul class="list-group list-group-flush">
            <li
              v-for="area in areas"
              :key="area.id"
              class="list-group-item d-flex justify-content-between align-items-center"
            >
              {{ area.area_code }}
              <button class="btn btn-sm btn-outline-danger" @click="removeArea(area)">Remove</button>
            </li>
            <li v-if="!areasLoading && areas.length === 0" class="list-group-item text-muted">
              No area codes mapped yet.
            </li>
          </ul>
          <div class="card-body">
            <div class="input-group">
              <input
                v-model="newAreaCode"
                type="text"
                class="form-control"
                placeholder="e.g. 600001"
                @keyup.enter="addArea"
              />
              <button class="btn btn-primary" :disabled="addingArea" @click="addArea">Map</button>
            </div>
          </div>
        </template>
      </div>
    </div>
  </div>
</template>
