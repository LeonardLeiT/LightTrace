<script setup lang="ts">
import { computed, ref } from 'vue'
import VerifyModelsDialog from './dialogs/VerifyModelsDialog.vue'
import Dialog from '../../components/Dialog.vue'
import { useProviderDialogs } from './useProviderDialogs'
import { useProviderHost } from './useProviderHost'
import { config, chatModels } from '../../services/modelConfig'
import Icon from '../../components/Icon.vue'
import AddProviderDialog from './dialogs/AddProviderDialog.vue'
import AddModelDialog from './dialogs/AddModelDialog.vue'
import { useModelChecks } from './useModelChecks'
import ApiKeyDialog from './dialogs/ApiKeyDialog.vue'
import ModelPicker from './dialogs/ModelPicker.vue'
import ProviderList from './components/ProviderList.vue'
import ProviderConnection from './components/ProviderConnection.vue'
import ProviderModels from './components/ProviderModels.vue'

defineProps<{settings?: boolean}>()
const selected = ref('deepseek')
const provider = computed(() => config.value.providers.find(item => item.id === selected.value) ?? config.value.providers[0])
const search = ref('')
const editor = useProviderHost(provider)
const { hostError, savingHost } = editor
const checks = useModelChecks(provider)
const { dialog, open, close, confirmKey, submitKey, verifyModels, commitModels, removing, confirmRemoval } = useProviderDialogs(provider, editor.saveHost, checks.reset)

async function deleteProvider() {
  if (await confirmRemoval()) {
    selected.value = config.value.defaultModel.split('/')[0] || config.value.providers[0].id
    search.value = ''
  }
}
</script>
<template>
  <div v-if="!settings" class="panel-title">
    <button aria-label="Back" @click="$router.push('/welcome')"><Icon name="back" /></button>
    <h1>Choose a Provider</h1>
  </div>
  <div class="provider-layout" :class="{'in-settings': settings}">
    <ProviderList v-model="selected" v-model:search="search" @add="open('provider')" />
    <section class="provider-main">
      <ProviderConnection v-model="selected" :provider="provider" :editor="editor"
        @add="open('provider')" @key="open('key')" @remove="open('remove')" />
      <ProviderModels :provider="provider" :checks="checks" :blocked="savingHost || !!hostError"
        @sync="open('picker')" @add="open('model')" />
    </section>
  </div>
  <footer v-if="!settings" class="footer">
    <div class="actions">
      <button @click="$router.push('/welcome')">Back</button>
      <button class="primary" :disabled="!chatModels.length || !!hostError" @click="$router.push('/default-models')">Next</button>
    </div>
  </footer>
  <Dialog v-if="dialog?.type === 'remove'" title="Delete provider?" @close="!removing && close()">
    <p>Delete <strong>{{ provider.name }}</strong> and its models from LightTrace?
      <template v-if="provider.hasKey">The API key saved for this endpoint will also be removed.</template>
      <template v-if="config.defaultModel.startsWith(provider.id + '/')">Your default assistant model will change.</template>
    </p>
    <div class="dialog-footer">
      <button :disabled="removing" @click="close">Cancel</button>
      <button class="delete-provider" :disabled="removing" @click="deleteProvider">{{ removing ? 'Deleting…' : 'Delete' }}</button>
    </div>
  </Dialog>
  <Dialog v-if="dialog?.type === 'confirm-key'" title="Change API key?" @close="close">
    <p>Replace the API key for {{ provider.name }}? Your current key stays active until the new key is verified.</p>
    <div class="dialog-footer">
      <button @click="close">Cancel</button>
      <button class="primary" @click="confirmKey">Change key</button>
    </div>
  </Dialog>
  <ApiKeyDialog :provider="provider" v-if="dialog?.type === 'key'" @close="close" :submit="submitKey" />
  <ModelPicker :provider="provider" v-if="dialog?.type === 'picker'" :catalog="dialog.catalog" :replacing="!!dialog.replacement"
    @close="close" @verify="verifyModels" @edit-key="open('key')" @manual="open('model')" />
  <AddProviderDialog v-if="dialog?.type === 'provider'" @close="close" @added="selected = $event; search = ''" />
  <AddModelDialog :provider="provider" v-if="dialog?.type === 'model'" @close="close" @verify="verifyModels" />
  <VerifyModelsDialog :provider="provider" v-if="dialog?.type === 'verify'" :models="dialog.models" :replacement="dialog.replacement"
    :confirmed-ids="dialog.confirmedIds" :commit="commitModels" @close="close" @verified="checks.markVerified" />
</template>
<style scoped>
.delete-provider { background: #bc3039; color: white; border-color: #bc3039; font-weight: 600 }
.delete-provider:hover:not(:disabled) { background: #a3232c }
.provider-layout { display: grid; flex: 1; min-height: 0; grid-template-columns: clamp(220px,17.5vw,330px) minmax(0,1fr); grid-template-rows: minmax(0,1fr) }
.provider-main { padding: 32px clamp(32px,5vw,80px); overflow: auto; width: 100%; max-width: 1100px; justify-self: center }
.in-settings .provider-main { padding: 26px clamp(20px, 3vw, 48px) }
.footer { border-top: 1px solid var(--line); padding: 12px 24px; display: flex; justify-content: flex-end; align-items: center; min-height: 64px; background: #fff; flex-shrink: 0 }
.footer button { border-radius: 9px; min-width: 76px; padding: 9px 14px }
@media(max-width: 960px) {
  .provider-layout { grid-template-columns: 205px minmax(0,1fr) }
  .provider-main { padding: 22px }
}
@media(max-width: 800px) {
  .provider-layout { display: block }
  .provider-main, .in-settings .provider-main { padding: 20px 16px 28px }
  .provider-main { overflow: visible }
  .in-settings .provider-main { height: 100%; overflow: auto }
  .footer { position: sticky; bottom: 0; padding: 10px 16px calc(10px + env(safe-area-inset-bottom)); z-index: 1 }
  .footer .actions { width: 100%; gap: 12px }
  .footer button { min-height: 46px; flex: 1 }
  .footer button.primary { flex: 2 }
}
</style>
