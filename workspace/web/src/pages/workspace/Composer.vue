<script setup lang="ts">
import { computed, ref } from 'vue'
import type { Attachment } from '../../services/api'
import ProjectFiles from '../../components/ProjectFiles.vue'
import Icon from '../../components/Icon.vue'
import ChoiceMenu from '../../components/ChoiceMenu.vue'
import { chatModels } from '../../services/modelConfig'
import AttachmentList from '../../components/AttachmentList.vue'
import { attachmentTypes, pasteFiles, pickFiles } from '../../services/attachments'

// The input area at the bottom of a chat: the text, the attachments, the model
// and the send button, which turns into a stop button while a reply streams.
const props = defineProps<{
  modelValue: string
  task: boolean
  streaming: boolean
  open: boolean
  disabled: boolean
  heading: string
  agentLabel: string
  workspaces: { value: string, name: string }[]
  projectId: string
  projectLocked: boolean
  squareLink: boolean
  note: string
  send: (text: string, files: (File | Attachment)[]) => Promise<boolean>
}>()
const emit = defineEmits<{ 'update:modelValue': [value: string], 'update:projectId': [id: string], stop: [] }>()

const draft = defineModel<string>('draft', { required: true })
const pending = ref<(File | Attachment)[]>([])
const file = ref<HTMLInputElement>()
const sending = ref(false)
const canSubmit = computed(() => (draft.value.trim() !== '' || pending.value.length > 0) && !sending.value && !props.streaming
  && chatModels.value.some(item => item.value === props.modelValue) && !props.disabled)

function onEnter(event: KeyboardEvent) {
  if (event.isComposing) return
  event.preventDefault()
  submit()
}
// The corner button sends, or stops the reply while one is streaming.
function primaryAction() {
  if (props.streaming) emit('stop')
  else submit()
}
async function submit() {
  if (!canSubmit.value) return
  sending.value = true
  const sent = await props.send(draft.value.trim(), pending.value)
  sending.value = false
  if (sent) pending.value = []
}
</script>

<template>
  <div class="composer">
    <h1 v-if="!open">
      <span class="watermark" aria-hidden="true">LightTrace</span>
      <img src="/assets/lighttrace.png" alt="">
      {{ heading }}
    </h1>
    <form @submit.prevent="submit" @paste="pending.push(...pasteFiles($event, pending.length, sending))">
      <div class="editor">
        <AttachmentList :project-id="projectId" :files="pending" :disabled="sending" @remove="pending.splice($event, 1)" />
        <textarea v-model="draft" aria-label="Message" :placeholder="task ? 'Describe the task you want to run…' : 'Ask a scientific question…'"
          rows="3" :readonly="sending" @keydown.enter.exact="onEnter" />
        <div class="toolbar">
          <input ref="file" type="file" multiple :accept="attachmentTypes" hidden
            @change="pending.push(...pickFiles($event, pending.length))">
          <button type="button" class="insert" aria-label="Attach files" title="Attach files" :disabled="sending" @click="file?.click()"><Icon name="attach" /></button>
          <ProjectFiles v-if="projectId" :project="projectId" :pending="pending" :disabled="sending" @select="pending.push($event)" />
          <ChoiceMenu class="model" :model-value="modelValue" :options="chatModels" label="Chat model" placeholder="Select a model"
            @update:model-value="emit('update:modelValue', $event)" />
          <button class="send" :class="{stop: streaming}" :aria-label="streaming ? 'Stop response' : sending ? 'Sending' : task ? 'Save task' : 'Send message'"
            :aria-disabled="!streaming && !canSubmit" type="submit" @click.prevent="primaryAction"><Icon :name="streaming ? 'stop' : 'send'" /></button>
        </div>
      </div>
      <div v-if="task" class="context">
        <RouterLink v-if="squareLink" to="/agent-square">Create a project in Agent Square</RouterLink>
        <span v-else class="agent" aria-live="polite"><Icon name="square" />{{ agentLabel }}</span>
        <ChoiceMenu v-if="workspaces.length" :model-value="projectId" @update:model-value="emit('update:projectId', $event)" :options="workspaces" folder
          label="Workspace" placeholder="Select workspace" :disabled="projectLocked" />
      </div>
    </form>
    <small v-if="open && (sending || streaming)" aria-live="polite">Waiting for the model…</small>
    <small v-else-if="open">{{ note }} Replies come from the selected model.</small>
  </div>
