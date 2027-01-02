<script setup lang="ts">
import { onMounted, ref } from 'vue'
import Icon from '../../components/Icon.vue'
import { api, type EngineReport, type WebSearchSettings } from '../../services/api'
import { notify } from '../../services/notifications'

const settings = ref<WebSearchSettings>({ engines: [], google: { hasKey: false, keyPreview: '' } })
const key = ref('')
const busy = ref('')
const report = ref<EngineReport[]>([])

async function load() {
  settings.value = await api.webSearch()
}
onMounted(load)

async function saveKey() {
  busy.value = 'save'
  try {
    settings.value = await api.saveGoogleKey(key.value.trim())
    key.value = ''
    notify('SerpAPI key saved. Google is now the fallback search engine.')
  } catch (error) {
    notify(String(error))
  }
  busy.value = ''
}

async function removeKey() {
  busy.value = 'remove'
  try {
    await api.deleteGoogleKey()
    settings.value = await api.webSearch()
    notify('SerpAPI key removed.')
  } catch (error) {
    notify(String(error))
  }
  busy.value = ''
}

async function test() {
  busy.value = 'test'
  report.value = []
  try {
    report.value = (await api.testWebSearch()).results
  } catch (error) {
    notify(String(error))
  }
  busy.value = ''
}
</script>

<template>
  <section class="web in-settings">
    <h2>Web Search</h2>
    <p class="intro">Chats search the web on their own when a question needs current information. Engines are tried in the order below; a stored key is kept in the operating system credential vault.</p>
    <div class="field">
      <label><Icon name="search" />DuckDuckGo</label>
      <div class="value"><p>Enabled · free, no key needed</p></div>
    </div>
    <div class="field">
      <label><Icon name="providers" />Google via SerpAPI</label>
      <div class="value">
        <template v-if="settings.google.hasKey">
          <p>Saved key {{ settings.google.keyPreview }}</p>
          <button class="secondary" :disabled="busy === 'remove'" @click="removeKey">{{ busy === 'remove' ? 'Removing…' : 'Remove key' }}</button>
        </template>
        <form v-else class="key-form" @submit.prevent="saveKey">
          <input v-model="key" type="password" autocomplete="off" placeholder="SerpAPI key" aria-label="SerpAPI key" :disabled="busy === 'save'">
          <button class="primary" :disabled="key.trim().length < 8 || busy === 'save'">{{ busy === 'save' ? 'Verifying…' : 'Save and verify' }}</button>
        </form>
      </div>
    </div>
    <div class="field">
      <label><Icon name="check" />Connection</label>
      <div class="value">
        <button class="secondary" :disabled="busy !== ''" @click="test">{{ busy === 'test' ? 'Testing…' : 'Test engines' }}</button>
        <ul v-if="report.length" class="report">
          <li v-for="item in report" :key="item.name">
            <Icon :name="item.ok ? 'success' : 'error'" />{{ item.name }} · {{ item.ok ? item.count + ' results' : item.error }}
          </li>
        </ul>
      </div>
    </div>
  </section>
</template>

<style scoped>
.web { overflow: auto; margin: 0 auto; width: min(100%, 960px); padding: 36px clamp(24px, 5vw, 64px) }
.in-settings h2 { margin: 0 0 10px; font-size: 26px; letter-spacing: -.6px; font-weight: 600 }
.intro { margin: 0 0 10px; color: var(--muted); font-size: 14px; line-height: 1.6; max-width: 70ch }
.field { display: grid; grid-template-columns: 1fr minmax(0, 56%); align-items: center; gap: 16px; padding: 22px 0; border-bottom: 1px solid var(--line) }
.field label { display: flex; align-items: center; gap: 10px; margin: 0 }
.value { display: flex; flex-direction: column; gap: 10px; min-width: 0 }
.value p { margin: 0; font-size: 14px; color: #455873 }
.key-form { display: flex; gap: 8px; min-width: 0 }
.key-form input { flex: 1; min-width: 0; min-height: 40px; border: 1px solid var(--line); border-radius: 10px; padding: 0 12px; font: inherit; background: white }
button.secondary { min-height: 38px; padding: 0 14px; border-radius: 10px; border: 1px solid var(--line); background: white; width: fit-content }
button.primary { min-height: 40px; padding: 0 16px; border-radius: 10px; border: 0; background: #165dce; color: white; font-weight: 600 }
button:disabled { opacity: .6 }
.report { list-style: none; margin: 0; padding: 0; display: flex; flex-direction: column; gap: 6px; font-size: 14px }
.report li { display: flex; align-items: center; gap: 8px; overflow-wrap: anywhere }
@media(max-width: 660px) {
  .web { padding: 24px 16px }
  .field { grid-template-columns: 1fr; gap: 10px; padding: 16px 0 }
  .key-form { flex-direction: column }
}
</style>
