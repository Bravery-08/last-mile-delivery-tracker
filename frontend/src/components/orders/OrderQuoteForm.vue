<script setup>
import { reactive, ref, computed } from 'vue'
import { useRouter } from 'vue-router'
import { useLiveQuote } from '@/composables/useLiveQuote'
import { useToast } from '@/composables/useToast'
import { ordersApi } from '@/api/orders'
import { adminApi } from '@/api/admin'

const props = defineProps({
  // true renders the customer picker and posts to POST /api/admin/orders
  // instead of POST /api/orders. Everything else -- validation, pricing,
  // the confirm button -- is identical, since both endpoints share the
  // same validate_order_payload()/price_order() pair server-side.
  forCustomer: { type: Boolean, default: false },
})
const emit = defineEmits(['created'])

const router = useRouter()
const toast = useToast()

const form = reactive({
  order_type: 'B2C',
  payment_type: 'prepaid',
  pickup_address: '',
  pickup_area_code: '',
  drop_address: '',
  drop_area_code: '',
  length_cm: '',
  breadth_cm: '',
  height_cm: '',
  actual_weight_kg: '',
})

const { quote, quoteError, quoting } = useLiveQuote(form)

// -- customer picker (admin mode only) -----------------------------------
const customerSearch = ref('')
const customerResults = ref([])
const selectedCustomer = ref(null)
let searchTimer = null

function onCustomerSearchInput() {
  selectedCustomer.value = null
  clearTimeout(searchTimer)
  const term = customerSearch.value.trim()
  if (!term) {
    customerResults.value = []
    return
  }
  searchTimer = setTimeout(async () => {
    customerResults.value = await adminApi.listCustomers({ search: term })
  }, 300)
}

function pickCustomer(customer) {
  selectedCustomer.value = customer
  customerSearch.value = `${customer.name} <${customer.email}>`
  customerResults.value = []
}

// -- submit ---------------------------------------------------------------
const submitting = ref(false)
const submitError = ref(null)

const canSubmit = computed(() => {
  if (!quote.value || quoting.value) return false
  if (props.forCustomer && !selectedCustomer.value) return false
  return true
})

async function submit() {
  submitError.value = null
  submitting.value = true
  try {
    const payload = { ...form }
    let order
    if (props.forCustomer) {
      payload.customer_id = selectedCustomer.value.id
      order = await adminApi.createOrderForCustomer(payload)
    } else {
      order = await ordersApi.create(payload)
    }
    toast.success(`Order #${order.id} created.`)
    emit('created', order.id)
    router.push({ name: 'order-detail', params: { id: order.id } })
  } catch (err) {
    submitError.value = err.response?.data?.error ?? 'Could not create the order.'
  } finally {
    submitting.value = false
  }
}
</script>

<template>
  <form class="row g-3" @submit.prevent="submit">
    <div v-if="forCustomer" class="col-12 position-relative">
      <label class="form-label">Customer</label>
      <input
        v-model="customerSearch"
        type="text"
        class="form-control"
        placeholder="Search by name or email"
        @input="onCustomerSearchInput"
      />
      <ul
        v-if="customerResults.length"
        class="list-group position-absolute shadow-sm"
        style="z-index: 10; width: calc(100% - 2rem)"
      >
        <li
          v-for="c in customerResults"
          :key="c.id"
          class="list-group-item list-group-item-action"
          style="cursor: pointer"
          @click="pickCustomer(c)"
        >
          {{ c.name }} — {{ c.email }}
        </li>
      </ul>
      <div v-if="selectedCustomer" class="form-text text-success">Selected: {{ selectedCustomer.name }}</div>
    </div>

    <div class="col-md-6">
      <label class="form-label">Order type</label>
      <select v-model="form.order_type" class="form-select">
        <option value="B2C">B2C</option>
        <option value="B2B">B2B</option>
      </select>
    </div>
    <div class="col-md-6">
      <label class="form-label">Payment type</label>
      <select v-model="form.payment_type" class="form-select">
        <option value="prepaid">Prepaid</option>
        <option value="cod">Cash on delivery</option>
      </select>
    </div>

    <div class="col-md-6">
      <label class="form-label">Pickup address</label>
      <textarea v-model="form.pickup_address" class="form-control" rows="2" required></textarea>
    </div>
    <div class="col-md-6">
      <label class="form-label">Pickup area code</label>
      <input v-model="form.pickup_area_code" type="text" class="form-control" required />
    </div>

    <div class="col-md-6">
      <label class="form-label">Drop address</label>
      <textarea v-model="form.drop_address" class="form-control" rows="2" required></textarea>
    </div>
    <div class="col-md-6">
      <label class="form-label">Drop area code</label>
      <input v-model="form.drop_area_code" type="text" class="form-control" required />
    </div>

    <div class="col-6 col-md-3">
      <label class="form-label">Length (cm)</label>
      <input v-model.number="form.length_cm" type="number" min="0" step="0.1" class="form-control" required />
    </div>
    <div class="col-6 col-md-3">
      <label class="form-label">Breadth (cm)</label>
      <input v-model.number="form.breadth_cm" type="number" min="0" step="0.1" class="form-control" required />
    </div>
    <div class="col-6 col-md-3">
      <label class="form-label">Height (cm)</label>
      <input v-model.number="form.height_cm" type="number" min="0" step="0.1" class="form-control" required />
    </div>
    <div class="col-6 col-md-3">
      <label class="form-label">Actual weight (kg)</label>
      <input
        v-model.number="form.actual_weight_kg"
        type="number"
        min="0"
        step="0.1"
        class="form-control"
        required
      />
    </div>

    <div class="col-12">
      <div v-if="quoting" class="text-muted small">Pricing this route…</div>
      <div v-else-if="quoteError" class="alert alert-warning py-2 mb-0">{{ quoteError }}</div>
      <div v-else-if="quote" class="card bg-light">
        <div class="card-body">
          <div class="row">
            <div class="col-sm-6">
              <div class="small text-muted">Billed weight</div>
              <div>
                {{ quote.billed_weight_kg }} kg
                <span class="badge text-bg-secondary">
                  {{ quote.billed_weight_kg === quote.volumetric_weight_kg ? 'volumetric' : 'actual' }}
                </span>
              </div>
            </div>
            <div class="col-sm-6 text-sm-end">
              <div class="small text-muted">Total</div>
              <div class="fs-5 fw-semibold">₹{{ quote.total_charge.toFixed(2) }}</div>
            </div>
          </div>
          <div class="small text-muted mt-2">
            Base ₹{{ quote.base_charge.toFixed(2) }}
            <span v-if="quote.cod_surcharge > 0"> + COD ₹{{ quote.cod_surcharge.toFixed(2) }}</span>
          </div>
        </div>
      </div>
    </div>

    <div v-if="submitError" class="col-12">
      <div class="alert alert-danger py-2 mb-0">{{ submitError }}</div>
    </div>

    <div class="col-12">
      <button type="submit" class="btn btn-primary" :disabled="!canSubmit || submitting">
        {{ submitting ? 'Confirming…' : 'Confirm order' }}
      </button>
    </div>
  </form>
</template>
