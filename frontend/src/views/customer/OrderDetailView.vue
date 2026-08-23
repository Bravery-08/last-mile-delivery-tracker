<script setup>
import { ref, computed, onMounted } from 'vue'
import { useRoute } from 'vue-router'
import { ordersApi } from '@/api/orders'
import { useToast } from '@/composables/useToast'
import StatusBadge from '@/components/common/StatusBadge.vue'
import OrderStatusTimeline from '@/components/orders/OrderStatusTimeline.vue'
import Modal from '@/components/common/Modal.vue'

const route = useRoute()
const toast = useToast()

const order = ref(null)
const loading = ref(true)
const loadError = ref(null)

const showReschedule = ref(false)
const newDate = ref('')
const rescheduling = ref(false)
const rescheduleError = ref(null)

async function load() {
  loading.value = true
  loadError.value = null
  try {
    order.value = await ordersApi.detail(route.params.id)
  } catch (err) {
    loadError.value = err.response?.data?.error ?? 'Could not load this order.'
  } finally {
    loading.value = false
  }
}

onMounted(load)

async function submitReschedule() {
  rescheduleError.value = null
  rescheduling.value = true
  try {
    await ordersApi.reschedule(route.params.id, { requested_new_date: newDate.value })
    toast.success('Reschedule requested.')
    showReschedule.value = false
    newDate.value = ''
    await load()
  } catch (err) {
    rescheduleError.value = err.response?.data?.error ?? 'Could not reschedule this order.'
  } finally {
    rescheduling.value = false
  }
}

// Backend requires requested_new_date to be strictly after today (UTC) --
// see app/orders/routes.py:reschedule. Setting the HTML date input's min to
// tomorrow keeps the browser from ever submitting a value the API would 422.
const minDate = computed(() => {
  const tomorrow = new Date()
  tomorrow.setDate(tomorrow.getDate() + 1)
  return tomorrow.toISOString().slice(0, 10)
})
</script>

<template>
  <div v-if="loading" class="text-muted">Loading…</div>
  <div v-else-if="loadError" class="alert alert-danger">{{ loadError }}</div>
  <template v-else>
    <div class="d-flex justify-content-between align-items-start mb-3 flex-wrap gap-2">
      <div>
        <h1 class="h4 mb-1">Order #{{ order.id }}</h1>
        <StatusBadge :status="order.status" />
      </div>
      <button v-if="order.status === 'failed'" class="btn btn-warning btn-sm" @click="showReschedule = true">
        Reschedule
      </button>
    </div>

    <div class="row g-3 mb-4">
      <div class="col-md-6">
        <div class="card h-100">
          <div class="card-body">
            <h2 class="h6">Pickup</h2>
            <p class="mb-1">{{ order.pickup_address }}</p>
            <p class="text-muted small mb-0">Area code {{ order.pickup_area_code }}</p>
          </div>
        </div>
      </div>
      <div class="col-md-6">
        <div class="card h-100">
          <div class="card-body">
            <h2 class="h6">Drop</h2>
            <p class="mb-1">{{ order.drop_address }}</p>
            <p class="text-muted small mb-0">Area code {{ order.drop_area_code }}</p>
          </div>
        </div>
      </div>
      <div class="col-12">
        <div class="card">
          <div class="card-body">
            <div class="row text-center">
              <div class="col-6 col-md-3">
                <div class="small text-muted">Billed weight</div>
                <div>{{ order.billed_weight_kg }} kg</div>
              </div>
              <div class="col-6 col-md-3">
                <div class="small text-muted">Base charge</div>
                <div>₹{{ order.base_charge.toFixed(2) }}</div>
              </div>
              <div class="col-6 col-md-3">
                <div class="small text-muted">COD surcharge</div>
                <div>₹{{ order.cod_surcharge.toFixed(2) }}</div>
              </div>
              <div class="col-6 col-md-3">
                <div class="small text-muted">Total</div>
                <div class="fw-semibold">₹{{ order.total_charge.toFixed(2) }}</div>
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>

    <h2 class="h5 mb-3">Status timeline</h2>
    <OrderStatusTimeline :history="order.status_history" />

    <Modal v-model="showReschedule" title="Reschedule delivery">
      <div class="mb-3">
        <label class="form-label">New delivery date</label>
        <input v-model="newDate" type="date" class="form-control" :min="minDate" required />
      </div>
      <div v-if="rescheduleError" class="alert alert-danger py-2">{{ rescheduleError }}</div>
      <template #footer>
        <button class="btn btn-secondary" @click="showReschedule = false">Cancel</button>
        <button class="btn btn-primary" :disabled="!newDate || rescheduling" @click="submitReschedule">
          {{ rescheduling ? 'Saving…' : 'Confirm reschedule' }}
        </button>
      </template>
    </Modal>
  </template>
</template>
