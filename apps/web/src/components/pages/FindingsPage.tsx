import { SectionCard, FieldRow } from "@/components/ui/page-primitives";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/states";
import type { InvestigationSummary, HypothesisOutcome } from "@/types/investigation";
import { cn } from "@/lib/utils";
import { CheckCircle2, CircleHelp, ShieldAlert, XCircle } from "lucide-react";

function outcomeBadge(outcome: HypothesisOutcome): { className: string; label: string; icon: typeof CheckCircle2 } {
  switch (outcome) {
    case "supported":
      return { className: "border-observation-border bg-observation-muted text-observation-foreground", label: "Supported", icon: CheckCircle2 };
    case "partially_supported":
      return { className: "border-interpretation-border bg-interpretation-muted text-interpretation-foreground", label: "Partially supported", icon: CircleHelp };
    case "unsupported":
      return { className: "border-suspect-border bg-suspect-muted text-suspect-foreground", label: "Unsupported", icon: XCircle };
    case "inconclusive":
      return { className: "border-missing-border bg-missing-muted text-foreground-muted", label: "Inconclusive", icon: CircleHelp };
  }
}

function outcomeAccent(outcome: HypothesisOutcome): string {
  switch (outcome) {
    case "supported": return "var(--app-observation)";
    case "partially_supported": return "var(--app-interpretation)";
    case "unsupported": return "var(--app-suspect)";
    case "inconclusive": return "var(--app-missing)";
  }
}

