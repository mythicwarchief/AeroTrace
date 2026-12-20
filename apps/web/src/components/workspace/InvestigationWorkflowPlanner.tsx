import { useState } from "react";
import { RotateCcw } from "lucide-react";

import { SectionCard } from "@/components/ui/page-primitives";
import { AnalysisSelectionPanel } from "@/components/workspace/AnalysisSelectionPanel";
import { EpisodeSelectionPanel } from "@/components/workspace/EpisodeSelectionPanel";
import { InvestigationScopePanel } from "@/components/workspace/InvestigationScopePanel";
import { WorkflowStatusPanel } from "@/components/workspace/WorkflowStatusPanel";
import { getApiOrigin } from "@/lib/api-client";
import type { LiveInvestigationController } from "@/lib/use-live-investigation";

export function InvestigationWorkflowPlanner({ controller }: { controller: LiveInvestigationController }) {
  const { state, analysisRequest } = controller;
  const [savedId, setSavedId] = useState(() => {
    try { return sessionStorage.getItem(`aerotrace:last-job:${getApiOrigin()}`) ?? ""; } catch { return ""; }
  });

  const hasSelection = state.selection.analysisId !== null;
  const episodeOptions = (analysisRequest.analysis?.episodes ?? []).map((episode) => ({
    id: episode.episode_id,
    label: `${episode.pollutant} episode`,
    meta: `${episode.start_time} to ${episode.end_time} · ${episode.duration_hours} hours (UTC)`,
  }));

  function handleReset() {
    controller.reset();
  }

  async function handleCreateAnalysis(
    request: Parameters<typeof analysisRequest.createAnalysis>[0],
  ) {
    await controller.createAnalysis(request);
  }

  return (
    <SectionCard
      title="Investigation workflow"
      description="Choose a persisted analysis or create one, select an episode, then run the actual local agents."
      action={
        hasSelection || analysisRequest.analysis || analysisRequest.error ? (
          <button
            type="button"
            onClick={handleReset}
            disabled={controller.busy}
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
          <div className="space-y-3 rounded-md border border-border bg-panel px-4 py-4">
            <label className="block text-[13px] font-medium text-foreground" htmlFor="persisted-analysis">Persisted analysis</label>
            <select id="persisted-analysis" className="w-full rounded-md border border-border bg-panel p-2 text-[12px]"
              value={state.selection.analysisId ?? ""} disabled={controller.busy || analysisRequest.loading}
              onChange={(event) => void controller.selectAnalysis(event.target.value)}>
              <option value="">Select an analysis</option>
              {controller.runs.map((run) => <option key={run.analysis_id} value={run.analysis_id}>
                {run.analysis_id} · {run.region} · {run.episode_count} episodes
              </option>)}
              {analysisRequest.analysis && !controller.runs.some((r) => r.analysis_id === analysisRequest.analysis?.analysis_id) ?
                <option value={analysisRequest.analysis.analysis_id}>{analysisRequest.analysis.analysis_id}</option> : null}
            </select>
            <button type="button" disabled={controller.runsLoading}
              onClick={() => void controller.refreshRuns()} className="text-[12px] text-accent-brand">Refresh analyses</button>
            {controller.runsLoading ? <p role="status">Loading persisted analyses…</p> : null}
            {controller.runsError ? <p role="alert">{controller.runsError}</p> : null}
            {!controller.runsLoading && !controller.runsError && controller.runs.length === 0 ?
              <p>No persisted analyses available. Create an analysis from existing source stores below.</p> : null}
            {analysisRequest.error ? <p role="alert">{analysisRequest.error}</p> : null}
          </div>
          <AnalysisSelectionPanel
            onCreate={handleCreateAnalysis}
            loading={analysisRequest.loading}
            error={analysisRequest.error}
            disabled={controller.busy}
          />

          <EpisodeSelectionPanel
            analysisSelected={hasSelection}
            options={episodeOptions}
            selectedId={state.selection.episodeId}
            onSelect={controller.selectEpisode}
            loading={analysisRequest.loading}
            disabled={analysisRequest.loading || controller.busy}
          />

          <InvestigationScopePanel
            analysisSelected={hasSelection}
            episodeSelected={state.selection.episodeId !== null}
            draft={state.scope}
            onConfirmChange={controller.confirmScope}
            disabled={controller.busy || controller.job !== null}
          />

          {analysisRequest.analysis && (
            <div className="rounded-md border border-border bg-surface-muted/20 px-4 py-3">
              <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">
                Selected analysis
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
              Create investigation
            </p>
            <p className="mt-2 text-[12px] leading-6 text-foreground-muted">
              Runs local Ollama agents on the saved analysis. Polling does not rerun analysis or infer missing source measurements.
            </p>
            <button
              type="button"
              disabled={!controller.canCreate}
              onClick={() => void controller.createInvestigation()}
              className="mt-3 inline-flex min-h-9 items-center rounded-md border border-border bg-accent-brand-muted px-3 py-2 text-[12px] font-medium text-foreground disabled:cursor-not-allowed disabled:opacity-60"
              aria-disabled={!controller.canCreate}
            >
              {controller.submitting ? "Submitting investigation…" : "Create investigation"}
            </button>
          </div>
          <div className="space-y-2 rounded-md border border-border bg-panel p-4">
            <label htmlFor="saved-investigation" className="block text-[12px]">Open existing API investigation (no new inference)</label>
            <input id="saved-investigation" value={savedId} disabled={controller.busy}
              onChange={(e) => setSavedId(e.target.value)} className="w-full rounded border border-border bg-panel p-2 font-mono text-[11px]" />
            <button type="button" disabled={controller.busy || !savedId.trim()}
              onClick={() => void controller.openInvestigation(savedId)} className="text-[12px] text-accent-brand">
              Open saved investigation
            </button>
          </div>
          {controller.error ? <div role="alert" className="rounded border border-suspect-border p-3">
            <p>{controller.error}</p>
            {controller.job && controller.job.status !== "failed" ?
              <button type="button" onClick={controller.retry}>Refresh job/report (no new inference)</button> : null}
          </div> : null}
          {controller.reportLoading ? <p role="status">Loading verified report…</p> : null}
          {controller.report ? <p role="status">Report loaded: {controller.report.mode} · {controller.report.verificationStatus}. Open Findings or Evidence Library.</p> : null}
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
