<script setup lang="ts">
import { computed } from 'vue'
import type { Model, Provider } from '../../../services/api'
import { modelFamily } from '../catalog'
import Icon from '../../../components/Icon.vue'
import BrandIcon from '../../../components/BrandIcon.vue'
import Capabilities from './Capabilities.vue'
const props = defineProps<{models: Model[], provider: Provider}>()
const groups = computed(() => {
  const families = new Map<string, Model[]>()
  for (const model of props.models) {
    const name = modelFamily(model.id)
    if (!families.has(name)) families.set(name, [])
    families.get(name)!.push(model)
  }
  return [...families].sort(([a], [b]) => a.localeCompare(b, 'en', {numeric: true}))
})
</script>
<template>
  <details v-for="[name, entries] in groups" :key="name" class="model-family" open>
    <summary><Icon name="chevron" /><strong>{{ name }}</strong><span class="family-count">{{ entries.length }}</span></summary>
    <component :is="$slots.select ? 'label' : 'div'" v-for="model in entries" :key="model.id" :class="$slots.select ? 'picker-row' : 'model-row'">
      <BrandIcon :provider="provider" :model-id="model.id" />
      <span class="model-name">{{ model.id }}</span>
      <span v-if="$slots.actions" class="model-type" :class="model.kind ?? 'chat'">{{ model.kind ?? 'chat' }}</span>
      <Capabilities :flags="model.capabilities" />
      <slot name="select" :model="model" />
      <slot name="actions" :model="model" />
    </component>
  </details>
</template>

<style scoped>
.picker-row { display: flex; align-items: center; gap: 8px; font-size: 12px; padding: 7px 5px; margin: 0; cursor: pointer; border-radius: 10px; transition: background .15s; min-height: 40px }
.model-name { flex: 1; overflow-wrap: anywhere; min-width: 0; font-size: 15px; line-height: 1.5; color: #344054; font-weight: 500 }
.picker-row+.picker-row { margin-top: 3px }
.picker-row:hover, .picker-row:focus-within { background: #f7f9fc; }
.model-family > summary { display: flex; align-items: center; gap: 9px; min-height: 44px; padding: 8px 12px; list-style: none; cursor: pointer; font-size: 15px; border-bottom: 1px solid #edf0f3; overflow-wrap: anywhere }
.model-family > summary strong { font-weight: 600; min-width: 0 }
.model-family > summary:hover { background: #f8fafc }
.model-family > summary::-webkit-details-marker { display: none; }
.model-family > summary .ui-icon { width: 16px; height: 16px; color: #6d7b8f; transform: rotate(-90deg); }
.model-family[open] > summary .ui-icon { transform: none; }
.family-count { font-size: 12px; font-variant-numeric: tabular-nums; color: #596473; background: #f2f4f6; padding: 2px 7px; border-radius: 10px; }
.model-family > .picker-row { padding-left: 22px; }
.model-row .model-name { font-size: inherit; }
.model-type { font-size: 13px; padding: 4px 8px; border-radius: 7px; text-transform: capitalize }
.chat { color: #285b9e; background: #edf4ff }
.embedding { color: #6051a0; background: #f1effc }
.image { color: #176586; background: #e7f6fc }
.model-row { display: flex; align-items: center; gap: 12px; padding: 8px 14px 8px 20px }
.model-row:hover { background: #f8fafc }
.picker-row .icon,.model-row .icon { width: 21px; height: 21px; border-radius: 50% }
@media (max-width: 600px) {
  .model-row { position: relative; min-height: 52px; flex-wrap: wrap; gap: 6px 9px; padding: 8px 50px 8px 12px }
  .model-row .model-name { font-size: 14px; flex-basis: 36% }
  .model-row .model-type { font-size: 12px }
  .model-row :deep(.remove-model) { position: absolute; right: 6px; top: 50%; transform: translateY(-50%); width: 40px; height: 40px }
  .model-row :deep(.check-result) { margin-left: 30px }
  .model-family > .picker-row { padding: 8px 4px; min-height: 48px }
  .picker-row .model-name { font-size: 14px }
  .picker-row { flex-wrap: wrap; gap: 8px }
  .picker-row .model-name { flex-basis: 48% }
}
@media(prefers-reduced-motion:reduce){.picker-row{transition:none}}
@media (orientation: portrait) and (max-width: 800px) {
  .model-row :deep(.capability-badges) { display: none }
}
</style>
