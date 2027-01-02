import { notify } from './notifications'

export const attachmentTypes = '.png,.jpg,.jpeg,.gif,.webp,.pdf,.txt,.md,.csv,.tsv,.json,.xml,.yaml,.yml,.log,.cif,.xyz'
const maxSize = 50 * 1024 * 1024
export const maxFiles = 20

function validateFiles(files: File[], count: number) {
  const accepted: File[] = []
  for (const file of files) {
    if (file.size > maxSize) {
      notify('Files up to 50 MB are accepted.')
    } else if (!file.size) {
      notify('Empty files cannot be attached.')
    } else if (count + accepted.length >= maxFiles) {
      notify('Up to 20 files can be attached to one message.')
      break
    } else {
      accepted.push(file)
    }
  }
  return accepted
}

export function pickFiles(event: Event, count: number) {
  const input = event.target as HTMLInputElement
  const files = Array.from(input.files ?? [])
  input.value = ''
  return validateFiles(files, count)
}

export function pasteFiles(event: ClipboardEvent, count: number, busy: boolean) {
  const clipboard = event.clipboardData
  if (!clipboard) return []
  // Some browsers expose screenshots only through items. Prefer files to avoid duplicates.
  const files = Array.from(clipboard.files)
  if (!files.length) {
    for (const item of clipboard.items) {
      if (item.kind !== 'file') continue
      const file = item.getAsFile()
      if (file) files.push(file)
    }
  }
  if (!files.length) return [] // Let the textarea paste ordinary text.
  event.preventDefault()
  if (busy) {
    notify('Wait for the current upload to finish before pasting files.')
    return []
  }
  return validateFiles(files, count).map((file, index) => {
    if (file.name) return file
    const suffix = file.type === 'image/jpeg' ? 'jpg' : file.type.split('/')[1] || 'bin'
    return new File([file], `pasted-${count + index + 1}.${suffix}`, { type: file.type })
  })
}
