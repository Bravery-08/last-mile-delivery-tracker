import { ref, watch } from 'vue'
import { ordersApi } from '@/api/orders'
import { isQuoteReady } from './quoteFields'

/**
 * @param {object} form a reactive() form object
 * @param {number} debounceMs
 */
export function useLiveQuote(form, debounceMs = 500) {
  const quote = ref(null)
  const quoteError = ref(null)
  const quoting = ref(false)
  let timer = null

  watch(
    form,
    (value) => {
      clearTimeout(timer)
      quote.value = null
      quoteError.value = null

      if (!isQuoteReady(value)) return

      timer = setTimeout(async () => {
        quoting.value = true
        try {
          quote.value = await ordersApi.quote({ ...value })
        } catch (err) {
          quoteError.value = err.response?.data?.error ?? "That route or package isn't serviceable."
        } finally {
          quoting.value = false
        }
      }, debounceMs)
    },
    { deep: true },
  )

  return { quote, quoteError, quoting }
}
