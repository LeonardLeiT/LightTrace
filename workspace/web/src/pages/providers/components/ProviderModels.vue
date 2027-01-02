<script setup lang="ts">
import { computed } from 'vue'
import Icon from '../../../components/Icon.vue'
import { updateProvider } from '../../../services/modelConfig'
import type { Provider } from '../../../services/api'
import type { useModelChecks } from '../useModelChecks'
import ModelList from './ModelList.vue'

const props = defineProps<{ provider: Provider, checks: ReturnType<typeof useModelChecks>, blocked: boolean }>()
defineEmits<{ sync: [], add: [] }>()
const { modelIds, results, busy, checkModels } = props.checks
const checkLabel = computed(() => busy.value ? 'Verifying models…' : 'Verify all models')
</script>

<template>
  <div class="section-heading">
    <h3>Models</h3>
    <div class="actions">
      <button class="check-models" type="button" :title="checkLabel" :aria-label="checkLabel"
        :disabled="busy || blocked || !modelIds.length"
        @click="checkModels(modelIds)">
        <Icon name="pulse" />Verify
      </button>
      <button @click="$emit('sync')"><Icon name="sync" />Sync</button>
      <button aria-label="Add model" title="Add model" @click="$emit('add')"><Icon name="plus" /></button>
    </div>
  </div>
  <div v-if="provider.models.length" class="models">
    <ModelList :key="provider.id" :models="provider.models" :provider="provider">
      <template #actions="{model}">
        <button v-if="results.has(model.id)" class="check-result" :class="results.get(model.id)?.state"
          :title="results.get(model.id)?.message"
          :aria-label="model.id + ': ' + results.get(model.id)?.message"
          :disabled="busy || blocked"
          @click="checkModels([model.id])">
          <Icon v-if="results.get(model.id)?.state === 'verified'" name="check" />
          <Icon v-else-if="results.get(model.id)?.state === 'failed'" name="error" />
          <Icon v-else name="pulse" />
          {{ results.get(model.id)?.state }}
        </button>
        <button class="remove-model" :aria-label="'Remove ' + model.id" @click="updateProvider(provider.id, p => {p.models = p.models.filter(m => m.id !== model.id)})"><Icon name="close" /></button>
      </template>
    </ModelList>
  </div>
  <div v-else class="empty">
    <div class="empty-symbol"><Icon name="box" /></div>
    <p>Click Sync to view available models.</p>
  </div>
</template>

<style scoped>
.section-heading { display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 8px; margin: 28px 0 14px }
.section-heading h3 { font-size: 18px; font-weight: 600; margin: 0 }
.section-heading .actions { gap: 0 }
.section-heading button { height: 42px; font-size: 15px; border-radius: 0; white-space: nowrap }
.section-heading button:first-child { border-radius: 11px 0 0 11px }
.section-heading button + button { border-left: 0 }
.section-heading button:last-child { border-radius: 0 11px 11px 0; width: 42px; padding: 0; color: #52647b }
.check-models:not(:disabled):hover { color: var(--accent) }
.check-result {
  border: 0;
  background: #f2f6fb;
  color: #496687;
  padding: 4px 8px;
  font-size: 13px;
  text-transform: capitalize;
  gap: 4px;
  border-radius: 7px;
}
.check-result:disabled { opacity: 1 }
.check-result .ui-icon { width: 13px; height: 13px }
.check-result.verified { color: #087653; background: #e6f8ef }
.check-result.failed { color: #b33232; background: #fff0ed }
.check-result:not(:disabled):hover { text-decoration: underline }
.empty { text-align: center; padding: 36px 10px }
.empty p { margin: 10px 0 0; color: #68778b; line-height: 1.5 }
.models { border: 1px solid var(--line); border-radius: 12px; overflow: hidden }
button.remove-model { border: 0; width: 32px; height: 32px; padding: 0; color: #758399 }
button.remove-model:hover { color: #b33232; background: #fff0ed }
.empty-symbol .ui-icon { width: 34px; height: 34px; stroke-width: 1.3; color: #99a9bc }
@media (orientation: portrait) and (max-width: 800px) {
  .section-heading { margin-top: 12px }
  .empty-symbol { display: none }
}
@media(max-width: 960px) {
  .section-heading button { font-size: 14px; padding: 8px 10px }
}
@media(max-width: 560px) {
  .section-heading { margin: 22px 0 12px; gap: 12px }
  .section-heading .actions { display: grid; grid-template-columns: 1fr 1fr 44px; gap: 6px }
  .section-heading .actions button { border: 1px solid var(--line); border-radius: 9px; min-height: 44px; padding: 4px; gap: 5px; font-size: 13px }
  .section-heading button:last-child { width: 44px }
  .empty { padding: 18px 10px }
  .empty p { font-size: 14px }
}
</style>
