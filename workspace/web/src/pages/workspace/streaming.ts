import { ref } from 'vue'
import { api, ApiError, type Attachment, type Chat, type ChatSummary, type MessageEvent, type RunningTool } from '../../services/api'
import { describe, notify } from '../../services/notifications'
import { generating, loadConversation, opened, store, storeSummary, thoughts } from './store'

// The replies being streamed, one per chat, so that several chats can generate
// at once and a chat keeps its progress while another one is open.
export interface PendingReply {
  chat: string
  text: string
  thought: string
  thoughtStart: number
  thoughtEnd: number | null
  running: RunningTool[]
}
export const pendingReplies = ref(new Map<string, PendingReply>())

// Browsers keep about six connections to one site; each reply holds one, so
// the number generated at the same time is limited to leave room for the rest.
export const MAX_STREAMS = 3

const LIMIT_NOTICE = `Up to ${MAX_STREAMS} replies can be generated at the same time. Wait for one to finish or stop it.`

function beginReply(chatId: string) {
  if (pendingReplies.value.has(chatId)) return
  pendingReplies.value.set(chatId, { chat: chatId, text: '', thought: '', thoughtStart: 0, thoughtEnd: null, running: [] })
}

// Text arrives faster than the page can draw it. New pieces are collected
// outside the reactive state and moved into it once per animation frame.
const incoming = new Map<string, { text: string, thought: string }>()
let flushQueued = false
function stage(chatId: string, kind: 'text' | 'thought', piece: string) {
  let buffer = incoming.get(chatId)
  if (!buffer) {
    buffer = { text: '', thought: '' }
    incoming.set(chatId, buffer)
  }
  buffer[kind] += piece
  if (!flushQueued) {
    flushQueued = true
    requestAnimationFrame(flush)
  }
}
function flush() {
  flushQueued = false
  for (const [chatId, buffer] of incoming) {
    const state = pendingReplies.value.get(chatId)
    if (state && (buffer.text || buffer.thought)) {
      if (buffer.thought) {
        state.thought += buffer.thought
        if (!state.thoughtStart) state.thoughtStart = Date.now()
        if (state.thoughtEnd !== null) {
          state.thoughtStart += Date.now() - state.thoughtEnd
          state.thoughtEnd = null
        }
      }
      if (buffer.text && state.thought && state.thoughtEnd === null) state.thoughtEnd = Date.now()
      state.text += buffer.text
    }
    incoming.delete(chatId)
  }
}

// Chats whose reply was asked to stop; repeated presses are ignored until that reply ends.
const stops = new Set<string>()

// A replay can include entries already present in the loaded snapshot.
function mergeEntries(chat: ChatSummary, incoming: Chat['entries']) {
  const current = opened.value.get(chat.id) ?? { ...chat, entries: [] }
  const ids = new Set(current.entries.map(entry => entry.id))
  const added = incoming.filter(entry => !ids.has(entry.id))
  const last = added.at(-1)
  if (!last) return current
  const updated = {
    ...current, entries: [...current.entries, ...added], head: last.id, updated_at: last.at,
  }
  store(updated)
  return updated
}

// Applies one streamed event to the shared state of the chat it belongs to.
function handleEvent(chat: ChatSummary, event: MessageEvent) {
  const state = pendingReplies.value.get(chat.id)
  if (event.type === 'user') {
    mergeEntries(chat, [event.entry])
  } else if (event.type === 'thought') {
    if (state) stage(chat.id, 'thought', event.text)
  } else if (event.type === 'delta') {
    if (state) stage(chat.id, 'text', event.text)
  } else if (event.type === 'tool_start') {
    if (!state) return
    state.running.push({ call_id: event.call_id, name: event.name, arguments: event.arguments })
    if (state.thought && state.thoughtEnd === null) state.thoughtEnd = Date.now()
  } else if (event.type === 'step') {
    flush()
    mergeEntries(chat, event.entries)
    if (state) { state.running = []; state.text = '' }
  } else if (event.type === 'error') {
    flush()
    notify(event.message)
  } else if (event.type === 'chat') {
    store(event.chat)
  } else {
    flush()
    if (state?.thought) {
      const answer = [...event.chat.entries].reverse().find(entry => entry.type === 'message' && entry.role === 'assistant')
      if (answer) thoughts.set(answer.id, { text: state.thought, seconds: Math.max(1, Math.round(((state.thoughtEnd ?? Date.now()) - state.thoughtStart) / 1000)) })
    }
    store(event.chat)
    if (event.type === 'stopped') notify('Response stopped.')
  }
}

type StartStream = (onEvent: (event: MessageEvent) => void) => Promise<void>

