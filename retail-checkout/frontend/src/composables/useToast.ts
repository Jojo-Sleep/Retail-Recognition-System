import { ref } from 'vue'

export type ToastType = 'success' | 'error' | 'info'

export interface ToastItem {
  id: number
  message: string
  type: ToastType
}

export const toasts = ref<ToastItem[]>([])
let nextId = 1

export function removeToast(id: number) {
  toasts.value = toasts.value.filter(t => t.id !== id)
}

export function showToast(message: string, type: ToastType = 'success', duration = 2400) {
  const id = nextId++
  // 最多同时显示 3 条，旧提示自动挤出
  toasts.value = [...toasts.value.slice(-2), { id, message, type }]
  window.setTimeout(() => removeToast(id), duration)
  return id
}

export const toast = {
  success: (message: string, duration = 2200) => showToast(message, 'success', duration),
  error: (message: string, duration = 3200) => showToast(message, 'error', duration),
  info: (message: string, duration = 2400) => showToast(message, 'info', duration),
}
