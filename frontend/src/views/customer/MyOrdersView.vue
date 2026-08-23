<script setup>
import { ref, onMounted } from 'vue'
import { useRouter } from 'vue-router'
import { ordersApi } from '@/api/orders'
import DataTable from '@/components/common/DataTable.vue'
import StatusBadge from '@/components/common/StatusBadge.vue'

const orders = ref([])
const loading = ref(true)
const router = useRouter()

const columns = [
  { key: 'id', label: 'Order' },
  { key: 'route', label: 'Route' },
  { key: 'status', label: 'Status' },
  { key: 'total_charge', label: 'Total' },
  { key: 'created_at', label: 'Placed' },
]

onMounted(async () => {
  orders.value = await ordersApi.list()
  loading.value = false
})

function openOrder(order) {
  router.push({ name: 'order-detail', params: { id: order.id } })
}
</script>

<template>
  <div class="d-flex justify-content-between align-items-center mb-3">
    <h1 class="h4 mb-0">My Orders</h1>
    <RouterLink to="/orders/new" class="btn btn-primary btn-sm">New Order</RouterLink>
  </div>

  <div v-if="loading" class="text-muted">Loading…</div>
  <DataTable v-else :items="orders" :columns="columns" empty-text="You haven't placed any orders yet.">
    <template #id="{ item }">
      <a href="#" @click.prevent="openOrder(item)">#{{ item.id }}</a>
    </template>
    <template #route="{ item }">{{ item.pickup_area_code }} → {{ item.drop_area_code }}</template>
    <template #status="{ item }"><StatusBadge :status="item.status" /></template>
    <template #total_charge="{ item }">₹{{ item.total_charge.toFixed(2) }}</template>
    <template #created_at="{ item }">{{ new Date(item.created_at).toLocaleDateString() }}</template>
  </DataTable>
</template>
