<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import Dialog from '../../../components/Dialog.vue'
import Icon from '../../../components/Icon.vue'
import { api, type Model, type Provider } from '../../../services/api'
import BrandIcon from '../../../components/BrandIcon.vue'
import { checkBatch } from '../useModelChecks'

const props = defineProps<{
  provider: Provider
  models: Model[]
  replacement?: string
  confirmedIds: string[]
  commit: (models: Model[]) => Promise<boolean>
}>()
const replacing = !!props.replacement
const emit = defineEmits<{close: [], verified: [ids: string[]]}>()
const controller = new AbortController()
const confirmed = ref(new Set(props.confirmedIds))
const passed = computed(() => props.models.filter(model => confirmed.value.has(model.id)))
const failed = ref(0)
const phase = ref<'checking' | 'saving' | 'done' | 'error'>('checking')

onBeforeUnmount(() => controller.abort())
onMounted(async () => {
  const pending = props.models.filter(model => !confirmed.value.has(model.id))
  // Manually entered image IDs need a catalog lookup. Never generate an image to verify a model.
  const image = pending.find(model => model.kind === 'image')
  if (image) {
    try {
      const catalog = await api.sync(props.provider.id)
      if (catalog.models.includes(image.id)) confirmed.value.add(image.id)
      else failed.value++
    } catch {
      failed.value++
    }
  }
  await checkBatch(props.provider.id, pending.filter(model => model.kind !== 'image'), controller.signal, (id, result) => {
    if (result.state === 'verified') confirmed.value.add(id)
    if (result.state === 'failed') failed.value++
  }, props.replacement)
  if (controller.signal.aborted) return
  if (!passed.value.length) {
    phase.value = 'done'
    return
  }
  phase.value = 'saving'
  const saved = await props.commit(passed.value)
  phase.value = saved ? 'done' : 'error'
  if (saved) emit('verified', passed.value.filter(model => model.kind !== 'image').map(model => model.id))
})

function close() {
  if (phase.value !== 'saving') emit('close')
}
</script>

<template>
  <Dialog class="verification" title="Verify and enable" @close="close">
    <template #heading>
      <BrandIcon :provider="provider" />{{ provider.name }} <span class="action-title">· Verify and enable</span>
    </template>
    <div class="steps" role="status">
      <div v-if="phase === 'checking'">
        <span class="spinner" />Checking models… {{ passed.length + failed }}/{{ models.length }}
      </div>
      <div v-else-if="phase === 'saving'"><span class="spinner" />Saving models…</div>
      <div v-else-if="phase === 'error'" class="failure"><Icon name="error" />Could not save verified models.</div>
      <div v-else-if="passed.length">
        <Icon name="success" />{{ replacing ? 'Update selected models' : failed ? 'Added ' + passed.length + ' models' : 'Add selected models' }}
      </div>
      <div v-for="model in passed" :key="model.id">
        <Icon name="success" />
        <BrandIcon :provider="provider" :model-id="model.id" />
        <span><span v-if="model.kind === 'image'">Listed in catalog · </span><span v-else class="verify-label">Verify · </span>{{ model.id }}</span>
      </div>
      <div v-if="failed && phase !== 'checking'" class="failure">
        <Icon name="error" />{{ failed }} of {{ models.length }} failed verification and were skipped.
      </div>
      <div v-if="replacing && phase === 'done' && !passed.length">The previous key and models are still active.</div>
      <div v-if="phase === 'done' && passed.length"><Icon name="success" />Enable provider</div>
    </div>
    <div class="dialog-footer">
      <button v-if="phase === 'checking'" @click="close">Cancel</button>
      <button v-else class="primary" :disabled="phase === 'saving'" @click="close">Done</button>
    </div>
  </Dialog>
</template>

<style scoped>
.verification { width: 450px }
.steps { max-height: 50vh; overflow: auto; display: grid; gap: 18px; padding: 2px 4px }
.steps > div { display: flex; align-items: center; gap: 12px; overflow-wrap: anywhere }
.steps .ui-icon, .spinner { width: 17px; height: 17px; flex-shrink: 0 }
.steps .ui-icon { color: #0baa55 }
.steps .icon { width: 20px; height: 20px; border-radius: 50% }
.failure, .failure .ui-icon { color: #b33232 }
.spinner { border-radius: 50%; border: 2px solid #dbe3ec; border-top-color: #3166cc; animation: spin .8s linear infinite }
@keyframes spin { to { transform: rotate(360deg) } }
.dialog-footer button { margin-left: auto }
@media (orientation: portrait) and (max-width: 800px) {
  .verify-label { display: none }
  .steps { gap: 12px }
}
</style>
