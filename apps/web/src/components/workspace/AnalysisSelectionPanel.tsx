import { Database, Info } from "lucide-react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

/**
 * Presentational analysis-run selector.
 *
 * Contract dependency (NOT wired): GET /api/v1/analysis/runs (cursor-paginated, optional region filter).
 * The item shape is unknown until the backend contract is confirmed, so this component accepts
 * a generic opaque option shape and renders only caller-provided labels/metadata.
 */

export interface AnalysisRunOption {
  /** Opaque ID returned by the API. */
  id: string;
  /** Human-readable label supplied by the adapter/caller (never fabricated here). */
  label: string;
  /** Optional secondary metadata supplied by the adapter/caller. */
  meta?: string | null;
}

export function AnalysisSelectionPanel({
  options,
  selectedId,
  onSelect,
  loading = false,
  error = null,
  disabled = false,
}: {
  options: AnalysisRunOption[];
  selectedId: string | null;
  onSelect: (id: string) => void;
  loading?: boolean;
  error?: string | null;
  disabled?: boolean;
}) {
  return (
    <Card className="min-w-0">
      <CardHeader className="px-5 py-4">
        <div>
          <CardTitle className="text-[15px] font-semibold tracking-[-0.01em] text-foreground">
            Analysis run
          </CardTitle>
          <CardDescription className="mt-1 text-[12px] leading-5">
            Select a persisted analysis run to investigate. Episodes are loaded from the selected analysis.
          </CardDescription>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface-muted px-2 py-1 text-[10px] font-medium text-foreground-subtle">
          <Database className="size-3" aria-hidden="true" />
          Step 1
        </span>
      </CardHeader>
      <CardContent className="px-5 py-4">
        {loading ? (
          <p className="text-[12px] text-foreground-muted">Loading analysis runs?</p>
        ) : error ? (
          <div className="rounded-md border border-suspect-border bg-suspect-muted/30 px-3 py-3 text-[12px] leading-6 text-foreground-muted">
            <p className="font-medium text-suspect-foreground">Analysis runs unavailable</p>
            <p className="mt-1">{error}</p>
          </div>
        ) : options.length === 0 ? (
          <div className="rounded-lg border border-dashed border-border-strong bg-surface-muted/20 px-4 py-5">
            <div className="flex items-start gap-3">
              <Info className="mt-0.5 size-4 shrink-0 text-foreground-subtle" aria-hidden="true" />
              <div>
                <p className="text-[13px] font-medium text-foreground">No analysis runs loaded</p>
                <p className="mt-1 text-[12px] leading-6 text-foreground-muted">
                  This panel will list persisted analysis runs from <code className="font-mono text-[11px]">GET /api/v1/analysis/runs</code> once
                  the endpoint is integrated. No analysis IDs are assumed or hardcoded.
                </p>
              </div>
            </div>
          </div>
        ) : (
          <ul className="space-y-2" role="listbox" aria-label="Analysis runs">
            {options.map((option) => {
              const selected = option.id === selectedId;
              return (
                <li key={option.id}>
                  <button
                    type="button"
                    role="option"
                    aria-selected={selected}
                    disabled={disabled}
                    onClick={() => onSelect(option.id)}
                    className={cn(
                      "press-feedback flex w-full items-start justify-between gap-3 rounded-md border px-3 py-3 text-left transition-all duration-150",
                      "focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]",
                      selected
                        ? "border-accent-brand-border bg-accent-brand-muted/30 shadow-[inset_3px_0_0_var(--color-accent-brand),0_1px_2px_rgba(15,23,42,0.03)]"
                        : "border-border bg-panel hover:border-border-strong hover:bg-surface-muted/30",
                      disabled && "cursor-not-allowed opacity-60 hover:transform-none",
                    )}
                  >
                    <div className="min-w-0">
                      <p className="text-[13px] font-medium text-foreground">{option.label}</p>
                      {option.meta ? <p className="mt-1 text-[11px] leading-5 text-foreground-muted">{option.meta}</p> : null}
                      <p className="mt-1 font-mono text-[10px] text-foreground-subtle">{option.id}</p>
                    </div>
                    <span className={cn("mt-1 inline-flex size-4 shrink-0 items-center justify-center rounded-full border transition-all duration-180",
                      selected ? "border-accent-brand bg-accent-brand" : "border-border-strong bg-panel"
                    )} aria-hidden="true">
                      <span className={cn("size-1.5 rounded-full bg-white transition-transform duration-180", selected ? "scale-100" : "scale-0")} />
                    </span>
                  </button>
                </li>
              );
            })}
          </ul>
        )}
      </CardContent>
    </Card>
  );
}