// Only replay an existing stream. A dropped POST may already have saved the question.
async function followReply(chat: ChatSummary, start: StartStream, onStored?: (saved: Chat) => void) {
  let frames = 0
  let finished = false
  let accepted = false
  let reconnects = 0
  const onEvent = (event: MessageEvent) => {
    frames++
    if (event.type === 'user' || event.type === 'chat') beginReply(chat.id)
    handleEvent(chat, event)
    if (!accepted && (event.type === 'user' || event.type === 'chat')) {
      accepted = true
      const stored = opened.value.get(chat.id)
      if (stored) onStored?.(stored)
    }
    if (event.type === 'done' || event.type === 'stopped' || event.type === 'error') finished = true
  }

  try {
    for (;;) {
      try {
        if (reconnects) await api.replay(chat, frames, onEvent)
        else await start(onEvent)
      } catch (error) {
        if (finished) return accepted
        if (!reconnects && !chat.generating && error instanceof ApiError && error.status < 500) throw error
      }
      if (finished) return accepted

      const snapshot = await api.chat(chat)
      store(snapshot)
      if (!accepted && snapshot.head !== chat.head) {
        accepted = true
        onStored?.(snapshot)
      }
      if (!snapshot.generating) return accepted
      beginReply(chat.id)
      if (++reconnects > 2) throw new Error('The response was interrupted. Reload to check its progress.')
    }
  } catch (error) {
    notify(describe(error))
    return accepted
  } finally {
    flush()
    pendingReplies.value.delete(chat.id)
    stops.delete(chat.id)
    incoming.delete(chat.id)
  }
}

async function send(
  text: string,
  selection: { kind: 'chat' | 'task', project?: string, model: string, files?: (File | Attachment)[] },
  current?: Chat,
) {
  if (pendingReplies.value.size >= MAX_STREAMS) throw new Error(LIMIT_NOTICE)
  const chat: ChatSummary = current ?? await api.createChat(selection.project, selection.kind)
  if (!current) storeSummary(chat)
  const attachments: { id: string, name: string }[] = []
  for (const file of selection.files ?? []) {
    const {id, name} = file instanceof File ? await api.upload(chat, file) : file
    attachments.push({id, name})
  }
  // Open the chat as soon as the question is stored, while the reply continues.
  return new Promise<Chat | undefined>(resolve => {
    followReply(chat, onEvent => api.streamMessage(chat, text, attachments, selection.model, onEvent), resolve)
      .then(() => resolve(undefined))
  })
}

// Stores the message and starts its reply; resolves to the chat once the message is stored.
export async function addMessage(
  text: string,
  selection: { kind: 'chat' | 'task', project?: string, model: string, files?: (File | Attachment)[] },
  current?: Chat,
) {
  try {
    return await send(text, selection, current)
  } catch (error) {
    notify(describe(error))
    return undefined
  }
}

// Regeneration and edits both start with a snapshot of the new branch.
async function streamBranch(chat: Chat, start: (onEvent: (event: MessageEvent) => void) => Promise<void>) {
  if (pendingReplies.value.has(chat.id)) return false
  if (pendingReplies.value.size >= MAX_STREAMS) {
    notify(LIMIT_NOTICE)
    return false
  }
  return followReply(chat, start)
}

export function regenerate(chat: Chat, model: string) {
  return streamBranch(chat, onEvent => api.streamRegenerate(chat, model, onEvent))
}

// Makes another stored version of a question or answer the one shown.
export async function selectEntry(chat: Chat, id: string): Promise<void> {
  try {
    store(await api.selectEntry(chat, id))
  } catch (error) {
    notify(describe(error))
  }
}

export function editMessage(chat: Chat, id: string, text: string, attachments: { id: string, name: string }[], model: string) {
  return streamBranch(chat, onEvent => api.streamEdit(chat, id, text, attachments, model, onEvent))
}

// Asks the server to stop the reply that is being generated for a chat.
export async function stopReply(chat: Pick<ChatSummary, 'id' | 'project'>): Promise<void> {
  if (stops.has(chat.id)) return
  stops.add(chat.id)
  try {
    await api.stopReply(chat)
  } catch (error) {
    stops.delete(chat.id)
    notify(describe(error))
  }
}

// Replies that were still being generated when the page was closed or reloaded
// continue on the server; attach to them again.
export function resumeGenerating() {
  for (const summary of generating()) {
    beginReply(summary.id)
    loadConversation(summary.id).then(loaded => {
      if (loaded) return followReply(summary, onEvent => api.replay(summary, 0, onEvent))
      pendingReplies.value.delete(summary.id)
    })
  }
}
