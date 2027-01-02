import { computed, ref } from 'vue'
import { api, type Chat, type ChatSummary, type Project } from '../../services/api'
import { describe, notify } from '../../services/notifications'

export type { Project }

// Projects and chat summaries live on the server. This module keeps copies in
// memory so that the sidebar and the router can look things up synchronously.
// The entries of a chat are loaded when it is opened and kept in `opened`.
const workspace = ref<{ projects: Project[], chats: ChatSummary[] }>({ projects: [], chats: [] })
// Chats whose entries are loaded, which are those that are or were open.
export const opened = ref(new Map<string, Chat>())

// The chat model chosen for a conversation is a browser preference.
const models = new Map<string, string>()
try {
  for (const [id, model] of Object.entries<string>(JSON.parse(localStorage.getItem('lighttrace.chatModels') || '{}'))) models.set(id, model)
} catch {
  notify('Could not read the saved model choices.')
}

export async function loadWorkspace() {
  workspace.value = await api.workspace()
}

export const projects = computed(() => workspace.value.projects)

// Chats the server is still generating a reply for, as listed when the workspace loaded.
export function generating() {
  return workspace.value.chats.filter(item => item.generating)
}

export function findProject(id: unknown) {
  return workspace.value.projects.find(project => project.id === id)
}

// The summary of a chat the sidebar lists.
export function findSummary(id: unknown) {
  return workspace.value.chats.find(item => item.id === id)
}

// A chat whose entries are loaded, which is one that is or was open.
export function findConversation(id: unknown) {
  return typeof id === 'string' ? opened.value.get(id) : undefined
}

const loading = new Map<string, Promise<boolean>>()

// The router and the stream reattachment can request the same snapshot together.
export function loadConversation(id: unknown): Promise<boolean> {
  const summary = findSummary(id)
  if (!summary) return Promise.resolve(false)
  if (opened.value.has(summary.id)) return Promise.resolve(true)
  const pending = loading.get(summary.id)
  if (pending) return pending
  const request = api.chat(summary).then(chat => {
    if (!findSummary(chat.id)) return false
    store(chat)
    return true
  }).catch(error => {
    notify(describe(error))
    return false
  }).finally(() => loading.delete(summary.id))
  loading.set(summary.id, request)
  return request
}

export function conversationsFor(project?: string) {
  // The server orders chats by their last activity; keep that order in memory
  // as well, because storing a chat moves it to the front of the local list.
  return workspace.value.chats
    .filter(item => item.project === (project ?? null))
    .sort((a, b) => Date.parse(b.updated_at) - Date.parse(a.updated_at))
}

export function startPage() {
  const { projects, chats } = workspace.value
  if (!projects.length && !chats.length) return '/agent-square'
  return { name: 'new-chat', query: { project: projects[0]?.id } }
}

export function addProject(project: Project) {
  workspace.value.projects = [project, ...workspace.value.projects]
}

// Reasoning shown next to finished answers for this session only; it is not stored.
export const thoughts = new Map<string, { text: string, seconds: number }>()

function summaryOf(chat: Chat): ChatSummary {
  return {
    version: chat.version, id: chat.id, agent: chat.agent, kind: chat.kind, title: chat.title, preview: chat.preview,
    created_at: chat.created_at, updated_at: chat.updated_at, head: chat.head, project: chat.project,
  }
}

// Keeps the sidebar copy of a chat in step with the server.
export function storeSummary(summary: ChatSummary) {
  const project = workspace.value.projects.find(item => item.id === summary.project)
  if (project) {
    project.updated_at = summary.updated_at
    workspace.value.projects = [project, ...workspace.value.projects.filter(item => item.id !== project.id)]
  }
  workspace.value.chats = [summary, ...workspace.value.chats.filter(item => item.id !== summary.id)]
}

// Keeps a loaded chat, with its entries, and its sidebar copy in step with the server.
export function store(chat: Chat) {
  opened.value.set(chat.id, chat)
  storeSummary(summaryOf(chat))
}

function forget(chats: Pick<ChatSummary, 'id'>[]) {
  const ids = new Set(chats.map(item => item.id))
  workspace.value.chats = workspace.value.chats.filter(item => !ids.has(item.id))
  for (const id of ids) {
    for (const entry of opened.value.get(id)?.entries ?? []) thoughts.delete(entry.id)
    opened.value.delete(id)
    models.delete(id)
  }
}

export async function renameChat(chat: Pick<ChatSummary, 'id' | 'project'>, title: string): Promise<boolean> {
  try {
    storeSummary(await api.renameChat(chat, title))
    return true
  } catch (error) {
    notify(describe(error))
    return false
  }
}

// Only successful deletions leave the cache and the current selection.
export async function removeChats(items: Pick<ChatSummary, 'id' | 'project'>[]): Promise<Set<string>> {
  const removed = new Set<string>()
  for (const item of items) {
    try {
      await api.deleteChat(item)
      removed.add(item.id)
      forget([item])
    } catch (error) {
      notify(describe(error))
    }
  }
  if (removed.size) saveModelChoices()
  return removed
}

export function savedModel(id: string) {
  return models.get(id)
}

export function changeModel(id: string, model: string) {
  models.set(id, model)
  saveModelChoices()
}

function saveModelChoices() {
  try {
    localStorage.setItem('lighttrace.chatModels', JSON.stringify(Object.fromEntries(models)))
  } catch {
    notify('Model choice is available for this session only.')
  }
}
