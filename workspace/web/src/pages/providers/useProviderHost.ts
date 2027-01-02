import { computed, ref, watch, type Ref } from 'vue'
import { validHost } from '../../services/validHost'
import type { Provider } from '../../services/api'
import { defaultHosts, updateProvider } from '../../services/modelConfig'

export function useProviderHost(provider: Ref<Provider>) {
  const host = ref('')
  const hostField = ref<HTMLInputElement>()
  const hostError = ref('')
  const defaultHost = computed(() => defaultHosts.get(provider.value.id))
  const editingHost = ref(false)
  const hostExpanded = ref(false)
  const savingHost = ref(false)

  watch([() => provider.value.id, () => provider.value.host], () => {
    host.value = provider.value.host
    hostError.value = ''
    editingHost.value = false
  }, { immediate: true })
  watch(() => provider.value.id, () => { hostExpanded.value = false })

  function editHost() {
    if (savingHost.value) return
    editingHost.value = true
    hostField.value?.focus()
  }

  function cancelHostEdit() {
    host.value = provider.value.host
    hostError.value = ''
    editingHost.value = false
    hostField.value?.blur()
  }

  function restoreHost() {
    if (!defaultHost.value || savingHost.value) return
    host.value = defaultHost.value
    editingHost.value = false
    hostField.value?.blur()
    void saveHost()
  }

  let pendingHost: Promise<boolean> | undefined
  function saveHost(): Promise<boolean> {
    if (pendingHost) return pendingHost
    editingHost.value = false
    const value = host.value.trim().replace(/\/+$/, '')
    if (!validHost(value)) {
      hostError.value = 'Enter a valid HTTP(S) URL without credentials, query or fragment.'
      return Promise.resolve(false)
    }
    hostError.value = ''
    host.value = value
    if (value === provider.value.host) return Promise.resolve(true)
    const id = provider.value.id
    savingHost.value = true
    pendingHost = updateProvider(id, entry => { entry.host = value }).then(ok => {
      if (!ok && provider.value.id === id) {
        host.value = provider.value.host
        hostError.value = 'Could not save the new host. The previous address was restored.'
      }
      return ok
    }).finally(() => {
      savingHost.value = false
      pendingHost = undefined
    })
    return pendingHost
  }

  return {
    host, hostField, hostError, defaultHost, editingHost, hostExpanded, savingHost,
    editHost, cancelHostEdit, restoreHost, saveHost,
  }
}
