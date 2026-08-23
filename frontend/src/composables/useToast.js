import { reactive } from 'vue'

const toasts = reactive([])
let nextId = 1

function push(message, variant) {
  const id = nextId++
  toasts.push({ id, message, variant })
  setTimeout(() => remove(id), 4000)
}

function remove(id) {
  const index = toasts.findIndex((t) => t.id === id)
  if (index !== -1) toasts.splice(index, 1)
}

export function useToast() {
  return {
    toasts,
    success: (message) => push(message, 'success'),
    error: (message) => push(message, 'danger'),
    remove,
  }
}
