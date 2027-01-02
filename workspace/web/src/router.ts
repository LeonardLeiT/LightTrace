import { createRouter, createWebHistory } from 'vue-router'
import { chatModels, config } from './services/modelConfig'

import Welcome from './pages/welcome/Welcome.vue'
import Providers from './pages/providers/Providers.vue'
import DefaultModels from './pages/default-models/DefaultModels.vue'
import Workspace from './pages/workspace/Workspace.vue'
import AgentSquare from './pages/agent-square/AgentSquare.vue'
import AgentDetail from './pages/agent-square/AgentDetail.vue'
import Chat from './pages/workspace/Chat.vue'
import { findProject, findSummary, startPage } from './pages/workspace/store'
import Settings from './pages/settings/Settings.vue'
import WebSearch from './pages/settings/WebSearch.vue'

const router = createRouter({
  history: createWebHistory(),
  routes: [
    {path: '/', redirect: () => config.value.initialized ? startPage() : '/welcome'},
    {path: '/welcome', component: Welcome, meta: {title: 'Welcome'}},
    {path: '/providers', component: Providers, meta: {title: 'Choose a Provider', setup: true}},
    {path: '/default-models', component: DefaultModels, meta: {title: 'Choose Default Models', setup: true}},
    {
      path: '/', component: Workspace, meta: {workspace: true},
      children: [
        {path: 'agent-square', name: 'square', component: AgentSquare, meta: {title: 'Agent Square'}},
        {path: 'agents/:agentId', name: 'agent', component: AgentDetail, meta: {title: 'Agent'}},
        {path: 'chat/new', name: 'new-chat', component: Chat, meta: {title: 'New Chat'}},
        {path: 'chat/:id', name: 'chat', component: Chat, meta: {title: 'Chat'}},
        {path: 'tasks/new', name: 'new-task', component: Chat, meta: {title: 'New Task', task: true}},
        {path: 'tasks/:id', name: 'task', component: Chat, meta: {title: 'Task', task: true}},
      ],
    },
    {
      path: '/settings',
      component: Settings,
      meta: {settings: true},
      children: [
        {path: '', redirect: '/settings/providers'},
        {path: 'providers', component: Providers, props: {settings: true}, meta: {title: 'Model Providers'}},
        {path: 'default-models', component: DefaultModels, props: {settings: true}, meta: {title: 'Default Models'}},
        {path: 'web-search', component: WebSearch, meta: {title: 'Web Search'}},
      ],
    },
  ],
})
router.beforeEach(to => {
  if (to.path === '/welcome' && config.value.initialized) return startPage()
  if (to.meta.setup && config.value.initialized) return '/settings' + to.path
  if ((to.meta.settings || to.meta.workspace) && !config.value.initialized) return '/welcome'
  if (to.meta.workspace && !config.value.defaultModel) {
    return chatModels.value.length ? '/settings/default-models' : '/settings/providers'
  }
  if (to.meta.workspace && to.params.id) {
    const item = findSummary(to.params.id)
    if (!item) return { name: 'new-chat' }
    const name = item.kind
    if (to.name !== name || Object.keys(to.query).length) return { name, params: { id: item.id } }
  } else if (to.meta.workspace && to.query.project && !findProject(to.query.project)) {
    return { path: to.path }
  }
  if (to.path === '/default-models' && !chatModels.value.length) return '/providers'
})
router.afterEach(to => { document.title = 'LightTrace · ' + (to.meta.settings ? 'Settings · ' : '') + to.meta.title })
export default router
