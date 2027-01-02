export interface Agent {
  id: string
  name: string
  description: string
  status: string
  icon?: 'lattice' | 'orbit' | 'motion'
  keywords?: string
  workflows?: string[]
}

export type Kind = 'chat' | 'embedding' | 'image'
export interface Model {
  id: string
  kind?: Kind
  capabilities?: Record<string, boolean | null>
  capability_source?: string
}
export interface ModelCatalog {
  models: string[]
  details: Model[]
}
export interface ProviderDefinition {
  id: string
  name: string
  host: string
  url?: string
  protocol: 'openai' | 'anthropic' | 'gemini'
}
export interface Provider extends ProviderDefinition {
  enabled: boolean
  hasKey?: boolean
  keyPreview?: string
  models: Model[]
}
export interface Config {
  version: 1
  initialized: boolean
  defaultModel: string
  embeddingModel: string
  providers: Provider[]
}
export interface Project {
  id: string
  name: string
  agent: string
  created_at: string
  updated_at: string
}
export interface Attachment {
  id: string
  type: 'image' | 'text' | 'pdf'
  name: string
  mime_type: string
  size: number
  text_chars: number
  truncated: boolean
}
export interface ProjectFile extends Attachment {
  references: { id: string, title: string, kind: 'chat' | 'task' }[]
}
export interface Entry {
  type: 'message'
  id: string
  role: 'user' | 'assistant'
  content: string
  at: string
  attachments: Attachment[]
  model: string
  citations: { kind: string, id: string, name: string, url?: string }[]
  usage: { input_tokens: number, output_tokens: number } | null
  stopped?: boolean
  parent: string
}
export interface ToolEntry {
  type: 'tool_call'
  id: string
  call_id: string
  name: string
  arguments: Record<string, unknown>
  status: 'ok' | 'error'
  output: string
  sources: { url: string, title: string }[]
  at: string
  parent: string
}
export interface ChatSummary {
  version: 2
  id: string
  agent: string
  kind: 'chat' | 'task'
  title: string
  preview: string
  created_at: string
  updated_at: string
  head: string
  project: string | null
  generating?: boolean
}
export interface Chat extends ChatSummary {
  entries: (Entry | ToolEntry)[]
}
export type RunningTool = { call_id: string, name: string, arguments: Record<string, unknown> }
export type MessageEvent =
  | { type: 'user', entry: Entry }
  | { type: 'chat', chat: Chat }
  | { type: 'thought', text: string }
  | { type: 'delta', text: string }
  | { type: 'tool_start', call_id: string, name: string, arguments: Record<string, unknown> }
  | { type: 'step', entries: (Entry | ToolEntry)[] }
  | { type: 'error', message: string }
  | { type: 'stopped', chat: Chat }
  | { type: 'done', chat: Chat }
export interface WebSearchSettings {
  engines: string[]
  google: { hasKey: boolean, keyPreview: string }
}
export interface EngineReport {
  name: string
  ok: boolean
  count: number
  error: string
}

export class ApiError extends Error {
  constructor(message: string, readonly status: number) {
    super(message)
  }
}

async function stream(path: string, body: object | null, onEvent: (event: MessageEvent) => void) {
  const response = await fetch('/api/' + path, {
    method: body ? 'POST' : 'GET',
    headers: body ? { 'Content-Type': 'application/json' } : undefined,
    body: body ? JSON.stringify(body) : undefined,
  })
  if (!response.ok) return read<never>(response)
  if (!response.body) throw new Error("The response stream is missing.")
  const reader = response.body.getReader()
  const decoder = new TextDecoder()
  let buffer = ''
  for (;;) {
    const { value, done } = await reader.read()
    if (done) return
    buffer += decoder.decode(value, { stream: true })
    let end = buffer.indexOf('\n\n')
    while (end >= 0) {
      const line = buffer.slice(0, end).split('\n').find(item => item.startsWith('data:'))
      buffer = buffer.slice(end + 2)
      if (line) onEvent(JSON.parse(line.slice(5)))
      end = buffer.indexOf('\n\n')
    }
  }
}

async function read<T>(response: Response): Promise<T> {
  const data = response.status === 204 ? undefined : await response.json()
  if (!response.ok) {
    throw new ApiError(typeof data.detail === 'string' ? data.detail : 'Check the model selection and endpoint.', response.status)
  }
  return data as T
}

async function request<T>(path: string, method = 'GET', body?: object, signal?: AbortSignal, replacement?: string): Promise<T> {
  const response = await fetch('/api/' + path, {
    method,
    signal,
    headers: { 'Content-Type': 'application/json', ...(replacement && {'X-Model-Replacement': replacement}) },
    body: JSON.stringify(body),
  })
  return read<T>(response)
}

function chatPath(chat: Pick<Chat, 'id' | 'project'>) {
  return chat.project ? `projects/${chat.project}/chats/${chat.id}` : `chats/${chat.id}`
}

