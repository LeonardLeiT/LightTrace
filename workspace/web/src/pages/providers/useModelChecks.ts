import { computed, onBeforeUnmount, reactive, watch, type Ref } from 'vue'
import { api, type Model, type Provider } from '../../services/api'


type Result = {
  state: 'queued' | 'checking' | 'verified' | 'failed'
  message: string
}

const maxConcurrentChecks = 4

async function verifyModel(providerId: string, model: Model, signal: AbortSignal, replacement?: string): Promise<Result> {
  try {
    const response = await api.check(providerId, model, signal, replacement)
    if (!response.verified || response.model !== model.id) throw new Error('Model verification failed.')
    return {state: 'verified', message: 'Connection verified'}
  } catch (error) {
    return {state: 'failed', message: error instanceof Error ? error.message : 'Connection failed'}
  }
}

export async function checkBatch(
  providerId: string,
  models: Model[],
  signal: AbortSignal,
  report: (id: string, result: Result) => void,
  replacement?: string,
) {
  const pending = models.values()
  async function run() {
    for (const model of pending) {
      if (signal.aborted) return
      report(model.id, {state: 'checking', message: 'Checking connection…'})
      const result = await verifyModel(providerId, model, signal, replacement)
      if (!signal.aborted) report(model.id, result)
    }
  }
  await Promise.all(Array.from({length: Math.min(models.length, maxConcurrentChecks)}, run))
}

export function useModelChecks(provider: Ref<Provider>) {
  const results = reactive(new Map<string, Result>())
  const modelIds = computed(() => provider.value.models.filter(m => m.kind !== 'image').map(m => m.id))
  const busy = computed(() => [...results.values()].some(r => r.state === 'queued' || r.state === 'checking'))
  let controller: AbortController | undefined

  function reset() {
    controller?.abort()
    controller = undefined
    results.clear()
  }

  watch([() => provider.value.id, () => provider.value.host, () => provider.value.protocol], reset)
  watch(modelIds, ids => {
    for (const id of results.keys()) {
      if (!ids.includes(id)) results.delete(id)
    }
  })
  onBeforeUnmount(reset)

  function markVerified(ids: string[]) {
    for (const id of ids) results.set(id, {state: 'verified', message: 'Connection verified'})
  }

  async function checkModels(ids: string[]) {
    if (controller) return
    const models = provider.value.models.filter(model => ids.includes(model.id) && model.kind !== 'image')
    for (const model of models) {
      results.set(model.id, {state: 'queued', message: 'Waiting to check'})
    }
    const { signal } = controller = new AbortController()
    await checkBatch(provider.value.id, models, signal, (id, result) => {
      if (results.has(id)) results.set(id, result)
    })
    if (!signal.aborted) controller = undefined
  }

  return { modelIds, results, busy, checkModels, markVerified, reset }
}
