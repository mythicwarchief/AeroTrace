import type { InvestigationSummary } from "@/types/investigation"
import { cn } from "@/lib/utils"

interface InvestigationOverviewProps {
  investigation: InvestigationSummary
  embedded?: boolean
}

function formatOutcome(outcome: string): string {
  return outcome.replaceAll("_", " ")
}

function outcomeTone(outcome: string): string {
  if (outcome === "supported") return "text-observation"
  if (outcome === "partially_supported") return "text-interpretation"
  if (outcome === "unsupported") return "text-suspect"
  return "text-missing"
}

function MetaRow({ label, value, mono = false }: { label: string; value: string; mono?: boolean }) {
  return (
    <div className="flex min-w-0 items-start justify-between gap-2 border-b border-border py-1.5 last:border-b-0">
      <span className="text-[10px] uppercase tracking-wide text-foreground-subtle">{label}</span>
      <span className={cn("min-w-0 break-words text-right text-[11px] text-foreground", mono && "metric-value")}>
        {value}
      </span>
    </div>
  )
}

export function InvestigationOverview({ investigation, embedded = false }: InvestigationOverviewProps) {
  const hypothesis = investigation.hypotheses[0]

  const content = (
    <>
      <div>
        <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-interpretation">
          Selected investigation
        </p>
        <h2 className="font-editorial mt-1 text-lg font-semibold leading-snug text-foreground">
          Winter pollution episode analysis
        </h2>
        <p className="mt-1.5 text-[11px] leading-relaxed text-foreground-muted">{investigation.statusNote}</p>
      </div>

      <div className="mt-3 rounded border border-border bg-background-elevated px-2.5 py-1.5">
        <MetaRow label="Episode" value={investigation.episodeId} mono />
        <MetaRow label="Region" value={investigation.region} />
        <MetaRow label="Pollutant" value={investigation.pollutant} mono />
        <MetaRow label="Window (UTC)" value={investigation.windowLabel} mono />
      </div>

      {hypothesis ? (
        <div className="mt-3 border-t border-border pt-3">
          <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-foreground-muted">
            Candidate hypothesis
          </p>
          <p className="font-editorial mt-1 text-base font-semibold leading-snug text-foreground">
            {hypothesis.name}
          </p>
          <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-[11px]">
            <span className="text-foreground-subtle">Outcome</span>
            <span className={cn("metric-value uppercase tracking-wide", outcomeTone(hypothesis.outcome))}>
              {formatOutcome(hypothesis.outcome)}
            </span>
          </div>
          <p className="mt-2 text-[11px] leading-relaxed text-foreground-muted">
            <span className="text-foreground-subtle">Rationale: </span>
            {hypothesis.rationale}
          </p>
          <p className="mt-1 text-[10px] text-foreground-subtle">
            No confidence value or evidence-strength score is displayed.
          </p>
        </div>
      ) : (
        <p className="mt-3 border-t border-border pt-3 text-[11px] text-foreground-muted">
          No candidate hypothesis data available for this investigation.
        </p>
      )}
    </>
  )

  if (embedded) return <div className="min-w-0">{content}</div>
  return <div className="rounded border border-border bg-panel p-3">{content}</div>
}
