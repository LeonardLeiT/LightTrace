<script setup lang="ts">
import { ref } from 'vue'
import Dialog from '../../../components/Dialog.vue'
import Icon from '../../../components/Icon.vue'
import BrandIcon from '../../../components/BrandIcon.vue'
import type { Provider } from '../../../services/api'

const props = defineProps<{
  provider: Provider
  submit: (secret: string, includeModels: boolean) => Promise<void>
}>()
const emit = defineEmits<{close: []}>()
const replacing = !!props.provider.hasKey
const secret = ref('')
const visible = ref(false)
const busy = ref(false)
const error = ref('')

async function saveKey(next: boolean) {
  const value = secret.value.trim()
  if (busy.value || !value) return
  busy.value = true
  error.value = ''
  try {
    await props.submit(value, next || replacing)
  } catch (err) {
    error.value = err instanceof Error ? err.message : 'Could not verify the API key.'
  } finally {
    busy.value = false
  }
}
</script>
<template>
  <Dialog class="key-dialog" :title="provider.name + ' · Add API key'" @close="!busy && emit('close')">
    <template #heading>
      <BrandIcon :provider="provider" />
      {{ provider.name }}
      <span class="action-title">· Add API key</span>
    </template>
    <form @submit.prevent="saveKey(true)">
      <div class="key-field">
        <input id="secret" v-model="secret" :type="visible ? 'text' : 'password'"
          aria-label="API Key" autocomplete="off" placeholder="Enter API key"
          :disabled="busy" autofocus required>
        <button
          type="button"
          class="visibility"
          :aria-label="visible ? 'Hide API key' : 'Show API key'"
          :title="visible ? 'Hide API key' : 'Show API key'"
          aria-controls="secret"
          @click="visible = !visible"
        >
          <Icon :name="visible ? 'eyeOff' : 'eye'" />
        </button>
      </div>
      <a v-if="provider.url" class="key-link" :href="provider.url" target="_blank" rel="noopener noreferrer">Get API Key</a>
      <p v-if="busy" role="status">Verifying API key…</p>
      <p v-if="error" class="error" role="alert">{{ error }} {{ provider.hasKey ? 'Your existing key is still in use.' : '' }}</p>
      <div class="dialog-footer">
        <button v-if="!replacing" type="button" :disabled="busy || !secret.trim()" @click="saveKey(false)">Save and close</button>
        <button type="submit" class="primary" :disabled="busy || !secret.trim()">Next</button>
      </div>
    </form>
  </Dialog>
</template>

<style scoped>
.key-dialog {
  width: 460px;
}

.key-field {
  position: relative;
}

.key-field input {
  padding: 0 40px 0 12px;
}

/* Edge adds a second reveal button to password inputs. */
.key-field input::-ms-reveal {
  display: none;
}

.visibility {
  position: absolute;
  top: 50%;
  right: 5px;
  transform: translateY(-50%);
  width: 32px;
  height: 32px;
  padding: 0;
  border: 0;
  background: transparent;
  color: var(--muted);
}

.visibility:hover {
  color: #171c25;
  background: #e9edf2;
}

.visibility:focus-visible {
  outline: 2px solid var(--accent);
  outline-offset: 0;
}

.key-link {
  display: inline-block;
  margin-top: 10px;
}

.key-link:hover {
  text-decoration: underline;
}

.dialog-footer .primary { margin-left: auto }
</style>
