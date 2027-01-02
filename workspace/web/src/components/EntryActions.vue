<script setup lang="ts">
import Icon from './Icon.vue'
import type { Entry } from '../services/api'

// The row under a question or an answer: copy, edit the question or regenerate
// the last answer, and switch between the stored versions of the same turn.
defineProps<{
  entry: Entry
  copied: boolean
  last: boolean
  streaming: boolean
  editing: boolean
  version?: { index: number, total: number, ids: string[] }
}>()
const emit = defineEmits<{ copy: [], regenerate: [], edit: [], select: [id: string] }>()
</script>

<template>
  <div class="actions">
    <button class="act" :aria-label="copied ? 'Copied' : 'Copy'" :title="copied ? 'Copied' : 'Copy'" @click="emit('copy')">
      <Icon :name="copied ? 'check' : 'copy'" />
    </button>
    <button v-if="entry.role === 'user'" class="act" aria-label="Edit" title="Edit" :disabled="streaming || editing" @click="emit('edit')">
      <Icon name="edit" />
    </button>
    <button v-else-if="last" class="act" aria-label="Regenerate" title="Regenerate" :disabled="streaming" @click="emit('regenerate')">
      <Icon name="refresh" />
    </button>
    <template v-if="version && version.total > 1">
      <span class="divider" aria-hidden="true"></span>
      <button class="act" aria-label="Previous version" title="Previous version" :disabled="streaming || version.index === 1" @click="emit('select', version.ids[version.index - 2])">
        <Icon name="previous" />
      </button>
      <span class="count" aria-live="polite">{{ version.index }}/{{ version.total }}</span>
      <button class="act" aria-label="Next version" title="Next version" :disabled="streaming || version.index === version.total" @click="emit('select', version.ids[version.index])">
        <Icon name="next" />
      </button>
    </template>
    <span v-if="entry.stopped" class="note">Stopped</span>
  </div>
</template>

<style scoped>
.actions { display: flex; align-items: center; gap: 2px; min-height: 32px; margin-top: -2px }
.act { width: 30px; height: 30px; padding: 0; border: 0; border-radius: 8px; background: transparent; color: #6b7a90; display: grid; place-items: center; transition: background .12s, color .12s }
.act:hover:not(:disabled),.act:focus-visible { background: #f1f4f9; color: #283b54 }
.act:disabled { opacity: .35; cursor: default }
.act .ui-icon { width: 16px; height: 16px }
.divider { width: 1px; height: 16px; margin: 0 6px; background: #dce3ed }
.count { min-width: 34px; text-align: center; font-size: 12px; color: #6b7a90; font-variant-numeric: tabular-nums }
.note { margin-left: 8px; font-size: 12px; color: #8794a8 }
</style>
