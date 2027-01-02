<script setup lang="ts">
import { computed, ref, onMounted } from 'vue'
import { api, type Model, type ModelCatalog, type Provider } from '../../../services/api'
import { catalogType } from '../catalog'
import Dialog from '../../../components/Dialog.vue'
import Icon from '../../../components/Icon.vue'
import BrandIcon from '../../../components/BrandIcon.vue'
import ModelList from '../components/ModelList.vue'

const emit = defineEmits<{close: [], editKey: [], manual: [], verify: [models: Model[], confirmed: string[]]}>()
const props = defineProps<{provider: Provider, catalog?: ModelCatalog, replacing: boolean}>()
const models = ref<Model[]>([])
const added = computed(() => new Map(props.provider.models.map(model => [model.id, model])))
const selected = ref<string[]>([])
const query = ref('')
const filter = ref('all')
const loading = ref(true)
const error = ref('')
const tabs = computed(() => [
  {key:'all', label:'All', count: models.value.length},
  ...Object.entries({chat:'Chat', image:'Image', embedding:'Embedding'}).map(([key,label]) =>
    ({key, label, count: models.value.filter(m => m.kind === key).length})),
].filter(tab => tab.count))
const visible = computed(() => models.value.filter(m =>
  m.id.toLowerCase().includes(query.value.trim().toLowerCase()) &&
  (filter.value === 'all' || m.kind === filter.value)))
function selectable(model: Model) {
  return props.replacing || !added.value.has(model.id)
}
const visibleChoices = computed(() => visible.value.filter(selectable).map(m => m.id))
const selectedIds = computed(() => new Set(selected.value))
const allVisibleSelected = computed(() => visibleChoices.value.every(id => selectedIds.value.has(id)))
const hiddenCount = computed(() => selected.value.length - visibleChoices.value.filter(id => selectedIds.value.has(id)).length)

function toggleVisible() {
  const ids = new Set(visibleChoices.value)
  selected.value = allVisibleSelected.value
    ? selected.value.filter(id => !ids.has(id))
    : [...new Set([...selected.value, ...ids])]
}

async function sync(catalog?: ModelCatalog) {
  loading.value = true
  error.value = ''
  try {
    const result = catalog ?? await api.sync(props.provider.id)
    const details = new Map(result.details.map(m => [m.id, m]))
    models.value = result.models.map(id => {
      const discovered = details.get(id) ?? {id}
      const saved = added.value.get(id)
      const kind = catalogType(discovered)
      if (saved?.kind === 'chat' && kind === 'image') return { ...discovered, kind }
      return { ...discovered, kind: saved?.kind ?? kind }
    })
    selected.value = props.replacing ? result.models.filter(id => added.value.has(id)) : []
  } catch (err) {
    error.value = String(err)
  } finally {
    loading.value = false
  }
}
onMounted(() => sync(props.catalog))

function add() {
  const additions = models.value.filter(model => selectedIds.value.has(model.id))
  emit('verify', additions, additions.filter(model => model.kind === 'image').map(model => model.id))
}
</script>
<template>
  <Dialog class="model-picker" title="Choose models" @close="emit('close')">
    <template #heading><BrandIcon :provider="provider" />{{ provider.name }} <span class="action-title">· Choose models</span></template>
    <div v-if="loading" class="discovery-status" role="status">Fetching available models…</div>
    <template v-else-if="error || !models.length">
      <p role="alert">{{ error || 'No models returned by this provider.' }}</p>
      <div class="dialog-footer"><button @click="sync()">Retry</button><button @click="emit('manual')">Add model manually</button></div>
    </template>
    <template v-else>
      <div class="picker-search">
        <div class="search-field">
          <Icon name="search" />
          <input v-model="query" placeholder="Search models…" aria-label="Search models">
        </div>
        <button :disabled="!visibleChoices.length" @click="toggleVisible">
          {{ allVisibleSelected && visibleChoices.length ? 'Deselect all' : 'Select all' }}
        </button>
      </div>
      <div class="picker-tabs">
        <button v-for="tab in tabs" :key="tab.key" :class="{active: filter === tab.key}" @click="filter = tab.key">{{ tab.label }} {{ tab.count }}</button>
      </div>
      <div v-if="hiddenCount" class="hidden-selection" role="status">
        {{ hiddenCount }} selected outside this view
        <button class="link" @click="query = ''; filter = 'all'">Show all</button>
      </div>
      <div class="picker-list">
        <ModelList :key="filter + ':' + !!query.trim()" :models="visible" :provider="provider">
          <template #select="{model}">
            <input v-if="!selectable(model)" type="checkbox" :checked="added.has(model.id)" disabled :aria-label="model.id">
            <input v-else v-model="selected" type="checkbox" :value="model.id" :aria-label="'Select ' + model.id">
          </template>
        </ModelList>
        <p v-if="!visible.length">No matching models.</p>
      </div>
      <div class="dialog-footer">
        <button class="link" @click="emit('editKey')">Edit key</button>
        <div class="actions">
          <button v-if="!replacing" @click="emit('close')">Skip</button>
          <button class="primary" :disabled="!selected.length" @click="add">
            {{ replacing ? 'Verify selected models' : 'Add selected models' }} ({{ selected.length }})
          </button>
        </div>
      </div>
    </template>
  </Dialog>
