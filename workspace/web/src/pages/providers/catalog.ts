import type { Kind, Model } from '../../services/api'
export function modelFamily(id: string) {
  const name = id.trim().toLowerCase()
  const slash = name.indexOf('/')
  if (slash > 0) return name.slice(0, slash)
  return name.match(/^[^\s_:\-/]+/)?.[0] || name
}

function isEmbeddingCandidate(name: string, embedding?: boolean | null) {
  if (embedding != null) return embedding
  if (/rerank|ranker/.test(name)) return false
  return /embed|(?:^|[-_.])(?:bge|e5|gte|m3e|mxbai|sbert|stella|instructor|nomic|jina-clip|snowflake-arctic-embed|text2vec|sentence-transformers)(?:$|[-_.\d])/.test(name)
}

export function catalogType(model: Model): Kind {
  if (model.kind) return model.kind
  const name = model.id.toLowerCase().split('/').pop() ?? ''
  if (isEmbeddingCandidate(name, model.capabilities?.embedding)) return 'embedding'
  if (/^(flux|dall-e|imagen|stable-diffusion|sdxl|gpt-image|qwen-image|wanx|seedream|kolors|cogview|z-image|ideogram|recraft)(?:[-_.\d]|$)/.test(name)) return 'image'
  return 'chat'
}
