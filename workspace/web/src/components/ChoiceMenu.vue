<script setup lang="ts">
import { computed, ref, useId } from 'vue'
import BrandIcon from './BrandIcon.vue'
import Icon from './Icon.vue'
import type { Provider } from '../services/api'

interface Option {
  value: string
  name: string
  modelId?: string
  provider?: Provider
}
const props = defineProps<{
  modelValue: string
  options: Option[]
  label: string
  placeholder: string
  folder?: boolean
  disabled?: boolean
}>()
const emit = defineEmits<{ 'update:modelValue': [value: string] }>()
const id = useId()
const selected = computed(() => props.options.find(item => item.value === props.modelValue))
const trigger = ref<HTMLButtonElement>()
const menu = ref<HTMLDivElement>()
const projectNameLimit = 20
const segmenter = new Intl.Segmenter(undefined, { granularity: 'grapheme' })

function displayName(item: Option) {
  if (!props.folder) return item.modelId ?? item.name
  const characters = Array.from(segmenter.segment(item.name), part => part.segment)
  return characters.length > projectNameLimit
    ? characters.slice(0, projectNameLimit).join('') + '...'
    : item.name
}

function positionMenu() {
  if (!trigger.value || !menu.value) return
  const rect = trigger.value.getBoundingClientRect()
  const width = Math.min(Math.max(rect.width, props.folder ? 240 : 286), window.innerWidth - 24)
  const below = window.innerHeight - rect.bottom - 20
  const above = rect.top - 20
  const openAbove = below < 220 && above > below
  Object.assign(menu.value.style, {
    width: width + 'px',
    left: Math.max(12, props.folder ? Math.min(rect.left, window.innerWidth - width - 12) : rect.right - width) + 'px',
    top: openAbove ? 'auto' : rect.bottom + 8 + 'px',
    bottom: openAbove ? window.innerHeight - rect.top + 8 + 'px' : 'auto',
    maxHeight: Math.min(320, openAbove ? above : below) + 'px',
  })
}

function moveFocus(event: KeyboardEvent) {
  if (!menu.value || !['ArrowDown', 'ArrowUp', 'Home', 'End'].includes(event.key)) return
  event.preventDefault()
  const options = Array.from(menu.value.querySelectorAll('button'))
  const index = options.indexOf(document.activeElement as HTMLButtonElement)
  const next = event.key === 'Home' ? 0 : event.key === 'End' ? options.length - 1
    : index + (event.key === 'ArrowDown' ? 1 : -1)
  options[Math.max(0, Math.min(next, options.length - 1))]?.focus()
}

function choose(value: string) {
  emit('update:modelValue', value)
  menu.value?.hidePopover()
  trigger.value?.focus()
}
</script>

<template>
  <button v-bind="$attrs" ref="trigger" type="button" class="choice" :popovertarget="id" :aria-label="label"
    :disabled="disabled || !options.length" :title="selected?.name" @click="positionMenu">
    <Icon v-if="folder" name="project" />
    <BrandIcon v-else-if="selected?.provider" :provider="selected.provider" :model-id="selected.modelId" />
    <span>{{ selected ? displayName(selected) : placeholder }}</span>
    <Icon v-if="!disabled" name="chevron" />
  </button>
  <div ref="menu" :id="id" class="choices" popover="auto" role="group" :aria-label="label" @keydown="moveFocus">
    <button v-for="item in options" :key="item.value" type="button" :aria-pressed="item.value === modelValue"
      :title="folder ? item.name : undefined" :aria-label="folder ? item.name : undefined"
      :autofocus="item.value === modelValue" @click="choose(item.value)">
      <Icon v-if="folder" name="project" />
      <BrandIcon v-else-if="item.provider" :provider="item.provider" :model-id="item.modelId" />
      <span class="name">{{ displayName(item) }}<small v-if="item.provider">{{ item.provider.name }}</small></span>
      <Icon v-if="item.value === modelValue" name="check" />
    </button>
  </div>
</template>

<style scoped>
.choice { min-width: 0; padding: 7px 9px; border: 0; font-size: 13px; font-weight: 500; color: #34455c; background: transparent; gap: 6px }
.choice:hover:not(:disabled),.choice:focus-visible,.choice:has(+ :popover-open) { background: #eff4fc }
.choice span { overflow: hidden; text-overflow: ellipsis; white-space: nowrap }
.choice .ui-icon:last-child { width: 14px; height: 14px }
.icon { width: 19px; height: 19px; border-radius: 50%; flex-shrink: 0; font-size: 11px }
.choices { margin: 0; padding: 5px; border: 1px solid var(--line); border-radius: 12px; box-shadow: 0 10px 28px #142b501a,0 2px 6px #142b5008; color: var(--ink); overflow: auto; overscroll-behavior: contain }
.choices button { display: flex; align-items: center; gap: 9px; width: 100%; min-height: 38px; border: 0; border-radius: 8px; padding: 7px 10px; text-align: left; font-size: 13px; line-height: 1.35 }
.choices .icon { width: 22px; height: 22px }
.choices .ui-icon { width: 16px; height: 16px }
.choices .name { flex: 1; min-width: 0; overflow-wrap: anywhere; font-weight: 500 }
.choices small { display: block; font-size: 12px; margin-top: 2px; color: var(--muted); font-weight: 400 }
.choices button[aria-pressed="true"] { color: #1457b9; background: #edf4ff }
.choices button:focus-visible { outline-offset: -2px }
</style>
