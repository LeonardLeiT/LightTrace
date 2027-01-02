import { computed, onBeforeUnmount, shallowRef, watch, type Ref } from 'vue'
import { api, type Model, type ModelCatalog, type Provider } from '../../services/api'
import { applyKeyStatus, ensureProviderSaved, removeProvider, updateProvider } from '../../services/modelConfig'

type Entry = 'key' | 'picker' | 'provider' | 'model' | 'remove'
type DialogState =
  | { type: 'confirm-key' | 'key' | 'provider' | 'model' | 'remove' }
  | { type: 'picker', catalog?: ModelCatalog, replacement?: string }
  | { type: 'verify', models: Model[], confirmedIds: string[], replacement?: string }

export function useProviderDialogs(
  provider: Ref<Provider>,
  saveHost: () => Promise<boolean>,
  resetChecks: () => void,
) {
  const dialog = shallowRef<DialogState>()
  const removing = shallowRef(false)
  let disposed = false

  function cancelReplacement(token?: string) {
    if (token) void api.cancelReplacement(token).catch(() => {})
  }

  function close() {
    const current = dialog.value
    dialog.value = undefined
    if (current && 'replacement' in current) cancelReplacement(current.replacement)
  }

  watch([() => provider.value.id, () => provider.value.host, () => provider.value.protocol], close)
  onBeforeUnmount(() => {
    disposed = true
    close()
  })

  async function open(type: Entry) {
    const id = provider.value.id
    if (type !== 'provider' && type !== 'remove') {
      if (!await saveHost() || provider.value.id !== id) return
      if (!await ensureProviderSaved(id) || provider.value.id !== id) return
    }
    if (disposed) return
    close()
    dialog.value = { type: type === 'key' && provider.value.hasKey ? 'confirm-key' : type }
  }

  function confirmKey() {
    if (dialog.value?.type === 'confirm-key') dialog.value = { type: 'key' }
  }

  async function confirmRemoval() {
    if (removing.value || dialog.value?.type !== 'remove') return
    removing.value = true
    try {
      if (!await removeProvider(provider.value.id)) return
      close()
      return true
    } finally {
      removing.value = false
    }
  }

  async function submitKey(secret: string, includeModels: boolean) {
    const current = dialog.value
    const source = provider.value
    const result = await api.secret(source, secret, includeModels)
    if (!result.replacement) {
      applyKeyStatus(source, result)
      if (provider.value.id === source.id) resetChecks()
    }
    if (dialog.value !== current) {
      cancelReplacement(result.replacement)
      return
    }
    if (result.catalog) {
      dialog.value = { type: 'picker', catalog: result.catalog, replacement: result.replacement }
    } else {
      cancelReplacement(result.replacement)
      close()
    }
  }

  function verifyModels(models: Model[], confirmedIds: string[] = []) {
    const replacement = dialog.value?.type === 'picker' ? dialog.value.replacement : undefined
    dialog.value = { type: 'verify', models, confirmedIds, replacement }
  }

  async function commitModels(passed: Model[]) {
    const current = dialog.value
    if (current?.type !== 'verify') return false
    // A pending write owns the token until it succeeds or fails, even if the page unmounts.
    const token = current.replacement
    current.replacement = undefined
    const saved = await updateProvider(provider.value.id, entry => {
      if (token) {
        entry.models = passed
      } else {
        entry.models.push(...passed.filter(model => !entry.models.some(item => item.id === model.id)))
      }
      entry.enabled = true
    }, token)
    if (!saved) cancelReplacement(token)
    else if (token) resetChecks()
    return saved
  }

  return {
    dialog: computed(() => dialog.value), open, close, confirmKey, submitKey,
    verifyModels, commitModels, removing, confirmRemoval,
  }
}
