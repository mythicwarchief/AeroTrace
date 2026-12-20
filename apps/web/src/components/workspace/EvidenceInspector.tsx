import type { ReactNode } from "react";
import { AlertTriangle, BarChart3, Eye, FileQuestion, FileText } from "lucide-react";

import { Badge } from "@/components/ui/badge";
import { formatUtc } from "@/lib/mappers";
import type {
  EvidenceBasis,
  EvidenceItem,
  EvidenceQualityStatus,
  EvidenceRelationship,
  InvestigationHypothesis,
} from "@/types/investigation";
import { cn } from "@/lib/utils";

interface EvidenceDetailInspectorProps {
  evidence: EvidenceItem[];
  hypotheses: InvestigationHypothesis[];
  selectedEvidenceId: string | null;
  selectedHypothesisId: string | null;
  onSelectEvidence: (id: string) => void;
  onSelectHypothesis: (id: string) => void;
  embedded?: boolean;
}

type RelationshipBadgeVariant = "supporting" | "contradictory" | "contextual" | "missing";

const BASIS_CONFIG: Record<
  EvidenceBasis,
  { label: string; icon: typeof Eye; className: string }
> = {
  observation: {
    label: "Observation",
    icon: Eye,
    className: "border-observation-border bg-observation-muted text-observation-foreground",
  },
  model_output: {
    label: "Model output",
    icon: BarChart3,
    className: "border-model-output-border bg-model-output-muted text-model-output-foreground",
  },
  interpretation: {
    label: "Interpretation",
    icon: FileQuestion,
    className: "border-interpretation-border bg-interpretation-muted text-interpretation-foreground",
  },
  derived: {
    label: "Derived diagnostic",
    icon: BarChart3,
    className: "border-model-output-border bg-model-output-muted text-model-output-foreground",
  },
  missing: {
    label: "Missing / unavailable",
    icon: AlertTriangle,
    className: "border-missing-border bg-missing-muted text-missing",
  },
};

const RELATIONSHIP_CONFIG: Record<
  EvidenceRelationship,
  { label: string; badgeVariant: RelationshipBadgeVariant; description: string }
> = {
  supporting: {
    label: "Supporting",
    badgeVariant: "supporting",
    description: "This record is presented as supporting the selected hypothesis.",
  },
  contradictory: {
    label: "Contradictory",
    badgeVariant: "contradictory",
    description: "This record is presented as conflicting with the selected hypothesis.",
  },
  contextual: {
    label: "Contextual",
    badgeVariant: "contextual",
    description: "This record provides context; it does not support or contradict by itself.",
  },
  missing: {
    label: "Missing",
    badgeVariant: "missing",
    description: "No qualified relationship was supplied for this hypothesis. The evidence record itself may still be available.",
  },
};

function qualityLabel(status: EvidenceQualityStatus): string {
  switch (status) {
    case "available":
      return "Available (not a scientific strength rating)";
    case "partial":
      return "Partial availability";
    case "valid":
      return "Valid";
    case "suspect":
      return "Suspect";
    case "missing":
      return "Missing";
  }
}

function qualityTone(status: EvidenceQualityStatus): string {
  switch (status) {
    case "available":
    case "partial":
      return "text-foreground-muted";
    case "valid":
      return "text-observation";
    case "suspect":
      return "text-suspect";
    case "missing":
      return "text-foreground-subtle";
  }
}

function MetadataRow({ label, value, mono = false }: { label: string; value: ReactNode; mono?: boolean }) {
  return (
    <div className="flex items-start justify-between gap-4 border-b border-border py-2 last:border-b-0">
      <dt className="shrink-0 text-[11px] text-foreground-muted">{label}</dt>
      <dd className={cn("min-w-0 text-right text-[12px] text-foreground", mono && "font-mono text-[11px]")}>{value}</dd>
    </div>
  );
}

