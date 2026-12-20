import { CalendarClock, Info } from "lucide-react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";

/**
 * Presentational episode selector.
 *
 * Contract dependency (NOT wired): GET /api/v1/analysis/runs/{analysis_id}
 * (returns analysis details including episodes). Episode field shape is unknown, so this
 * component renders only caller-provided labels/metadata.
 */

export interface EpisodeOption {
  /** Opaque episode ID returned by the API. */
  id: string;
  label: string;
  meta?: string | null;
}

export function EpisodeSelectionPanel({
  analysisSelected,
  options,
  selectedId,
  onSelect,
  loading = false,
  error = null,
  disabled = false,
}: {
  analysisSelected: boolean;
  options: EpisodeOption[];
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
            Episode
          </CardTitle>
          <CardDescription className="mt-1 text-[12px] leading-5">
            Choose the episode to investigate within the selected analysis run.
          </CardDescription>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface-muted px-2 py-1 text-[10px] font-medium text-foreground-subtle">
          <CalendarClock className="size-3" aria-hidden="true" />
          Step 2
        </span>
      </CardHeader>
      <CardContent className="px-5 py-4">
        {!analysisSelected ? (
          <div className="rounded-lg border border-dashed border-border bg-surface-muted/20 px-4 py-5">
            <p className="text-[13px] font-medium text-foreground">Select an analysis first</p>
            <p className="mt-1 text-[12px] leading-6 text-foreground-muted">
              Episodes are scoped to an analysis run. Once an analysis is selected, its episodes will be loaded for selection.
            </p>
          </div>
        ) : loading ? (
          <p className="text-[12px] text-foreground-muted">Loading episodes?</p>
        ) : error ? (
          <div className="rounded-md border border-suspect-border bg-suspect-muted/30 px-3 py-3 text-[12px] leading-6 text-foreground-muted">
            <p className="font-medium text-suspect-foreground">Episodes unavailable</p>
            <p className="mt-1">{error}</p>
          </div>
        ) : options.length === 0 ? (
          <div className="rounded-lg border border-dashed border-border-strong bg-surface-muted/20 px-4 py-5">
            <div className="flex items-start gap-3">
              <Info className="mt-0.5 size-4 shrink-0 text-foreground-subtle" aria-hidden="true" />
              <div>
                <p className="text-[13px] font-medium text-foreground">No episodes loaded</p>
                <p className="mt-1 text-[12px] leading-6 text-foreground-muted">
                  Episodes will be listed from the selected analysis detail response when the endpoint is integrated. No episode IDs are assumed.
                </p>
              </div>
            </div>
          </div>
        ) : (
          <ul className="space-y-2" role="listbox" aria-label="Episodes">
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