</template>

<style scoped>
.composer { isolation: isolate; container-type: inline-size }
h1 { position: relative; display: flex; align-items: center; justify-content: center; gap: 10px; font-size: clamp(18px, 2vw, 22px); font-weight: 500; letter-spacing: -.03em; margin: 0 0 28px; line-height: 1.35 }
h1 img { width: 36px; border-radius: 9px }
.watermark { position: absolute; inset: auto 0 -30px; text-align: center; font-size: min(12vw, 132px); font-weight: 800; letter-spacing: -.07em; line-height: 1; pointer-events: none; background: radial-gradient(#c2dcff 1px, transparent 1.4px) 0 0 / 5px 5px; background-clip: text; color: transparent; opacity: .62; z-index: -1 }
.editor .attachment-list { margin-bottom: 8px }
form { border-radius: 20px; background: #f4f6f9 }
.editor { background: white; padding: 16px 14px 12px; border: 1px solid #dce3ed; border-radius: 20px; box-shadow: 0 4px 16px #163d6808 }
.editor:focus-within { border-color: #9ab9ed }
textarea { display: block; width: 100%; border: 0; font: inherit; color: inherit; resize: none; outline: none; padding: 2px 4px; line-height: 1.5 }
textarea::placeholder { color: #8794a8 }
.toolbar,.context,.agent { display: flex; align-items: center; gap: 8px }
.toolbar { margin-top: 8px }
.insert,.send { width: 36px; height: 36px; padding: 0; border-radius: 50%; flex-shrink: 0; transition: background .12s, border-color .12s, transform .08s }
.insert:hover,.insert:focus-visible { background: #e9eff8; border-color: #c8d6e8 }
.insert:active { background: #dbe5f2; transform: scale(.96) }
.send { border: none; color: white; background: linear-gradient(135deg,#4d82ff,#9966ee) }
.send:hover:not([aria-disabled="true"]),.send:focus-visible:not([aria-disabled="true"]) { background: #4c67df }
.send:active:not([aria-disabled="true"]) { transform: scale(.94) }
.send[aria-disabled="true"] { opacity: .55; cursor: default }
.send.stop,.send.stop:hover,.send.stop:focus-visible { background: #1f2937 }
.send.stop:hover { background: #111827 }
.send.stop .ui-icon { width: 14px; height: 14px; fill: currentColor }
.agent { margin: 0; min-width: 0; font-size: 13px; color: #4c5c73; white-space: nowrap; flex-shrink: 0 }
.context { padding: 6px 16px 8px; gap: 16px }
.context a { padding: 6px 0; font-size: 14px }
.context a:hover { text-decoration: underline }
.toolbar :deep(.model) { margin-left: auto; min-width: 0; max-width: calc(100% - 88px) }
.toolbar:has(.project-files) :deep(.model) { max-width: calc(100% - 132px) }
.context :deep(.choice) { max-width: 60%; background: #ffffffa6 }
.context :deep(.choice:disabled) { opacity: 1 }
small { display: block; text-align: center; color: var(--muted); margin-top: 12px }
@container(max-width:520px){
  h1 { font-size: 18px; gap: 8px; margin-bottom: 20px }
  h1 img { width: 30px }
  .watermark { font-size: 18cqw; bottom: -12px }
  .context { padding-inline: 10px; gap: 8px }
  .context :deep(.choice) { flex: 1; max-width: 55% }
}
</style>
