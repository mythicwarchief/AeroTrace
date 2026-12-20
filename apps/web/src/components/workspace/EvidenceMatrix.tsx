import { useEffect, useRef } from "react";

import { Card, CardContent, CardHeader, CardTitle, CardDescription } from "@/components/ui/card";
import type {
  EvidenceBasis,
  EvidenceItem,
  EvidenceRelationship,
  InvestigationHypothesis,
} from "@/types/investigation";
import { cn } from "@/lib/utils";

interface EvidenceMatrixProps {
  hypotheses: InvestigationHypothesis[];
  evidence: EvidenceItem[];
  selectedEvidenceId: string | null;
  selectedHypothesisId: string | null;
  onSelectEvidence: (id: string) => void;
  onSelectHypothesis: (id: string) => void;
}

const RELATIONSHIP_CONFIG: Record<
  EvidenceRelationship,
  { label: string; short: string; cellClassName: string; dot: string; chip: string }
> = {
  supporting: {
    label: "Supporting",
    short: "Supports",
    cellClassName: "bg-observation-muted",
    dot: "bg-observation",
    chip: "text-observation-foreground",
  },
  contradictory: {
    label: "Contradictory",
    short: "Contradicts",
    cellClassName: "bg-suspect-muted",
    dot: "bg-suspect",
    chip: "text-suspect-foreground",
  },
  contextual: {
    label: "Contextual",
    short: "Context",
    cellClassName: "bg-accent-brand-muted",
    dot: "bg-accent-brand",
    chip: "text-context-foreground",
  },
  missing: {
    label: "Missing",
    short: "Missing",
    cellClassName: "bg-missing-muted",
    dot: "bg-missing",
    chip: "text-foreground-muted",
  },
};

const BASIS_CONFIG: Record<EvidenceBasis, { label: string; className: string }> = {
  observation: {
    label: "Observation",
    className: "border-observation-border bg-observation-muted text-observation-foreground",
  },
  model_output: {
    label: "Model output",
    className: "border-model-output-border bg-model-output-muted text-model-output-foreground",
  },
  interpretation: {
    label: "Interpretation",
    className: "border-interpretation-border bg-interpretation-muted text-interpretation-foreground",
  },
  derived: {
    label: "Derived diagnostic",
    className: "border-model-output-border bg-model-output-muted text-model-output-foreground",
  },
  missing: {
    label: "Missing / unavailable",
    className: "border-missing-border bg-missing-muted text-foreground-muted",
  },
};

