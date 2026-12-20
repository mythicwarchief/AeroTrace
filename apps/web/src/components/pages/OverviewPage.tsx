import type { ReactNode } from "react";
import { ArrowRight, Database, Flame, MapPinned, Radio, Wind, Activity } from "lucide-react";

import { SectionCard, FieldRow } from "@/components/ui/page-primitives";
import { EmptyState } from "@/components/ui/states";
import { formatCount, formatFreshnessStatus, formatUtcRange, sourceStatusLabel } from "@/lib/mappers";
import type { EnvironmentalCoverageResponse, StationListResponse } from "@/types/api";
import type { AppSection } from "@/types/navigation";
import type { InvestigationSummary } from "@/types/investigation";
import { cn } from "@/lib/utils";

function scopeValue(inv: InvestigationSummary): string {
  return `${inv.region} ? ${inv.pollutant}`;
}

function sourceAvailability(coverage: EnvironmentalCoverageResponse | null): { available: number; total: number; label: string } {
  const keys = ["openaq", "era5", "firms"] as const;
  const total = keys.length;
  const available = keys.filter((k) => coverage?.sources?.[k]?.status === "available").length;
  return { available, total, label: `${available} of ${total} sources available` };
}

function statusLabel(status: InvestigationSummary["workflowStatus"] | null): string {
  if (!status) return "No workflow";
  return status.charAt(0).toUpperCase() + status.slice(1);
}