export const api = {
  agents: () => request<Agent[]>('agents'),
  load: () => request<Config & { builtins: ProviderDefinition[] }>('setup'),
  save: (config: Config, replacement?: string) =>
    request<{hasKey: Record<string, boolean>, keyPreview: Record<string, string>}>('model-configs', 'PUT', config, undefined, replacement),
  cancelReplacement: (replacement: string) =>
    request<void>('model-configs/replacement', 'DELETE', undefined, undefined, replacement),
  secret: (provider: Provider, secret: string, include_models: boolean) =>
    request<{hasKey: boolean, keyPreview?: string, catalog?: ModelCatalog, replacement?: string}>(`model-configs/${provider.id}/secret`, 'PUT', {
      host: provider.host, secret, include_models, replacement: !!provider.hasKey,
    }),
  sync: (id: string) =>
    request<ModelCatalog>(`models/${id}/sync`, 'POST'),
  check: (id: string, model: Model, signal: AbortSignal, replacement?: string) =>
    request<{verified: boolean, model: string}>(`models/${id}/check`, 'POST', {model_name: model.id, kind: model.kind, replacement}, signal),
  workspace: () => request<{projects: Project[], chats: ChatSummary[]}>('workspace'),
  chat: (chat: Pick<ChatSummary, 'id' | 'project'>) => request<Chat>(chatPath(chat)),
  searchChats: (term: string, project: string | undefined, signal: AbortSignal) =>
    request<{chats: ChatSummary[]}>(`workspace/search?q=${encodeURIComponent(term)}${project ? `&project=${encodeURIComponent(project)}` : ''}`, 'GET', undefined, signal),
  createProject: (name: string, agent: string) => request<Project>('projects', 'POST', {name, agent}),
  createChat: (project: string | undefined, kind: 'chat' | 'task') =>
    request<ChatSummary>(project ? `projects/${project}/chats` : 'chats', 'POST', {kind}),
  streamMessage: (chat: Pick<ChatSummary, 'id' | 'project'>, content: string, attachments: {id: string, name: string}[], model: string, onEvent: (event: MessageEvent) => void) =>
    stream(`${chatPath(chat)}/messages/stream`, {content, attachments, model}, onEvent),
  streamRegenerate: (chat: Pick<ChatSummary, 'id' | 'project'>, model: string, onEvent: (event: MessageEvent) => void) =>
    stream(`${chatPath(chat)}/regenerate`, {model}, onEvent),
  streamEdit: (chat: Pick<ChatSummary, 'id' | 'project'>, id: string, content: string, attachments: {id: string, name: string}[], model: string, onEvent: (event: MessageEvent) => void) =>
    stream(`${chatPath(chat)}/messages/${id}/edit`, {content, attachments, model}, onEvent),
  selectEntry: (chat: Pick<ChatSummary, 'id' | 'project'>, id: string) => request<Chat>(`${chatPath(chat)}/entries/${id}/select`, 'POST'),
  replay: (chat: Pick<ChatSummary, 'id' | 'project'>, after: number, onEvent: (event: MessageEvent) => void) =>
    stream(`${chatPath(chat)}/stream?after=${after}`, null, onEvent),
  upload: async (chat: Pick<ChatSummary, 'id' | 'project'>, file: File): Promise<Attachment> => {
    const response = await fetch(`/api/${chatPath(chat)}/attachments`, {
      method: 'POST', headers: {'X-File-Name': encodeURIComponent(file.name)}, body: file,
    })
    return read<Attachment>(response)
  },
  attachmentUrl: (chat: Pick<ChatSummary, 'id' | 'project'>, id: string) => `/api/${chatPath(chat)}/attachments/${id}`,
  attachmentText: (chat: Chat, id: string, offset: number, signal: AbortSignal) =>
    request<{text: string, total: number, next: number}>(chatPath(chat) + '/attachments/' + id + '/text?offset=' + offset, 'GET', undefined, signal),
  projectFiles: (project: string) => request<ProjectFile[]>('projects/' + project + '/files'),
  projectFileUrl: (project: string, id: string) => '/api/projects/' + project + '/files/' + id,
  saveProjectFile: (project: string, chat: string, id: string) =>
    request<Attachment>('projects/' + project + '/files', 'POST', {chat_id: chat, attachment_id: id}),
  deleteProjectFile: (project: string, id: string) => request<void>('projects/' + project + '/files/' + id, 'DELETE'),
  renameChat: (chat: Pick<ChatSummary, 'id' | 'project'>, title: string) => request<ChatSummary>(chatPath(chat), 'PATCH', {title}),
  deleteChat: (chat: Pick<ChatSummary, 'id' | 'project'>) => request<void>(chatPath(chat), 'DELETE'),
  stopReply: (chat: Pick<ChatSummary, 'id' | 'project'>) => request<void>(`${chatPath(chat)}/stop`, 'POST'),
  webSearch: () => request<WebSearchSettings>('web-search'),
  saveGoogleKey: (secret: string) => request<WebSearchSettings>('web-search/google/key', 'PUT', {secret}),
  deleteGoogleKey: () => request<void>('web-search/google/key', 'DELETE'),
  testWebSearch: () => request<{results: EngineReport[], available: boolean}>('web-search/test', 'POST'),
}
