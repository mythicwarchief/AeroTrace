import { FlaskConical, Radio, RefreshCw } from "lucide-react";
import { motion, useReducedMotion } from "motion/react";

import { Badge } from "@/components/ui/badge";
import { cn } from "@/lib/utils";
import type { ApiMode } from "@/lib/api-client";

export type LiveConnectionStatus = "idle" | "checking" | "connected" | "partial" | "error";

interface Props {
  mode: ApiMode;
  onModeChange: (mode: ApiMode) => void;
  onRefresh?: () => void;
  refreshing?: boolean;
  apiOrigin?: string;
  liveStatus?: LiveConnectionStatus;
  className?: string;
  tone?: "light" | "dark";
}

function liveStatusBadge(
  status: LiveConnectionStatus,
): { label: string; variant: "completed" | "failed" | "queued" | "default" } {
  switch (status) {
    case "connected":
      return { label: "Connected", variant: "completed" };
    case "partial":
      return { label: "Partial", variant: "queued" };
    case "error":
      return { label: "Error", variant: "failed" };
    case "checking":
      return { label: "Checking", variant: "default" };
    case "idle":
      return { label: "Live", variant: "default" };
  }
}

/** Single, compact Demo/Live control. */
export function ModeToggle({
  mode,
  onModeChange,
  onRefresh,
  refreshing,
  apiOrigin,
  liveStatus = "idle",
  className,
  tone = "light",
}: Props) {
  const reduceMotion = useReducedMotion();
  const status = liveStatusBadge(liveStatus);
  const dark = tone === "dark";

  return (
    <div
      className={cn("flex flex-wrap items-center gap-2", className)}
      aria-label="Data mode"
      data-testid="mode-toggle"
    >
      <div className={cn(
        "relative inline-flex items-center rounded-md border p-0.5",
        dark ? "border-[#3a5f7d] bg-[#0b2238]" : "border-border bg-surface-muted",
      )}>
        {(["demo", "live"] as const).map((value) => {
          const active = mode === value;
          const Icon = value === "demo" ? FlaskConical : Radio;
          return (
            <button
              key={value}
              type="button"
              onClick={() => onModeChange(value)}
              aria-pressed={active}
              className={cn(
                "press-feedback relative inline-flex min-h-8 items-center gap-1.5 rounded-[5px] px-2.5 text-xs font-medium transition-colors duration-150 ease-out",
                "focus-visible:outline-2 focus-visible:outline-offset-2",
                dark ? "focus-visible:outline-[#7fd7e3]" : "focus-visible:outline-[var(--ring)]",
                active
                  ? (dark ? "text-white" : "text-foreground")
                  : (dark ? "text-[#9fc2d8] hover:text-white" : "text-foreground-muted hover:text-foreground"),
              )}
            >
              {active ? (
                <motion.span
                  layoutId={reduceMotion ? undefined : `mode-toggle-pill-${tone}`}
                  className={cn(
                    "absolute inset-0 rounded-[5px] border shadow-[0_1px_2px_rgba(15,23,42,0.12)]",
                    dark ? "border-[#4b8ea0] bg-[linear-gradient(135deg,rgba(31,122,140,0.55),rgba(46,196,182,0.25))]" : "border-border bg-panel",
                  )}
                  transition={reduceMotion ? { duration: 0 } : { type: "spring", stiffness: 500, damping: 38, mass: 0.7 }}
                  aria-hidden="true"
                />
              ) : null}
              <span className="relative z-10 inline-flex items-center gap-1.5">
                <Icon className={cn("size-3.5 transition-transform duration-200", active ? "scale-100" : "scale-[0.98]")} aria-hidden="true" />
                {value === "demo" ? "Demo" : "Live"}
              </span>
            </button>
          );
        })}
      </div>

      {mode === "live" ? (
        <div className="flex min-w-0 items-center gap-2">
          <Badge variant={status.variant} className="shrink-0 normal-case tracking-normal">
            <span className={cn("mr-0.5 inline-block size-1.5 rounded-full",
              status.variant === "completed" ? "bg-observation" :
              status.variant === "failed" ? "bg-suspect" :
              status.variant === "queued" ? "bg-interpretation" : "bg-missing"
            )} aria-hidden="true" />
            {status.label}
          </Badge>
          {apiOrigin ? (
            <span
              className={cn("hidden max-w-[220px] truncate font-mono text-[10px] xl:inline", dark ? "text-[#8eb2c9]" : "text-foreground-subtle")}
              title={apiOrigin}
            >
              {apiOrigin}
            </span>
          ) : null}
          {onRefresh ? (
            <button
              type="button"
              onClick={onRefresh}
              disabled={refreshing}
              className={cn(
                "press-feedback inline-flex min-h-8 items-center gap-1.5 rounded-md border px-2.5 text-[11px] font-medium transition-colors duration-150 disabled:opacity-50",
                dark
                  ? "border-[#3a5f7d] bg-[#112d45] text-[#d7e8f4] hover:bg-[#163a5a]"
                  : "border-border bg-panel text-foreground-muted hover:border-border-strong hover:bg-surface-muted hover:text-foreground",
              )}
              aria-label="Refresh live data"
            >
              <RefreshCw
                className={cn("size-3.5", refreshing && "animate-spin")}
                aria-hidden="true"
                style={refreshing ? { animationDuration: "1.1s" } : undefined}
              />
              Refresh
            </button>
          ) : null}
        </div>
      ) : null}
    </div>
  );
}
