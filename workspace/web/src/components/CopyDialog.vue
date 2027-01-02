<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import Dialog from './Dialog.vue'

// Shown when the browser keeps the page from writing to the clipboard, as
// embedded browsers do: the text is selected so that the keyboard copies it.
const props = defineProps<{ text: string }>()
const emit = defineEmits<{ close: [] }>()
const area = ref<HTMLTextAreaElement>()
onMounted(async () => {
  await nextTick()
  area.value?.focus()
  area.value?.select()
})
</script>

<template>
  <Dialog title="Copy manually" @close="emit('close')">
    <p>This browser does not let the page write to the clipboard. The text below is selected; press Ctrl+C (⌘C on a Mac) to copy it.</p>
    <textarea ref="area" :value="props.text" readonly rows="10" aria-label="Text to copy" spellcheck="false" />
    <div class="dialog-footer"><span></span><button type="button" @click="emit('close')">Close</button></div>
  </Dialog>
</template>

<style scoped>
textarea { display: block; width: 100%; margin-top: 12px; padding: 10px 12px; border: 1px solid var(--line); border-radius: 10px; font: inherit; font-size: 14px; line-height: 1.5; resize: vertical; color: var(--ink); background: #f8fafc; white-space: pre-wrap; overflow-wrap: anywhere }
textarea:focus-visible { outline: 2px solid #9ab9ed; outline-offset: 1px }
</style>
