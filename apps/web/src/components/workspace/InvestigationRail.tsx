import { Database, Radio, RefreshCw, SlidersHorizontal } from "lucide-react"

import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card"
import type { LiveConnectionStatus } from "@/components/layout/ModeToggle"
import type { ApiMode } from "@/lib/api-client"
import type { EnvironmentalCoverageResponse } from "@/types/api"
import { cn } from "@/lib/utils"

interface InvestigationRailProps {
  mode: ApiMode
  scopeLabel: string
  windowLabel: string
  selectedTimestamp: string
  connectionStatus: LiveConnectionStatus
  coverage: EnvironmentalCoverageResponse | null
  onRefresh?: () => void
  refreshing?: boolean
  apiOrigin?: string
}

type LayerKey = "openaq" | "era5" | "firms"

const LAYERS: Array<{ key: LayerKey; label: string; detail: string }> = [
  { key: "openaq", label: "OpenAQ observations", detail: "Ground-station observations" },
  { key: "era5", label: "ERA5 meteorology", detail: "Reanalysis, not station observations" },
  { key: "firms", label: "NASA FIRMS", detail: "Thermal anomalies, not PM2.5 causation" },
]

const QUALITY_STATES = [
  { label: "Valid", dot: "bg-observation", tone: "text-observation" },
  { label: "Suspect", dot: "bg-suspect", tone: "text-suspect" },
  { label: "Missing", dot: "bg-missing", tone: "text-missing" },
] as const

function LayerRow({
  label,
  detail,
  status,
}: {
  label: string
  detail: string
  status: "available" | "unavailable" | "fixture"
}) {
  const chip =
    status === "available"
      ? "border-observation-border bg-observation-muted text-observation"
      : status === "fixture"
        ? "border-interpretation-border bg-interpretation-muted text-interpretation"
        : "border-missing-border bg-missing-muted text-missing"

  return (
    <li className="flex items-start gap-2.5 rounded border border-border bg-background-elevated px-2.5 py-2">
      <input
        id={`layer-${label.replace(/\s+/g, "-").toLowerCase()}`}
        type="checkbox"
        disabled
        checked={false}
        aria-label={`${label} layer visibility, unavailable in Phase A`}
        className="mt-0.5 size-3.5 shrink-0 accent-[var(--observation)] disabled:cursor-not-allowed"
      />
      <label htmlFor={`layer-${label.replace(/\s+/g, "-").toLowerCase()}`} className="min-w-0 flex-1 cursor-not-allowed">
        <span className="flex flex-wrap items-center gap-x-2 gap-y-1">
          <span className="text-xs font-medium text-foreground">{label}</span>
          <span className={cn("rounded border px-1.5 py-0.5 text-[9px] font-medium uppercase tracking-wide", chip)}>
            {status === "available" ? "Source available" : status === "fixture" ? "Fixture label" : "Unavailable"}
          </span>
        </span>
        <span className="mt-0.5 block text-[11px] leading-relaxed text-foreground-muted">{detail}</span>
      </label>
    </li>
  )
}

function ScopeRow({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="min-w-0">
      <p className="text-[10px] font-medium uppercase tracking-[0.1em] text-foreground-subtle">{label}</p>
      <p className={cn("mt-0.5 break-words text-xs text-foreground", mono && "metric-value")}>{value}</p>
    </div>
  )
}

