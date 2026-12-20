import { SectionCard } from "@/components/ui/page-primitives";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/states";
import { EvidenceMatrix } from "@/components/workspace/EvidenceMatrix";
import { EvidenceDetailInspector } from "@/components/workspace/EvidenceInspector";
import type { InvestigationSummary } from "@/types/investigation";
import type { LiveReport } from "@/lib/live-report";

export function EvidenceLibraryPage({
  mode,
  investigation,
  selectedEvidenceId,
  selectedHypothesisId,
  onSelectEvidence,
  onSelectHypothesis,
  report,
}: {
  mode: "demo" | "live";
  investigation: InvestigationSummary | null;
  selectedEvidenceId: string | null;
  selectedHypothesisId: string | null;
  onSelectEvidence: (id: string) => void;
  onSelectHypothesis: (id: string) => void;
  report?: LiveReport | null;
}) {
  const isDemo = mode === "demo" && investigation;

  if (!investigation || (!isDemo && !report)) {
    return (
      <div className="flex flex-col gap-6">
        <Hero
          eyebrow="Evidence library "
          title="Evidence library"
          description="Evidence records and relationships are shown only when available from the API."
        />
        <EmptyState
          title="No live evidence records"
            description="Load a completed API investigation first. No synthetic evidence is substituted while the report is unavailable."
        />
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <Hero
        eyebrow={isDemo ? "Demo investigation" : "Actual API report · internal only"}
        title="Evidence library"
        description={isDemo ? "Static synthetic evidence for layout review." : "Original evidence IDs and embedded provenance from the verified report. Context links do not establish source contribution."}
      />

      <SectionCard
        title="Case context"
        description="Evidence is never presented as a measurement unless its source basis is explicit."
        action={<Badge variant="demo" className="normal-case tracking-normal">{isDemo ? "Synthetic demo" : "Internal only · inconclusive attribution"}</Badge>}
      >
        <div className="grid gap-3 sm:grid-cols-3 text-[12px]">
          <p><span className="font-semibold text-foreground">Investigation:</span> <span className="font-mono text-foreground-muted">{investigation.investigationId}</span></p>
          <p><span className="font-semibold text-foreground">Region:</span> <span className="text-foreground-muted">{investigation.region}</span></p>
          <p><span className="font-semibold text-foreground">Pollutant:</span> <span className="text-foreground-muted">{investigation.pollutant}</span></p>
        </div>
      </SectionCard>

      <SectionCard
        title="Evidence relationships"
        description="Cells show the recorded relationship between each evidence record and hypothesis. Select a cell to inspect provenance."
      >
        <EvidenceMatrix
          hypotheses={investigation.hypotheses}
          evidence={investigation.evidence}
          selectedEvidenceId={selectedEvidenceId}
          selectedHypothesisId={selectedHypothesisId}
          onSelectEvidence={onSelectEvidence}
          onSelectHypothesis={onSelectHypothesis}
        />
      </SectionCard>

      <EvidenceDetailInspector
        evidence={investigation.evidence}
        hypotheses={investigation.hypotheses}
        selectedEvidenceId={selectedEvidenceId}
        selectedHypothesisId={selectedHypothesisId}
        onSelectEvidence={onSelectEvidence}
        onSelectHypothesis={onSelectHypothesis}
      />
    </div>
  );
}

function Hero({ eyebrow, title, description }: { eyebrow: string; title: string; description: string }) {
  return (
    <div className="atmo-hero-subtle relative overflow-hidden rounded-2xl border border-[var(--app-hero-border)] px-6 py-6 shadow-[0_14px_40px_var(--app-shadow-strong)]">
      <div className="pointer-events-none absolute -right-16 -top-16 size-56 rounded-full bg-[var(--app-hero-glow-teal-soft)] blur-2xl" aria-hidden="true" />
      <div className="relative">
        <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[var(--app-hero-label)]">{eyebrow}</p>
        <h2 className="mt-2 text-[28px] font-semibold tracking-[-0.02em] text-[var(--app-hero-text)] sm:text-[32px]">{title}</h2>
        <p className="mt-2 max-w-2xl text-[13px] leading-6 text-[var(--app-hero-muted)]">{description}</p>
      </div>
    </div>
  );
}