export function OverviewPage({
  mode,
  investigation,
  coverage,
  stations,
  onNavigate,
}: {
  mode: "demo" | "live";
  investigation: InvestigationSummary | null;
  coverage: EnvironmentalCoverageResponse | null;
  stations: StationListResponse | null;
  onNavigate: (section: AppSection) => void;
}) {
  const isDemo = mode === "demo" && investigation;
  const source = sourceAvailability(coverage);
  const stationCount = stations?.items?.length ?? null;
  const coverageWindow = coverage
    ? formatUtcRange(coverage.start_time, coverage.end_time)
    : "Unavailable";

  return (
    <div className="flex flex-col gap-6">
      {/* Hero */}
      <div className="atmo-hero relative overflow-hidden rounded-2xl border border-[var(--app-hero-border)] px-6 py-6 shadow-[0_14px_40px_var(--app-shadow-strong)]">
        <div className="pointer-events-none absolute -right-16 -top-16 size-56 rounded-full bg-[var(--app-hero-glow-teal)] blur-2xl" aria-hidden="true" />
        <div className="pointer-events-none absolute bottom-[-30px] left-[35%] size-40 rounded-full bg-[var(--app-hero-glow-amber)] blur-2xl" aria-hidden="true" />
        <div className="relative grid gap-6 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
          <div>
            <p className="inline-flex items-center gap-2 rounded-full border border-[var(--app-hero-glass)] bg-[var(--app-hero-glass)] px-3 py-1 text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--app-hero-label)]">
              <Wind className="size-3.5" aria-hidden="true" />
              Atmospheric intelligence workspace
            </p>
            <h2 className="mt-3 text-[28px] font-semibold tracking-[-0.02em] text-[var(--app-hero-text)] sm:text-[34px]">
              Trace pollution. Inspect evidence. Stay honest.
            </h2>
            <p className="mt-2 max-w-2xl text-[13px] leading-6 text-[var(--app-hero-muted)]">
              AeroTrace brings together ground observations, meteorological context, and evidence-linked hypotheses for Delhi-NCR PM2.5 investigations. {isDemo ? "You are viewing a clearly labeled synthetic demo case." : "You are viewing live metadata from configured sources."}
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              <button type="button" onClick={() => onNavigate("investigation")} className="press-feedback inline-flex items-center gap-2 rounded-lg bg-[var(--app-teal-glow)] px-4 py-2.5 text-[13px] font-medium text-[var(--app-navy)] shadow-[0_6px_16px_var(--app-shadow-teal)] hover:brightness-110">
                Open investigation workspace <ArrowRight className="size-4" aria-hidden="true" />
              </button>
              <button type="button" onClick={() => onNavigate("evidence")} className="press-feedback inline-flex items-center gap-2 rounded-lg border border-[var(--app-hero-glass-strong)] bg-[var(--app-hero-glass)] px-4 py-2.5 text-[13px] font-medium text-[var(--app-hero-text)] hover:bg-[var(--app-hero-glass-hover)]">
                View evidence library
              </button>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <HeroMetric label="Scope" value={isDemo ? investigation.region : "Delhi-NCR"} detail={isDemo ? investigation.pollutant : "PM2.5"} icon={<MapPinned className="size-4" />} accent="var(--app-accent-bright)" />
            <HeroMetric label="Workflow" value={isDemo ? statusLabel(investigation.workflowStatus) : "Unavailable"} detail={isDemo ? "Synthetic demo state" : "No live run connected"} icon={<Activity className="size-4" />} accent="var(--app-sidebar-status-warning)" />
            <HeroMetric label="Sources" value={coverage ? `${source.available}/${source.total}` : "?"} detail={coverage ? source.label : "Coverage unavailable"} icon={<Database className="size-4" />} accent="var(--app-chart-5)" />
            <HeroMetric label="Stations" value={stationCount === null ? "?" : formatCount(stationCount)} detail={stationCount === null ? "Metadata unavailable" : "Station records"} icon={<Radio className="size-4" />} accent="var(--app-aqi-satisfactory)" />
          </div>
        </div>
      </div>

      {/* Visual band: AQI context + spatial preview */}
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        <SectionCard
          title="PM2.5 concentration context"
          description="Visual reference scale for concentration bands (µg/m³). This is concentration context, not the CPCB AQI index value."
          contentClassName="px-5 py-4"
        >
          <div className="grid gap-3 sm:grid-cols-6">
            <Band color="var(--app-aqi-good)" label="Good" range="0–30" />
            <Band color="var(--app-aqi-satisfactory)" label="Satisfactory" range="31–60" />
            <Band color="var(--app-aqi-moderate)" label="Moderate" range="61–90" />
            <Band color="var(--app-aqi-poor)" label="Poor" range="91–120" />
            <Band color="var(--app-aqi-very-poor)" label="Very poor" range="121–250" />
            <Band color="var(--app-aqi-severe)" label="Severe" range=">250" />
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-3 text-[11px] text-foreground-muted">
            <span className="inline-flex items-center gap-2 rounded-md border border-border bg-surface-muted/50 px-2.5 py-1.5"><span className="size-2 rounded-full bg-observation" /> Observation evidence</span>
            <span className="inline-flex items-center gap-2 rounded-md border border-border bg-surface-muted/50 px-2.5 py-1.5"><span className="size-2 rounded-full bg-model-output" /> Model output</span>
            <span className="inline-flex items-center gap-2 rounded-md border border-border bg-surface-muted/50 px-2.5 py-1.5"><span className="size-2 rounded-full bg-interpretation" /> Interpretation</span>
            <span className="inline-flex items-center gap-2 rounded-md border border-border bg-surface-muted/50 px-2.5 py-1.5"><Flame className="size-3 text-suspect" /> Fire context (when available)</span>
          </div>
        </SectionCard>

        <SectionCard
          title="Spatial preview"
          description="Open the Investigation workspace for the interactive map, layers, and station-level context."
          action={<button type="button" onClick={() => onNavigate("investigation")} className="press-feedback inline-flex items-center gap-1.5 rounded-md border border-accent-brand-border bg-accent-brand-muted px-3 py-2 text-[12px] font-medium text-accent-brand hover:brightness-110">Open map <ArrowRight className="size-3.5" aria-hidden="true" /></button>}
          contentClassName="p-0"
        >
          <button type="button" onClick={() => onNavigate("investigation")} className="group relative block w-full overflow-hidden rounded-b-lg text-left">
            <div className="h-[170px] bg-[linear-gradient(135deg,var(--app-map-header-from)_0%,var(--app-map-header-to)_35%,var(--app-map-surface)_65%,var(--app-map-panel-soft)_100%)]">
              <svg viewBox="0 0 600 220" className="h-full w-full" aria-hidden="true">
                <defs>
                  <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
                    <path d="M 40 0 L 0 0 0 40" fill="none" stroke="var(--app-map-grid-line)" strokeWidth="1"/>
                  </pattern>
                </defs>
                <rect width="600" height="220" fill="url(#grid)" />
                <path d="M90,40 L260,35 L360,70 L420,150 L300,185 L140,165 Z" fill="var(--app-context-teal-bg)" stroke="var(--app-accent-brand)" strokeWidth="2" strokeDasharray="6 5" />
                <circle cx="210" cy="95" r="26" fill="var(--app-aqi-very-poor)" fillOpacity="0.18" stroke="var(--app-aqi-very-poor)" />
                <circle cx="290" cy="120" r="22" fill="var(--app-aqi-poor)" fillOpacity="0.18" stroke="var(--app-aqi-poor)" />
                <circle cx="340" cy="88" r="18" fill="var(--app-aqi-moderate)" fillOpacity="0.18" stroke="var(--app-aqi-moderate)" />
                <circle cx="170" cy="135" r="16" fill="var(--app-aqi-satisfactory)" fillOpacity="0.20" stroke="var(--app-aqi-satisfactory)" />
                <circle cx="250" cy="145" r="14" fill="var(--app-missing)" fillOpacity="0.20" stroke="var(--app-missing)" />
                <path d="M120 80 L185 95" stroke="var(--app-chart-5)" strokeWidth="2.5" />
                <path d="M185 95 l-8 -4 l2 4 l-2 4 z" fill="var(--app-chart-5)" />
                <path d="M360 120 L300 115" stroke="var(--app-chart-5)" strokeWidth="2.5" />
                <path d="M300 115 l8 -4 l-2 4 l2 4 z" fill="var(--app-chart-5)" />
                <text x="24" y="200" fontSize="11" fill="var(--app-map-legend)" fontFamily="IBM Plex Sans, sans-serif">Delhi-NCR investigation area (illustrative preview)</text>
              </svg>
            </div>
            <div className="absolute bottom-3 right-3 inline-flex items-center gap-1.5 rounded-md bg-[var(--app-navy-soft)]/90 px-3 py-1.5 text-[11px] font-medium text-[var(--app-hero-text)] shadow">
              Interactive map <ArrowRight className="size-3.5 transition-transform duration-200 group-hover:translate-x-1" />
            </div>
          </button>
        </SectionCard>
      </div>

      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.7fr)_minmax(0,1fr)]">
        <SectionCard
          title="Case summary"
          description={isDemo ? "A static demo investigation used to review the evidence workflow." : "Live mode shows metadata only. Findings and evidence are shown only when available from the API."}
          action={
            <button
              type="button"
              onClick={() => onNavigate("investigation")}
              className="press-feedback inline-flex items-center gap-1.5 rounded-md border border-border bg-panel px-3 py-2 text-[12px] font-medium text-foreground-muted transition-colors duration-150 hover:border-border-strong hover:bg-surface-muted hover:text-foreground"
            >
              Open investigation <ArrowRight className="size-3.5" aria-hidden="true" />
            </button>
          }
        >
          {isDemo ? (
            <div className="grid gap-6 lg:grid-cols-2">
              <dl className="space-y-0">
                <FieldRow label="Investigation ID" value={investigation.investigationId} mono />
                <FieldRow label="Episode" value={investigation.episodeId} mono />
                <FieldRow label="Scope" value={scopeValue(investigation)} />
                <FieldRow label="Window (UTC)" value={investigation.windowLabel} mono />
              </dl>
              <div className="rounded-xl border border-[var(--app-callout-border)] bg-[linear-gradient(180deg,var(--app-callout-bg),var(--app-surface-muted))] p-4">
                <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-accent-brand">Status note</p>
                <p className="mt-2 text-[13px] leading-7 text-foreground-muted">{investigation.statusNote}</p>
                <div className="mt-4 flex flex-wrap gap-2">
                  <NavChip label="View findings" onClick={() => onNavigate("findings")} />
                  <NavChip label="Open evidence library" onClick={() => onNavigate("evidence")} />
                </div>
              </div>
            </div>
          ) : (
            <div className="grid gap-6 lg:grid-cols-2">
              <dl className="space-y-0">
                <FieldRow label="Scope" value="Delhi-NCR ? PM2.5" />
                <FieldRow label="Requested window" value={coverageWindow} mono />
                <FieldRow label="Coverage freshness" value={coverage ? formatFreshnessStatus(coverage.data_freshness.freshness_status) : "Unavailable"} />
                <FieldRow label="API connection" value={coverage ? "Metadata endpoints queried" : "No coverage response"} />
              </dl>
              <EmptyState
                title="No live investigation record"
                description="This build does not load investigation or report endpoints. Live view is limited to source coverage and station metadata returned by the API."
                className="py-6"
              />
            </div>
          )}
        </SectionCard>

        <SectionCard title="Source status" description="Configured sources and their current availability.">
          <ul className="space-y-3">
            {(["openaq", "era5", "firms"] as const).map((key) => {
              const summary = coverage?.sources?.[key];
              const label = key === "openaq" ? "OpenAQ" : key === "era5" ? "ERA5" : "NASA FIRMS";
              const detail =
                key === "openaq"
                  ? "Ground observations."
                  : key === "era5"
                    ? "Meteorological reanalysis."
                    : "Fire detections (not requested for this dataset).";
              const status = sourceStatusLabel(summary);
              const available = summary?.status === "available";
              return (
                <li key={key} className="flex items-start justify-between gap-4 border-b border-border pb-3 last:border-b-0 last:pb-0">
                  <div className="min-w-0">
                    <div className="flex items-center gap-2">
                      <span className={cn("size-2.5 rounded-full", available ? "bg-aqi-good" : "bg-[var(--app-status-dot-muted)]")} aria-hidden="true" />
                      <p className="text-[13px] font-medium text-foreground">{label}</p>
                    </div>
                    <p className="mt-1 pl-4 text-[12px] leading-5 text-foreground-muted">{detail}</p>
                  </div>
                  <span className={cn("shrink-0 rounded-md px-2 py-0.5 text-[11px]", available ? "bg-observation-muted text-observation-foreground" : "bg-missing-muted text-foreground-subtle")}>
                    {coverage ? status : "Unknown"}
                  </span>
                </li>
              );
            })}
          </ul>
          {mode === "live" && !coverage ? (
            <p className="mt-4 text-[12px] text-foreground-muted">Source status will appear when coverage loads.</p>
          ) : null}
          {isDemo ? (
            <p className="mt-4 rounded-md border border-[var(--app-note-border)] bg-[var(--app-note-bg)] px-3 py-2 text-[11px] leading-5 text-foreground-muted">
              Demo note: FIRMS is shown as unavailable/unknown context and is not treated as evidence.
            </p>
          ) : null}
        </SectionCard>
      </div>

      <div className="grid gap-4 md:grid-cols-3">
        <ContextLink
          icon={<MapPinned className="size-4" />}
          title="Investigation workspace"
          description="Interactive map, station context, and atmospheric time series."
          onClick={() => onNavigate("investigation")}
          accent="teal"
        />
        <ContextLink
          icon={<Radio className="size-4" />}
          title="Findings"
          description={isDemo ? "Review candidate hypotheses and the demo outcome." : "No live findings available from the API."}
          onClick={() => onNavigate("findings")}
          accent="amber"
        />
        <ContextLink
          icon={<Database className="size-4" />}
          title="Evidence library"
          description={isDemo ? "Inspect evidence records, relationships, and provenance." : "Evidence records appear only when provided by the API."}
          onClick={() => onNavigate("evidence")}
          accent="navy"
        />
      </div>
    </div>
  );
}

