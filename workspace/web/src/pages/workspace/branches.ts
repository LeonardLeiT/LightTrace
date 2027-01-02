import type { Chat, Entry, ToolEntry } from '../../services/api'

export type Item = Entry | ToolEntry

export interface Version {
  index: number
  total: number
  ids: string[]
}

const isQuestion = (entry: Item) => entry.type === 'message' && entry.role === 'user'

// The entries of the branch a chat currently shows, from its first entry to its head.
export function activeEntries(chat: Chat): Item[] {
  const byId = new Map(chat.entries.map(entry => [entry.id, entry]))
  const path: Item[] = []
  const seen = new Set<string>()
  let current = chat.head
  while (current) {
    const entry = byId.get(current)
    if (!entry || seen.has(current)) break
    seen.add(current)
    path.push(entry)
    current = entry.parent ?? ''
  }
  return path.reverse()
}

// Versions of one turn, each named by its first entry: the questions that share
// a branch point, and the answers that share a question. Every entry of an
// answer maps to its version, so the switcher can be placed under the answer.
export function versionsOf(chat: Chat): Map<string, Version> {
  const found = new Map<string, Version>()
  const group = (parent: string, members: Item[], kind: (entry: Item) => boolean) => {
    const ids = chat.entries.filter(entry => (entry.parent ?? '') === parent && kind(entry)).map(entry => entry.id)
    // A version is named by its first entry; the others belong to the same version.
    const index = ids.indexOf(members[0].id)
    if (index < 0) return
    const version: Version = { index: index + 1, total: ids.length, ids }
    members.forEach(member => found.set(member.id, version))
  }
  const path = activeEntries(chat)
  for (let index = 0; index < path.length; index++) {
    const entry = path[index]
    if (!isQuestion(entry)) continue
    group(entry.parent ?? '', [entry], isQuestion)
    const answer: Item[] = []
    for (let later = index + 1; later < path.length && !isQuestion(path[later]); later++) answer.push(path[later])
    if (answer.length) group(entry.id, answer, item => !isQuestion(item))
  }
  return found
}
