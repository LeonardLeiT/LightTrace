<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref } from 'vue'
import Icon from '../../components/Icon.vue'
import type { Chat } from '../../services/api'
import { exportConversation, type ExportFormat } from '../../services/export'
import { notify } from '../../services/notifications'

// The share button of an open conversation; it offers the export formats.
const props = defineProps<{ chat: Chat, disabled: boolean }>()
const open = ref(false)
function close() { open.value = false }
onMounted(() => document.addEventListener('click', close))
onBeforeUnmount(() => document.removeEventListener('click', close))

async function exportAs(format: ExportFormat) {
  try {
    await exportConversation(props.chat, format)
    notify(format === 'html' ? 'Exported as an HTML file.' : 'Exported as a Markdown file.')
  } catch {
    notify('The export failed.')
  }
}
</script>

<template>
  <div class="share-bar">
    <button class="share" aria-label="Share" aria-haspopup="menu" :aria-expanded="open" :disabled="disabled" title="Share"
      @click.stop="open = !open"><Icon name="share" /></button>
    <div v-if="open" class="share-menu" role="menu" @click.stop>
      <button role="menuitem" @click="exportAs('html'); open = false"><Icon name="docs" />HTML</button>
      <button role="menuitem" @click="exportAs('markdown'); open = false"><Icon name="file" />Markdown</button>
    </div>
  </div>
</template>

<style scoped>
/* The bar only holds the button; text scrolling beneath it stays visible and clickable. */
.share-bar { position: sticky; top: 0; z-index: 2; display: flex; justify-content: flex-end; height: 34px; margin-bottom: 6px; pointer-events: none }
.share { pointer-events: auto; width: 34px; height: 34px; padding: 0; border: 0; border-radius: 8px; background: #ffffffe6; color: #6b7a90; display: grid; place-items: center }
.share:hover:not(:disabled),.share:focus-visible { background: #f1f4f9; color: #283b54 }
.share:disabled { opacity: .4; cursor: default }
.share-menu { pointer-events: auto; position: absolute; top: 38px; right: 0; z-index: 3; min-width: 150px; padding: 4px; border: 1px solid var(--line); border-radius: 12px; background: white; box-shadow: 0 8px 24px #163d6814 }
.share-bar .share-menu button { display: flex; align-items: center; justify-content: flex-start; gap: 10px; width: 100%; min-height: 36px; padding: 8px 12px; border: 0; border-radius: 8px; background: transparent; color: var(--ink); text-align: left; font-size: 14px }
.share-menu button:hover { background: #f1f4f9 }
.share-menu .ui-icon { width: 16px; height: 16px; color: #6b7a90 }
</style>
