<script setup lang="ts">
import { ref, onMounted, onBeforeUnmount } from 'vue'
import Icon from './Icon.vue'
defineProps<{title: string}>()
const emit = defineEmits<{close: []}>()
const dialog = ref<HTMLDialogElement>()
onMounted(() => dialog.value?.showModal())
onBeforeUnmount(() => dialog.value?.close())
</script>
<template>
  <dialog ref="dialog" aria-labelledby="dialog-title" @cancel.prevent="emit('close')">
    <div class="dialog-head">
      <h2 id="dialog-title"><slot name="heading">{{ title }}</slot></h2>
      <button class="close" aria-label="Close" @click="emit('close')"><Icon name="close" /></button>
    </div>
    <div class="dialog-body"><slot /></div>
  </dialog>
</template>

<style scoped>
dialog { --inset: 24px; font-size: 15px; border: 1px solid var(--line); border-radius: 16px; padding: 0; width: 470px; max-width: calc(100vw - 32px); color: var(--ink); box-shadow: 0 20px 60px #13234524 }
dialog::backdrop { background: #0b143552; backdrop-filter: blur(2px) }
.dialog-head { display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 18px var(--inset) }
.dialog-head h2 { display: flex; align-items: center; gap: 8px; font-size: 17px; font-weight: 600; margin: 0; overflow-wrap: anywhere; min-width: 0 }
.dialog-head :deep(.icon) { width: 22px; height: 22px; border-radius: 6px }
.dialog-head :deep(.action-title) { color: var(--muted); font-size: 14px; font-weight: 400 }
.dialog-body { padding: 0 var(--inset) var(--inset) }
.close { border: 0; padding: 0; background: none; color: var(--muted); width: 30px; height: 30px; flex-shrink: 0; display: grid; place-items: center; border-radius: 7px }
.close:hover { background: #f3f5f8; color: #364152 }
.dialog-body :deep(p) { color: var(--muted); line-height: 1.6 }
.dialog-body :deep(.dialog-footer) { display: flex; justify-content: space-between; gap: 8px; align-items: center; flex-wrap: wrap; margin-top: 20px }
.dialog-body :deep(.dialog-footer button) { min-height: 40px }
.dialog-body :deep(form input), .dialog-body :deep(form select) { height: 44px }
.dialog-body :deep(form label:not(:first-child)) { margin-top: 20px }
@media(max-width:480px) {
  dialog { --inset: 16px }
  .dialog-head { padding-block: 10px }
  .close { width: 40px; height: 40px }
  .dialog-body :deep(.dialog-footer button) { padding: 7px 9px; min-height: 44px }
  .dialog-body :deep(form input), .dialog-body :deep(form select) { font-size: 16px }
}
</style>