export function FindingsPage({
  mode,
  investigation,
}: {
  mode: "demo" | "live";
  investigation: InvestigationSummary | null;
}) {
  const isDemo = mode === "demo" && investigation;

  if (!isDemo) {
    return (
      <div className="flex flex-col gap-6">
        <div className="atmo-hero-subtle rounded-2xl border border-[var(--app-hero-border)] px-6 py-6">
          <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--app-hero-label)]">Findings</p>
          <h2 className="mt-2 text-[26px] font-semibold tracking-[-0.02em] text-[var(--app-hero-text)]">Investigation outcomes</h2>
          <p className="mt-2 max-w-2xl text-[13px] leading-6 text-[var(--app-hero-muted)]">Hypothesis assessments and evidence-backed conclusions appear here when a verified live investigation result is available.</p>
        </div>
        <SectionCard
          title="Findings"
          description="Investigation outcomes and hypothesis assessments."
        >
          <EmptyState
            title="No live findings available"
            description="The running API does not expose investigation or report endpoints in this build. Findings cannot be shown without a verified backend result. Demo mode contains a synthetic example for layout review."
            className="py-10"
          />
        </SectionCard>
        <SectionCard title="What will appear here" description="When the findings endpoint is connected.">
          <ul className="grid gap-3 text-[13px] leading-6 text-foreground-muted sm:grid-cols-2">
            <li className="rounded-md border border-border bg-surface-muted/30 px-3 py-3">Hypothesis assessments with explicit outcomes and rationale.</li>
            <li className="rounded-md border border-border bg-surface-muted/30 px-3 py-3">Supporting and contradictory evidence references per claim.</li>
            <li className="rounded-md border border-border bg-surface-muted/30 px-3 py-3">Coverage/freshness limitations and data quality notes.</li>
            <li className="rounded-md border border-border bg-surface-muted/30 px-3 py-3">A clear inconclusive state when evidence is insufficient.</li>
          </ul>
        </SectionCard>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="atmo-hero-subtle rounded-2xl border border-[var(--app-hero-border)] px-6 py-6 shadow-[0_14px_40px_var(--app-shadow-strong)]">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--app-hero-label)]">Findings · Demo fixture</p>
            <h2 className="mt-2 text-[26px] font-semibold tracking-[-0.02em] text-[var(--app-hero-text)]">Hypothesis assessment</h2>
            <p className="mt-2 max-w-3xl text-[13px] leading-6 text-[var(--app-hero-muted)]">
              Candidate explanations for the selected episode. Outcomes reflect evidence relationships in this synthetic demo — they are not real investigation conclusions.
            </p>
          </div>
          <Badge variant="demo" className="normal-case tracking-normal border-[var(--app-hero-glass-strong)] bg-[var(--app-hero-glass)] text-[var(--app-hero-text)]">Synthetic demo</Badge>
        </div>
      </div>

      <SectionCard
        title="Case outcome"
        description="Summary of the demo investigation fixture. This is not a real backend result."
      >
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">Status note</p>
            <p className="mt-2 max-w-3xl text-[14px] leading-7 text-foreground">{investigation.statusNote}</p>
            <div className="mt-4 flex flex-wrap gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-md border border-missing-border bg-missing-muted px-2.5 py-1.5 text-[11px] font-medium text-foreground-muted">
                <ShieldAlert className="size-3.5" aria-hidden="true" />
                Outcome: inconclusive (demo)
              </span>
              <span className="inline-flex items-center rounded-md border border-[var(--app-callout-border)] bg-[var(--app-callout-bg)] px-2.5 py-1.5 text-[11px] text-[var(--app-callout-text)]">
                {investigation.hypotheses.length} candidate hypotheses
              </span>
            </div>
          </div>
          <dl className="rounded-xl border border-[var(--app-map-border)] bg-[linear-gradient(180deg,var(--app-map-header-from),var(--app-chart-panel-to))] px-4 py-3">
            <FieldRow label="Investigation" value={investigation.investigationId} mono />
            <FieldRow label="Region" value={investigation.region} />
            <FieldRow label="Pollutant" value={investigation.pollutant} />
            <FieldRow label="Window (UTC)" value={investigation.windowLabel} mono />
          </dl>
        </div>
      </SectionCard>

      <div>
        <div className="mb-3 flex items-end justify-between gap-4">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.16em] text-accent-brand">Candidate hypotheses</p>
            <h3 className="mt-1 text-[20px] font-semibold tracking-[-0.01em] text-foreground">Evidence-linked explanations</h3>
            <p className="mt-1 text-[12px] leading-5 text-foreground-muted">
              Each hypothesis is a candidate explanation. Relationships to evidence are shown in the Evidence Library.
            </p>
          </div>
        </div>
        <div className="grid gap-4">
          {investigation.hypotheses.map((h, index) => {
            const badge = outcomeBadge(h.outcome);
            const Icon = badge.icon;
            const accent = outcomeAccent(h.outcome);
            return (
              <article key={h.id} className="overflow-hidden rounded-xl border border-border bg-panel shadow-[0_2px_10px_var(--app-shadow-card)]">
                <div className="h-1 w-full" style={{ background: `linear-gradient(90deg, ${accent}, ${accent}33)` }} aria-hidden="true" />
                <div className="p-5">
                  <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
                    <div className="min-w-0">
                      <div className="flex items-center gap-2">
                        <span className="inline-flex size-6 items-center justify-center rounded-md bg-[var(--app-navy-soft)] font-mono text-[10px] font-semibold text-[var(--app-hero-text)]">H{index + 1}</span>
                        <p className="text-[10px] uppercase tracking-[0.12em] text-foreground-subtle">Candidate hypothesis</p>
                      </div>
                      <h3 className="mt-2 text-[17px] font-semibold tracking-[-0.01em] text-foreground">{h.name}</h3>
                    </div>
                    <span className={cn("inline-flex shrink-0 items-center gap-1.5 rounded-md border px-2.5 py-1.5 text-[11px] font-medium", badge.className)}>
                      <Icon className="size-3.5" aria-hidden="true" />
                      {badge.label}
                    </span>
                  </div>
                  <p className="mt-3 max-w-4xl text-[13px] leading-7 text-foreground-muted">{h.rationale}</p>
                  <p className="mt-4 font-mono text-[10px] text-foreground-subtle">{h.id}</p>
                </div>
              </article>
            );
          })}
        </div>
      </div>
    </div>
  );
}
