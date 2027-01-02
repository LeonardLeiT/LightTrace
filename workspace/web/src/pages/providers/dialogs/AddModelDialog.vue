<script setup lang="ts">
import { ref } from 'vue'
import Dialog from '../../../components/Dialog.vue'
import type { Kind, Model, Provider } from '../../../services/api'

const props = defineProps<{provider: Provider}>()
const emit = defineEmits<{close: [], verify: [models: Model[]]}>()
const modelId = ref('')
const kind = ref<Kind>('chat')
const error = ref('')
function addModel() {
  const id = modelId.value.trim()
  if (!id || props.provider.models.some(m => m.id === id)) {
    error.value = id ? 'This model has already been added.' : 'Enter a model ID.'
    return
  }
  emit('verify', [{id, kind: kind.value}])
}
</script>
<template>
  <Dialog title="Add a model" @close="emit('close')">
    <form @submit.prevent="addModel">
      <label for="model-id">Model ID</label>
      <input id="model-id" v-model="modelId" placeholder="Enter the exact model ID" required>
      <label for="model-kind">Model type</label>
      <select id="model-kind" v-model="kind">
        <option value="chat">Chat / Assistant</option>
        <option value="image">Image</option>
        <option value="embedding">Embedding</option>
      </select>
      <p class="error" role="alert">{{ error }}</p>
      <div class="dialog-footer"><button class="primary">Add model</button></div>
    </form>
  </Dialog>
</template>
