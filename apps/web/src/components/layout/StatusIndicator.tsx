import { AnimatePresence, motion, useReducedMotion } from "motion/react"
import {
  AlertCircle,
  CheckCircle2,
  Clock,
  LoaderCircle,
} from "lucide-react"

import { Badge } from "@/components/ui/badge"
import type { InvestigationWorkflowStatus } from "@/types/investigation"
import { cn } from "@/lib/utils"

const STATUS_CONFIG: Record<
  InvestigationWorkflowStatus,
  {
    label: string
    variant: "queued" | "running" | "completed" | "failed"
    icon: typeof Clock
  }
> = {
  queued: { label: "Queued", variant: "queued", icon: Clock },
  running: { label: "Running", variant: "running", icon: LoaderCircle },
  completed: { label: "Completed", variant: "completed", icon: CheckCircle2 },
  failed: { label: "Failed", variant: "failed", icon: AlertCircle },
}

interface StatusIndicatorProps {
  status: InvestigationWorkflowStatus
  className?: string
  showLabel?: boolean
}

export function StatusIndicator({
  status,
  className,
  showLabel = true,
}: StatusIndicatorProps) {
  const reduceMotion = useReducedMotion()
  const config = STATUS_CONFIG[status]
  const Icon = config.icon

  return (
    <Badge
      variant={config.variant}
      className={cn("gap-1.5 font-mono normal-case tracking-normal", className)}
      role="status"
      aria-live="polite"
      aria-atomic="true"
    >
      {/* Animated icon and label are visual only; a single static live-region text
          announces the current status so exiting/entering labels are never both read. */}
      <span
        className="relative inline-flex size-3.5 items-center justify-center"
        aria-hidden="true"
      >
        <AnimatePresence initial={false} mode="popLayout">
          <motion.span
            key={status}
            initial={reduceMotion ? { opacity: 1 } : { opacity: 0, y: -2, scale: 0.9 }}
            animate={{ opacity: 1, y: 0, scale: 1 }}
            exit={reduceMotion ? { opacity: 1 } : { opacity: 0, y: 2, scale: 0.9 }}
            transition={{ duration: 0.18, ease: [0.2, 0, 0, 1] }}
            className="inline-flex"
          >
            <Icon
              className={cn("size-3.5", status === "running" && !reduceMotion && "animate-spin")}
              aria-hidden="true"
              style={status === "running" && !reduceMotion ? { animationDuration: "1.4s" } : undefined}
            />
          </motion.span>
        </AnimatePresence>
      </span>
      {showLabel ? (
        <span className="inline-flex" aria-hidden="true">
          <AnimatePresence initial={false} mode="popLayout">
            <motion.span
              key={config.label}
              initial={reduceMotion ? { opacity: 1 } : { opacity: 0, y: -2 }}
              animate={{ opacity: 1, y: 0 }}
              exit={reduceMotion ? { opacity: 1 } : { opacity: 0, y: 2 }}
              transition={{ duration: 0.18, ease: [0.2, 0, 0, 1] }}
            >
              {config.label}
            </motion.span>
          </AnimatePresence>
        </span>
      ) : null}
      <span className="sr-only">Investigation status: {config.label}</span>
    </Badge>
  )
}