function HeroMetric({ label, value, detail, icon, accent }: { label: string; value: string; detail: string; icon: ReactNode; accent: string }) {
  return (
    <div className="rounded-xl border border-[var(--app-hero-glass)] bg-[var(--app-hero-glass)] p-3.5 backdrop-blur-[2px]">
      <div className="flex items-center justify-between gap-2">
        <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-[var(--app-hero-label)]">{label}</p>
        <span style={{ color: accent }}>{icon}</span>
      </div>
      <p className="mt-2 text-[22px] font-semibold tracking-[-0.01em] text-[var(--app-hero-text)]">{value}</p>
      <p className="mt-1 text-[11px] leading-4 text-[var(--app-hero-muted)]">{detail}</p>
    </div>
  );
}

function Band({ color, label, range }: { color: string; label: string; range: string }) {
  return (
    <div className="overflow-hidden rounded-lg border border-border bg-panel">
      <div className="h-2.5" style={{ backgroundColor: color }} aria-hidden="true" />
      <div className="px-2.5 py-2">
        <p className="text-[11px] font-medium text-foreground">{label}</p>
        <p className="font-mono text-[10px] text-foreground-subtle">{range}</p>
      </div>
    </div>
  );
}

function NavChip({ label, onClick }: { label: string; onClick: () => void }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="press-feedback inline-flex items-center gap-1 rounded-md border border-accent-brand-border bg-[var(--app-hero-glass)] px-2.5 py-1.5 text-[11px] font-medium text-accent-brand transition-colors duration-150 hover:bg-[var(--app-hero-glass-strong)]"
    >
      {label}
      <ArrowRight className="size-3" aria-hidden="true" />
    </button>
  );
}

