import type { ToolEntry } from './api'

// Short descriptions of the tools the assistant can call, shared by the chat
// page and the exported files.
export function pageLabel(url: string) {
  try {
    const parsed = new URL(url)
    return parsed.host + parsed.pathname
  } catch {
    return url
  }
}

export function titleOf(name: string, args: Record<string, unknown>) {
  if (name === 'web_search') return `Searched: ${String(args.query ?? '')}`
  if (name === 'web_fetch') return `Read: ${pageLabel(String(args.url ?? ''))}`
  if (name === 'find_papers') return `Searched papers: ${String(args.query ?? '')}`
  if (name === 'resolve_doi') return `Resolved DOI: ${String(args.doi ?? '')}`
  if (name === 'lookup_reference') return args.kind === 'time' ? 'Looked up the current date' : `Looked up: ${String(args.key ?? args.date ?? '')}`
  if (name === 'get_weather') return `Weather: ${String(args.place ?? '')}`
  if (name === 'get_exchange_rates') return `Exchange rates: ${String(args.base ?? '')}`
  if (name === 'get_news') return 'Read technology headlines'
  if (name === 'get_location') return 'Looked up the location'
  return name
}

export function toolTitle(entry: ToolEntry) {
  return titleOf(entry.name, entry.arguments)
}
