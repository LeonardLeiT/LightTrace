import { computed, ref } from 'vue'
import { api, type Config, type Kind, type Provider } from './api'
import { notify } from './notifications'

export const config = ref<Config>({version: 1, initialized: false, defaultModel: '', embeddingModel: '', providers: []})
const persistedIds = new Set<string>()

export const defaultHosts = new Map<string, string>()

export async function initialize() {
  const { builtins, ...saved } = await api.load()
  persistedIds.clear()
  defaultHosts.clear()
  for (const entry of saved.providers) persistedIds.add(entry.id)
  for (const definition of builtins) {
    defaultHosts.set(definition.id, definition.host)
    if (!persistedIds.has(definition.id)) {
      saved.providers.push({ ...definition, enabled: false, models: [] })
    }
  }
  config.value = saved
}

function options(settings: Config, kind: Kind) {
  return settings.providers.filter(p => p.enabled).flatMap(p =>
    p.models.filter(m => m.kind === kind).map(m => ({
      value: p.id + '/' + m.id, name: m.id + ' · ' + p.name, modelId: m.id, provider: p,
    })))
}
export const chatModels = computed(() => options(config.value, 'chat'))
export const embeddings = computed(() => options(config.value, 'embedding'))

// Publish each snapshot only after the backend confirms the write.
let pending = Promise.resolve()
export async function save(change: (draft: Config) => void, replacement?: string): Promise<boolean> {
  const operation = pending.then(async () => {
    const draft: Config = JSON.parse(JSON.stringify(config.value))
    change(draft)
    if (!options(draft, 'chat').some(m => m.value === draft.defaultModel)) draft.defaultModel = ''
    if (!options(draft, 'embedding').some(m => m.value === draft.embeddingModel)) draft.embeddingModel = ''
    const result = await api.save(draft, replacement)
    for (const entry of draft.providers) {
      persistedIds.add(entry.id)
      if (entry.id in result.hasKey) {
        entry.hasKey = result.hasKey[entry.id]
        entry.keyPreview = result.keyPreview[entry.id]
      }
    }
    config.value = draft
  })
  pending = operation.catch(() => {})
  try {
    await operation
    return true
  } catch (error) {
    notify(String(error))
    return false
  }
}

export function updateProvider(id: string, change: (entry: Provider) => void, replacement?: string) {
  return save(draft => change(draft.providers.find(p => p.id === id)!), replacement)
}

export async function removeProvider(id: string) {
  if (!id.startsWith('custom-')) return false
  const removed = await save(draft => {
    draft.providers = draft.providers.filter(item => item.id !== id)
    if (draft.defaultModel.startsWith(id + '/')) {
      draft.defaultModel = options(draft, 'chat')[0]?.value ?? ''
    }
  })
  if (removed) persistedIds.delete(id)
  return removed
}

export function applyKeyStatus(provider: Provider, result: {hasKey: boolean, keyPreview?: string}) {
  const current = config.value.providers.find(item => item.id === provider.id)
  if (!current || current.host !== provider.host || current.protocol !== provider.protocol) {
    throw new Error('The provider changed. Check the endpoint and try again.')
  }
  current.hasKey = result.hasKey
  current.keyPreview = result.keyPreview
}

// Built-in providers are saved on the first configuration write.
export function ensureProviderSaved(id: string) {
  if (persistedIds.has(id)) return Promise.resolve(true)
  return save(() => {})
}
