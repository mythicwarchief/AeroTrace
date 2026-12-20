import { useReducer } from "react";
import { RotateCcw } from "lucide-react";

import { SectionCard } from "@/components/ui/page-primitives";
import { AnalysisSelectionPanel } from "@/components/workspace/AnalysisSelectionPanel";
import { EpisodeSelectionPanel } from "@/components/workspace/EpisodeSelectionPanel";
import { InvestigationScopePanel } from "@/components/workspace/InvestigationScopePanel";
import { WorkflowStatusPanel } from "@/components/workspace/WorkflowStatusPanel";
import {
  INITIAL_INVESTIGATION_WORKFLOW_STATE,
  reduceInvestigationWorkflow,
} from "@/types/investigation-workflow";

/**
 * Presentational workflow planner for the future investigation flow.
 *
 * This composes isolated step panels and a local reducer state machine. It makes NO API calls
 * and holds NO hardcoded analysis/episode IDs. Real options will be injected by a data hook/adapter
 * once GET /api/v1/analysis/runs and GET /api/v1/analysis/runs/{analysis_id} contracts are wired.
 */
export function InvestigationWorkflowPlanner() {
  const [state, dispatch] = useReducer(reduceInvestigationWorkflow, INITIAL_INVESTIGATION_WORKFLOW_STATE);

  const hasSelection = state.selection.analysisId !== null;

  return (
    <SectionCard
      title="Investigation workflow"
      description="Prepare and track an investigation. Steps become active as backend endpoints are connected; nothing here is executed automatically."
      action={
        hasSelection || state.status !== "idle" ? (
          <button
            type="button"
            onClick={() => dispatch({ type: "reset" })}
            className="press-feedback inline-flex items-center gap-1.5 rounded-md border border-border bg-panel px-3 py-2 text-[12px] font-medium text-foreground-muted transition-colors duration-150 hover:border-border-strong hover:bg-surface-muted hover:text-foreground"
          >
            <RotateCcw className="size-3.5" aria-hidden="true" />
            Reset selection
          </button>
        ) : null
      }
    >
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
        <div className="space-y-4">
          <AnalysisSelectionPanel
            options={[]}
            selectedId={state.selection.analysisId}
            onSelect={(id) => dispatch({ type: "select_analysis", analysisId: id })}
          />
          <EpisodeSelectionPanel
            analysisSelected={hasSelection}
            options={[]}
            selectedId={state.selection.episodeId}
            onSelect={(id) => dispatch({ type: "select_episode", episodeId: id })}
          />
          <InvestigationScopePanel
            analysisSelected={hasSelection}
            episodeSelected={state.selection.episodeId !== null}
            draft={state.scope}
            onConfirmChange={(confirmed) => dispatch({ type: "set_scope_configured", configured: confirmed })}
          />

          <div className="rounded-md border border-border bg-surface-muted/20 px-4 py-3">
            <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">Create investigation (not connected)</p>
            <p className="mt-2 text-[12px] leading-6 text-foreground-muted">
              When the API is wired, this step will call <code className="font-mono text-[11px]">POST /api/v1/investigations</code>, then poll
              {" "}<code className="font-mono text-[11px]">GET /api/v1/investigations/{"{id}"}</code> for status and load results/report on completion.
              No request is made in this build.
            </p>
            <button
              type="button"
              disabled
              className="mt-3 inline-flex min-h-9 cursor-not-allowed items-center rounded-md border border-border bg-surface-muted px-3 py-2 text-[12px] font-medium text-foreground-subtle"
              aria-disabled="true"
              title="Disabled until investigation endpoints are integrated"
            >
              Create investigation
            </button>
          </div>
        </div>

        <WorkflowStatusPanel
          status={state.status}
          investigationId={state.investigationId}
          errorMessage={state.errorMessage}
        />
      </div>
    </SectionCard>
  );
}
