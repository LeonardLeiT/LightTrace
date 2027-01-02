import { reactive } from 'vue'

// Unsaved text and model choices live only for the current application session.
const drafts = new Map<string, { text: string, model: string }>()

export function projectDraft(project: string | undefined, defaultModel: string) {
  const key = project ?? ''
  const existing = drafts.get(key)
  if (existing) return existing
  const draft = reactive({ text: '', model: defaultModel })
  drafts.set(key, draft)
  return draft
}
