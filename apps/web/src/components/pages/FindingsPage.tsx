import { SectionCard, FieldRow } from "@/components/ui/page-primitives";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/states";
import type { InvestigationSummary, HypothesisOutcome } from "@/types/investigation";
import { cn } from "@/lib/utils";
import { CheckCircle2, CircleHelp, ShieldAlert, XCircle } from "lucide-react";
import type { LiveReport } from "@/lib/live-report";
import { getApiOrigin } from "@/lib/api-client";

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
  report,
}: {
  mode: "demo" | "live";
  investigation: InvestigationSummary | null;
  report?: LiveReport | null;
}) {
  const isDemo = mode === "demo" && investigation;

  if (!investigation || (!isDemo && !report)) {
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
            description="Select analysis and episode inputs in Investigation, or open an existing API job. Only verified backend facts from a loaded internal report are shown here."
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
            <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--app-hero-label)]">Findings · {isDemo ? "Demo fixture" : "Actual API report"}</p>
            <h2 className="mt-2 text-[26px] font-semibold tracking-[-0.02em] text-[var(--app-hero-text)]">Hypothesis assessment</h2>
            <p className="mt-2 max-w-3xl text-[13px] leading-6 text-[var(--app-hero-muted)]">
              {isDemo ? "Candidate explanations from a synthetic demo, not real investigation conclusions." :
                "Verified backend facts with source references. Model interpretations are withheld; execution completion does not establish causal attribution."}
            </p>
          </div>
          <Badge variant="demo" className="normal-case tracking-normal border-[var(--app-hero-glass-strong)] bg-[var(--app-hero-glass)] text-[var(--app-hero-text)]">{isDemo ? "Synthetic demo" : "Internal only · review required"}</Badge>
        </div>
      </div>

      <SectionCard
        title="Case outcome"
        description={isDemo ? "Summary of a synthetic fixture, not a real backend result." : "Original report status; scientific attribution remains inconclusive."}
      >
        <div className="grid gap-6 lg:grid-cols-[minmax(0,1.4fr)_minmax(0,1fr)]">
          <div>
            <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">Status note</p>
            <p className="mt-2 max-w-3xl text-[14px] leading-7 text-foreground">{investigation.statusNote}</p>
            <div className="mt-4 flex flex-wrap gap-2">
              <span className="inline-flex items-center gap-1.5 rounded-md border border-missing-border bg-missing-muted px-2.5 py-1.5 text-[11px] font-medium text-foreground-muted">
                <ShieldAlert className="size-3.5" aria-hidden="true" />
                Outcome: inconclusive {isDemo ? "(demo)" : "— scientific review required"}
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

      {!isDemo && report ? <>
        <SectionCard title="Report verification" description="Job completion, agent execution and scientific verification are separate.">
          <dl>
            <FieldRow label="API job" value={investigation.workflowStatus} />
            <FieldRow label="Agent execution" value={report.executionStatus} />
            <FieldRow label="Report mode" value={report.mode} />
            <FieldRow label="Verification" value={report.verificationStatus} />
            <FieldRow label="Publication" value="internal_only — not canonical publication" />
            <FieldRow label="Verified backend facts" value={String(report.claims.length)} />
            <FieldRow label="Rejected claims withheld" value={String(report.rejectedIds.length)} />
            <FieldRow label="Interpretations requiring review" value={String(report.reviewIds.length)} />
            <FieldRow label="FIRMS detection count" value={report.detectionCount === null ? "Unknown / unavailable" : String(report.detectionCount)} />
            <FieldRow label="Temporal overlap" value={report.overlap === null ? "Unknown / unassessed" : String(report.overlap)} />
            <FieldRow label="Trajectory" value={report.trajectoryAvailable ? "Supplied" : "Unavailable — not evidence against transport"} />
          </dl>
          <p className="mt-3 text-[13px]">{report.conclusion}</p>
          <a className="mt-3 inline-block text-[12px] text-accent-brand"
            href={`${getApiOrigin()}/api/v1/investigations/${encodeURIComponent(report.investigationId)}/report`}
            target="_blank" rel="noreferrer">Open structured internal report JSON</a>
        </SectionCard>
        <SectionCard title="Agent execution stages" description="Stage success is not scientific verification.">
          {report.stages.map((stage) => <p key={stage.agentId} className="py-2 text-[13px]">
            {stage.agentId}: {stage.status} · {stage.modelCalls ?? "unknown"} model calls{stage.error ? ` · ${stage.error}` : ""}
          </p>)}
        </SectionCard>
        <SectionCard title="Verified backend facts" description="Only accepted metric bindings. Rejected and review-required narrative text is never displayed.">
          {report.claims.length === 0 ? <p>No eligible exact facts were verified.</p> :
            <ul className="space-y-3">{report.claims.map((claim) => <li key={claim.id} className="rounded border border-border p-3">
              <p className="text-[13px]">{claim.statement}</p>
              <p className="mt-1 break-all font-mono text-[11px]">{claim.id} · {claim.evidenceId}</p>
              <p className="mt-1 text-[11px]">Method: {claim.method ?? "not supplied"} · version: {claim.version ?? "not supplied"}</p>
            </li>)}</ul>}
        </SectionCard>
        <SectionCard title="Missing data and scientific limitations">
          <ul className="space-y-2 text-[13px]">{[...report.missing, ...report.limitations].map((note, i) =>
            <li key={`${i}-${note}`}>{note}</li>)}</ul>
        </SectionCard>
      </> : null}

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
