import { useEffect, useState } from "react"
import type { ToastMessage } from "@/components/ui/toast"

/** Small helper hook for local/demo toast state (future API actions). */
export function useToasts(timeoutMs = 3200) {
  const [toasts, setToasts] = useState<ToastMessage[]>([])

  useEffect(() => {
    if (toasts.length === 0) return
    const timers = toasts.map((t) =>
      window.setTimeout(() => {
        setToasts((prev) => prev.filter((p) => p.id !== t.id))
      }, timeoutMs),
    )
    return () => timers.forEach((t) => window.clearTimeout(t))
  }, [toasts, timeoutMs])

  const push = (toast: Omit<ToastMessage, "id">) => {
    setToasts((prev) => [
      ...prev,
      { ...toast, id: `toast_${Date.now()}_${Math.random().toString(36).slice(2, 7)}` },
    ])
  }
  const dismiss = (id: string) => setToasts((prev) => prev.filter((t) => t.id !== id))

  return { toasts, push, dismiss }
}
