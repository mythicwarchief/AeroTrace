import type { ReactNode } from "react"
import { Crosshair, MapPinned } from "lucide-react"

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

interface InvestigationCanvasProps {
  scopeLabel: string
  windowLabel: string
  selectedTimestamp: string
  layerContext: string
  children: ReactNode
  /** Live metadata layout flows with the page instead of introducing a nested scroll area. */
  scroll?: boolean
}

function CanvasMeta({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="min-w-0">
      <p className="text-[10px] font-medium uppercase tracking-[0.1em] text-foreground-subtle">{label}</p>
      <p className={`mt-0.5 break-words text-[11px] text-foreground ${mono ? "metric-value" : ""}`}>{value}</p>
    </div>
  )
}

/** Primary visual zone. Spatial rendering remains a deliberate neutral placeholder in Phase A. */
export function InvestigationCanvas({
  scopeLabel,
  windowLabel,
  selectedTimestamp,
  layerContext,
  children,
  scroll = true,
}: InvestigationCanvasProps) {
  return (
    <Card className="flex min-h-0 flex-col">
      <CardHeader className="gap-2">
        <CardTitle className="flex items-center gap-2">
          <MapPinned className="size-3.5 text-observation" aria-hidden="true" />
          Investigation canvas
        </CardTitle>
        <div className="grid grid-cols-[repeat(auto-fit,minmax(150px,1fr))] gap-2">
          <CanvasMeta label="Scope" value={scopeLabel} />
          <CanvasMeta label="Window (UTC)" value={windowLabel} mono />
          <CanvasMeta label="Selected time" value={selectedTimestamp} mono />
          <CanvasMeta label="Layer context" value={layerContext} />
        </div>
      </CardHeader>
      <CardContent
        className={
          scroll
            ? "zone-scroll flex min-h-0 flex-1 flex-col gap-3 xl:max-h-[min(70vh,900px)]"
            : "flex min-h-0 flex-1 flex-col gap-3"
        }
      >
        <div className="flex min-w-0 flex-1 flex-col gap-3">{children}</div>
        <p className="flex items-center gap-1.5 border-t border-border pt-2 text-[10px] leading-relaxed text-foreground-subtle">
          <Crosshair className="size-3 shrink-0" aria-hidden="true" />
          No interpolated pollution surface, plume, trajectory or fire detection is rendered in this phase.
        </p>
      </CardContent>
    </Card>
  )
}