</template>

<style scoped>
.model-picker { width: 510px; height: min(720px,90dvh) }
.model-picker[open] { display: flex; flex-direction: column }
.model-picker :deep(.dialog-body) { flex: 1; min-height: 0; overflow: auto; display: flex; flex-direction: column }
.picker-search { display: flex; gap: 7px }
.picker-search .search-field { flex: 1 }
.picker-search input { min-width: 0; height: 42px }
.picker-search button { white-space: nowrap; color: #52647b }
.picker-tabs { display: flex; background: var(--surface); border-radius: var(--radius); padding: 4px; gap: 3px; margin: 12px 0 }
.picker-tabs button { flex: 1; border: 0; background: none; padding: 7px 3px; border-radius: 7px; color: var(--muted) }
.picker-tabs button.active { background: white; box-shadow: 0 1px 4px #182d4910; color: var(--ink); font-weight: 500 }
.picker-list { flex: 1; overflow: auto; min-height: 100px }
.hidden-selection { display: flex; justify-content: space-between; gap: 8px; font-size: 14px; color: var(--muted); margin-bottom: 12px }
.dialog-footer { border-top: 1px solid var(--line); padding-top: 16px }
.discovery-status { padding: 35px 0; color: var(--muted) }
input[type=checkbox] { padding: 0; appearance: none; width: 18px; height: 18px; flex-shrink: 0; border: 1px solid #b6c3d2; border-radius: 5px; background: #fff; position: relative; cursor: pointer; margin-left: 3px }
input[type=checkbox]:checked { background: var(--ink); border-color: var(--ink) }
input[type=checkbox]:checked:after { content: ''; position: absolute; left: 5px; top: 2px; width: 4px; height: 8px; border: solid white; border-width: 0 1.6px 1.6px 0; transform: rotate(45deg) }
input[type=checkbox]:disabled { opacity: .4; cursor: default }
input[type=checkbox]:focus-visible { outline: 2px solid #a5c5ef; outline-offset: 3px }
@media (max-width:480px) {
  .model-picker { width: 100%; max-width: 100%; height: 100dvh; max-height: 100dvh; margin: 0; border-radius: 0; border: 0; padding-top: env(safe-area-inset-top) }
  .model-picker :deep(.dialog-body) { padding-bottom: calc(12px + env(safe-area-inset-bottom)) }
  .picker-search input { height: 44px; font-size: 16px }
  .picker-tabs button { min-width: 0; overflow-wrap: anywhere }
  .picker-search button { padding: 7px }
  .actions { flex-wrap: wrap; gap: 6px }
  .picker-list :deep(.capability) { width: 18px; }
  .picker-tabs { display: grid; grid-template-columns: repeat(2, 1fr); margin: 10px 0 }
  .picker-tabs button { min-height: 40px; font-size: 14px }
  .picker-tabs:has(button:nth-child(3):last-child) { grid-template-columns: repeat(3, minmax(0, 1fr)) }
  .dialog-footer { padding-top: 10px; margin-top: 10px }
  .dialog-footer .actions { flex: 1; justify-content: flex-end }
  .dialog-footer button { font-size: 14px }

}
@media (max-width:360px) {
  .picker-tabs:has(button:nth-child(3):last-child) { grid-template-columns: repeat(2, 1fr) }
  .picker-tabs button:last-child:nth-child(odd) { grid-column: 1 / -1 }
  .dialog-footer .actions { flex-basis: 100% }
  .dialog-footer .primary { flex: 1 }
}
@media (orientation: portrait) and (max-width: 800px) {
  .dialog-footer .actions button:not(.primary) { display: none }
  .picker-tabs { margin-block: 8px }
}
</style>
