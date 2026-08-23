<script setup>
defineProps({
  items: { type: Array, required: true },
  columns: { type: Array, required: true }, // [{ key, label }]
  emptyText: { type: String, default: 'Nothing to show yet.' },
})
</script>

<template>
  <div class="table-responsive">
    <table class="table table-hover align-middle">
      <thead>
        <tr>
          <th v-for="col in columns" :key="col.key">{{ col.label }}</th>
          <th v-if="$slots.actions"></th>
        </tr>
      </thead>
      <tbody>
        <tr v-if="items.length === 0">
          <td :colspan="columns.length + ($slots.actions ? 1 : 0)" class="text-center text-muted py-4">
            {{ emptyText }}
          </td>
        </tr>
        <tr v-for="item in items" :key="item.id">
          <td v-for="col in columns" :key="col.key">
            <slot :name="col.key" :item="item">{{ item[col.key] }}</slot>
          </td>
          <td v-if="$slots.actions" class="text-end">
            <slot name="actions" :item="item" />
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