export function InvestigationRail({
  mode,
  scopeLabel,
  windowLabel,
  selectedTimestamp,
  connectionStatus,
  coverage,
  onRefresh,
  refreshing = false,
  apiOrigin,
}: InvestigationRailProps) {
  const layerStatus = (key: LayerKey): "available" | "unavailable" | "fixture" => {
    if (mode === "demo") return "fixture"
    return coverage?.sources[key]?.status === "available" ? "available" : "unavailable"
  }

  return (
    <Card className="flex min-h-0 flex-col">
      <CardHeader className="gap-2">
        <CardTitle className="flex items-center gap-2">
          <SlidersHorizontal className="size-3.5 text-observation" aria-hidden="true" />
          Investigation controls
        </CardTitle>
      </CardHeader>
      <CardContent className="zone-scroll flex flex-col gap-4 xl:max-h-[min(66vh,760px)]">
        <section aria-labelledby="rail-scope-heading" className="space-y-2.5">
          <h3 id="rail-scope-heading" className="text-[10px] font-semibold uppercase tracking-[0.12em] text-foreground-muted">
            Scope &amp; time range
          </h3>
          <div className="space-y-2.5 rounded border border-border bg-background-elevated p-2.5">
            <ScopeRow label="Region / scope" value={scopeLabel} />
            <ScopeRow label="Window (UTC)" value={windowLabel} mono />
            <ScopeRow label="Selected timestamp" value={selectedTimestamp} mono />
          </div>
        </section>

        <section aria-labelledby="rail-layers-heading" className="space-y-2">
          <h3 id="rail-layers-heading" className="text-[10px] font-semibold uppercase tracking-[0.12em] text-foreground-muted">
            Data sources &amp; layers
          </h3>
          <p className="text-[11px] leading-relaxed text-foreground-subtle">
            Visibility toggles require spatial integration and are disabled in Phase A. Labels describe source roles only.
          </p>
          <ul className="space-y-1.5">
            {LAYERS.map((layer) => (
              <LayerRow
                key={layer.key}
                label={layer.label}
                detail={layer.detail}
                status={layerStatus(layer.key)}
              />
            ))}
          </ul>
        </section>

        <section aria-labelledby="rail-quality-heading" className="space-y-2">
          <h3 id="rail-quality-heading" className="text-[10px] font-semibold uppercase tracking-[0.12em] text-foreground-muted">
            Data quality filters
          </h3>
          <p className="text-[11px] leading-relaxed text-foreground-subtle">
            Filtering is planned. No filter is active; station quality states remain visible in the canvas.
          </p>
          <ul className="space-y-1.5">
            {QUALITY_STATES.map((quality) => (
              <li key={quality.label} className="flex items-center gap-2.5 rounded border border-border bg-background-elevated px-2.5 py-2">
                <input
                  id={`quality-${quality.label.toLowerCase()}`}
                  type="checkbox"
                  disabled
                  checked={false}
                  aria-label={`${quality.label} quality filter, unavailable in Phase A`}
                  className="size-3.5 shrink-0 accent-[var(--observation)] disabled:cursor-not-allowed"
                />
                <label htmlFor={`quality-${quality.label.toLowerCase()}`} className={cn("flex flex-1 cursor-not-allowed items-center gap-2 text-xs", quality.tone)}>
                  <span className={cn("size-1.5 rounded-full", quality.dot)} aria-hidden="true" />
                  {quality.label}
                </label>
                <span className="text-[9px] uppercase tracking-wide text-foreground-subtle">Planned</span>
              </li>
            ))}
          </ul>
        </section>

        <section aria-labelledby="rail-connection-heading" className="space-y-2 border-t border-border pt-3">
          <h3 id="rail-connection-heading" className="text-[10px] font-semibold uppercase tracking-[0.12em] text-foreground-muted">
            Connection
          </h3>
          <div className="rounded border border-border bg-background-elevated p-2.5">
            <p className="flex items-center gap-2 text-xs text-foreground">
              {mode === "live" ? (
                <Radio className="size-3.5 text-observation" aria-hidden="true" />
              ) : (
                <Database className="size-3.5 text-interpretation" aria-hidden="true" />
              )}
              {mode === "live" ? `Live API · ${connectionStatus}` : "Synthetic fixture"}
            </p>
            <p className="mt-1 break-all font-mono text-[10px] text-foreground-subtle">
              {mode === "live" ? (apiOrigin ?? "API origin unavailable") : "No backend connection in demo mode"}
            </p>
            {mode === "live" && onRefresh ? (
              <button
                type="button"
                onClick={onRefresh}
                disabled={refreshing}
                className="press-feedback mt-2 inline-flex min-h-8 w-full items-center justify-center gap-2 rounded border border-border bg-panel-subtle px-2 text-[11px] text-foreground transition-colors duration-[180ms] ease-out hover:bg-surface-muted disabled:cursor-not-allowed disabled:opacity-60"
              >
                <RefreshCw className={cn("size-3.5", refreshing && "animate-spin")} aria-hidden="true" />
                {refreshing ? "Refreshing…" : "Refresh live data"}
              </button>
            ) : null}
          </div>
        </section>
      </CardContent>
    </Card>
  )
}
