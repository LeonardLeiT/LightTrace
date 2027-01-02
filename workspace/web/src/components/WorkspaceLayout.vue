<script setup lang="ts">
import { ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import Icon from './Icon.vue'
import BrandMark from './BrandMark.vue'
import ResourceLinks from './ResourceLinks.vue'

defineProps<{ title?: string }>()
const collapsed = ref(false)
const drawer = ref(false)
const route = useRoute()
watch(() => route.fullPath, () => { drawer.value = false })
</script>

<template>
  <div class="workspace" :class="{collapsed, drawer}" @keydown.esc="drawer = false">
    <button v-if="drawer" class="overlay" aria-label="Close sidebar" @click="drawer = false"></button>
    <aside>
      <div class="brand">
        <BrandMark />
        <slot name="tools" />
        <button class="icon desktop" aria-label="Collapse sidebar" @click="collapsed = true"><Icon name="sidebar" /></button>
        <button class="icon mobile" aria-label="Close navigation" @click="drawer = false"><Icon name="close" /></button>
      </div>
      <slot name="sidebar" :close="() => drawer = false" />
      <footer>
        <slot name="footer" />
        <ResourceLinks compact />
      </footer>
    </aside>
    <section>
      <div class="bar" :class="{empty: !title}">
        <button class="icon desktop" aria-label="Expand sidebar" @click="collapsed = false"><Icon name="sidebar" /></button>
        <button class="icon mobile" aria-label="Open navigation" @click="drawer = true"><Icon name="sidebar" /></button>
        <span v-if="title">{{ title }}</span>
      </div>
      <slot />
    </section>
  </div>
</template>

<style scoped>
.workspace { height: 100dvh; display: flex; background: white }
aside { flex: 0 0 268px; min-width: 0; display: flex; flex-direction: column; padding: 14px 12px 8px; background: #f7f9fc; border-right: 1px solid var(--line); overflow: auto; font-size: 15px }
.brand,footer,.bar { display: flex; align-items: center; gap: 4px }
.brand { padding: 0 4px; margin-bottom: 18px }
aside :deep(:where(button, nav[aria-label="Settings"] a)),.icon { display: flex; align-items: center; gap: 10px; min-height: 40px; padding: 8px 12px; border: 0; background: transparent; text-align: left; color: #283b54; border-radius: var(--radius) }
aside :deep(button:not(.icon)) { width: 100%; justify-content: flex-start }
aside :deep(:where(button:hover:not(:disabled), nav[aria-label="Settings"] a:hover)),.icon:hover { background: #e9eff8 }
aside :deep(:where(.icon)),.icon { flex: none; width: 34px; min-height: 34px; padding: 0; justify-content: center }
aside :deep(.active),aside :deep(.router-link-active) { color: #1457b9; background: #e4eeff; font-weight: 600 }
footer { border-top: 1px solid var(--line); padding-top: 8px; margin-top: auto }
section { min-width: 0; flex: 1; display: flex; flex-direction: column; overflow: auto; background: white }
.workspace:not(.collapsed) .bar.empty { display: none }
.bar span { overflow: hidden; white-space: nowrap; text-overflow: ellipsis }
.bar { padding: 12px 20px; min-height: 54px; color: #40526b; font-weight: 500; gap: 12px }
.bar .desktop, aside .mobile, .bar .mobile, .collapsed aside { display: none }
.collapsed .bar .desktop { display: flex }
@media(max-width:800px){
  aside,.collapsed aside { display: none; position: fixed; inset: 0 auto 0 0; width: min(288px,90vw); z-index: 5; padding-bottom: env(safe-area-inset-bottom) }
  .drawer aside,aside .mobile,.bar .mobile { display: flex }
  aside .desktop,.collapsed .bar .desktop { display: none }
  .overlay { position: fixed; inset: 0; background: #0b143550; border: 0; border-radius: 0; z-index: 4 }
  .bar, .workspace:not(.collapsed) .bar.empty { display: flex; padding: 8px 12px; min-height: 50px }
}
</style>
