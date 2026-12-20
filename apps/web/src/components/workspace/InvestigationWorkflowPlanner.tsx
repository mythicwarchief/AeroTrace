import { useReducer } from "react";
import { RotateCcw } from "lucide-react";

import { SectionCard } from "@/components/ui/page-primitives";
import { AnalysisSelectionPanel } from "@/components/workspace/AnalysisSelectionPanel";
import { EpisodeSelectionPanel } from "@/components/workspace/EpisodeSelectionPanel";
import { InvestigationScopePanel } from "@/components/workspace/InvestigationScopePanel";
import { WorkflowStatusPanel } from "@/components/workspace/WorkflowStatusPanel";
import { useAnalysis } from "@/lib/use-analysis";
import {
  INITIAL_INVESTIGATION_WORKFLOW_STATE,
  reduceInvestigationWorkflow,
} from "@/types/investigation-workflow";

export function InvestigationWorkflowPlanner() {
  const [state, dispatch] = useReducer(
    reduceInvestigationWorkflow,
    INITIAL_INVESTIGATION_WORKFLOW_STATE,
  );
  const analysisRequest = useAnalysis();

  const hasSelection = state.selection.analysisId !== null;
  const episodeOptions = (analysisRequest.analysis?.episodes ?? []).map((episode) => ({
    id: episode.episode_id,
    label: `${episode.pollutant} episode`,
    meta: `${new Date(episode.start_time).toLocaleString()} ? ${new Date(episode.end_time).toLocaleString()} ? ${episode.duration_hours} hours`,
  }));

  function handleReset() {
    analysisRequest.reset();
    dispatch({ type: "reset" });
  }

  async function handleCreateAnalysis(
    request: Parameters<typeof analysisRequest.createAnalysis>[0],
  ) {
    const result = await analysisRequest.createAnalysis(request);
    if (result) {
      dispatch({ type: "select_analysis", analysisId: result.analysis_id });
    }
  }

  return (
    <SectionCard
      title="Investigation workflow"
      description="Create an environmental analysis, select a detected episode, and prepare an investigation."
      action={
        hasSelection || analysisRequest.analysis || analysisRequest.error ? (
          <button
            type="button"
            onClick={handleReset}
            className="press-feedback inline-flex items-center gap-1.5 rounded-md border border-border bg-panel px-3 py-2 text-[12px] font-medium text-foreground-muted transition-colors duration-150 hover:border-border-strong hover:bg-surface-muted hover:text-foreground"
          >
            <RotateCcw className="size-3.5" aria-hidden="true" />
            Reset workflow
          </button>
        ) : null
      }
    >
      <div className="grid gap-4 xl:grid-cols-[minmax(0,1.2fr)_minmax(0,1fr)]">
        <div className="space-y-4">
          <AnalysisSelectionPanel
            onCreate={handleCreateAnalysis}
            loading={analysisRequest.loading}
            error={analysisRequest.error}
          />

          <EpisodeSelectionPanel
            analysisSelected={hasSelection}
            options={episodeOptions}
            selectedId={state.selection.episodeId}
            onSelect={(id) => dispatch({ type: "select_episode", episodeId: id })}
            disabled={analysisRequest.loading}
          />

          <InvestigationScopePanel
            analysisSelected={hasSelection}
            episodeSelected={state.selection.episodeId !== null}
            draft={state.scope}
            onConfirmChange={(confirmed) =>
              dispatch({ type: "set_scope_configured", configured: confirmed })
            }
          />

          {analysisRequest.analysis && (
            <div className="rounded-md border border-border bg-surface-muted/20 px-4 py-3">
              <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">
                Analysis created
              </p>
              <p className="mt-2 break-all font-mono text-[11px] text-foreground-muted">
                {analysisRequest.analysis.analysis_id}
              </p>
              <p className="mt-1 text-[11px] text-foreground-subtle">
                {episodeOptions.length} episode(s) returned by the API.
              </p>
              {episodeOptions.length === 0 && (
                <p className="mt-2 text-[12px] leading-5 text-foreground-muted">
                  No episodes were detected for this analysis. Try a different time window or analysis configuration.
                </p>
              )}
            </div>
          )}

          <div className="rounded-md border border-border bg-surface-muted/20 px-4 py-3">
            <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">
              Create investigation (next integration step)
            </p>
            <p className="mt-2 text-[12px] leading-6 text-foreground-muted">
              Investigation creation and background status polling will be connected after the analysis and episode selection flow is verified.
            </p>
            <button
              type="button"
              disabled
              className="mt-3 inline-flex min-h-9 cursor-not-allowed items-center rounded-md border border-border bg-surface-muted px-3 py-2 text-[12px] font-medium text-foreground-subtle"
              aria-disabled="true"
              title="Investigation creation is not connected yet"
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
