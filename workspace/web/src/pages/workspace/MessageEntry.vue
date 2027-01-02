<script setup lang="ts">
import { onBeforeUnmount, ref } from 'vue'
import Icon from '../../components/Icon.vue'
import CopyDialog from '../../components/CopyDialog.vue'
import EntryActions from '../../components/EntryActions.vue'
import QuestionEditor from '../../components/QuestionEditor.vue'
import { api, type Chat, type Entry, type ToolEntry } from '../../services/api'
import { copyText } from '../../services/clipboard'
import { renderMarkdown } from '../../services/markdown'
import { pageLabel, toolTitle } from '../../services/toolTitles'
import type { Version } from './branches'

// One stored entry of the branch on screen: a tool call, a question or an answer.
defineProps<{
  chat: Chat
  entry: Entry | ToolEntry
  last: boolean
  streaming: boolean
  editing: boolean
  editorOpen: boolean
  version?: Version
  thought?: { text: string, seconds: number }
  expanded: boolean
}>()
const emit = defineEmits<{
  edit: []
  cancelEdit: []
  submitEdit: [draft: { text: string, attachments: { id: string, name: string }[] }]
  regenerate: []
  select: [id: string]
  toggleThought: []
  preview: [id: string]
}>()

function toolFailure(entry: ToolEntry) {
  return entry.output.replace(/^Tool failed: \w+ failed: /, '')
}

// Copying is handled here, so every entry keeps its own "copied" mark.
const copied = ref(false)
let copiedTimer: ReturnType<typeof setTimeout> | undefined
onBeforeUnmount(() => clearTimeout(copiedTimer))
// Text the browser would not copy; it is shown selected for the keyboard to copy.
const copying = ref('')
async function copyEntry(text: string) {
  try {
    await copyText(text)
    copied.value = true
    clearTimeout(copiedTimer)
    copiedTimer = setTimeout(() => { copied.value = false }, 1500)
  } catch {
    copying.value = text
  }
}
</script>

<template>
  <div v-if="entry.type === 'tool_call'" class="entry tool">
    <div class="activity" :class="{failed: entry.status === 'error'}">
      <div class="activity-title">
        <Icon name="search" /><span>{{ toolTitle(entry) }}</span>
        <Icon class="state" :name="entry.status === 'ok' ? 'success' : 'error'" />
      </div>
      <p v-if="entry.status === 'error'" class="activity-error">{{ toolFailure(entry) }}</p>
      <div v-else-if="entry.sources.length" class="activity-sources">
        <a v-for="source in entry.sources" :key="source.url" :href="source.url" target="_blank" rel="noopener" :title="source.url">{{ source.title || source.url }}</a>
      </div>
    </div>
  </div>
  <div v-else class="entry" :class="[entry.role, { last }]">
    <div v-if="entry.role === 'assistant' && thought" class="thought" :class="{open: expanded}">
      <button class="thought-head" @click="emit('toggleThought')">
        <Icon name="pulse" /><span>Thought for {{ thought.seconds }}s</span><Icon class="chev" name="chevron" />
      </button>
      <div v-if="expanded" class="thought-body">{{ thought.text }}</div>
    </div>
    <QuestionEditor v-if="editing" :key="entry.id" :chat="chat" :entry="entry" @cancel="emit('cancelEdit')" @submit="emit('submitEdit', $event)" />
    <template v-else>
      <div v-if="entry.attachments.length" class="attachments">
        <button v-for="item in entry.attachments" :key="item.id" type="button"
          :class="item.type === 'image' ? 'thumbnail' : 'chip'" @click="emit('preview', item.id)">
          <img v-if="item.type === 'image'" :src="api.attachmentUrl(chat, item.id)" :alt="item.name">
          <template v-else><Icon name="file" />{{ item.name }}</template>
        </button>
      </div>
      <div v-if="entry.role === 'assistant' && entry.content" class="markdown" v-html="renderMarkdown(entry.content)" />
      <p v-else-if="entry.content">{{ entry.content }}</p>
      <ul v-if="entry.role === 'assistant' && entry.citations.length" class="citations">
        <li v-for="citation in entry.citations" :key="citation.kind + citation.id">
          <a v-if="citation.kind === 'web'" :href="citation.url" target="_blank" rel="noopener" :title="citation.name || citation.url">{{ citation.name || pageLabel(citation.url || '') }}</a>
          <button v-else-if="citation.kind === 'attachment'" @click="emit('preview', citation.id)">{{ citation.name }}</button>
          <span v-else>{{ citation.name }}</span>
        </li>
      </ul>
      <EntryActions v-if="entry.content || entry.attachments.length" :entry="entry" :copied="copied"
        :last="last" :streaming="streaming" :editing="editorOpen" :version="version"
        @copy="copyEntry(entry.content)" @edit="emit('edit')" @regenerate="emit('regenerate')" @select="emit('select', $event)" />
    </template>
    <CopyDialog v-if="copying" :text="copying" @close="copying = ''" />
  </div>
</template>

<style scoped>
/* Actions under a question or an answer appear on hover; the latest answer keeps them in view. */
.entry :deep(.actions) { opacity: 0; transition: opacity .12s }
.entry:hover :deep(.actions),.entry:focus-within :deep(.actions),.entry.assistant.last :deep(.actions) { opacity: 1 }
@media(hover:none){.entry :deep(.actions){opacity:1}}
</style>
