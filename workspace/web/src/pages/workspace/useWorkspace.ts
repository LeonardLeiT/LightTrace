import { computed, inject, onMounted, provide, ref, watch, type InjectionKey } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { api, type Agent } from '../../services/api'
import { findConversation, findProject, findSummary, loadConversation, type Project } from './store'

const key: InjectionKey<ReturnType<typeof createWorkspace>> = Symbol('workspace')

export function createWorkspace() {
  const route = useRoute()
  const router = useRouter()
  const agents = ref<Agent[]>([])
  const error = ref('')
  const conversation = computed(() => findConversation(route.params.id))
  // A listed chat that is being opened: its entries are still loading.
  const opening = computed(() => !!route.params.id && !conversation.value && !!findSummary(route.params.id))
  const scope = computed(() => ({ project: conversation.value?.project ?? findSummary(route.params.id)?.project ?? route.query.project }))
  const project = computed(() => {
    const current = findProject(scope.value.project)
    if (route.name === 'agent' && current?.agent !== route.params.agentId) return undefined
    return current
  })

  // The entries of a chat are loaded the first time its page opens.
  watch(() => route.params.id, id => { loadConversation(id) }, { immediate: true })

  onMounted(async () => {
    try {
      agents.value = await api.agents()
    } catch {
      error.value = 'Could not load the agent registry.'
    }
  })

  function openProject(item: Project, mode: 'new-chat' | 'new-task' = 'new-chat') {
    const destination = { name: mode, query: { project: item.id } }
    if (mode === 'new-task') router.replace(destination)
    else router.push(destination)
    return true
  }

  function explore(item: Agent) {
    router.push({ name: 'agent', params: { agentId: item.id }, query: scope.value })
  }

  const workspace = { agents, error, conversation, opening, project, scope, openProject, explore }
  provide(key, workspace)
  return workspace
}

export function useWorkspace() {
  return inject(key)!
}
