<script setup lang="ts">
import { ref } from 'vue'
import Dialog from '../../../components/Dialog.vue'
import type { Provider } from '../../../services/api'
import { save } from '../../../services/modelConfig'
import { validHost } from '../../../services/validHost'
const emit = defineEmits<{close: [], added: [id: string]}>()
const name = ref('')
const endpoint = ref('')
const error = ref('')
const saving = ref(false)
async function addProvider() {
  if (!name.value.trim() || !validHost(endpoint.value.trim())) {
    error.value = 'Enter a name and a valid HTTP(S) API host.'
    return
  }
  const entry: Provider = {
    id: 'custom-' + Date.now(), name: name.value.trim(), host: endpoint.value.trim(),
    models: [], enabled: false, protocol: 'openai',
  }
  saving.value = true
  if (await save(draft => { draft.providers.push(entry) })) {
    emit('added', entry.id)
    emit('close')
  }
  saving.value = false
}
</script>
<template>
  <Dialog title="Add a Provider" @close="emit('close')">
    <form @submit.prevent="addProvider">
      <label for="provider-name">Provider name</label>
      <input id="provider-name" v-model="name" required>
      <label for="provider-host">API Host</label>
      <input id="provider-host" v-model="endpoint" type="url" required>
      <p>Custom providers use the OpenAI-compatible protocol.</p>
      <p class="error" role="alert">{{ error }}</p>
      <div class="dialog-footer"><button class="primary" :disabled="saving">Add provider</button></div>
    </form>
  </Dialog>
</template>