function ContextLink({
  icon,
  title,
  description,
  onClick,
  accent,
}: {
  icon: ReactNode;
  title: string;
  description: string;
  onClick: () => void;
  accent: "teal" | "amber" | "navy";
}) {
  const accentStyles = {
    teal: "bg-[var(--app-context-teal-bg)] border-[var(--app-context-teal-border)] text-[var(--app-context-teal-text)]",
    amber: "bg-[var(--app-context-amber-bg)] border-[var(--app-context-amber-border)] text-[var(--app-context-amber-text)]",
    navy: "bg-[var(--app-context-navy-bg)] border-[var(--app-context-navy-border)] text-[var(--app-context-navy-text)]",
  } as const;
  return (
    <button
      type="button"
      onClick={onClick}
      className="interactive-surface group rounded-xl border border-border bg-panel p-4 text-left shadow-[0_2px_8px_var(--app-shadow-card)] hover:border-border-strong focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
    >
      <div className="flex items-center justify-between gap-3">
        <div className={cn("flex size-10 items-center justify-center rounded-lg border", accentStyles[accent])}>
          {icon}
        </div>
        <ArrowRight className="size-4 text-foreground-subtle transition-transform duration-200 ease-out group-hover:translate-x-1" aria-hidden="true" />
      </div>
      <p className="mt-4 text-[14px] font-medium text-foreground">{title}</p>
      <p className="mt-1 text-[12px] leading-6 text-foreground-muted">{description}</p>
    </button>
  );
}
