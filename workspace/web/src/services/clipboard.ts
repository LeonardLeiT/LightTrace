// Copies text to the clipboard for the user's click.
//
// The Clipboard API is the direct way and is tried first where it exists. The
// legacy way copies from a focused, selected text area and serves pages opened
// without HTTPS, such as a local network address, or browsers that refuse the
// API. When both are refused the page shows the text for the keyboard to copy.
export async function copyText(text: string): Promise<void> {
  if (navigator.clipboard && window.isSecureContext) {
    try {
      await navigator.clipboard.writeText(text)
      return
    } catch {
      // Fall back to the legacy way below.
    }
  }
  if (!legacyCopy(text)) throw new Error('The browser could not copy the text.')
}

function legacyCopy(text: string): boolean {
  const focused = document.activeElement as HTMLElement | null
  const area = document.createElement('textarea')
  area.value = text
  area.setAttribute('readonly', '')
  area.style.position = 'fixed'
  area.style.top = '0'
  area.style.left = '0'
  area.style.width = '1px'
  area.style.height = '1px'
  area.style.padding = '0'
  area.style.border = 'none'
  area.style.outline = 'none'
  area.style.background = 'transparent'
  document.body.appendChild(area)
  try {
    area.focus()
    area.select()
    area.setSelectionRange(0, area.value.length)
    return document.execCommand('copy')
  } catch {
    return false
  } finally {
    area.remove()
    focused?.focus()
  }
}
