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
      <div className="atmo-hero relative overflow-hidden rounded-2xl border border-[#1e4f70] px-6 py-6 shadow-[0_14px_40px_rgba(16,42,67,0.16)]">
        <div className="pointer-events-none absolute -right-16 -top-16 size-56 rounded-full bg-[#2ec4b6]/12 blur-2xl" aria-hidden="true" />
        <div className="pointer-events-none absolute bottom-[-30px] left-[35%] size-40 rounded-full bg-[#e0b400]/10 blur-2xl" aria-hidden="true" />
        <div className="relative grid gap-6 xl:grid-cols-[minmax(0,1.5fr)_minmax(0,1fr)]">
          <div>
            <p className="inline-flex items-center gap-2 rounded-full border border-white/15 bg-white/10 px-3 py-1 text-[10px] font-semibold uppercase tracking-[0.16em] text-[#bfe7ef]">
              <Wind className="size-3.5" aria-hidden="true" />
              Atmospheric intelligence workspace
            </p>
            <h2 className="mt-3 text-[28px] font-semibold tracking-[-0.02em] text-white sm:text-[34px]">
              Trace pollution. Inspect evidence. Stay honest.
            </h2>
            <p className="mt-2 max-w-2xl text-[13px] leading-6 text-[#c9dced]">
              AeroTrace brings together ground observations, meteorological context, and evidence-linked hypotheses for Delhi-NCR PM2.5 investigations. {isDemo ? "You are viewing a clearly labeled synthetic demo case." : "You are viewing live metadata from configured sources."}
            </p>
            <div className="mt-5 flex flex-wrap gap-2">
              <button type="button" onClick={() => onNavigate("investigation")} className="press-feedback inline-flex items-center gap-2 rounded-lg bg-[#2ec4b6] px-4 py-2.5 text-[13px] font-medium text-[#082a30] shadow-[0_6px_16px_rgba(46,196,182,0.25)] hover:bg-[#5ad8ca]">
                Open investigation workspace <ArrowRight className="size-4" aria-hidden="true" />
              </button>
              <button type="button" onClick={() => onNavigate("evidence")} className="press-feedback inline-flex items-center gap-2 rounded-lg border border-white/20 bg-white/8 px-4 py-2.5 text-[13px] font-medium text-white hover:bg-white/12">
                View evidence library
              </button>
            </div>
          </div>
          <div className="grid grid-cols-2 gap-3">
            <HeroMetric label="Scope" value={isDemo ? investigation.region : "Delhi-NCR"} detail={isDemo ? investigation.pollutant : "PM2.5"} icon={<MapPinned className="size-4" />} accent="#7fe3d6" />
            <HeroMetric label="Workflow" value={isDemo ? statusLabel(investigation.workflowStatus) : "Unavailable"} detail={isDemo ? "Synthetic demo state" : "No live run connected"} icon={<Activity className="size-4" />} accent="#f2c36b" />
            <HeroMetric label="Sources" value={coverage ? `${source.available}/${source.total}` : "?"} detail={coverage ? source.label : "Coverage unavailable"} icon={<Database className="size-4" />} accent="#93c5fd" />
            <HeroMetric label="Stations" value={stationCount === null ? "?" : formatCount(stationCount)} detail={stationCount === null ? "Metadata unavailable" : "Station records"} icon={<Radio className="size-4" />} accent="#86efac" />
          </div>
        </div>
      </div>

      {/* Visual band: AQI context + spatial preview */}
      <div className="grid gap-6 xl:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        <SectionCard
          title="PM2.5 concentration context"
          description="Visual reference scale for concentration bands (?g/m?). This is concentration context, not the CPCB AQI index value."
          contentClassName="px-5 py-4"
        >
          <div className="grid gap-3 sm:grid-cols-6">
            <Band color="#2e9b5f" label="Good" range="0?30" />
            <Band color="#7fbf3f" label="Satisfactory" range="31?60" />
            <Band color="#e0b400" label="Moderate" range="61?90" />
            <Band color="#e67e22" label="Poor" range="91?120" />
            <Band color="#d64545" label="Very poor" range="121?250" />
            <Band color="#7a2e6b" label="Severe" range=">250" />
          </div>
          <div className="mt-4 flex flex-wrap items-center gap-3 text-[11px] text-foreground-muted">
            <span className="inline-flex items-center gap-2 rounded-md border border-border bg-surface-muted/50 px-2.5 py-1.5"><span className="size-2 rounded-full bg-[#0f8a7a]" /> Observation evidence</span>
            <span className="inline-flex items-center gap-2 rounded-md border border-border bg-surface-muted/50 px-2.5 py-1.5"><span className="size-2 rounded-full bg-[#5b6fd6]" /> Model output</span>
            <span className="inline-flex items-center gap-2 rounded-md border border-border bg-surface-muted/50 px-2.5 py-1.5"><span className="size-2 rounded-full bg-[#d97706]" /> Interpretation</span>
            <span className="inline-flex items-center gap-2 rounded-md border border-border bg-surface-muted/50 px-2.5 py-1.5"><Flame className="size-3 text-[#dc5a2a]" /> Fire context (when available)</span>
          </div>
        </SectionCard>

        <SectionCard
          title="Spatial preview"
          description="Open the Investigation workspace for the interactive map, layers, and station-level context."
          action={<button type="button" onClick={() => onNavigate("investigation")} className="press-feedback inline-flex items-center gap-1.5 rounded-md border border-[#9fd0da] bg-[#edf8fa] px-3 py-2 text-[12px] font-medium text-[#166477] hover:bg-[#e1f2f5]">Open map <ArrowRight className="size-3.5" aria-hidden="true" /></button>}
          contentClassName="p-0"
        >
          <button type="button" onClick={() => onNavigate("investigation")} className="group relative block w-full overflow-hidden rounded-b-lg text-left">
            <div className="h-[170px] bg-[linear-gradient(135deg,#d9edf2_0%,#c7dde8_35%,#b9d4c5_65%,#dce8d6_100%)]">
              <svg viewBox="0 0 600 220" className="h-full w-full" aria-hidden="true">
                <defs>
                  <pattern id="grid" width="40" height="40" patternUnits="userSpaceOnUse">
                    <path d="M 40 0 L 0 0 0 40" fill="none" stroke="rgba(22,58,90,0.10)" strokeWidth="1"/>
                  </pattern>
                </defs>
                <rect width="600" height="220" fill="url(#grid)" />
                <path d="M90,40 L260,35 L360,70 L420,150 L300,185 L140,165 Z" fill="rgba(31,122,140,0.10)" stroke="#1f7a8c" strokeWidth="2" strokeDasharray="6 5" />
                <circle cx="210" cy="95" r="26" fill="rgba(214,69,69,0.18)" stroke="#d64545" />
                <circle cx="290" cy="120" r="22" fill="rgba(230,126,34,0.18)" stroke="#e67e22" />
                <circle cx="340" cy="88" r="18" fill="rgba(224,180,0,0.18)" stroke="#e0b400" />
                <circle cx="170" cy="135" r="16" fill="rgba(127,191,63,0.2)" stroke="#7fbf3f" />
                <circle cx="250" cy="145" r="14" fill="rgba(123,138,152,0.2)" stroke="#7b8a98" />
                <path d="M120 80 L185 95" stroke="#5b8fd6" strokeWidth="2.5" />
                <path d="M185 95 l-8 -4 l2 4 l-2 4 z" fill="#5b8fd6" />
                <path d="M360 120 L300 115" stroke="#5b8fd6" strokeWidth="2.5" />
                <path d="M300 115 l8 -4 l-2 4 l2 4 z" fill="#5b8fd6" />
                <text x="24" y="200" fontSize="11" fill="#35556f" fontFamily="IBM Plex Sans, sans-serif">Delhi-NCR investigation area (illustrative preview)</text>
              </svg>
            </div>
            <div className="absolute bottom-3 right-3 inline-flex items-center gap-1.5 rounded-md bg-[#163a5a]/90 px-3 py-1.5 text-[11px] font-medium text-white shadow">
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
              <div className="rounded-xl border border-[#cfe3ea] bg-[linear-gradient(180deg,#f3fafb,#edf6f8)] p-4">
                <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-[#1f6f82]">Status note</p>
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
                      <span className={cn("size-2.5 rounded-full", available ? "bg-[#2e9b5f]" : "bg-[#94a3b3]")} aria-hidden="true" />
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
            <p className="mt-4 rounded-md border border-[#eadfd2] bg-[#fffaf5] px-3 py-2 text-[11px] leading-5 text-foreground-muted">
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
    <div className="rounded-xl border border-white/12 bg-white/8 p-3.5 backdrop-blur-[2px]">
      <div className="flex items-center justify-between gap-2">
        <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-[#b7d3e4]">{label}</p>
        <span style={{ color: accent }}>{icon}</span>
      </div>
      <p className="mt-2 text-[22px] font-semibold tracking-[-0.01em] text-white">{value}</p>
      <p className="mt-1 text-[11px] leading-4 text-[#b9cedd]">{detail}</p>
    </div>
  );
}

function Band({ color, label, range }: { color: string; label: string; range: string }) {
  return (
    <div className="overflow-hidden rounded-lg border border-border bg-white">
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
      className="press-feedback inline-flex items-center gap-1 rounded-md border border-[#b9d7de] bg-white/70 px-2.5 py-1.5 text-[11px] font-medium text-[#1a5f70] transition-colors duration-150 hover:bg-white"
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
    teal: "bg-[#e7f7f4] border-[#bde3db] text-[#0f6f64]",
    amber: "bg-[#fff8e8] border-[#f2dba7] text-[#a16207]",
    navy: "bg-[#edf3f8] border-[#c9d9e8] text-[#1e4f73]",
  } as const;
  return (
    <button
      type="button"
      onClick={onClick}
      className="interactive-surface group rounded-xl border border-border bg-panel p-4 text-left shadow-[0_2px_8px_rgba(16,42,67,0.04)] hover:border-[#b9ccd8] hover:bg-white focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]"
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
