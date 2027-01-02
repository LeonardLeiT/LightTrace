import { createApp } from 'vue'
import App from './App.vue'
import router from './router'
import { initialize } from './services/modelConfig'
import { loadWorkspace } from './pages/workspace/store'
import { resumeGenerating } from './pages/workspace/streaming'

import './base.css'
import './config.css'

async function start() {
  try {
    await initialize()
    await loadWorkspace()
    resumeGenerating()
    const app = createApp(App).use(router)
    await router.isReady()
    app.mount('#app')
  } catch {
    document.getElementById('app')!.textContent = 'LightTrace could not connect. Start the server with python main.py, then reload this page.'
  }
}
start()
