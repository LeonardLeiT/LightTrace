import { api, type Attachment, type Chat, type Entry, type ToolEntry } from './api'
import { renderMarkdown } from './markdown'
import { toolTitle } from './toolTitles'
import { activeEntries } from '../pages/workspace/branches'

export type ExportFormat = 'html' | 'markdown'

// Earlier versions of a turn stay in the chat record; exports show the branch on screen.
function current(chat: Chat): (Entry | ToolEntry)[] {
  return activeEntries(chat)
}

function escapeHtml(text: string) {
  return text.replace(/[&<>"']/g, character => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' })[character]!)
}

// Only web links become clickable; anything else is shown as plain text.
function webLink(url: string, label: string) {
  return /^https?:\/\//i.test(url) ? `<a href="${escapeHtml(url)}" target="_blank" rel="noopener">${escapeHtml(label)}</a>` : escapeHtml(label)
}

function fileName(chat: Chat, extension: string) {
  const name = chat.title.replace(/[\\/:*?"<>|\u0000-\u001f]+/g, '').trim().slice(0, 80)
  return `${name || 'conversation'}.${extension}`
}

function download(text: string, type: string, name: string) {
  const url = URL.createObjectURL(new Blob([text], { type }))
  const link = document.createElement('a')
  link.href = url
  link.download = name
  document.body.appendChild(link)
  link.click()
  link.remove()
  setTimeout(() => URL.revokeObjectURL(url), 1000)
}

const IMAGE_BUDGET = 20 * 1024 * 1024

// Image attachments are embedded as data URLs so that one file shows them on its own.
async function images(chat: Chat, attachments: Attachment[]): Promise<Map<string, string>> {
  const embedded = new Map<string, string>()
  let total = 0
  for (const item of attachments) {
    if (item.type !== 'image' || total + item.size > IMAGE_BUDGET) continue
    try {
      const blob = await (await fetch(api.attachmentUrl(chat, item.id))).blob()
      embedded.set(item.id, await new Promise<string>((resolve, reject) => {
        const reader = new FileReader()
        reader.onload = () => resolve(String(reader.result))
        reader.onerror = () => reject(reader.error)
        reader.readAsDataURL(blob)
      }))
      total += item.size
    } catch {
      // The image is listed by name instead.
    }
  }
  return embedded
}

function attachmentsHtml(list: Attachment[], embedded: Map<string, string>) {
  return list.map(item => {
    const image = embedded.get(item.id)
    return image ? `<img src="${image}" alt="${escapeHtml(item.name)}">` : `<span class="file">${escapeHtml(item.name)}</span>`
  }).join('')
}

async function html(chat: Chat): Promise<string> {
  const entries = current(chat)
  const embedded = await images(chat, entries.flatMap(entry => entry.type === 'message' ? entry.attachments : []))
  const models = [...new Set(entries.flatMap(entry => entry.type === 'message' && entry.role === 'assistant' && entry.model ? [entry.model] : []))]
  const body = entries.map(entry => {
    if (entry.type === 'tool_call') {
      const sources = entry.sources.map(source => webLink(source.url, source.title || source.url)).join('')
      return `<div class="tool">${escapeHtml(toolTitle(entry))}${entry.status === 'error' ? ' <span class="failed">failed</span>' : ''}` +
        (sources ? `<div class="sources">${sources}</div>` : '') + '</div>'
    }
    const files = entry.attachments.length ? `<div class="attachments">${attachmentsHtml(entry.attachments, embedded)}</div>` : ''
    if (entry.role === 'user') {
      return `<section class="user"><div class="bubble">${escapeHtml(entry.content)}</div>${files}</section>`
    }
    return `<section class="assistant"><div class="who">LightTrace${entry.model ? ` · ${escapeHtml(entry.model)}` : ''}</div>` +
      `<div class="markdown">${renderMarkdown(entry.content)}</div>${files}${entry.stopped ? '<p class="note">Stopped</p>' : ''}</section>`
  }).join('\n')
  return `<!doctype html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>${escapeHtml(chat.title || 'Conversation')}</title>
<style>
body { margin: 0; background: #fff; color: #1c2733; font: 15px/1.7 -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, "Helvetica Neue", Arial, "PingFang SC", "Microsoft YaHei", sans-serif }
main { max-width: 760px; margin: 0 auto; padding: 36px 24px 64px }
header { border-bottom: 1px solid #e6ebf2; padding-bottom: 16px; margin-bottom: 28px }
h1 { font-size: 22px; font-weight: 600; margin: 0 0 6px; letter-spacing: -.01em }
.meta { color: #6b7a90; font-size: 13px }
section { margin: 0 0 28px }
.user { display: flex; flex-direction: column; align-items: flex-end; gap: 8px }
.bubble { max-width: 85%; background: #f1f4f9; border-radius: 18px 18px 4px 18px; padding: 12px 16px; white-space: pre-wrap; overflow-wrap: anywhere }
.who { color: #6b7a90; font-size: 12px; font-weight: 600; text-transform: uppercase; letter-spacing: .04em; margin-bottom: 6px }
.tool { color: #5b6b82; font-size: 13px; margin: 4px 0 }
.tool::before { content: "◆"; font-size: 9px; margin-right: 8px; color: #8794a8; vertical-align: 1px }
.sources { margin: 2px 0 0 19px; display: flex; flex-wrap: wrap; gap: 4px 12px }
.sources a { color: #1457b9; text-decoration: none; overflow-wrap: anywhere }
.sources a:hover, .markdown a:hover { text-decoration: underline }
.failed { color: #b42318 }
.markdown { overflow-wrap: anywhere }
.markdown > :first-child { margin-top: 0 }
.markdown > :last-child { margin-bottom: 0 }
.markdown p { margin: 0 0 12px }
.markdown h1, .markdown h2, .markdown h3, .markdown h4 { font-size: 17px; margin: 20px 0 8px }
.markdown ul, .markdown ol { margin: 8px 0; padding-left: 24px }
.markdown a { color: #1457b9 }
.markdown code { font-family: ui-monospace, Consolas, "Courier New", monospace; font-size: 13px; background: #f1f4f9; padding: 1px 5px; border-radius: 5px }
.markdown pre { background: #f1f4f9; padding: 12px 14px; border-radius: 10px; overflow: auto }
.markdown pre code { background: none; padding: 0 }
.markdown table { border-collapse: collapse; margin: 10px 0; font-size: 14px }
.markdown th, .markdown td { border: 1px solid #dce3ed; padding: 6px 10px; text-align: left }
.markdown th { background: #f1f4f9 }
.markdown blockquote { margin: 10px 0; padding-left: 12px; border-left: 3px solid #dce3ed; color: #4c5c73 }
.attachments { display: flex; flex-wrap: wrap; gap: 8px; justify-content: flex-end }
.assistant .attachments { justify-content: flex-start }
.attachments img { display: block; max-width: 320px; max-height: 260px; border-radius: 12px }
.file { font-size: 13px; color: #4c5c73; background: #f1f4f9; border-radius: 8px; padding: 3px 9px }
.note { color: #6b7a90; font-size: 13px; margin: 6px 0 0 }
.print { position: fixed; top: 14px; right: 14px; padding: 8px 14px; border: 1px solid #dce3ed; border-radius: 999px; background: #fff; color: #1457b9; font: inherit; font-size: 13px; cursor: pointer }
.print:hover { background: #f1f4f9 }
footer { margin-top: 48px; color: #8794a8; font-size: 12px; text-align: center }
@media print { .print { display: none } body { font-size: 12px } main { padding: 0 } section { break-inside: avoid } }
</style>
</head>
<body>
<button class="print" type="button" onclick="window.print()">Print or save as PDF</button>
<main>
<header>
  <h1>${escapeHtml(chat.title || 'Conversation')}</h1>
  <div class="meta">Exported from LightTrace on ${escapeHtml(new Date().toLocaleString())}${models.length ? ` · Model: ${escapeHtml(models.join(', '))}` : ''}</div>
</header>
${body}
<footer>Generated by LightTrace</footer>
</main>
</body>
</html>
`
}

function markdown(chat: Chat): string {
  const lines = [`# ${chat.title || 'Conversation'}`, '', `Exported from LightTrace on ${new Date().toLocaleString()}.`, '']
  for (const entry of current(chat)) {
    if (entry.type === 'tool_call') {
      const sources = entry.sources
        .filter(source => /^https?:\/\//i.test(source.url))
        .map(source => `[${source.title || source.url}](${source.url.replace(/\(/g, '%28').replace(/\)/g, '%29')})`)
      lines.push(`> ${toolTitle(entry)}${entry.status === 'error' ? ' (failed)' : ''}${sources.length ? ` — ${sources.join(', ')}` : ''}`, '')
      continue
    }
    const files = entry.attachments.length ? `\n\n*Attachments: ${entry.attachments.map(item => item.name).join(', ')}*` : ''
    const who = entry.role === 'user' ? 'You' : `LightTrace${entry.model ? ` (${entry.model})` : ''}`
    lines.push(`**${who}**${entry.stopped ? ' — stopped' : ''}`, '', `${entry.content}${files}`, '')
  }
  return lines.join('\n')
}

// Writes a conversation to a file the browser downloads: a self-contained HTML
// page or the text of the current turns as Markdown.
export async function exportConversation(chat: Chat, format: ExportFormat): Promise<void> {
  if (format === 'markdown') {
    download(markdown(chat), 'text/markdown;charset=utf-8', fileName(chat, 'md'))
    return
  }
  download(await html(chat), 'text/html;charset=utf-8', fileName(chat, 'html'))
}
