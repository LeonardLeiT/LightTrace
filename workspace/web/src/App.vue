<script setup lang="ts">
import { notice } from './services/notifications'
import BrandMark from './components/BrandMark.vue'
import ResourceLinks from './components/ResourceLinks.vue'
</script>
<template>
  <div :class="{'setup-view': $route.meta.setup}">
    <header v-if="$route.meta.setup">
      <BrandMark />
      <ResourceLinks />
    </header>
    <component :is="$route.meta.setup ? 'main' : 'div'" :class="{'config-body': $route.meta.setup}">
      <RouterView />
    </component>
  </div>
  <div v-show="notice" id="toast" role="status">{{ notice }}</div>
</template>

<style scoped>
header {
  min-height: calc(68px + env(safe-area-inset-top));
  flex-shrink: 0;
  display: flex;
  align-items: center;
  gap: 12px;
  padding: env(safe-area-inset-top) 28px 0;
  background: var(--header-gradient);
  border-bottom: 1px solid #dce5f2;
  z-index: 1;
}
#toast { position: fixed; bottom: calc(24px + env(safe-area-inset-bottom)); left: 50%; transform: translateX(-50%); background: #202b3b; color: white; padding: 12px 20px; border-radius: 9px; font-size: 13px; z-index: 20; max-width: 90vw; pointer-events: none }
.setup-view { height: 100dvh; display: flex; flex-direction: column; background: #fff }
.config-body { overflow: hidden; flex: 1; min-height: 0; display: flex; flex-direction: column }
@media(max-width:760px){
  header{padding-inline:16px;gap:12px}
}
@media(max-width:560px){
  header{min-height:calc(56px + env(safe-area-inset-top));padding-inline:12px;gap:6px}
  #toast{bottom:calc(76px + env(safe-area-inset-bottom));width:max-content;text-align:center}
}
@media(max-width:360px){
  header{padding-inline:8px;gap:4px}
}
@media(max-width:800px){
  .setup-view{height:auto;min-height:100dvh}
  .setup-view .config-body{overflow:visible}
}
</style>
