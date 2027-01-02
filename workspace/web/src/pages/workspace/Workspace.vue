<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import WorkspaceLayout from '../../components/WorkspaceLayout.vue'
import Dialog from '../../components/Dialog.vue'
import Icon from '../../components/Icon.vue'
import { createWorkspace } from './useWorkspace'
import { conversationsFor, projects, removeChats, renameChat } from './store'
import { pendingReplies } from './streaming'
import { notify } from '../../services/notifications'
import { api, type ChatSummary } from '../../services/api'

const route = useRoute()
const router = useRouter()
const { agents, conversation, opening, project, scope, openProject, explore } = createWorkspace()
const expanded = ref(true)
const tasks = ref(false)
const search = ref('')
const searching = ref(false)
watch(() => route.fullPath, () => { tasks.value = !!route.meta.task }, { immediate: true })
const matches = (text: string) => text.toLowerCase().includes(search.value.trim().toLowerCase())
const scopedChats = computed(() => conversationsFor(project.value?.id))
const results = ref<Set<string> | null>(null)
const term = computed(() => search.value.trim())
// A title or branch change can change which chats match the same search.
const searchVersion = computed(() => term.value
  ? JSON.stringify(scopedChats.value.map(item => [item.id, item.title, item.head]))
  : '')
watch([term, () => project.value?.id, searchVersion], ([query, projectId], previous, onCleanup) => {
  if (!query) {
    results.value = null
    return
  }
  if (query !== previous[0] || projectId !== previous[1]) results.value = new Set()
  const controller = new AbortController()
  const timer = setTimeout(async () => {
    try {
      const response = await api.searchChats(query, projectId, controller.signal)
      if (!controller.signal.aborted) results.value = new Set(response.chats.map(item => item.id))
    } catch {
      if (!controller.signal.aborted) {
        results.value = new Set()
        notify('Could not search chats.')
      }
    }
  }, 200)
  onCleanup(() => {
    clearTimeout(timer)
    controller.abort()
  })
}, { flush: 'sync' })
const conversations = computed(() => scopedChats.value.filter(item =>
  item.kind === (tasks.value ? 'task' : 'chat') && (!results.value || results.value.has(item.id))))
const visibleProjects = computed(() => projects.value.filter(item => matches(item.name)))

// Chats are grouped by their last activity, as ChatGPT and DeepSeek do.
function groupLabel(updatedAt: string) {
  const startOfDay = (daysAgo: number) => { const day = new Date(); day.setHours(0, 0, 0, 0); return day.getTime() - daysAgo * 86_400_000 }
  const time = new Date(updatedAt).getTime()
  if (time >= startOfDay(0)) return 'Today'
  if (time >= startOfDay(1)) return 'Yesterday'
  if (time >= startOfDay(7)) return 'Previous 7 days'
  if (time >= startOfDay(30)) return 'Previous 30 days'
  return new Date(updatedAt).toLocaleDateString('en-US', { month: 'long', year: 'numeric' })
}
const groups = computed(() => {
  const labels = new Map<string, ChatSummary[]>()
  for (const item of conversations.value) {
    const label = search.value.trim() ? '' : groupLabel(item.updated_at)
    labels.set(label, [...(labels.get(label) ?? []), item])
  }
  return Array.from(labels, ([label, items]) => ({ label, items }))
})
function titleOf(item: ChatSummary) {
  return item.title || item.preview || 'Untitled chat'
}

function openChat(projectId = project.value?.id) {
  tasks.value = false
  router.push({ name: 'new-chat', query: { project: projectId || undefined } })
}

// Row menu, rename dialog and delete confirmation.
const menuFor = ref('')
function closeMenus() { menuFor.value = '' }
onMounted(() => document.addEventListener('click', closeMenus))
onBeforeUnmount(() => document.removeEventListener('click', closeMenus))

const renaming = ref<ChatSummary | null>(null)
const renameText = ref('')
const deleting = ref<ChatSummary | null>(null)
const busy = ref(false)

function startRename(item: ChatSummary) {
  renaming.value = item
  renameText.value = item.title
}
async function confirmRename() {
  const item = renaming.value
  const title = renameText.value.trim()
  if (!item || !title || busy.value) return
  busy.value = true
  const ok = await renameChat(item, title)
  busy.value = false
  if (ok) renaming.value = null
}

