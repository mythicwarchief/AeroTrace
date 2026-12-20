import { Activity } from "lucide-react"

import { Badge } from "@/components/ui/badge"
import { StatusIndicator } from "@/components/layout/StatusIndicator"
import { ModeToggle } from "@/components/layout/ModeToggle"
import type { LiveConnectionStatus } from "@/components/layout/ModeToggle"
import type { ApiMode } from "@/lib/api-client"
import type { InvestigationWorkflowStatus } from "@/types/investigation"

interface TopNavProps {
  mode: ApiMode
  onModeChange: (mode: ApiMode) => void
  liveStatus: LiveConnectionStatus
  apiOrigin?: string
  onRefresh?: () => void
  refreshing?: boolean
  investigationId: string | null
  status: InvestigationWorkflowStatus | null
  isDemoData: boolean
}

export function TopNav({
  mode,
  onModeChange,
  liveStatus,
  apiOrigin,
  onRefresh,
  refreshing,
  investigationId,
  status,
  isDemoData,
}: TopNavProps) {
  return (
    <header className="sticky top-0 z-40 border-b border-border bg-background-elevated/95">
      <div className="mx-auto flex min-h-12 w-full max-w-[1920px] flex-wrap items-center justify-between gap-x-4 gap-y-2 px-3 py-1.5 sm:px-4 lg:px-5">
        <div className="flex min-w-0 items-center gap-2.5">
          <div className="flex size-7 shrink-0 items-center justify-center rounded-[2px] border border-border-strong bg-panel text-observation">
            <Activity className="size-3.5" aria-hidden="true" />
          </div>
          <div className="min-w-0">
            <div className="flex items-baseline gap-2">
              <span className="text-sm font-semibold tracking-[0.01em] text-foreground">AeroTrace</span>
              <span className="hidden text-[10px] text-foreground-subtle sm:inline">
                Atmospheric forensics · investigation workstation
              </span>
            </div>
          </div>
          <nav aria-label="Primary" className="ml-2 hidden items-center lg:flex">
            <span className="rounded-[2px] border border-border bg-panel-subtle px-2 py-1 text-[10px] uppercase tracking-wide text-foreground-muted">
              Investigation
            </span>
          </nav>
        </div>

        <div className="flex min-w-0 flex-wrap items-center justify-end gap-x-3 gap-y-1.5">
          <div className="flex min-w-0 items-center gap-2">
            <span className="hidden text-[10px] uppercase tracking-wide text-foreground-subtle sm:inline">
              Case
            </span>
            <span className="metric-value max-w-[180px] truncate rounded-[2px] border border-border bg-panel px-1.5 py-1 text-[10px] text-foreground-muted">
              {investigationId ?? "No live investigation loaded"}
            </span>
          </div>
          <div className="flex items-center gap-2">
            <span className="hidden text-[10px] uppercase tracking-wide text-foreground-subtle sm:inline">
              Status
            </span>
            {status ? (
              <StatusIndicator status={status} />
            ) : (
              <Badge variant="missing" className="normal-case tracking-normal">
                Not available
              </Badge>
            )}
          </div>
          <ModeToggle
            mode={mode}
            onModeChange={onModeChange}
            liveStatus={mode === "live" ? liveStatus : "idle"}
            apiOrigin={mode === "live" ? apiOrigin : undefined}
            onRefresh={mode === "live" ? onRefresh : undefined}
            refreshing={refreshing}
          />
          {isDemoData ? (
            <span className="sr-only">Synthetic fixture data is displayed.</span>
          ) : null}
        </div>
      </div>
    </header>
  )
}
