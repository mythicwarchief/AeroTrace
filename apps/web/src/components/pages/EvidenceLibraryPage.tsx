import { SectionCard } from "@/components/ui/page-primitives";
import { Badge } from "@/components/ui/badge";
import { EmptyState } from "@/components/ui/states";
import { EvidenceMatrix } from "@/components/workspace/EvidenceMatrix";
import { EvidenceDetailInspector } from "@/components/workspace/EvidenceInspector";
import type { InvestigationSummary } from "@/types/investigation";

export function EvidenceLibraryPage({
  mode,
  investigation,
  selectedEvidenceId,
  selectedHypothesisId,
  onSelectEvidence,
  onSelectHypothesis,
}: {
  mode: "demo" | "live";
  investigation: InvestigationSummary | null;
  selectedEvidenceId: string | null;
  selectedHypothesisId: string | null;
  onSelectEvidence: (id: string) => void;
  onSelectHypothesis: (id: string) => void;
}) {
  const isDemo = mode === "demo" && investigation;

  if (!isDemo) {
    return (
      <div className="flex flex-col gap-6">
        <div className="atmo-hero-subtle rounded-2xl border border-[#1e4f70] px-6 py-6">
          <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[#9fd0da]">Evidence library</p>
          <h2 className="mt-2 text-[26px] font-semibold tracking-[-0.02em] text-white">Evidence & provenance</h2>
          <p className="mt-2 max-w-2xl text-[13px] leading-6 text-[#c9dced]">Source records, relationships, and provenance appear here only when backed by a verified investigation result.</p>
        </div>
        <SectionCard
          title="Evidence library"
          description="Source records, relationships, and provenance for investigation claims."
        >
          <EmptyState
            title="No live evidence records"
            description="Evidence is displayed only when returned by a verified API investigation result. This build does not fabricate evidence, relationships, or provenance."
            className="py-10"
          />
        </SectionCard>
        <SectionCard title="Evidence rules" description="How AeroTrace treats evidence.">
          <ul className="grid gap-3 text-[13px] leading-6 text-foreground-muted sm:grid-cols-2">
            <li className="rounded-md border border-border bg-surface-muted/30 px-3 py-3">Observations, model outputs, and interpretations are labeled separately.</li>
            <li className="rounded-md border border-border bg-surface-muted/30 px-3 py-3">Missing evidence remains visible and is never treated as support.</li>
            <li className="rounded-md border border-border bg-surface-muted/30 px-3 py-3">Provenance includes source, time window, and location context when known.</li>
            <li className="rounded-md border border-border bg-surface-muted/30 px-3 py-3">Conflicting signals can coexist; the system may remain inconclusive.</li>
          </ul>
        </SectionCard>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="atmo-hero-subtle rounded-2xl border border-[#1e4f70] px-6 py-6">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <p className="text-[10px] font-semibold uppercase tracking-[0.16em] text-[#9fd0da]">Evidence library ? Demo fixture</p>
            <h2 className="mt-2 text-[26px] font-semibold tracking-[-0.02em] text-white">Evidence matrix & provenance</h2>
            <p className="mt-2 max-w-3xl text-[13px] leading-6 text-[#c9dced]">
              Review how evidence relates to candidate hypotheses. Relationships are explicit and evidence-based; missing records stay visible. This is a synthetic demo, not a real investigation result.
            </p>
          </div>
          <Badge variant="demo" className="normal-case tracking-normal border-white/20 bg-white/10 text-white">Synthetic demo</Badge>
        </div>
      </div>

      <EvidenceMatrix
        hypotheses={investigation.hypotheses}
        evidence={investigation.evidence}
        selectedEvidenceId={selectedEvidenceId}
        selectedHypothesisId={selectedHypothesisId}
        onSelectEvidence={onSelectEvidence}
        onSelectHypothesis={onSelectHypothesis}
      />

      <SectionCard
        title="Evidence detail"
        description="Provenance and per-hypothesis relationship for the selected record."
      >
        <EvidenceDetailInspector
          evidence={investigation.evidence}
          hypotheses={investigation.hypotheses}
          selectedEvidenceId={selectedEvidenceId}
          selectedHypothesisId={selectedHypothesisId}
          onSelectEvidence={onSelectEvidence}
          onSelectHypothesis={onSelectHypothesis}
          embedded
        />
      </SectionCard>
    </div>
  );
}