export function EvidenceDetailInspector({
  evidence,
  hypotheses,
  selectedEvidenceId,
  selectedHypothesisId,
  onSelectEvidence,
  onSelectHypothesis,
  embedded = false,
}: EvidenceDetailInspectorProps) {
  const selected = evidence.find((item) => item.id === selectedEvidenceId) ?? evidence[0];
  const selectedHypothesis =
    hypotheses.find((h) => h.id === selectedHypothesisId) ?? hypotheses[0] ?? null;

  if (!selected) {
    return <p className="text-[13px] text-foreground-muted">No evidence is available for this investigation.</p>;
  }

  const basis = BASIS_CONFIG[selected.basis];
  const BasisIcon = basis.icon;
  const activeRelationship = selectedHypothesis
    ? (selected.relationships[selectedHypothesis.id] ?? "missing")
    : "missing";
  const activeRelationshipConfig = RELATIONSHIP_CONFIG[activeRelationship];
  const measurementValue = selected.measurement === null
    ? "No measurement"
    : selected.unit
      ? `${selected.measurement} ${selected.unit}`
      : selected.measurement;

  const content = (
    <div className={cn("flex flex-col gap-5", embedded ? "" : "p-4")}>
      <div className="flex flex-col gap-4 lg:flex-row lg:items-start lg:justify-between">
        <div className="min-w-0">
          <div className="flex flex-wrap items-center gap-2">
            <span className={cn("inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-[10px] font-medium", basis.className)}>
              <BasisIcon className="size-3" aria-hidden="true" />
              {basis.label}
            </span>
            <span className={cn("text-[11px] font-medium", qualityTone(selected.quality))}>
              {qualityLabel(selected.quality)}
            </span>
          </div>
          <h3 className="mt-3 text-[18px] font-semibold tracking-[-0.01em] text-foreground">{selected.title}</h3>
          <p className="mt-2 max-w-3xl text-[13px] leading-7 text-foreground-muted">{selected.summary}</p>
        </div>
        <div className="shrink-0 rounded-lg border border-border bg-surface-muted/30 px-4 py-3 lg:min-w-[240px]">
          <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">Selected record</p>
          <p className="mt-2 font-mono text-[11px] text-foreground-muted">{selected.id}</p>
          <p className="mt-2 text-[12px] text-foreground-muted">{selected.sourceLabel}</p>
        </div>
      </div>

      <div className="grid gap-5 xl:grid-cols-[minmax(0,1.1fr)_minmax(0,1fr)]">
        <div className="rounded-lg border border-border bg-panel px-4 py-4">
          <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">Provenance</p>
          <dl className="mt-3">
            <MetadataRow label="Source" value={<span className="inline-flex items-center gap-2"><FileText className="size-3.5 text-foreground-subtle" aria-hidden="true" />{selected.sourceLabel}</span>} />
            <MetadataRow label="Evidence basis" value={basis.label} />
            <MetadataRow label="Measurement / value" value={measurementValue} mono={selected.measurement !== null} />
            <MetadataRow label="Timestamp (UTC)" value={selected.timestampUtc ? formatUtc(selected.timestampUtc) : "Not provided"} mono={!!selected.timestampUtc} />
            <MetadataRow label="Geographic scope" value={selected.geographicScope || "Not provided"} />
            <MetadataRow label={selected.quality === "available" || selected.quality === "partial" ? "Availability" : "Quality / validation"} value={qualityLabel(selected.quality)} />
            <MetadataRow label="Provenance" value={selected.provenance} />
          </dl>
          {selected.limitations ? (
            <p className="mt-3 rounded-md border border-border bg-surface-muted/30 px-3 py-2 text-[11px] leading-5 text-foreground-muted">
              <span className="font-medium text-foreground">Limitations: </span>
              {selected.limitations}
            </p>
          ) : null}
        </div>

        <div className="rounded-lg border border-border bg-panel px-4 py-4">
          <div className="flex items-start justify-between gap-3">
            <div>
              <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">Relationship to hypothesis</p>
              <p className="mt-2 text-[13px] leading-6 text-foreground-muted">
                {selectedHypothesis ? selectedHypothesis.name : "No hypothesis selected."}
              </p>
            </div>
            <Badge variant={activeRelationshipConfig.badgeVariant} className="normal-case tracking-normal">
              {activeRelationshipConfig.label}
            </Badge>
          </div>
          <p className="mt-3 text-[12px] leading-6 text-foreground-muted">{activeRelationshipConfig.description}</p>

          <div className="mt-4 space-y-2">
            {hypotheses.map((h) => {
              const relationship = selected.relationships[h.id] ?? "missing";
              const config = RELATIONSHIP_CONFIG[relationship];
              const active = h.id === selectedHypothesis?.id;
              return (
                <button
                  key={h.id}
                  type="button"
                  onClick={() => onSelectHypothesis(h.id)}
                  aria-pressed={active}
                  className={cn(
                    "press-feedback flex w-full items-center justify-between gap-3 rounded-lg border px-3 py-2.5 text-left transition-all duration-150",
                    "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring",
                    active
                      ? "border-accent-brand-border bg-accent-brand-muted shadow-[inset_3px_0_0_var(--app-accent-brand)]"
                      : "border-border bg-surface-muted/20 hover:border-border-strong hover:bg-surface-muted/40",
                  )}
                >
                  <span className="min-w-0 text-[12px] text-foreground">{h.name}</span>
                  <Badge variant={config.badgeVariant} className="shrink-0 normal-case tracking-normal">
                    {config.label}
                  </Badge>
                </button>
              );
            })}
          </div>
        </div>
      </div>

      <div>
        <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">All evidence records</p>
        <div className="mt-3 grid gap-2 sm:grid-cols-2 xl:grid-cols-3">
          {evidence.map((item) => {
            const active = item.id === selected.id;
            const itemBasis = BASIS_CONFIG[item.basis];
            return (
              <button
                key={item.id}
                type="button"
                onClick={() => onSelectEvidence(item.id)}
                aria-pressed={active}
                className={cn(
                  "press-feedback rounded-lg border px-3 py-3 text-left transition-all duration-150",
                  "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring",
                  active
                    ? "border-accent-brand-border bg-accent-brand-muted shadow-[0_1px_2px_var(--app-shadow-card),inset_3px_0_0_var(--app-accent-brand)]"
                    : "border-border bg-panel hover:border-border-strong hover:bg-surface-muted/20",
                )}
              >
                <div className="flex items-start justify-between gap-2">
                  <p className="min-w-0 text-[12px] font-medium leading-5 text-foreground">{item.title}</p>
                  <span className={cn("mt-0.5 size-2 shrink-0 rounded-full", item.quality === "missing" ? "bg-missing" : item.basis === "observation" ? "bg-observation" : item.basis === "model_output" ? "bg-model-output" : "bg-interpretation")} aria-hidden="true" />
                </div>
                <p className="mt-2 text-[10px] text-foreground-subtle">{itemBasis.label}</p>
              </button>
            );
          })}
        </div>
      </div>
    </div>
  );

  if (embedded) return content;
  return <div className="rounded-lg border border-border bg-panel">{content}</div>;
}
