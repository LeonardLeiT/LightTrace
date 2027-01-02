<script setup lang="ts">
import { useRouter } from 'vue-router'
import WorkspaceLayout from '../../components/WorkspaceLayout.vue'
import Icon from '../../components/Icon.vue'
import { config, chatModels } from '../../services/modelConfig'


const router = useRouter()
const previous = router.options.history.state.returnTo
const returnTo = typeof previous === 'string' && router.resolve(previous).meta.workspace ? previous : '/'
const sections = [
  { path: '/settings/providers', label: 'Model Providers', icon: 'providers' },
  { path: '/settings/default-models', label: 'Default Models', icon: 'lattice' },
  { path: '/settings/web-search', label: 'Web Search', icon: 'search' },
] as const
</script>

<template>
  <WorkspaceLayout>
    <template #sidebar="{ close }">
      <nav aria-label="Settings">
        <h1>Settings</h1>
        <RouterLink v-for="section in sections" :key="section.path" :to="{ path: section.path, state: { returnTo } }" @click="close">
          <Icon :name="section.icon" />{{ section.label }}
        </RouterLink>
      </nav>
    </template>
    <template #footer>
      <button @click="router.push(returnTo)">
        <Icon name="back" />Back
      </button>
    </template>
    <main class="config-view">
      <p v-if="!config.defaultModel" class="notice" role="status">
        <template v-if="chatModels.length">Choose a default assistant model to return to your workspace.</template>
        <template v-else>Enable a chat model to return to your workspace.</template>
      </p>
      <RouterView />
    </main>
  </WorkspaceLayout>
</template>

<style scoped>
h1 { font-size: 20px; font-weight: 600; margin: 12px 12px 16px }
main { min-width: 0; min-height: 0; flex: 1; display: flex; flex-direction: column; overflow: auto }
.notice { margin: 0; padding: 12px 24px; color: #815717; background: #fff8e8 }
@media(max-width:800px) {
  main { padding-bottom: env(safe-area-inset-bottom) }
}
</style>
