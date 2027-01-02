<script setup lang="ts">
import { computed } from 'vue'
import { Eye, Globe, Layers, Lightbulb, Wrench } from '@lucide/vue'

const capabilityInfo = {
  vision: ['Vision', Eye],
  reasoning: ['Reasoning', Lightbulb],
  tools: ['Tool calling', Wrench],
  web: ['Web search', Globe],
  embedding: ['Embedding', Layers],
} as const
const props = defineProps<{flags?: Record<string, boolean | null>}>()
const badges = computed(() => Object.entries(capabilityInfo)
  .filter(([key]) => typeof props.flags?.[key] === 'boolean')
  .map(([key, [name, icon]]) => {
    const state = props.flags?.[key] ? 'supported' : 'unsupported'
    return {key, icon, state, title: name + ': ' + state}
  }))
</script>
<template>
  <span v-if="badges.length" class="capability-badges">
    <span v-for="badge in badges" :key="badge.key" class="capability" :class="[badge.key, badge.state]" tabindex="0" role="img" :title="badge.title" :aria-label="badge.title">
      <component :is="badge.icon" aria-hidden="true" />
    </span>
  </span>
</template>

<style scoped>
.capability-badges { display: inline-flex; gap: 3px; align-items: center; margin-left: auto; flex-shrink: 0 }
.capability { width: 23px; height: 16px; border-radius: 12px; display: inline-flex; align-items: center; justify-content: center; background: #f1f2f4; color: #b7bec7; transition: background .15s,transform .15s; cursor: help }
.capability svg { width: 12px; height: 12px; flex-shrink: 0; stroke-width: 1.9 }
.capability.unsupported { background: #fafafa; color: #b1b7bf }
.capability.supported.vision { background: #eaf8f2; color: #20a174 }
.capability.supported.reasoning { background: #f0edfc; color: #8170cb }
.capability.supported.tools { background: #fff3e9; color: #d78d49 }
.capability.supported.web { background: #edf4ff; color: #5188d3 }
.capability.supported.embedding { background: #f7effb; color: #a273be }
.capability:hover,.capability:focus-visible { transform: translateY(-1px); box-shadow: 0 2px 5px #26374c0a }
@media(prefers-reduced-motion:reduce){
  .capability{transition:none}
  .capability:hover,.capability:focus-visible{transform:none}
}
</style>