async function erase(items: ChatSummary[]) {
  busy.value = true
  const currentId = conversation.value?.id
  const removed = await removeChats(items)
  busy.value = false
  if (currentId && removed.has(currentId) && route.params.id === currentId) router.replace({ name: 'new-chat', query: { project: project.value?.id } })
  return removed
}
async function confirmDelete() {
  const item = deleting.value
  if (!item || busy.value || pendingReplies.value.has(item.id)) return
  await erase([item])
  deleting.value = null
}

// Multi-select mode, entered from the toolbar icon or a row menu. Leaving the
// last chat unchecked ends the mode.
const selecting = ref(false)
const selected = ref<Set<string>>(new Set())
const confirmingBulk = ref(false)
watch([() => project.value?.id, tasks, term], () => {
  selecting.value = false
  selected.value = new Set()
  confirmingBulk.value = false
  menuFor.value = ''
})
watch(conversations, items => {
  const visible = new Set(items.map(item => item.id))
  selected.value = new Set([...selected.value].filter(id => visible.has(id)))
})
function toggleSelecting() {
  selecting.value = !selecting.value
  selected.value = new Set()
}
function toggleSelected(id: string) {
  const next = new Set(selected.value)
  if (!next.delete(id)) next.add(id)
  selected.value = next
  if (!next.size) selecting.value = false
}
const selectedChats = computed(() => conversations.value.filter(item => selected.value.has(item.id)))
const blocked = computed(() => selectedChats.value.some(item => pendingReplies.value.has(item.id)))
const blockedHint = 'Stop the response before deleting this chat.'
async function confirmBulkDelete() {
  if (busy.value || blocked.value) return
  const removed = await erase(selectedChats.value)
  confirmingBulk.value = false
  selected.value = new Set([...selected.value].filter(id => !removed.has(id)))
  selecting.value = selected.value.size > 0
}
</script>

