<script setup lang="ts">
import { computed, onBeforeUnmount, ref, watch } from 'vue'
import Icon from '../../components/Icon.vue'
import ShareMenu from './ShareMenu.vue'
import MessageEntry from './MessageEntry.vue'
import type { Chat, Entry, RunningTool, ToolEntry } from '../../services/api'
import { titleOf } from '../../services/toolTitles'
import { renderMarkdown } from '../../services/markdown'
import type { Version } from './branches'
import { useScrollFollow } from './useScrollFollow'
import type { PendingReply } from './streaming'
import { thoughts } from './store'

// The scrolling area of an open chat: its stored entries, the reply being
// generated, and the share button above them.
const props = defineProps<{
  chat: Chat
  entries: (Entry | ToolEntry)[]
  live?: PendingReply
  lastAnswer?: string
  versions: Map<string, Version>
  editing: string
  expandedThoughts: Set<string>
}>()
const emit = defineEmits<{
  edit: [id: string]
  cancelEdit: []
  submitEdit: [entry: Entry, draft: { text: string, attachments: { id: string, name: string }[] }]
  regenerate: []
  select: [id: string]
  toggleThought: [id: string]
  preview: [id: string]
}>()

const { follow, onScroll, scrollToBottom } = useScrollFollow(() => props.chat.id)

const streaming = computed(() => props.live !== undefined)
const streamText = computed(() => props.live?.text ?? '')
const streamThought = computed(() => props.live?.thought ?? '')
const streamRunning = computed<RunningTool[]>(() => props.live?.running ?? [])

// The reasoning block opens on its own while the model thinks and folds once
// the answer or a tool call takes over; a click always wins.
const thoughtExpanded = ref<boolean | null>(null)
const clock = ref(Date.now())
let timer: ReturnType<typeof setInterval> | undefined
watch(streaming, active => {
  clock.value = Date.now()
  if (timer) clearInterval(timer)
  timer = active ? setInterval(() => { clock.value = Date.now() }, 1000) : undefined
  if (active) thoughtExpanded.value = null
}, { immediate: true })
onBeforeUnmount(() => { if (timer) clearInterval(timer) })
const thoughtSeconds = computed(() => {
  const state = props.live
  if (!state?.thoughtStart) return 0
  return Math.max(1, Math.round(((state.thoughtEnd ?? clock.value) - state.thoughtStart) / 1000))
})
const thoughtOpen = computed(() => thoughtExpanded.value ?? (!streamText.value && !streamRunning.value.length))

function runningTitle(tool: RunningTool) {
  const title = titleOf(tool.name, tool.arguments)
  return title.replace(/^(Searched|Read|Weather|Exchange rates|Resolved|Looked up)/, (verb: string) => ({
    Searched: 'Searching', Read: 'Reading', Weather: 'Checking the weather', 'Exchange rates': 'Checking exchange rates',
    Resolved: 'Resolving', 'Looked up': 'Looking up',
  }[verb] ?? verb)) + '…'
}
function thoughtFor(entry: Entry) {
  return thoughts.get(entry.id)
}
// Only questions can be edited; the editor reports the draft for one of them.
function submitEdit(entry: Entry | ToolEntry, draft: { text: string, attachments: { id: string, name: string }[] }) {
  if (entry.type === 'message' && entry.role === 'user') emit('submitEdit', entry, draft)
}
</script>

<template>
  <div ref="messages" class="messages" aria-live="polite" @scroll="onScroll">
    <ShareMenu :chat="chat" :disabled="streaming" />
    <div ref="thread" class="thread">
      <MessageEntry v-for="entry in entries" :key="entry.id" :chat="chat" :entry="entry"
        :last="entry.id === lastAnswer" :streaming="streaming" :editing="editing === entry.id" :editor-open="editing !== ''"
        :version="versions.get(entry.id)" :thought="entry.type === 'message' && entry.role === 'assistant' ? thoughtFor(entry) : undefined"
        :expanded="expandedThoughts.has(entry.id)"
        @edit="$emit('edit', entry.id)" @cancel-edit="$emit('cancelEdit')" @submit-edit="submitEdit(entry, $event)"
        @preview="$emit('preview', $event)" @regenerate="$emit('regenerate')" @select="$emit('select', $event)" @toggle-thought="$emit('toggleThought', entry.id)" />
      <div v-if="live" class="entry assistant" aria-live="polite">
        <div v-if="streamThought" class="thought" :class="{open: thoughtOpen}">
          <button class="thought-head" @click="thoughtExpanded = !thoughtOpen">
            <Icon name="pulse" /><span>{{ streamText || streamRunning.length ? `Thought for ${thoughtSeconds}s` : `Thinking… ${thoughtSeconds}s` }}</span><Icon class="chev" name="chevron" />
          </button>
          <div v-if="thoughtOpen" class="thought-body">{{ streamThought }}</div>
        </div>
        <div v-for="tool in streamRunning" :key="tool.call_id" class="activity running">
          <div class="activity-title"><span class="spinner"></span><span>{{ runningTitle(tool) }}</span></div>
        </div>
        <div v-if="streamText" class="markdown" v-html="renderMarkdown(streamText)" />
        <span v-else-if="!streamThought && !streamRunning.length" class="cursor" aria-label="Waiting for the model" />
      </div>
    </div>
    <button v-if="!follow" class="jump" @click="scrollToBottom(true)"><Icon name="chevron" />Jump to latest</button>
  </div>
</template>

<style scoped>
.messages { flex: 1; overflow-y: auto; overflow-x: hidden; padding: 12px 0; scrollbar-width: none }
.messages::-webkit-scrollbar { display: none }
.thread { display: flex; flex-direction: column; gap: 18px }
.jump { position: sticky; bottom: 8px; align-self: center; z-index: 2; display: flex; align-items: center; gap: 6px; margin-top: -44px; padding: 8px 14px; border: 1px solid #dce3ed; border-radius: 999px; background: white; color: var(--accent); font-size: 13px; box-shadow: 0 4px 14px #163d6814 }
.jump .ui-icon { width: 14px; height: 14px; transform: rotate(180deg) }
</style>
