<script setup lang="ts">
import {
  Activity, ArrowLeft, ArrowRight, ArrowUpRight, Atom, Box, Check, ChevronDown,
  CircleAlert, CircleCheck, Eye, EyeOff, Inbox, Pencil, Plus, RefreshCw,
  RotateCcw, Search, Waves, X, Settings, Cloud, MessageSquare, Layers, BookOpen, LayoutGrid,
  PanelLeft, Folder, FolderOpen, ArrowUp, Library, Trash2, Paperclip, FileText, ListChecks, Square,
  Copy, Share, ChevronLeft, ChevronRight,
} from '@lucide/vue'

const icons = {
  back: ArrowLeft,
  forward: ArrowRight,
  external: ArrowUpRight,
  search: Search,
  sync: RefreshCw,
  restore: RotateCcw,
  edit: Pencil,
  plus: Plus,
  close: X,
  chevron: ChevronDown,
  eye: Eye,
  eyeOff: EyeOff,
  pulse: Activity,
  check: Check,
  success: CircleCheck,
  error: CircleAlert,
  box: Inbox,
  lattice: Box,
  orbit: Atom,
  motion: Waves,
  settings: Settings,
  providers: Cloud,
  assistant: MessageSquare,
  embedding: Layers,
  docs: BookOpen,
  square: LayoutGrid,
  sidebar: PanelLeft,
  project: Folder,
  selectedProject: FolderOpen,
  send: ArrowUp,
  library: Library,
  delete: Trash2,
  attach: Paperclip,
  file: FileText,
  listChecks: ListChecks,
  stop: Square,
  copy: Copy,
  refresh: RefreshCw,
  share: Share,
  previous: ChevronLeft,
  next: ChevronRight,
}

defineProps<{ name: keyof typeof icons }>()
</script>

<template>
  <component :is="icons[name]" class="ui-icon" :stroke-width="1.8" aria-hidden="true" />
</template>

<style scoped>
.ui-icon { width: 18px; height: 18px; display: inline-block; vertical-align: middle; flex-shrink: 0 }
</style>
