<script setup lang="ts">
import Icon from './Icon.vue'

defineProps<{ compact?: boolean }>()
const links = [
  { label: 'Docs', url: '' },
  { label: 'GitHub', url: '' },
]
</script>

<template>
  <nav class="resources" :class="{ compact }" aria-label="Resources">
    <a v-for="link in links" :key="link.label" :href="link.url || undefined" :aria-disabled="!link.url"
      :aria-label="link.label" :title="link.label" target="_blank" rel="noopener noreferrer">
      <Icon v-if="link.label === 'Docs'" name="docs" />
      <img v-else src="/assets/github.svg" alt="" width="18" height="18">
      <span v-if="!compact">{{ link.label }}</span>
    </a>
  </nav>
</template>

<style scoped>
.resources { display: flex; align-items: center; gap: 2px }
a { display: inline-flex; align-items: center; justify-content: center; gap: 8px; min-height: 40px; padding: 0 14px; border-radius: 10px; font-size: 15px; font-weight: 500; color: #111827 }
a[aria-disabled="true"] { cursor: default }
a[href]:hover { background: white; color: var(--accent) }
.compact { gap: 4px }
.compact a { width: 34px; min-height: 34px; padding: 0 }
.compact a[aria-disabled="true"] { opacity: .45 }
@media(max-width:760px) {
  span { display: none }
  a { padding-inline: 10px }
}
@media(max-width:560px) {
  .resources:not(.compact) { gap: 0 }
  .resources:not(.compact) a { width: 40px; padding: 0 }
}
</style>
