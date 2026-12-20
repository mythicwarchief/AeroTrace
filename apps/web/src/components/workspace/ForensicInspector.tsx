import type { ReactNode } from "react"
import { FileSearch } from "lucide-react"

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"

interface ForensicInspectorProps {
  selectedId: string
  contextLabel: string
  children: ReactNode
  /** Live metadata layout flows with the page instead of introducing a nested scroll area. */
  scroll?: boolean
}

/** Right zone: selected investigation, hypothesis, evidence and provenance context. */
export function ForensicInspector({ selectedId, contextLabel, children, scroll = true }: ForensicInspectorProps) {
  return (
    <Card className="flex min-h-0 flex-col">
      <CardHeader className="gap-2">
        <CardTitle className="flex items-center gap-2">
          <FileSearch className="size-3.5 text-interpretation" aria-hidden="true" />
          Forensic inspector
        </CardTitle>
        <div className="flex flex-wrap items-center gap-x-3 gap-y-1 text-[10px] text-foreground-subtle">
          <span className="font-mono text-foreground-muted">{selectedId}</span>
          <span aria-hidden="true">·</span>
          <span>{contextLabel}</span>
        </div>
      </CardHeader>
      <CardContent
        className={
          scroll
            ? "zone-scroll flex min-h-0 flex-1 flex-col gap-3 xl:max-h-[min(70vh,900px)]"
            : "flex min-h-0 flex-1 flex-col gap-3"
        }
      >
        {children}
      </CardContent>
    </Card>
  )
}
