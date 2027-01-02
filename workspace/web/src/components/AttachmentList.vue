<script setup lang="ts">
import { onBeforeUnmount, shallowReactive, watch } from 'vue'
import { api, type Attachment, type Chat } from '../services/api'
import Icon from './Icon.vue'

const props = defineProps<{ files: (File | Attachment)[], chat?: Chat, projectId?: string, disabled?: boolean }>()
const emit = defineEmits<{ remove: [index: number] }>()
const previews = shallowReactive(new Map<File, string>())

watch(() => props.files.slice(), files => {
  for (const [file, url] of previews) {
    if (!files.includes(file)) {
      URL.revokeObjectURL(url)
      previews.delete(file)
    }
  }
  for (const file of files) {
    if (file instanceof File && file.type.startsWith('image/') && !previews.has(file)) {
      previews.set(file, URL.createObjectURL(file))
    }
  }
}, { immediate: true })

onBeforeUnmount(() => {
  for (const url of previews.values()) URL.revokeObjectURL(url)
})

function preview(file: File | Attachment) {
  if (file instanceof File) return previews.get(file)
  if (file.type !== 'image') return
  if (props.chat) return api.attachmentUrl(props.chat, file.id)
  if (props.projectId) return api.projectFileUrl(props.projectId, file.id)
}
</script>

<template>
  <ul v-if="files.length" class="attachment-list" aria-label="Attached files" aria-live="polite">
    <li v-for="(file, index) in files" :key="index">
      <img v-if="preview(file)" :src="preview(file)" alt="">
      <Icon v-else name="file" />
      <span :title="file.name">{{ file.name }}</span>
      <button type="button" aria-label="Remove file" :disabled="disabled" @click="emit('remove', index)">
        <Icon name="close" />
      </button>
    </li>
  </ul>
</template>

<style scoped>
.attachment-list { list-style: none; margin: 0; padding: 0; display: flex; flex-wrap: wrap; gap: 8px }
li { display: inline-flex; align-items: center; gap: 8px; max-width: 100%; padding: 6px 8px; border-radius: 12px; background: #f1f4f9; font-size: 14px }
img { width: 44px; height: 44px; object-fit: contain; border-radius: 6px; background: white; flex-shrink: 0 }
span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap }
button { width: 24px; height: 24px; padding: 0; border: 0; border-radius: 50%; background: transparent; color: #6b7a90; flex-shrink: 0 }
button:hover:not(:disabled) { background: #e4e9f2 }
button .ui-icon { width: 15px; height: 15px }
</style>
