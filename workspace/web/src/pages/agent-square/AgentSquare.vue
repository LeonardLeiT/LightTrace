<script setup lang="ts">
import { computed, ref } from 'vue'
import Icon from '../../components/Icon.vue'
import AgentArt from './AgentArt.vue'
import { useWorkspace } from '../workspace/useWorkspace'

const { agents, error, explore } = useWorkspace()

const search = ref('')
const searchField = ref<HTMLInputElement>()
const filtered = computed(() => {
  const query = search.value.trim().toLowerCase()
  return agents.value.filter(agent =>
    [agent.id, agent.name, agent.description, agent.keywords].join(' ').toLowerCase().includes(query))
})
</script>
<template>
  <main class="square">
    <div class="square-top">
      <h1>Agent Square</h1>
      <div class="search-field">
        <Icon name="search" />
        <input ref="searchField" v-model="search" id="agent-search" placeholder="Search agents…" aria-label="Search agents" @keydown.esc="search = ''">
        <button v-if="search" aria-label="Clear search" @click="search = ''; searchField?.focus()">
          <Icon name="close" />
        </button>
      </div>
    </div>
    <p v-if="error" role="alert">{{ error }}</p>
    <p v-else-if="search.trim() && !filtered.length" class="empty">No matching agents.</p>
    <div v-else class="cards">
      <article v-for="agent in filtered" :key="agent.id" class="card">
        <AgentArt :agent="agent" />
        <div class="card-body">
          <h2>{{ agent.name }}</h2>
          <p>{{ agent.description }}</p>
          <div class="card-foot">
            <span>{{ agent.status === 'reserved' ? 'Coming later' : agent.status === 'planned' ? 'In development' : agent.status }}</span>
            <button :aria-label="'Explore ' + agent.name" @click="explore(agent)">Explore <Icon name="forward" /></button>
          </div>
        </div>
      </article>
    </div>
  </main>
</template>

<style scoped>
.square {
  container-type: inline-size;
  flex: 1;
  padding: clamp(36px, 6vh, 64px) max(28px, (100% - 1124px) / 2) 56px;
}
.square h1 { font-size: clamp(28px, 3vw, 36px); letter-spacing: -.045em; margin: 0; font-weight: 650 }
.square-top { display: flex; align-items: center; justify-content: space-between; gap: 16px }
.search-field { width: 310px }
.search-field input { height: 46px; padding-right: 40px; border-radius: 12px; font-size: 15px; border-color: #d2ddeb; box-shadow: 0 2px 6px #1d3e6806 }
.search-field button { position: absolute; top: 6px; right: 6px; width: 32px; height: 32px; padding: 0; border: 0; color: var(--muted) }
.empty { color: var(--muted); margin: 48px 0 }
.cards { display: grid; grid-template-columns: repeat(3,minmax(0,1fr)); gap: 24px; margin-top: 36px }
.card { position: relative; border: 1px solid #dce5f1; background: white; border-radius: 18px; overflow: hidden; display: flex; flex-direction: column; box-shadow: 0 6px 20px #193f7410, 0 2px 4px #183c6306 }
.card-body { display: flex; flex: 1; flex-direction: column; padding: 26px 26px 20px }
.card h2 { font-size: 23px; font-weight: 600; letter-spacing: -.03em; margin: 0 0 10px }
.card p { color: #53647b; line-height: 1.6; margin: 0 0 26px }
.card-foot { margin-top: auto; display: flex; justify-content: space-between; align-items: center; gap: 8px; font-size: 14px; color: var(--muted); min-height: 54px; border-top: 1px solid #ebeff5; padding-top: 16px }
.card-foot button { color: white; font-weight: 600; border: 0; padding: 9px 15px; background: var(--ink); border-radius: 10px }
.card-foot button::after { content: ''; position: absolute; inset: 0 }
.card:hover button, .card:focus-within button { background: #174a8c }
.card:hover, .card:focus-within { border-color: #92b9e4; box-shadow: 0 12px 28px #183f7420 }
.card:focus-within { outline: 2px solid var(--accent); outline-offset: 3px }
@container(max-width:900px){
  .square{padding:36px 20px}
  .cards{gap:16px;margin-top:24px}
  .card-body{padding:18px 16px 12px}
  .card h2{font-size:20px}
  .card p{font-size:15px;margin-bottom:16px}
  .card-foot{font-size:13px}
  .card-foot button{padding-inline:10px}
}
@container(max-width:680px){
  .cards{grid-template-columns:1fr}
  .card{display:grid;grid-template-columns: minmax(0,31%) minmax(0,1fr)}
  .art{aspect-ratio:auto}
  .card-foot{border:0;padding-top:0;min-height:38px}
  .card-foot button{min-height:40px}
  .card p{margin-bottom:8px}
}
@container(max-width:510px){
  .square-top{display:block}
  .square-top .search-field{margin-top:12px;width:100%}
  .cards{gap:12px;margin-top:18px}
  .square{padding:12px 16px calc(24px + env(safe-area-inset-bottom))}
  .search-field input{font-size:16px}
  .card{border-radius:14px;grid-template-columns: minmax(0,28%) minmax(0,1fr)}
  .card-body{padding:16px 14px 10px}
  .card h2{font-size:18px;margin-bottom:6px}
  .card p{font-size:14px;line-height:1.5}
  .card-foot{font-size:13px;flex-wrap:wrap;gap:0;min-height:30px}
  .card-foot button{gap:6px;padding:8px 12px}
  .search-field button{width:40px;height:40px;top:2px;right:2px}
}
@container(max-width:310px){
  .card{grid-template-columns: 24% minmax(0,1fr)}
  .card-body{padding:12px}
  .card-foot button{font-size:12px}
}
@media (orientation: portrait) and (max-width: 800px) {
  .card-foot span { display: none }
  .card-foot { justify-content: flex-end }
}
</style>