<template>
  <WorkspaceLayout :title="route.name === 'agent' ? undefined : project?.name">
    <template #tools>
        <button class="icon" aria-label="Search workspace" @click="searching = !searching; search = ''"><Icon name="search" /></button>
    </template>
    <template #sidebar="{ close }">
      <input v-if="searching" v-model="search" autofocus type="search" placeholder="Search projects and chats…" aria-label="Search projects and chats">
      <button class="new" @click="close(); openChat()"><Icon name="plus" />New Chat</button>
      <nav aria-label="Workspace">
        <button disabled title="Coming soon"><Icon name="library" />Knowledge Base</button>
        <div class="row">
          <button :class="{active: route.name === 'square'}" @click="router.push({name: 'square', query: scope}); close()">
            <Icon name="square" />Agent Square
          </button>
          <button class="icon" aria-label="Toggle agents" :aria-expanded="expanded" @click="expanded = !expanded">
            <Icon name="chevron" :class="{closed: !expanded}" />
          </button>
        </div>
        <div v-if="expanded" class="agents">
          <button v-for="item in agents" :key="item.id" :class="{active: route.params.agentId === item.id}"
            @click="explore(item)">
            <Icon :name="item.icon ?? 'box'" />{{ item.name }}
          </button>
        </div>
      </nav>
      <div v-if="visibleProjects.length || project" class="projects">
        <button v-for="item in visibleProjects" :key="item.id" :class="{active: project?.id === item.id}"
          @click="close(); openProject(item)">
          <Icon :name="project?.id === item.id ? 'selectedProject' : 'project'" /><span>{{ item.name }}</span>
        </button>
        <button v-if="project" @click="openChat('')"><Icon name="assistant" />Personal chats</button>
      </div>
      <div class="tabs">
        <button :class="{selected: !tasks}" @click="tasks = false">Chat</button>
        <button :class="{selected: tasks}" @click="tasks = true">Tasks</button>
      </div>
      <div class="history" :class="{selecting}">
        <div v-if="selecting" class="selection">
          <span aria-live="polite">{{ selected.size ? `${selected.size} ${selected.size === 1 ? 'chat' : 'chats'} selected` : 'Select chats' }}</span>
          <button class="icon" aria-label="Exit selection" title="Exit" @click="toggleSelecting"><Icon name="close" /></button>
        </div>
        <h2 v-if="!groups.length || search.trim()" class="group tools">{{ groups.length ? 'Results' : (tasks ? 'Tasks' : 'Chats') }}
          <button v-if="!selecting" class="icon toggle" aria-label="Multi-select" title="Multi-select" @click="toggleSelecting"><Icon name="listChecks" /></button>
        </h2>
        <template v-for="(group, position) in groups" :key="group.label">
          <h2 v-if="group.label" class="group" :class="{tools: position === 0}">{{ group.label }}
            <button v-if="position === 0 && !selecting" class="icon toggle" aria-label="Multi-select" title="Multi-select" @click="toggleSelecting"><Icon name="listChecks" /></button>
          </h2>
          <div v-for="item in group.items" :key="item.id" class="chat-row" :class="{active: !selecting && conversation?.id === item.id, checked: selected.has(item.id)}">
            <template v-if="selecting">
              <button class="row-select" role="checkbox" :aria-checked="selected.has(item.id)" :aria-label="'Select ' + titleOf(item)" @click="toggleSelected(item.id)">
                <span class="check"><Icon v-if="selected.has(item.id)" name="check" /></span><span>{{ titleOf(item) }}</span>
              </button>
            </template>
            <template v-else>
              <button class="chat" @click="router.push({name: item.kind, params: {id: item.id}})">
                <Icon :name="item.kind === 'task' ? 'square' : 'assistant'" /><span>{{ titleOf(item) }}</span>
                  <span v-if="pendingReplies.has(item.id)" class="generating" title="Generating" aria-label="Generating"></span>
              </button>
              <div class="menu-slot">
                <button class="icon more" aria-label="Chat actions" aria-haspopup="menu" :aria-expanded="menuFor === item.id" @click.stop="menuFor = menuFor === item.id ? '' : item.id"><Icon name="chevron" /></button>
                <div v-if="menuFor === item.id" class="menu" role="menu" @click.stop>
                  <button role="menuitem" @click="startRename(item); menuFor = ''"><Icon name="edit" />Rename</button>
                  <button role="menuitem" class="danger" :disabled="pendingReplies.has(item.id)" :title="pendingReplies.has(item.id) ? blockedHint : undefined" @click="deleting = item; menuFor = ''"><Icon name="delete" />Delete</button>
                </div>
              </div>
            </template>
          </div>
        </template>
        <p v-if="!conversations.length">{{ search ? 'No matches' : tasks ? 'No tasks yet' : 'No chats yet' }}</p>
      </div>
      <div v-if="selecting" class="bulk">
        <span v-if="blocked" role="status">Stop selected responses before deleting.</span>
        <button class="danger" :disabled="!selected.size || busy || blocked" @click="confirmingBulk = true"><Icon name="delete" />Delete</button>
      </div>
    </template>
    <template #footer>
        <button @click="router.push({path: '/settings/providers', state: {returnTo: route.fullPath}})">
          <Icon name="settings" />Settings
        </button>
    </template>
    <div class="content">
      <!-- The page of a chat is created once its entries have loaded, so it never opens as an empty chat. -->
      <RouterView v-slot="{ Component }">
        <div v-if="opening" class="opening" aria-busy="true"></div>
        <component :is="Component" v-else :key="conversation ? conversation.id : 'new:' + (project?.id ?? '')" />
      </RouterView>
    </div>
    <Dialog v-if="renaming" title="Rename chat" @close="renaming = null">
      <form @submit.prevent="confirmRename">
        <label for="rename-title">Title</label>
        <input id="rename-title" v-model="renameText" autofocus maxlength="200" required>
        <div class="dialog-footer">
          <button type="button" @click="renaming = null">Cancel</button>
          <button class="primary" :disabled="!renameText.trim() || busy">Save</button>
        </div>
      </form>
    </Dialog>
    <Dialog v-if="deleting" title="Delete chat?" @close="deleting = null">
      <p>“{{ titleOf(deleting) }}” and its attachments will be deleted. This cannot be undone.</p>
      <div class="dialog-footer">
        <button type="button" @click="deleting = null">Cancel</button>
        <span v-if="pendingReplies.has(deleting.id)" role="status">{{ blockedHint }}</span>
        <button class="primary" :disabled="busy || pendingReplies.has(deleting.id)" @click="confirmDelete">Delete chat</button>
      </div>
    </Dialog>
    <Dialog v-if="confirmingBulk" :title="`Delete ${selected.size} chats?`" @close="confirmingBulk = false">
      <p>The selected chats and their attachments will be deleted. This cannot be undone.</p>
      <div class="dialog-footer">
        <button type="button" @click="confirmingBulk = false">Cancel</button>
        <span v-if="blocked" role="status">Stop selected responses before deleting.</span>
        <button class="primary" :disabled="busy || blocked" @click="confirmBulkDelete">Delete chats</button>
      </div>
    </Dialog>
  </WorkspaceLayout>
</template>

