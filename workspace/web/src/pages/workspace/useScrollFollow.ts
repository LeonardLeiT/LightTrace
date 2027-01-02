import { nextTick, onBeforeUnmount, ref, useTemplateRef, watch, type WatchSource } from 'vue'

// Keeps the message area pinned to the newest content while the reader is at
// the bottom, and stops following once they scroll up.
export function useScrollFollow(reset: WatchSource) {
  const messages = useTemplateRef<HTMLElement>('messages')
  const thread = useTemplateRef<HTMLElement>('thread')
  const follow = ref(true)
  let observer: ResizeObserver | undefined

  function onScroll() {
    const element = messages.value
    if (element) follow.value = element.scrollHeight - element.scrollTop - element.clientHeight < 80
  }
  function scrollToBottom(smooth = false) {
    const element = messages.value
    if (!element) return
    element.scrollTo({ top: element.scrollHeight, behavior: smooth ? 'smooth' : 'auto' })
    follow.value = true
  }
  // Growing content pulls the view down only while the reader is following.
  watch(thread, element => {
    observer?.disconnect()
    if (element) {
      observer = new ResizeObserver(() => { if (follow.value) scrollToBottom() })
      observer.observe(element)
    }
  })
  watch(reset, () => {
    follow.value = true
    nextTick(() => scrollToBottom())
  }, { immediate: true, flush: 'post' })
  onBeforeUnmount(() => observer?.disconnect())
  return { follow, onScroll, scrollToBottom }
}
