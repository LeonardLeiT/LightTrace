<script setup lang="ts">
import { computed } from 'vue'
import { config } from '../../../services/modelConfig'
import Icon from '../../../components/Icon.vue'
import BrandIcon from '../../../components/BrandIcon.vue'

const selected = defineModel<string>({ required: true })
const search = defineModel<string>('search', { required: true })
defineEmits<{ add: [] }>()
const providers = computed(() => config.value.providers.filter(item =>
  item.name.toLowerCase().includes(search.value.toLowerCase())))
</script>

<template>
<aside class="sidebar">
  <div class="search-field">
    <Icon name="search" />
    <input v-model="search" placeholder="Search providers…" aria-label="Search providers">
  </div>
  <div id="provider-list">
    <button v-for="item in providers" :key="item.id" class="provider" :class="{selected: item.id === selected}" @click="selected = item.id">
      <BrandIcon :provider="item" /><span>{{ item.name }}</span>
      <span v-if="item.enabled" class="dot" aria-label="Enabled"></span>
    </button>
  </div>
  <button class="add-provider" @click="$emit('add')"><Icon name="plus" />Add Provider</button>
</aside>
</template>

<style scoped>
.sidebar { border-right: 1px solid var(--line); padding: 16px; display: flex; flex-direction: column; min-height: 0; overflow: hidden; background: #fbfcfe }
.search-field { margin-bottom: 10px }
.search-field input { background: white; border-color: var(--line) }
#provider-list { overflow: auto; min-height: 0; margin-bottom: 14px }
.provider { width: 100%; display: flex; align-items: center; gap: 12px; border: 0; text-align: left; padding: 8px 12px; margin-bottom: 4px; min-height: 44px; border-radius: var(--radius); color: #273344; background: transparent }
.provider.selected { background: var(--tint); color: #174f9c; font-weight: 600 }
.provider .dot { margin-left: auto; width: 7px; height: 7px; border-radius: 50%; background: #18ac6b; flex-shrink: 0 }
.provider>span:not(.icon):not(.dot) { overflow: hidden; text-overflow: ellipsis; white-space: nowrap }
.provider .icon { width: 26px; height: 26px; border-radius: 7px; font-size: 13px }
.add-provider { margin-top: auto; min-height: 42px; border-radius: 12px; padding: 8px }
.in-settings .sidebar { background: white }
@media(max-width: 960px) { .provider { padding: 8px } }
@media(max-width: 800px) { .sidebar { display: none } }
</style>