<style scoped>
.opening { flex: 1 }
.generating { flex: none; width: 7px; height: 7px; margin-left: auto; border-radius: 50%; background: var(--accent); animation: generating 1.2s ease-in-out infinite }
@keyframes generating { 50% { opacity: .25 } }
.row,.tabs { display: flex; align-items: center; gap: 4px }
.content { min-height: 0; overflow: auto; flex: 1; display: flex; flex-direction: column }
.new { background: #165dce; color: white; font-weight: 600; margin: 8px 0 14px; min-height: 44px }
.new:hover:not(:disabled) { background: #114eaf }
.closed { transform: rotate(-90deg) }
.agents { margin: 2px 0 0 16px; padding-left: 8px; border-left: 1px solid #dce4ef }
.agents button { font-size: 14px; min-height: 36px }
.projects { margin-top: 12px; max-height: 24vh; overflow: auto; flex-shrink: 0 }
button span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap }
.tabs { border-bottom: 1px solid var(--line); margin: 12px 0 0 }
.tabs button:not(.icon) { justify-content: center; border-radius: 0; font-size: 14px; color: var(--muted); flex: 1 }
.tabs button.selected { color: var(--accent); box-shadow: inset 0 -2px var(--accent); font-weight: 600 }
.history { flex: 1; min-height: 72px; overflow: auto }
.history p { font-size: 14px; color: var(--muted); margin: 12px }
.selection { position: sticky; top: 0; z-index: 1; display: flex; align-items: center; justify-content: space-between; gap: 8px; padding: 6px 12px; background: #f7f9fc; font-size: 14px; font-weight: 600 }
.selection .icon { width: 28px; min-height: 28px }
.group { display: flex; align-items: center; justify-content: space-between; gap: 8px; min-height: 30px; font-size: 12px; font-weight: 600; color: var(--muted); margin: 6px 6px 0 12px; text-transform: uppercase; letter-spacing: .04em }
.group.tools { margin-top: 2px }
.group .toggle { width: 28px; min-height: 28px; color: #7a8aa0; opacity: 0; transition: opacity .12s }
.history:hover .group .toggle,.group .toggle:focus-visible { opacity: 1 }
.group .toggle:hover { color: var(--accent); background: #e9eff8 }
.chat-row { position: relative; display: flex; align-items: center; gap: 2px; border-radius: var(--radius) }
.chat-row:hover,.chat-row.active { background: #e9eff8 }
.chat-row.active { color: #1457b9; font-weight: 600 }
.chat-row .chat { flex: 1; min-width: 0; min-height: 40px; padding: 8px 12px; display: flex; align-items: center; gap: 10px; border: 0; background: transparent; color: inherit; text-align: left; border-radius: var(--radius) }
.chat-row .row-select { flex: 1; min-width: 0; min-height: 40px; padding: 8px 12px; display: flex; align-items: center; gap: 12px; border: 0; background: transparent; color: inherit; text-align: left; border-radius: var(--radius) }
.chat-row.checked { background: #e4eeff }
.check { flex: none; width: 20px; height: 20px; border: 1.5px solid #b4c0cf; border-radius: 50%; background: white; color: white; display: grid; place-items: center; transition: background .12s, border-color .12s }
.check .ui-icon { width: 13px; height: 13px }
.chat-row:hover .check { border-color: #8fa3bd }
.chat-row.checked .check { border-color: var(--accent); background: var(--accent) }
.menu-slot { position: relative; flex-shrink: 0 }
.menu-slot .more { width: 28px; min-height: 28px; opacity: 0; transform: rotate(-90deg) }
.chat-row:hover .menu-slot .more,.menu-slot .more[aria-expanded="true"],.chat-row:focus-within .menu-slot .more { opacity: 1 }
.menu { position: absolute; right: 6px; top: 32px; z-index: 6; min-width: 150px; padding: 5px; border-radius: 12px; background: white; border: 1px solid var(--line); box-shadow: 0 10px 28px #142b501a }
.menu button { min-height: 34px; font-size: 14px; width: 100%; justify-content: flex-start }
.menu button.danger { color: #b42318 }
.menu button:disabled, .bulk button:disabled { opacity: .5; cursor: not-allowed }
.bulk [role="status"] { font-size: 13px; color: var(--muted) }
.bulk { display: flex; align-items: center; justify-content: flex-end; gap: 8px; padding: 8px 0; border-top: 1px solid var(--line); font-size: 14px; color: var(--muted) }
.bulk button { min-height: 36px; color: #b42318 }
@media(max-width:800px) {
  .menu-slot .more { opacity: 1 }
}
</style>
