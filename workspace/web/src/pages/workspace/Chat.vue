<script setup lang="ts">
import { computed, ref, toRefs, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import type { Attachment } from '../../services/api'
import AttachmentPreview from './AttachmentPreview.vue'
import Composer from './Composer.vue'
import MessageList from './MessageList.vue'
import { useWorkspace } from './useWorkspace'
import { chatModels, config } from '../../services/modelConfig'
import { changeModel, findProject, projects, savedModel } from './store'
import { addMessage, editMessage, pendingReplies, regenerate, selectEntry, stopReply } from './streaming'
import { activeEntries, versionsOf } from './branches'
import { projectDraft } from './drafts'

const { agents, error, conversation, project, openProject } = useWorkspace()
const route = useRoute()
const router = useRouter()
const task = computed(() => !!route.meta.task)

function switchProject(id: string) {
  const item = findProject(id)
  if (item) openProject(item, 'new-task')
}

function switchMode(name: 'new-chat' | 'new-task') {
  router.replace({ name, query: { project: project.value?.id } })
}

const workspaces = computed(() => projects.value.map(item => ({ value: item.id, name: item.name })))
const agent = computed(() => agents.value.find(item => item.id === (project.value?.agent ?? conversation.value?.agent)))
const { text: draft, model } = conversation.value
  ? { text: ref(''), model: ref(savedModel(conversation.value.id) ?? config.value.defaultModel) }
  : toRefs(projectDraft(project.value?.id, config.value.defaultModel))
if (!chatModels.value.some(item => item.value === model.value)) model.value = config.value.defaultModel

// The reply being generated for this chat, if any; other chats stream on their own.
const live = computed(() => conversation.value ? pendingReplies.value.get(conversation.value.id) : undefined)
const streaming = computed(() => live.value !== undefined)

// The page shows the branch that ends at the chat's head; other versions stay stored.
const entries = computed(() => conversation.value ? activeEntries(conversation.value) : [])
const previewId = ref('')
const attachments = computed(() => entries.value.flatMap(entry => entry.type === 'message' ? entry.attachments : []))
const preview = computed(() => attachments.value.find(file => file.id === previewId.value))
const images = computed(() => [...new Set(attachments.value.filter(file => file.type === 'image').map(file => file.id))])
const versions = computed(() => conversation.value ? versionsOf(conversation.value) : new Map())

// Only the current answer of the last turn can be generated again.
const lastAnswer = computed(() => {
  const path = entries.value
  const last = path[path.length - 1]
  if (!last || (last.type === 'message' && last.role === 'user')) return undefined
  for (let index = path.length - 1; index >= 0; index--) {
    const entry = path[index]
    if (entry.type === 'message' && entry.role === 'assistant') return entry.id
  }
  return undefined
})

function chooseModel(value: string) {
  model.value = value
  if (conversation.value) changeModel(conversation.value.id, value)
}

// Reasoning blocks of finished answers start folded; the reader opens the ones they want.
const expandedThoughts = ref<Set<string>>(new Set())
function toggleThought(id: string) {
  const next = new Set(expandedThoughts.value)
  if (!next.delete(id)) next.add(id)
  expandedThoughts.value = next
}

// Editing a question replaces its bubble with an editor until it is sent or cancelled.
const editing = ref('')
watch([() => conversation.value?.id, streaming], () => { editing.value = '' })
function submitEdit(entry: { id: string }, draft: { text: string, attachments: { id: string, name: string }[] }) {
  if (!conversation.value) return
  // The editor stays open with the draft when the server did not accept the edit.
  editMessage(conversation.value, entry.id, draft.text, draft.attachments, model.value).then(accepted => { if (accepted) editing.value = '' })
}

function regenerateLast() {
  if (conversation.value && !streaming.value) regenerate(conversation.value, model.value)
}

// Sends a message from the composer and opens the chat it belongs to.
async function send(text: string, files: (File | Attachment)[]) {
  const selectedModel = model.value
  const chat = await addMessage(text, {
    kind: task.value ? 'task' : 'chat', project: project.value?.id, model: selectedModel, files,
  }, conversation.value)
  if (!chat) return false
  draft.value = ''
  changeModel(chat.id, selectedModel)
  router.replace({ name: chat.kind, params: { id: chat.id } })
  return true
}
function stop() {
  if (conversation.value) stopReply(conversation.value)
}
function stopOnEscape(event: KeyboardEvent) {
  if (streaming.value) {
    event.preventDefault()
    stop()
  }
}
</script>

<template>
  <div class="chat-layout">
    <main :class="{fresh: !conversation}" @keydown.esc="stopOnEscape">
      <div v-if="!conversation" class="modes" role="group" aria-label="Mode">
        <button :aria-pressed="!task" @click="switchMode('new-chat')">Chat</button>
        <button :aria-pressed="task" @click="switchMode('new-task')">Task</button>
      </div>
      <MessageList v-else :chat="conversation" :entries="entries" :live="live" :last-answer="lastAnswer" :versions="versions"
        :editing="editing" :expanded-thoughts="expandedThoughts"
        @edit="editing = $event" @cancel-edit="editing = ''" @submit-edit="submitEdit" @regenerate="regenerateLast"
        @select="selectEntry(conversation, $event)" @toggle-thought="toggleThought" @preview="previewId = $event" />
      <Composer v-model:draft="draft" :model-value="model" @update:model-value="chooseModel" :task="task" :streaming="streaming" :open="!!conversation"
        :disabled="task && !agent" :heading="task ? 'What should your agent work on?' : 'Any scientific questions in mind?'"
        :agent-label="agent?.name ?? (error || 'Select a workspace')" :workspaces="workspaces" :project-id="project?.id ?? ''"
        :project-locked="!!conversation" :square-link="!workspaces.length && !conversation"
        :note="task ? 'Tasks are saved on this computer. Execution is not connected yet.' : 'Messages are saved on this computer.'"
        :send="send" @update:project-id="switchProject" @stop="stop" />
    </main>
    <AttachmentPreview v-if="conversation && preview" :key="preview.id" :chat="conversation" :file="preview"
      :images="images" @select="previewId = $event" @close="previewId = ''" />
  </div>
</template>

<style scoped>
.chat-layout { display: flex; flex: 1; min-height: 0 }
main { min-width: 0; max-width: 760px; position: relative; margin: 0 auto; padding: 14px 24px 26px; display: flex; flex-direction: column; flex: 1; min-height: 0 }
.modes { display: flex; width: min(248px, 100%); margin: 0 auto; padding: 3px; background: #f1f3f6; border-radius: 24px }
.modes button { flex: 1; height: 38px; border: 0; border-radius: 22px; background: transparent; color: #66748a; font-weight: 500 }
.modes button:hover:not(:disabled) { background: transparent; color: var(--ink) }
.modes button[aria-pressed="true"],.modes button[aria-pressed="true"]:hover:not(:disabled) { color: var(--ink); background: white; box-shadow: 0 2px 8px #1b30541a }
.fresh :deep(.composer) { margin: clamp(88px, 22vh, 218px) 0 0 }
@media(max-width:560px){main{padding:12px 16px 20px}.fresh :deep(.composer){margin-top:16vh}}
@media(max-height:560px){.fresh :deep(.composer){margin-top:52px}}
</style>