export function EvidenceMatrix({
  hypotheses,
  evidence,
  selectedEvidenceId,
  selectedHypothesisId,
  onSelectEvidence,
  onSelectHypothesis,
}: EvidenceMatrixProps) {
  const selectedCellRef = useRef<HTMLButtonElement | null>(null);
  const evidenceIndex = evidence.findIndex((item) => item.id === selectedEvidenceId);
  const hypothesisIndex = hypotheses.findIndex((h) => h.id === selectedHypothesisId);

  useEffect(() => {
    selectedCellRef.current?.focus();
  }, [selectedEvidenceId, selectedHypothesisId]);

  function handleCellKeyDown(e: React.KeyboardEvent<HTMLButtonElement>, row: number, col: number) {
    const maxRow = evidence.length - 1;
    const maxCol = hypotheses.length - 1;
    let nextRow = row;
    let nextCol = col;

    switch (e.key) {
      case "ArrowRight":
        nextCol = Math.min(maxCol, col + 1);
        break;
      case "ArrowLeft":
        nextCol = Math.max(0, col - 1);
        break;
      case "ArrowDown":
        nextRow = Math.min(maxRow, row + 1);
        break;
      case "ArrowUp":
        nextRow = Math.max(0, row - 1);
        break;
      case "Home":
        nextCol = 0;
        if (e.ctrlKey) nextRow = 0;
        break;
      case "End":
        nextCol = maxCol;
        if (e.ctrlKey) nextRow = maxRow;
        break;
      default:
        return;
    }

    if (nextRow === row && nextCol === col) return;
    e.preventDefault();
    onSelectEvidence(evidence[nextRow].id);
    onSelectHypothesis(hypotheses[nextCol].id);
  }

  return (
    <Card className="overflow-hidden">
      <CardHeader className="gap-4 px-5 py-4 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <CardTitle className="text-[16px] font-semibold tracking-[-0.01em] text-foreground">
            Evidence relationship matrix
          </CardTitle>
          <CardDescription className="mt-1 max-w-3xl text-[12px] leading-6">
            Rows are evidence records. Columns are candidate hypotheses. Select a cell to inspect provenance and the stated relationship.
          </CardDescription>
        </div>
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-[11px] text-foreground-muted">
          {(Object.keys(RELATIONSHIP_CONFIG) as EvidenceRelationship[]).map((key) => (
            <span key={key} className="inline-flex items-center gap-2">
              <span className={cn("size-2 rounded-full", RELATIONSHIP_CONFIG[key].dot)} aria-hidden="true" />
              {RELATIONSHIP_CONFIG[key].label}
            </span>
          ))}
        </div>
      </CardHeader>
      <CardContent className="px-0 py-0">
        <p className="sr-only" aria-live="polite">
          Selected evidence: {selectedEvidenceId ?? "none"}. Selected hypothesis: {selectedHypothesisId ?? "none"}.
        </p>
        <div className="overflow-auto">
          <table className="w-full min-w-[920px] border-collapse text-left" role="grid" aria-label="Evidence by hypothesis relationship matrix">
            <thead>
              <tr className="border-b border-border bg-surface-muted/40">
                <th scope="col" className="sticky left-0 z-10 min-w-[280px] border-r border-border bg-surface-muted/40 px-5 py-3 text-[11px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">
                  Evidence record
                </th>
                <th scope="col" className="min-w-[140px] border-r border-border px-4 py-3 text-[11px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">
                  Basis
                </th>
                {hypotheses.map((h, index) => {
                  const selected = h.id === selectedHypothesisId;
                  return (
                    <th
                      key={h.id}
                      scope="col"
                      className={cn(
                        "min-w-[190px] border-r border-border px-4 py-3 align-bottom last:border-r-0",
                        selected && "bg-accent-brand-muted/30",
                      )}
                    >
                      <button
                        type="button"
                        onClick={() => onSelectHypothesis(h.id)}
                        className={cn(
                          "press-feedback w-full rounded-md px-1 py-1 text-left transition-colors duration-150",
                          "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring",
                          selected ? "bg-panel/50" : "hover:bg-panel/50",
                        )}
                        aria-pressed={selected}
                        aria-label={`Select hypothesis: ${h.name}`}
                      >
                        <p className="font-mono text-[10px] text-foreground-subtle">H{index + 1}</p>
                        <p className={cn("mt-1 text-[12px] font-medium leading-5", selected ? "text-foreground" : "text-foreground-muted")}>
                          {h.name.replace(" (candidate)", "")}
                        </p>
                      </button>
                    </th>
                  );
                })}
              </tr>
            </thead>
            <tbody>
              {evidence.map((item, rowIndex) => {
                const rowSelected = item.id === selectedEvidenceId;
                const basis = BASIS_CONFIG[item.basis];
                return (
                  <tr key={item.id} className={cn("border-b border-border last:border-b-0", rowSelected && "bg-surface-muted/20")}>
                    <th scope="row" className={cn("sticky left-0 z-10 border-r border-border bg-panel px-5 py-3 align-top", rowSelected && "bg-surface-muted")}>
                      <button
                        type="button"
                        onClick={() => onSelectEvidence(item.id)}
                        className={cn(
                          "press-feedback w-full rounded-md px-1 py-1 text-left transition-colors duration-150",
                          "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring",
                          rowSelected ? "bg-panel/40" : "hover:bg-surface-muted/60",
                        )}
                        aria-pressed={rowSelected}
                        aria-label={`Select evidence: ${item.title}`}
                      >
                        <p className={cn("text-[13px] font-medium leading-5", rowSelected ? "text-foreground" : "text-foreground-muted")}>
                          {item.title}
                        </p>
                        <p className="mt-1 font-mono text-[10px] leading-4 text-foreground-subtle">{item.id}</p>
                      </button>
                    </th>
                    <td className="border-r border-border px-4 py-3 align-top">
                      <span className={cn("inline-flex items-center rounded-md border px-2 py-0.5 text-[10px] font-medium", basis.className)}>
                        {basis.label}
                      </span>
                      <p className="mt-2 text-[11px] leading-5 text-foreground-subtle">{item.sourceLabel}</p>
                    </td>
                    {hypotheses.map((h, colIndex) => {
                      const relationship = item.relationships[h.id] ?? "missing";
                      const config = RELATIONSHIP_CONFIG[relationship];
                      const isSelected = rowSelected && h.id === selectedHypothesisId;
                      const isTabStop =
                        (evidenceIndex === rowIndex && hypothesisIndex === colIndex) ||
                        (evidenceIndex === -1 && hypothesisIndex === -1 && rowIndex === 0 && colIndex === 0);

                      return (
                        <td key={h.id} className={cn("border-r border-border px-2 py-2 align-middle last:border-r-0 transition-colors duration-150", config.cellClassName, isSelected && "bg-panel/30 shadow-[inset_0_0_0_1px_var(--app-accent-brand-border)]")}>
                          <button
                            ref={isSelected ? selectedCellRef : undefined}
                            type="button"
                            tabIndex={isTabStop ? 0 : -1}
                            role="gridcell"
                            aria-selected={isSelected}
                            aria-label={`${item.title}. ${h.name}. ${config.label}.`}
                            onClick={() => {
                              onSelectEvidence(item.id);
                              onSelectHypothesis(h.id);
                            }}
                            onKeyDown={(e) => handleCellKeyDown(e, rowIndex, colIndex)}
                            onFocus={() => {
                              onSelectEvidence(item.id);
                              onSelectHypothesis(h.id);
                            }}
                            className={cn(
                              "press-feedback flex w-full items-center justify-between gap-2 rounded-md px-2.5 py-2.5 text-left transition-all duration-150",
                              "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring",
                              isSelected
                                ? "bg-panel text-foreground shadow-[inset_0_0_0_1px_var(--app-accent-brand-border),0_1px_2px_var(--app-shadow-card)]"
                                : "hover:bg-panel/70",
                            )}
                          >
                            <span className="inline-flex items-center gap-2">
                              <span className={cn("size-2.5 rounded-full transition-transform duration-150", config.dot, isSelected && "scale-125 ring-2 ring-[var(--app-ring-offset)] shadow-sm")} aria-hidden="true" />
                              <span className={cn("text-[12px] font-medium", config.chip)}>{config.short}</span>
                            </span>
                            <span className={cn("font-mono text-[10px] transition-all duration-150", isSelected ? "translate-x-0 text-accent-brand opacity-100" : "-translate-x-1 text-foreground-subtle opacity-0")}>
                              Selected
                            </span>
                          </button>
                        </td>
                      );
                    })}
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <div className="border-t border-border px-5 py-3 text-[11px] leading-5 text-foreground-muted">
          <span className="font-medium text-foreground">Reading guide:</span> &quot;Supporting&quot; or &quot;Contradictory&quot; describes the relationship stated by the record; it is not a computed score. &quot;Missing&quot; means no record was available.
        </div>
      </CardContent>
    </Card>
  );
}
