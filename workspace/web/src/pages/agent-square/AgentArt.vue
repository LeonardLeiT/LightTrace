<script setup lang="ts">
import { ref } from 'vue'
import Icon from '../../components/Icon.vue'
import type { Agent } from '../../services/api'

defineProps<{ agent: Agent }>()
const failedId = ref('')
</script>

<template>
  <div class="art" aria-hidden="true">
    <img v-if="failedId !== agent.id" :src="'/assets/agents/' + agent.id + '.webp'" alt="" @error="failedId = agent.id">
    <Icon v-else :name="agent.icon ?? 'box'" />
  </div>
</template>

<style scoped>
.art { position: relative; aspect-ratio: 2.25; background: #edf3fa; color: var(--accent); display: grid; place-items: center }
.art img { position: absolute; inset: 0; width: 100%; height: 100%; object-fit: cover }
.art .ui-icon { width: 36px; height: 36px }
</style>
