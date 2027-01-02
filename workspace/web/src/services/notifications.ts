import { ref } from 'vue'

export const notice = ref('')
let timer: number
export function notify(message: string) {
  notice.value = message
  clearTimeout(timer)
  timer = window.setTimeout(() => notice.value = '', 5000)
}

// The text to show for a failed request, without the "Error:" prefix of a thrown Error.
export function describe(error: unknown) {
  return error instanceof Error ? error.message : String(error)
}
