import { Settings2 } from "lucide-react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { InvestigationScopeDraft } from "@/types/investigation-workflow";

/**
 * Presentational scope-configuration step.
 *
 * Contract dependency (NOT wired): POST /api/v1/investigations request body.
 * The real scope fields (region/bbox/window/options) are NOT assumed. This panel only
 * captures an explicit "configuration confirmed" intent so the workflow state machine
 * has a deliberate gate before creation. When the POST contract is confirmed, replace
 * this with real form fields and a typed draft.
 */

export function InvestigationScopePanel({
  analysisSelected,
  episodeSelected,
  draft,
  onConfirmChange,
  disabled = false,
}: {
  analysisSelected: boolean;
  episodeSelected: boolean;
  draft: InvestigationScopeDraft;
  onConfirmChange: (confirmed: boolean) => void;
  disabled?: boolean;
}) {
  const ready = analysisSelected && episodeSelected;
  return (
    <Card className="min-w-0">
      <CardHeader className="px-5 py-4">
        <div>
          <CardTitle className="text-[15px] font-semibold tracking-[-0.01em] text-foreground">
            Investigation scope
          </CardTitle>
          <CardDescription className="mt-1 text-[12px] leading-5">
            Confirm the scope before creating an investigation. Real scope inputs will map to the POST contract when integrated.
          </CardDescription>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface-muted px-2 py-1 text-[10px] font-medium text-foreground-subtle">
          <Settings2 className="size-3" aria-hidden="true" />
          Step 3
        </span>
      </CardHeader>
      <CardContent className="px-5 py-4">
        {!ready ? (
          <div className="rounded-lg border border-dashed border-border bg-surface-muted/20 px-4 py-5">
            <p className="text-[13px] font-medium text-foreground">Select analysis and episode first</p>
            <p className="mt-1 text-[12px] leading-6 text-foreground-muted">
              Scope configuration becomes available after an analysis run and an episode are selected.
            </p>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="rounded-md border border-border bg-surface-muted/30 px-3 py-3">
              <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">Scope inputs (pending contract)</p>
              <p className="mt-2 text-[12px] leading-6 text-foreground-muted">
                The request body for <code className="font-mono text-[11px]">POST /api/v1/investigations</code> is not wired in this build.
                No scope fields are guessed. When the contract is confirmed, this panel will expose the real inputs (for example region, time window, or episode reference) and validate them before submit.
              </p>
            </div>

            <label className={cn("press-feedback flex cursor-pointer items-start gap-3 rounded-md border px-3 py-3 transition-all duration-150",
              draft.confirmed ? "border-accent-brand-border bg-accent-brand-muted/20 shadow-[inset_3px_0_0_var(--color-accent-brand)]" : "border-border bg-panel hover:border-border-strong hover:bg-surface-muted/30",
              disabled && "cursor-not-allowed opacity-60 hover:transform-none")}>
              <input
                type="checkbox"
                className="mt-0.5 size-4 accent-[var(--accent-brand)]"
                checked={draft.confirmed}
                disabled={disabled}
                onChange={(e) => onConfirmChange(e.target.checked)}
              />
              <span className="min-w-0">
                <span className="block text-[13px] font-medium text-foreground">Scope reviewed for this investigation</span>
                <span className="mt-1 block text-[12px] leading-5 text-foreground-muted">
                  Confirms the selected analysis/episode are the intended inputs. It does not create or run an investigation.
                </span>
              </span>
            </label>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
