<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watchEffect } from 'vue'
import Icon from '../../components/Icon.vue'
import { api, type Attachment, type Chat } from '../../services/api'
import { describe } from '../../services/notifications'

const props = defineProps<{ chat: Chat, file: Attachment, images: string[] }>()
const emit = defineEmits<{ close: [], select: [id: string] }>()
const url = computed(() => api.attachmentUrl(props.chat, props.file.id))
const image = computed(() => props.file.type === 'image')
const viewer = ref<HTMLDialogElement>()
const canvas = ref<HTMLDivElement>()
const zoom = ref(1)
const position = computed(() => props.images.indexOf(props.file.id))
const error = ref('')
const saving = ref(false)
const saved = ref(false)
const page = ref<{text: string, total: number, next: number}>()
const offsets = ref([0])
const offset = computed(() => offsets.value[offsets.value.length - 1])

watchEffect(onCleanup => {
  if (props.file.type !== 'text') return
  const controller = new AbortController()
  onCleanup(() => controller.abort())
  page.value = undefined
  error.value = ''
  api.attachmentText(props.chat, props.file.id, offset.value, controller.signal)
    .then(result => { page.value = result })
    .catch(reason => { if (!controller.signal.aborted) error.value = describe(reason) })
})

async function save() {
  if (!props.chat.project) return
  saving.value = true
  error.value = ''
  try {
    await api.saveProjectFile(props.chat.project, props.chat.id, props.file.id)
    saved.value = true
  } catch (reason) {
    error.value = describe(reason)
  } finally {
    saving.value = false
  }
}

function move(step: number) {
  const id = props.images[position.value + step]
  if (id) emit('select', id)
}

function keys(event: KeyboardEvent) {
  if (!image.value && document.querySelector('dialog[open]')) return
  if (event.key === 'Escape') {
    event.stopPropagation()
    emit('close')
  } else if (image.value && event.key === 'ArrowLeft') move(-1)
  else if (image.value && event.key === 'ArrowRight') move(1)
}

function drag(event: PointerEvent) {
  const box = canvas.value
  if (!box || zoom.value === 1 || event.pointerType === 'touch') return
  if (event.type === 'pointerdown') box.setPointerCapture(event.pointerId)
  else if (box.hasPointerCapture(event.pointerId)) box.scrollBy(-event.movementX, -event.movementY)
}

onMounted(() => {
  if (image.value) viewer.value?.showModal()
  window.addEventListener('keydown', keys, true)
})
onUnmounted(() => {
  if (image.value) viewer.value?.close()
  window.removeEventListener('keydown', keys, true)
})
</script>

<template>
  <component :is="image ? 'dialog' : 'aside'" ref="viewer" class="preview" :aria-label="file.name"
    @cancel.prevent="emit('close')" @click.self="emit('close')">
    <header>
      <strong :title="file.name">{{ file.name }}</strong>
      <button aria-label="Close preview" title="Close" @click="emit('close')"><Icon name="close" /></button>
    </header>
    <div class="actions">
      <a :href="url" :download="file.name">Download</a>
      <a :href="file.type === 'text' ? url + '/text?full=true' : url" target="_blank" rel="noopener">Open in new tab <Icon name="external" /></a>
      <button v-if="chat.project" :disabled="saving || saved" @click="save">
        {{ saved ? 'Saved to project' : saving ? 'Saving…' : 'Save to project' }}
      </button>
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
    <template v-if="image">
      <div ref="canvas" class="canvas" :class="{zoomed: zoom > 1}" @click.self="emit('close')"
        @pointerdown="drag" @pointermove="drag">
        <div class="picture" :style="{width: zoom * 100 + '%', height: zoom * 100 + '%'}" @click.self="emit('close')">
          <img :src="url" :alt="file.name" draggable="false">
        </div>
      </div>
      <footer>
        <button aria-label="Previous image" :disabled="position <= 0" @click="move(-1)"><Icon name="previous" /></button>
        <span>{{ position + 1 }} / {{ images.length }}</span>
        <button aria-label="Next image" :disabled="position >= images.length - 1" @click="move(1)"><Icon name="next" /></button>
        <button aria-label="Zoom out" :disabled="zoom <= 1" @click="zoom -= 0.5">−</button>
        <button aria-label="Reset zoom" @click="zoom = 1">{{ zoom * 100 }}%</button>
        <button aria-label="Zoom in" :disabled="zoom >= 5" @click="zoom += 0.5">+</button>
      </footer>
    </template>
    <iframe v-else-if="file.type === 'pdf'" :title="file.name" :src="url" />
    <template v-else-if="page">
      <pre>{{ page.text }}</pre>
      <footer v-if="offset || page.next < page.total">
        <button :disabled="!offset" @click="offsets.pop()">Previous</button>
        <span>{{ offset + 1 }}–{{ page.next }} / {{ page.total }}</span>
        <button :disabled="page.next >= page.total" @click="offsets.push(page.next)">Next</button>
      </footer>
    </template>
    <p v-else-if="!error">Loading…</p>
  </component>
</template>

<style scoped>
.preview { display: flex; flex-direction: column; min-width: 0; font-size: 14px; color: var(--ink); background: white }
aside { width: 42%; border-left: 1px solid var(--line) }
dialog { width: 100%; height: 100%; max-width: none; max-height: none; margin: 0; padding: 0; border: 0; background: #101828f5; color: white }
dialog::backdrop { background: #10182880 }
header, .actions, footer { display: flex; align-items: center; gap: 10px; padding: 12px 16px; flex-wrap: wrap }
header { flex-wrap: nowrap; padding-bottom: 4px }
strong { flex: 1; overflow: hidden; text-overflow: ellipsis; white-space: nowrap; font-size: 16px }
button { padding: 7px 10px }
.actions a { display: inline-flex; align-items: center; gap: 4px; padding: 6px 0 }
.actions a:hover { text-decoration: underline }
dialog a { color: white }
dialog button { color: var(--ink) }
footer { justify-content: center; gap: 6px; border-top: 1px solid var(--line) }
dialog footer { border-color: #ffffff30 }
p { margin: 10px 16px }
.canvas, iframe, pre { flex: 1; min-height: 0; overflow: auto; border: 0; margin: 0 }
.picture { display: flex; align-items: center; justify-content: center }
.canvas img { display: block; max-width: 100%; max-height: 100%; user-select: none }
.zoomed img { width: 100%; height: 100%; object-fit: contain }
.zoomed { cursor: grab }
.zoomed:active { cursor: grabbing }
pre { padding: 16px; background: var(--surface); font: 14px/1.6 ui-monospace, Consolas, monospace; white-space: pre-wrap; overflow-wrap: anywhere }
@media(max-width: 1000px) {
  aside { position: fixed; inset: 0; z-index: 100; width: 100%; border: none }
}
@media(max-width: 480px) {
  .actions, footer { gap: 6px; padding: 8px 10px; font-size: 13px }
  footer button { padding: 6px 8px }
}
</style>
