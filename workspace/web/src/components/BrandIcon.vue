<script setup lang="ts">
import { computed, ref } from 'vue'
import { defaultHosts } from '../services/modelConfig'
import type { Provider } from '../services/api'

const props = defineProps<{provider: Provider, modelId?: string}>()
const brands = {
  deepseek: /^deepseek/,
  kimi: /^(kimi|moonshot)/,
  zhipu: /^(glm|zhipu|chatglm)/,
  minimax: /^minimax/,
  xiaomimimo: /^(mimo|xiaomi)/,
  stepfun: /^(stepfun|step[-\d])/,
  ling: /^(ling[-.\d]|ring[-.\d]|ming[-.\d])/,
  antgroup: /^(antdigital|antgroup)/,
  teleai: /^(xing[-.\d]|xing$|teleai)/,
  alibabacloud: /^(wan[x.\d-]|fun-asr|cosyvoice|paraformer|text-embedding-v|gte-)/,
  hunyuan: /^(hunyuan|tencent)/,
  doubao: /^(doubao|seedream|seedance|seed-)/,
  baidu: /^(ernie|baidu)/,
  metaai: /^(llama|meta-llama|metaai)/,
  mistral: /^(mistral|mixtral|codestral|pixtral)/,
  spark: /^(spark|iflytek)/,
  cohere: /^(cohere|command-r)/,
  sensenova: /^(sensenova|sensechat)/,
  yi: /^(yi[-.\d]|01-ai)/,
  grok: /^(grok|xai)/,
  jina: /^jina/,
  flux: /^(flux|black-forest-labs)/,
  qwen: /^(qwen|qwq|qvq|tongyi)/,
  baichuan: /^baichuan/,
  anthropic: /^(claude|anthropic)/,
  gemini: /^(gemini|gemma|imagen|veo)/,
  openai: /^(openai|gpt|chatgpt|o[1-9](?:$|[-_.])|dall-e|text-embedding-3)/,
}
const parts = computed(() => props.modelId?.split('/').map(part => part.trim()).filter(Boolean).reverse() ?? [])
const brand = computed(() => {
  if (!props.modelId && defaultHosts.has(props.provider.id)) return props.provider.id
  for (const part of props.modelId ? parts.value : [props.provider.name.trim()]) {
    const match = Object.entries(brands).find(([, pattern]) => pattern.test(part.toLowerCase()))
    if (match) return match[0]
  }
})
const image = computed(() => brand.value
  ? '/assets/providers/' + brand.value + (brand.value === 'teleai' ? '.ico' : '.svg')
  : '')
const failedImage = ref('')
const initial = computed(() => Array.from(parts.value[0] ?? props.provider.name.trim())[0]?.toUpperCase())
</script>
<template>
  <span v-if="image && image !== failedImage" class="icon provider-brand" :class="'provider-brand-' + brand">
    <img :src="image" alt="" width="24" height="24" @error="failedImage = image">
  </span>
  <span v-else class="icon" :class="{'model-initial': modelId}"
    aria-hidden="true">{{ initial }}</span>
</template>

<style scoped>
.icon { width: 27px; height: 27px; display: grid; place-items: center; border-radius: 8px; background: #54779c; color: white; font-size: 12px; font-weight: 700; flex-shrink: 0 }
.model-initial { background: #e9eef6; color: #425675; border-radius: 50%; line-height: 1 }
.icon.provider-brand { overflow: hidden; border: 0; background-color: #f4f5f7; }
.icon.provider-brand img { display: block; object-fit: contain; width: 72%; height: 72%; }
.icon.provider-brand-deepseek { background: #5068ff; }
.icon.provider-brand-deepseek img { filter: brightness(0) invert(1); width: 80%; height: 80%; }
.icon.provider-brand-qwen { background: #f1eeff; }
.icon.provider-brand-siliconflow { background: #f1ebff; }
.icon.provider-brand-baichuan { background: #fff2e4; }
.icon.provider-brand-anthropic { background: #d6ad8d; }
.icon.provider-brand-gemini { background: #f1f6ff; }
.icon.provider-brand-openai { background: #f4f4f4; }
</style>
