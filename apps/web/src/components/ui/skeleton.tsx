import type * as React from "react"

import { cn } from "@/lib/utils"

export function Skeleton({ className, ...props }: React.ComponentProps<"div">) {
  return (
    <div
      className={cn("rounded-md bg-surface-muted", className)}
      aria-hidden="true"
      {...props}
    />
  )
}

export function ChartSkeleton() {
  return (
    <div
      className="rounded-md border border-border bg-surface p-4"
      aria-label="Loading chart"
      role="status"
    >
      <div className="mb-4 flex items-start justify-between gap-4">
        <div className="space-y-2">
          <Skeleton className="h-4 w-40" />
          <Skeleton className="h-3 w-72 max-w-full" />
        </div>
        <Skeleton className="h-8 w-20" />
      </div>
      <Skeleton className="h-[320px] w-full" />
      <div className="mt-3 flex gap-3 border-t border-border pt-3">
        <Skeleton className="h-3 w-32" />
        <Skeleton className="h-3 w-40" />
      </div>
      <span className="sr-only">Loading atmospheric chart</span>
    </div>
  )
}
