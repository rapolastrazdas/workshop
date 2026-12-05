import { reactive } from 'vue'

export const notice = reactive({
  message: '', kind: 'info' as 'info' | 'error', path: '', target: undefined as HTMLElement | undefined,
})
let timer: ReturnType<typeof setTimeout> | undefined

export function dismissNotice() {
  clearTimeout(timer)
  notice.message = ''
  notice.path = ''
  notice.target = undefined
}

export function showNotice(message: string, path = window.location.pathname, kind: 'info' | 'error' = 'info',
  target?: HTMLElement) {
  dismissNotice()
  if (!message) return
  notice.message = message
  notice.path = path
  notice.kind = kind
  notice.target = target
  timer = setTimeout(dismissNotice, 5000)
}

export function clearNoticeOnNavigation(path: string) {
  if (notice.message && notice.path !== path) dismissNotice()
}
