<script setup lang="ts">
import { ref } from 'vue'
import Dialog from './Dialog.vue'
import Icon from './Icon.vue'
import { api, type Attachment, type ProjectFile } from '../services/api'
import { maxFiles } from '../services/attachments'
import { describe } from '../services/notifications'

const props = defineProps<{ project: string, pending: (File | Attachment)[], disabled: boolean }>()
const emit = defineEmits<{ select: [file: Attachment] }>()
const open = ref(false)
const loading = ref(false)
const files = ref<ProjectFile[]>([])
const removing = ref<ProjectFile>()
const error = ref('')

function attached(item: Attachment) {
  return props.pending.some(file => !(file instanceof File) && file.id === item.id)
}

async function refresh() {
  loading.value = true
  error.value = ''
  try {
    files.value = await api.projectFiles(props.project)
  } catch (reason) {
    error.value = describe(reason)
  } finally {
    loading.value = false
  }
}

async function remove(item: ProjectFile) {
  removing.value = undefined
  loading.value = true
  try {
    await api.deleteProjectFile(props.project, item.id)
    files.value = files.value.filter(file => file.id !== item.id)
  } catch (reason) {
    await refresh()
    error.value = describe(reason)
  } finally {
    loading.value = false
  }
}
</script>

<template>
  <button type="button" class="project-files" :disabled="disabled" title="Project files" aria-label="Project files"
    @click="open = true; refresh()"><Icon name="project" /></button>
  <Teleport to="body">
    <Dialog v-if="open" title="Project files" @close="open = false; removing = undefined">
      <p v-if="error" role="alert">{{ error }}</p>
      <p v-if="loading">Loading files…</p>
      <p v-else-if="!files.length && !error">Open an attachment in this project and choose Save to project.</p>
      <p v-if="pending.length >= maxFiles">Up to {{ maxFiles }} files can be attached to one message.</p>
      <ul v-if="!loading">
        <li v-for="item in files" :key="item.id">
          <div class="row">
            <a :href="api.projectFileUrl(project, item.id)" :download="item.name" :title="'Download ' + item.name">{{ item.name }}</a>
            <button type="button" :disabled="attached(item) || pending.length >= maxFiles"
              @click="emit('select', item)">{{ attached(item) ? 'Attached' : 'Attach' }}</button>
            <button type="button" class="delete" :aria-label="'Delete ' + item.name" :disabled="attached(item) || !!item.references.length"
              @click="removing = item"><Icon name="delete" /></button>
          </div>
          <small v-if="item.references.length">Used by {{ item.references.map(ref => ref.title).join(', ') }}</small>
        </li>
      </ul>
      <Dialog v-if="removing" title="Delete project file?" @close="removing = undefined">
        <p>{{ removing.name }}</p>
        <div class="dialog-footer">
          <button type="button" @click="removing = undefined">Cancel</button>
          <button type="button" class="primary" @click="remove(removing)">Delete</button>
        </div>
      </Dialog>
    </Dialog>
  </Teleport>
</template>

<style scoped>
.project-files { flex: none; width: 36px; height: 36px; padding: 0; border-radius: 50%; color: var(--muted) }
ul { list-style: none; margin: 0; padding: 0; max-height: 55dvh; overflow: auto }
li { padding: 12px 0; border-top: 1px solid var(--line) }
.row { display: flex; align-items: center; gap: 8px }
a { flex: 1; min-width: 0; overflow-wrap: anywhere }
.delete { padding: 8px; color: var(--muted) }
small { display: block; color: var(--muted); margin-top: 6px; overflow-wrap: anywhere }
</style>
