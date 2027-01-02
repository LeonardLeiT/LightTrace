<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import Dialog from '../../components/Dialog.vue'
import Icon from '../../components/Icon.vue'
import AgentArt from './AgentArt.vue'
import { useWorkspace } from '../workspace/useWorkspace'
import { addProject, projects } from '../workspace/store'
import { api } from '../../services/api'
import { notify } from '../../services/notifications'

const { agents, error, scope, openProject } = useWorkspace()
const route = useRoute()
const router = useRouter()
const agent = computed(() => agents.value.find(item => item.id === route.params.agentId))
const agentProjects = computed(() => projects.value.filter(item => item.agent === agent.value?.id))
const workflows = computed(() => agent.value?.workflows ?? [])
const creating = ref(false)
const saving = ref(false)
const name = ref('')

function closeDialog() {
  creating.value = false
  name.value = ''
}
watch(() => route.params.agentId, closeDialog)

async function createProject() {
  const title = name.value.trim()
  if (!title || !agent.value || saving.value) return
  saving.value = true
  try {
    const project = await api.createProject(title, agent.value.id)
    addProject(project)
    closeDialog()
    openProject(project)
  } catch (error) {
    notify(String(error))
  }
  saving.value = false
}
</script>

<template>
  <main class="detail">
    <button class="link" @click="router.push({name: 'square', query: scope})"><Icon name="back" />Agent Square</button>
    <template v-if="agent">
      <header class="intro">
        <div>
          <h1>{{ agent.name }}</h1>
          <p>{{ agent.description }}</p>
        </div>
        <AgentArt :agent="agent" />
      </header>
      <section v-if="workflows.length" class="workflows" aria-labelledby="workflows-title">
        <h2 id="workflows-title">Workflows</h2>
        <ol>
          <li v-for="flow in workflows" :key="flow">{{ flow }}</li>
        </ol>
      </section>
      <section aria-labelledby="projects-title">
        <h2 id="projects-title">Projects <span>{{ agentProjects.length }}</span></h2>
        <div class="project-grid">
          <button v-for="item in agentProjects" :key="item.id" class="project-card" :title="item.name" @click="openProject(item)">
            <Icon name="project" />
            <span>{{ item.name }}</span>
            <Icon name="forward" />
          </button>
          <button class="project-card create" @click="creating = true">
            <Icon name="plus" />
            <span>Create project</span>
          </button>
        </div>
      </section>
    </template>
    <p v-else-if="error || agents.length">{{ error || 'Agent not found.' }}</p>
    <Dialog v-if="creating && agent" :title="'Create project · ' + agent.name" @close="closeDialog">
      <form @submit.prevent="createProject">
        <label for="project-name">Project name</label>
        <input id="project-name" v-model="name" autofocus maxlength="100" placeholder="Enter project name">
        <div class="dialog-footer">
          <button type="button" @click="closeDialog">Cancel</button>
          <button class="primary" :disabled="!name.trim() || saving">{{ saving ? 'Creating…' : 'Create' }}</button>
        </div>
      </form>
    </Dialog>
  </main>
</template>

<style scoped>
.detail { container-type: inline-size; width: min(1124px, 100%); padding: clamp(28px, 5vh, 54px) 32px; margin: 0 auto }
.link { font-size: 14px; color: var(--muted) }
.link:hover:not(:disabled) { color: var(--accent) }
.intro { display: grid; grid-template-columns: 1fr 42%; align-items: center; margin: 20px 0 36px; overflow: hidden; background: #f4f8ff; border-radius: 20px }
.intro > div:first-child { padding: 28px 0 28px 36px }
.intro .art { width: 100%; align-self: stretch; mask-image: linear-gradient(90deg, transparent, black 25%) }
h1 { margin: 0 0 10px; font-size: clamp(28px, 3vw, 36px); font-weight: 650; letter-spacing: -.04em }
p { margin: 0; color: #455873; line-height: 1.6; max-width: 48ch }
h2 { display: flex; align-items: center; gap: 10px; font-size: 21px; font-weight: 600; letter-spacing: -.025em; margin: 0 0 18px }
h2 span { border-radius: 12px; color: var(--muted); background: var(--surface); font-size: 13px; padding: 3px 9px; font-weight: 500 }
.workflows { margin-bottom: 36px }
.workflows ol { margin: 0; padding-left: 22px; color: #455873; font-size: 15px; line-height: 1.7 }
.workflows li::marker { color: var(--accent); font-weight: 600 }
.project-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(min(100%, 240px), 1fr)); gap: 20px }
.project-card {
  position: relative;
  min-height: 142px;
  padding: 22px;
  flex-direction: column;
  align-items: flex-start;
  justify-content: space-between;
  gap: 16px;
  border: 1px solid #dce5f1;
  border-radius: 16px;
  background: white;
  box-shadow: 0 3px 12px #193f740a;
  text-align: left;
  font-size: 17px;
  font-weight: 600;
}
.project-card span { display: -webkit-box; -webkit-box-orient: vertical; -webkit-line-clamp: 2; overflow: hidden; overflow-wrap: anywhere }
.project-card .ui-icon:first-child { color: var(--accent); width: 40px; height: 40px; padding: 9px; border-radius: 12px; background: var(--tint) }
.project-card .ui-icon:last-child { position: absolute; right: 20px; top: 32px; color: var(--muted) }
.project-card.create { align-items: center; justify-content: center; gap: 10px; border: 1px dashed #a3bfdf; background: #f8fbff; color: var(--accent); font-size: 15px; box-shadow: none }
.project-card.create .ui-icon { border-radius: 50%; background: #e6f1ff }
.project-card:hover:not(:disabled) { border-color: #8fb6e8; background: #f7faff }
.project-card:hover .ui-icon:last-child { color: var(--accent) }
@container(max-width:680px) {
  .intro { grid-template-columns: 1fr 32%; margin-bottom: 28px }
  .intro > div:first-child { padding: 24px 0 24px 24px }
}
@media(max-width:560px) {
  .detail { padding: 12px 16px 24px }
  .intro { display: flex; flex-direction: column-reverse; margin: 16px 0 24px; border-radius: 16px }
  .intro > div:first-child { padding: 18px 20px 22px; width: 100% }
  .intro .art { mask-image: none }
  .workflows { margin-bottom: 24px }
  .project-grid { gap: 12px }
  h2 { font-size: 18px; margin-bottom: 12px }
  .project-card, .project-card.create { min-height: 76px; padding: 16px; flex-direction: row; justify-content: flex-start; align-items: center; font-size: 16px }
  .project-card .ui-icon:last-child { position: static; margin-left: auto }
}
</style>
