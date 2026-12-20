import { AlertCircle, CheckCircle2, Info, X } from "lucide-react";
import { AnimatePresence, motion, useReducedMotion } from "motion/react";

import { cn } from "@/lib/utils";

export type ToastTone = "info" | "success" | "error";

export interface ToastMessage {
  id: string;
  title: string;
  description?: string;
  tone?: ToastTone;
}

interface ToastViewportProps {
  toasts: ToastMessage[];
  onDismiss: (id: string) => void;
}

const toneStyles: Record<ToastTone, string> = {
  info: "border-border-strong bg-surface text-foreground",
  success:
    "border-observation-border bg-observation-muted text-foreground",
  error:
    "border-suspect-border bg-suspect-muted text-foreground",
};

const toneIcon: Record<ToastTone, typeof Info> = {
  info: Info,
  success: CheckCircle2,
  error: AlertCircle,
};

const toneIconClass: Record<ToastTone, string> = {
  info: "text-accent-brand",
  success: "text-observation",
  error: "text-suspect",
};

export function ToastViewport({ toasts, onDismiss }: ToastViewportProps) {
  const reduceMotion = useReducedMotion();

  return (
    <div
      aria-live="polite"
      aria-label="Notifications"
      className="pointer-events-none fixed bottom-4 right-4 z-50 flex w-[min(24rem,calc(100vw-2rem))] flex-col gap-2"
    >
      <AnimatePresence initial={false}>
        {toasts.map((toast) => {
          const tone = toast.tone ?? "info";
          const Icon = toneIcon[tone];
          return (
            <motion.div
              key={toast.id}
              layout={!reduceMotion}
              initial={reduceMotion ? { opacity: 1 } : { opacity: 0, y: 16, scale: 0.96 }}
              animate={{ opacity: 1, y: 0, scale: 1 }}
              exit={reduceMotion ? { opacity: 0 } : { opacity: 0, y: 10, scale: 0.96 }}
              transition={reduceMotion ? { duration: 0.01 } : { type: "spring", stiffness: 420, damping: 30, mass: 0.8 }}
              className={cn(
                "pointer-events-auto rounded-lg border px-3 py-3 shadow-[0_8px_24px_rgba(15,23,42,0.08)]",
                toneStyles[tone],
              )}
              role={tone === "error" ? "alert" : "status"}
            >
              <div className="flex items-start gap-3">
                <div className={cn("mt-0.5 flex size-7 shrink-0 items-center justify-center rounded-full bg-panel/70", toneIconClass[tone])}>
                  <Icon className="size-4" aria-hidden="true" />
                </div>
                <div className="min-w-0 flex-1">
                  <p className="text-[13px] font-medium text-foreground">{toast.title}</p>
                  {toast.description ? (
                    <p className="mt-1 text-[12px] leading-relaxed text-foreground-muted">{toast.description}</p>
                  ) : null}
                </div>
                <button
                  type="button"
                  onClick={() => onDismiss(toast.id)}
                  className="press-feedback inline-flex min-h-7 min-w-7 items-center justify-center rounded-md text-foreground-subtle transition-colors duration-150 hover:bg-surface-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]"
                  aria-label="Dismiss notification"
                >
                  <X className="size-3.5" aria-hidden="true" />
                </button>
              </div>
            </motion.div>
          );
        })}
      </AnimatePresence>
    </div>
  );
}
