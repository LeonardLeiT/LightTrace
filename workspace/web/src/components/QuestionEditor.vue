<script setup lang="ts">
import { computed, ref } from 'vue'
import Icon from './Icon.vue'
import { api, type Attachment, type Chat, type Entry } from '../services/api'
import { describe, notify } from '../services/notifications'
import { attachmentTypes, pasteFiles, pickFiles } from '../services/attachments'
import ProjectFiles from './ProjectFiles.vue'
import AttachmentList from './AttachmentList.vue'

// Edits a question in place: its text and attachments can change, and sending
// starts a new branch from that question.
const props = defineProps<{ chat: Chat, entry: Entry }>()
const emit = defineEmits<{ cancel: [], submit: [{ text: string, attachments: { id: string, name: string }[] }] }>()

const text = ref(props.entry.content)
const files = ref<Attachment[]>([...props.entry.attachments])
const picker = ref<HTMLInputElement>()
const busy = ref(false)
const canSend = computed(() => (text.value.trim() !== '' || files.value.length > 0) && !busy.value)

async function uploadFiles(chosen: File[]) {
  if (!chosen.length || busy.value) return
  busy.value = true
  for (const file of chosen) {
    try {
      files.value.push(await api.upload(props.chat, file))
    } catch (error) {
      notify(describe(error))
    }
  }
  busy.value = false
}

function onKeydown(event: KeyboardEvent) {
  if (event.isComposing) return
  if (event.key === 'Enter' && !event.shiftKey) {
    event.preventDefault()
    submit()
  } else if (event.key === 'Escape') {
    event.stopPropagation()
    emit('cancel')
  }
}

function submit() {
  if (canSend.value) emit('submit', { text: text.value.trim(), attachments: files.value.map(({ id, name }) => ({ id, name })) })
}
</script>

<template>
  <form class="editor" @submit.prevent="submit" @keydown="onKeydown"
    @paste="uploadFiles(pasteFiles($event, files.length, busy))">
    <AttachmentList :files="files" :chat="chat" :disabled="busy" @remove="files.splice($event, 1)" />
    <textarea v-model="text" rows="3" aria-label="Edit message" />
    <div class="bar">
      <input ref="picker" type="file" multiple hidden :accept="attachmentTypes"
        @change="uploadFiles(pickFiles($event, files.length))">
      <button type="button" class="icon" aria-label="Attach files" title="Attach files" :disabled="busy" @click="picker?.click()"><Icon name="plus" /></button>
      <ProjectFiles v-if="chat.project" :project="chat.project" :pending="files" :disabled="busy" @select="files.push($event)" />
      <button type="button" class="text" @click="emit('cancel')">Cancel</button>
      <button type="submit" class="text primary" :disabled="!canSend">{{ busy ? 'Uploading…' : 'Send' }}</button>
    </div>
  </form>
</template>

<style scoped>
.editor { display: flex; flex-direction: column; gap: 8px; width: min(560px, 100%); padding: 12px 14px; border: 1px solid #9ab9ed; border-radius: 18px; background: white; box-shadow: 0 4px 16px #163d6808 }
textarea { display: block; width: 100%; border: 0; font: inherit; color: inherit; resize: none; outline: none; padding: 2px 4px; line-height: 1.5 }
.bar { display: flex; align-items: center; gap: 8px }
.icon { width: 32px; height: 32px; padding: 0; border-radius: 50%; display: grid; place-items: center; color: #6b7a90 }
.icon:hover:not(:disabled) { background: #f1f4f9; color: #283b54 }
.icon:disabled { opacity: .45 }
.icon .ui-icon { width: 18px; height: 18px }
.text { margin-left: auto; padding: 7px 16px; border-radius: 999px; font-size: 14px; color: #283b54 }
.text + .text { margin-left: 0 }
.primary { background: var(--ink); border-color: var(--ink); color: white }
.primary:hover:not(:disabled) { background: #1b3263 }
.primary:disabled { opacity: .5; cursor: not-allowed }
</style>
