<script setup lang="ts">
import Icon from '../../../components/Icon.vue'
import BrandIcon from '../../../components/BrandIcon.vue'
import { config, updateProvider } from '../../../services/modelConfig'
import type { Provider } from '../../../services/api'
import type { useProviderHost } from '../useProviderHost'

const props = defineProps<{ provider: Provider, editor: ReturnType<typeof useProviderHost> }>()
const selected = defineModel<string>({ required: true })
defineEmits<{ add: [], key: [], remove: [] }>()
const {
  host, hostField, hostError, defaultHost, editingHost, hostExpanded, savingHost,
  editHost, cancelHostEdit, restoreHost, saveHost,
} = props.editor
</script>

<template>
  <div class="provider-heading">
    <BrandIcon :provider="provider" />
    <h2>{{ provider.name }}</h2>
    <div class="mobile-provider">
      <select v-model="selected" aria-label="Model provider" :disabled="savingHost">
        <option v-for="item in config.providers" :key="item.id" :value="item.id">{{ item.name }}</option>
      </select>
      <Icon name="chevron" />
    </div>
    <button class="mobile-add" aria-label="Add Provider" @click="$emit('add')"><Icon name="plus" /></button>
    <button v-if="provider.id.startsWith('custom-')" class="remove-provider" type="button"
      aria-label="Delete provider" title="Delete provider" :disabled="savingHost" @click="$emit('remove')">
      <Icon name="delete" />
    </button>
    <button class="switch" :class="{on: provider.enabled}" role="switch" :aria-checked="provider.enabled" :aria-label="'Enable ' + provider.name" @click="updateProvider(provider.id, p => {p.enabled = !p.enabled})"></button>
  </div>
  <div class="field">
    <label>API Key <a v-if="provider.url" :href="provider.url" target="_blank" rel="noopener noreferrer">Get API key <Icon name="external" /></a></label>
    <div class="input-row key-row">
      <input :value="provider.keyPreview" readonly placeholder="Add API key"
        aria-label="API key status" aria-haspopup="dialog" @click="$emit('key')"
        @keydown.enter.prevent="$emit('key')" @keydown.space.prevent="$emit('key')">
    </div>
  </div>
  <div class="field host-field" :class="{ 'compact-host': defaultHost && !hostExpanded && !hostError }">
    <label for="host">API Host</label>
    <button v-if="defaultHost" class="host-toggle" type="button" :aria-expanded="hostExpanded || !!hostError"
      aria-controls="host-settings" :disabled="!!hostError" @click="hostExpanded = !hostExpanded">
      API Host <Icon name="chevron" />
    </button>
    <div id="host-settings" class="input-row host-row">
      <input id="host" ref="hostField" v-model="host" type="url"
        placeholder="https://api.example.com/v1"
        :readonly="savingHost || (!!defaultHost && !editingHost)"
        :aria-invalid="!!hostError"
        @keydown.enter.prevent="hostField?.blur()"
        @keydown.esc.prevent="cancelHostEdit" @input="hostError = ''" @blur="saveHost">
      <template v-if="defaultHost">
        <button type="button" aria-label="Edit API Host" title="Edit API Host"
          :disabled="savingHost" @click="editHost"><Icon name="edit" /></button>
        <button type="button" aria-label="Restore default API Host" :title="'Restore ' + defaultHost"
          :disabled="savingHost || (host === defaultHost && provider.host === defaultHost)"
          @pointerdown.prevent @click="restoreHost"><Icon name="restore" /></button>
      </template>
    </div>
    <p class="error" role="alert">{{ hostError }}</p>
  </div>
</template>

<style scoped>
.provider-heading { display: flex; align-items: center; gap: 10px; margin-bottom: 24px; min-height: 28px }
.provider-heading h2 { font-size: 20px; font-weight: 600; margin: 0; color: #172132; overflow-wrap: anywhere }
.mobile-provider, .mobile-add { display: none }
.remove-provider { margin-left: auto; width: 36px; height: 36px; padding: 0; border: 0; color: var(--muted); flex-shrink: 0 }
.remove-provider:hover:not(:disabled) { background: #fff0ed; color: #b33232 }
.remove-provider + .switch { margin-left: 4px }
.switch { margin-left: auto; flex-shrink: 0; width: 44px; height: 24px; border-radius: 20px; padding: 2px; background: #dce1e7; border: 0 }
.switch:before { content: ''; display: block; width: 20px; height: 20px; border-radius: 50%; background: white; box-shadow: 0 1px 3px #0002 }
.switch.on { background: #12b778 }
.switch.on:before { margin-left: 20px }
label a { font-size: 14px; margin-left: 7px; color: var(--accent); font-weight: 400 }
label a:hover { text-decoration: underline }
.field .error:empty { display: none }
input { height: 44px; background: #f8f9fb; border-radius: 10px; border-color: var(--line) }
.key-row input:hover { border-color: #b6c8df }
.host-row input:read-only { cursor: default }
.host-row input:not(:read-only):focus { background: white }
.host-row button { width: 44px; height: 44px; flex-shrink: 0; padding: 0; color: #52647b }
.host-row button:hover:not(:disabled) { background: #f3f6fa; color: #126bcd }
.key-row input[placeholder] { text-align: center; cursor: pointer }
.key-row input:not(:placeholder-shown) { text-align: left }
.input-row button { border-radius: 10px; background: #fff }
.field label a .ui-icon { width: 12px; height: 12px; vertical-align: -1px }
.host-toggle { display: none }
@media (orientation: portrait) and (max-width: 800px) {
  .host-field:has(.host-toggle) > label, .compact-host #host-settings { display: none }
  .host-toggle { display: flex; justify-content: space-between; width: 100%; min-height: 44px; padding: 0; border: 0; color: var(--muted); background: transparent }
  .host-toggle[aria-expanded="true"] .ui-icon { transform: rotate(180deg) }
  .host-field:has(.host-toggle) { margin-bottom: 0 }
}
@media(max-width: 800px) {
  .provider-heading h2 { display: none }
  .provider-heading { gap: 8px; margin-bottom: 20px }
  .mobile-provider { display: block; flex: 1; position: relative; min-width: 0 }
  .mobile-provider select { appearance: none; font-weight: 600; font-size: 17px; padding: 0 26px 0 4px; height: 44px; border: 0; text-overflow: ellipsis; color: var(--ink) }
  .mobile-provider .ui-icon { position: absolute; right: 5px; top: 13px; pointer-events: none; color: var(--muted) }
  .mobile-add { display: inline-flex; padding: 0; width: 44px; height: 44px; flex-shrink: 0 }
  .switch { margin-left: 4px }
}
</style>
