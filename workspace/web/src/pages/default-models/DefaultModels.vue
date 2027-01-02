<script setup lang="ts">
import { ref } from 'vue'
import ChoiceMenu from '../../components/ChoiceMenu.vue'
import { useRouter } from 'vue-router'
import Icon from '../../components/Icon.vue'
import { config, chatModels, embeddings, save } from '../../services/modelConfig'
import { notify } from '../../services/notifications'

const props = defineProps<{settings?: boolean}>()
const router = useRouter()
const assistant = ref(config.value.defaultModel || chatModels.value[0]?.value || '')
const embedding = ref(config.value.embeddingModel)
const saving = ref(false)
async function finish() {
  saving.value = true
  const ok = await save(draft => {
    draft.defaultModel = assistant.value
    draft.embeddingModel = embedding.value
    draft.initialized = true
  })
  saving.value = false
  if (ok && config.value.initialized) {
    if (props.settings) {
      notify('Default models saved.')
    } else {
      await router.replace('/')
      notify('Workspace configured. Welcome to LightTrace.')
    }
  }
}
</script>
<template>
  <div v-if="!settings" class="panel-title">
    <button aria-label="Back" @click="router.push('/providers')"><Icon name="back" /></button>
    <h1>Choose Default Models</h1>
  </div>
  <section class="defaults" :class="{'in-settings': settings}">
    <h2 v-if="settings">Default Models</h2>
    <div class="field">
      <label for="default-model"><Icon v-if="settings" name="assistant" />Default Assistant Model</label>
      <ChoiceMenu id="default-model" v-model="assistant" :options="chatModels" label="Default Assistant Model"
        placeholder="No chat models available" :disabled="saving" />
    </div>
    <div class="field">
      <label for="embedding-model"><Icon v-if="settings" name="embedding" />Embedding Model · Optional</label>
      <ChoiceMenu id="embedding-model" v-model="embedding" :options="[{value: '', name: 'Set up later'}, ...embeddings]"
        label="Embedding Model" placeholder="Set up later" :disabled="saving" />
    </div>
    <button class="primary" :disabled="!assistant || saving" @click="finish">
      <Icon name="check" />{{ settings ? 'Save changes' : 'Get Started' }}
    </button>
    <p v-if="!settings">You can change these anytime in Settings.</p>
  </section>
</template>

<style scoped>
.defaults { overflow: auto; margin: clamp(32px, 10vh, 96px) auto 32px; padding: 6px 20px; flex-shrink: 1; width: min(100%,460px) }
.defaults>p { color: var(--muted); font-size: 14px; line-height: 1.6; text-align: center; margin: 14px 0 0 }
.defaults .primary { width: 100%; min-height: 46px; margin-top: 8px }
.defaults :deep(.choice) { width: 100%; min-height: 44px; border: 1px solid var(--line); padding: 10px 12px; background: white }
.defaults :deep(.choice .ui-icon:last-child) { margin-left: auto }
.defaults .primary .ui-icon { width: 16px; height: 16px; }
.defaults.in-settings { margin: 0 auto; width: min(100%, 960px); padding: 36px clamp(24px, 5vw, 64px) }
.in-settings h2 { margin: 0 0 24px; font-size: 26px; letter-spacing: -.6px; font-weight: 600 }
.in-settings .field { display: grid; grid-template-columns: 1fr minmax(0, 44%); align-items: center; gap: 16px; padding: 22px 0; border-bottom: 1px solid var(--line) }
.in-settings label { display: flex; align-items: center; gap: 10px; margin: 0 }
.in-settings .primary { display: flex; width: fit-content; min-height: 40px; margin: 24px 0 0 auto }
@media(max-width: 660px) {
  .defaults.in-settings { padding: 24px 16px }
  .in-settings .field { grid-template-columns: 1fr; gap: 10px; padding: 16px 0 }
  .in-settings .primary { width: 100% }
}
@media(max-width:560px){
  .defaults{margin:24px auto;overflow:visible;padding-inline:16px}
  .in-settings h2{font-size:22px;margin-bottom:8px}
  .in-settings .field{margin-bottom:8px}
  .in-settings .primary{min-height:46px}
}
@media (orientation: portrait) and (max-width: 800px) {
  .in-settings h2, .defaults > p { display: none }
  .defaults.in-settings { padding-top: 12px }
}
</style>
