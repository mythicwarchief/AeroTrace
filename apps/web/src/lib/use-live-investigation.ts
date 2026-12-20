import { useCallback, useEffect, useReducer, useRef, useState } from "react";
import { api, formatApiError, getApiOrigin } from "@/lib/api-client";
import { parseLiveReport, reportToInvestigation, type LiveReport } from "@/lib/live-report";
import { useAnalysis } from "@/lib/use-analysis";
import type { AnalysisRunCreateDTO, AnalysisRunSummaryDTO, InvestigationJobDTO } from "@/types/api";
import { INITIAL_INVESTIGATION_WORKFLOW_STATE, reduceInvestigationWorkflow } from "@/types/investigation-workflow";
import type { InvestigationSummary } from "@/types/investigation";

interface Binding { id: string; analysisId: string; datasetId: string; episodeId: string }

export function useLiveInvestigation() {
  const analysisRequest = useAnalysis();
  const resetAnalysis = analysisRequest.reset;
  const [state, dispatch] = useReducer(reduceInvestigationWorkflow, INITIAL_INVESTIGATION_WORKFLOW_STATE);
  const [runs, setRuns] = useState<AnalysisRunSummaryDTO[]>([]);
  const [runsLoading, setRunsLoading] = useState(false);
  const [runsError, setRunsError] = useState<string | null>(null);
  const [job, setJob] = useState<InvestigationJobDTO | null>(null);
  const [binding, setBinding] = useState<Binding | null>(null);
  const [report, setReport] = useState<LiveReport | null>(null);
  const [investigation, setInvestigation] = useState<InvestigationSummary | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [submissionUncertain, setSubmissionUncertain] = useState(false);
  const [reportLoading, setReportLoading] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [retryIndex, setRetryIndex] = useState(0);
  const generation = useRef(0);
  const submissionLock = useRef(false);
  const requestRef = useRef<AbortController | null>(null);
  const runsRef = useRef<AbortController | null>(null);

  const refreshRuns = useCallback(async () => {
    runsRef.current?.abort();
    const controller = new AbortController();
    runsRef.current = controller;
    setRunsLoading(true);
    setRunsError(null);
    try {
      const items: AnalysisRunSummaryDTO[] = [];
      let cursor: string | undefined;
      const seen = new Set<string>();
      do {
        const page = await api.getAnalysisRuns(cursor, { signal: controller.signal });
        if (controller.signal.aborted) return;
        items.push(...page.items);
        cursor = page.pagination.next_cursor ?? undefined;
        if (page.pagination.has_more && (!cursor || seen.has(cursor) || seen.size >= 100)) {
          throw new Error("Invalid or excessive analysis pagination; narrow the persisted catalogue.");
        }
        if (cursor) seen.add(cursor);
        if (!page.pagination.has_more) cursor = undefined;
      } while (cursor);
      setRuns(items);
    } catch (cause) {
      if (!controller.signal.aborted) setRunsError(formatApiError(cause));
    } finally {
      if (!controller.signal.aborted) setRunsLoading(false);
    }
  }, []);

  const stop = useCallback(() => {
    generation.current++;
    requestRef.current?.abort();
    runsRef.current?.abort();
    submissionLock.current = false;
  }, []);
  useEffect(() => {
    const timer = setTimeout(() => void refreshRuns(), 0);
    return () => { clearTimeout(timer); stop(); };
  }, [refreshRuns, stop]);

  const clear = useCallback(() => {
    generation.current++;
    requestRef.current?.abort();
    submissionLock.current = false;
    setSubmitting(false);
    setSubmissionUncertain(false);
    setBinding(null);
    setJob(null);
    setReport(null);
    setInvestigation(null);
    setReportLoading(false);
    setError(null);
    dispatch({ type: "reset" });
    resetAnalysis();
  }, [resetAnalysis]);

  const selectAnalysis = async (id: string) => {
    clear();
    if (!id.trim()) return;
    const epoch = generation.current;
    const result = await analysisRequest.loadAnalysis(id);
    if (result && generation.current === epoch) {
      if (result.analysis_id !== id) { resetAnalysis(); setError("Loaded analysis identity does not match the selection."); return; }
      dispatch({ type: "select_analysis", analysisId: result.analysis_id });
    }
  };
  const createAnalysis = async (request: AnalysisRunCreateDTO) => {
    clear();
    const epoch = generation.current;
    const result = await analysisRequest.createAnalysis(request);
    if (result && generation.current === epoch) {
      dispatch({ type: "select_analysis", analysisId: result.analysis_id });
      void refreshRuns();
    }
  };
  const selectEpisode = (id: string) => {
    if (!analysisRequest.analysis?.episodes.some((e) => e.episode_id === id)) return;
    generation.current++;
    requestRef.current?.abort();
    setBinding(null); setJob(null); setReport(null); setInvestigation(null);
    if (!submissionUncertain) setError(null);
    setReportLoading(false);
    dispatch({ type: "select_episode", episodeId: id });
  };

  const bind = (next: InvestigationJobDTO) => {
    if (!next.investigation_id.trim()) throw new Error("API did not return an investigation ID.");
    setJob(next);
    dispatch({ type: "mark_queued", investigationId: next.investigation_id });
    setBinding({ id: next.investigation_id, analysisId: next.analysis_id,
      datasetId: next.dataset_id, episodeId: next.episode_id });
    try { sessionStorage.setItem(`aerotrace:last-job:${getApiOrigin()}`, next.investigation_id); } catch { /* Storage may be disabled. */ }
  };

  const createInvestigation = async () => {
    const analysis = analysisRequest.analysis;
    const episodeId = state.selection.episodeId;
    if (submissionLock.current || submissionUncertain || binding || analysisRequest.loading) return;
    if (!analysis || !analysis.analysis_id.trim() || !episodeId?.trim() ||
        !analysis.episodes.some((e) => e.episode_id === episodeId) || !state.scope.confirmed) {
      setError("Select a valid analysis and episode, then confirm the scope.");
      return;
    }
    submissionLock.current = true;
    setSubmitting(true); setError(null);
    const controller = new AbortController();
    requestRef.current = controller;
    const epoch = generation.current;
    try {
      const next = await api.createInvestigation({ analysis_id: analysis.analysis_id, episode_id: episodeId },
        { signal: controller.signal });
      if (controller.signal.aborted || generation.current !== epoch) return;
      if (next.analysis_id !== analysis.analysis_id || next.episode_id !== episodeId || next.dataset_id !== analysis.dataset_id) {
        throw new Error("Created job does not match the requested inputs.");
      }
      bind(next);
    } catch (cause) {
      if (!controller.signal.aborted && generation.current === epoch) {
        setSubmissionUncertain(true);
        setError(`${formatApiError(cause)} No automatic submission retry was made; a timed-out request may have created a server job.`);
      }
    } finally {
      if (generation.current === epoch) { submissionLock.current = false; setSubmitting(false); }
    }
  };

  const openInvestigation = async (id: string) => {
    if (submissionLock.current) return;
    clear();
    if (!id.trim()) { setError("Enter a persisted investigation ID."); return; }
    submissionLock.current = true; setSubmitting(true);
    const epoch = generation.current;
    const controller = new AbortController();
    requestRef.current = controller;
    try {
      const next = await api.getInvestigation(id.trim(), { signal: controller.signal });
      if (controller.signal.aborted || generation.current !== epoch) return;
      if (next.investigation_id !== id.trim()) throw new Error("Saved investigation identity does not match the requested ID.");
      const analysis = await analysisRequest.loadAnalysis(next.analysis_id);
      if (generation.current !== epoch || controller.signal.aborted) return;
      if (!analysis || analysis.dataset_id !== next.dataset_id ||
          !analysis.episodes.some((e) => e.episode_id === next.episode_id)) {
        throw new Error("Saved job does not resolve to the original analysis and episode.");
      }
      dispatch({ type: "select_analysis", analysisId: next.analysis_id });
      dispatch({ type: "select_episode", episodeId: next.episode_id });
      dispatch({ type: "set_scope_configured", configured: true });
      bind(next);
    } catch (cause) {
      if (!controller.signal.aborted && generation.current === epoch) setError(formatApiError(cause));
    } finally {
      if (generation.current === epoch) { submissionLock.current = false; setSubmitting(false); }
    }
  };

  useEffect(() => {
    if (!binding) return;
    const controller = new AbortController();
    const epoch = generation.current;
    let timer: ReturnType<typeof setTimeout> | undefined;
    const started = Date.now();
    const poll = async () => {
      if (controller.signal.aborted || generation.current !== epoch) return;
      try {
        const next = await api.getInvestigation(binding.id, { signal: controller.signal });
        if (controller.signal.aborted || generation.current !== epoch) return;
        if (next.investigation_id !== binding.id || next.analysis_id !== binding.analysisId ||
            next.dataset_id !== binding.datasetId || next.episode_id !== binding.episodeId) {
          throw new Error("Polled job identity changed.");
        }
        setJob(next);
        if (next.status === "failed") {
          dispatch({ type: "mark_failed", investigationId: binding.id, errorMessage: next.error?.message ?? "Investigation failed." });
          setError(next.error?.message ?? "Investigation failed.");
          return;
        }
        if (next.status === "completed") {
          dispatch({ type: "mark_completed", investigationId: binding.id });
          setReportLoading(true);
          const payload = await api.getInvestigationReport(binding.id, { signal: controller.signal });
          if (controller.signal.aborted || generation.current !== epoch) return;
          const checked = parseLiveReport(payload);
          const mapped = reportToInvestigation(checked, next);
          setReport(checked); setInvestigation(mapped); setReportLoading(false);
          return;
        }
        if (next.status === "running") dispatch({ type: "mark_running", investigationId: binding.id });
        if (Date.now() - started > 360_000) throw new Error("Local polling stopped after six minutes; the server job may still be running. Refresh status without submitting again.");
        timer = setTimeout(() => void poll(), 2000);
      } catch (cause) {
        if (!controller.signal.aborted && generation.current === epoch) { setError(formatApiError(cause)); setReportLoading(false); }
      }
    };
    timer = setTimeout(() => void poll(), 0);
    return () => { controller.abort(); if (timer) clearTimeout(timer); };
  }, [binding, retryIndex]);

  const busy = submitting || job?.status === "queued" || job?.status === "running";
  return {
    state, analysisRequest, runs, runsLoading, runsError, refreshRuns,
    job, report, investigation, submitting, reportLoading, error, busy,
    canCreate: !busy && !binding && !submissionUncertain && !analysisRequest.loading && state.scope.confirmed &&
      Boolean(analysisRequest.analysis?.episodes.some((e) => e.episode_id === state.selection.episodeId)),
    selectAnalysis, selectEpisode, createAnalysis, createInvestigation, openInvestigation,
    confirmScope: (confirmed: boolean) => dispatch({ type: "set_scope_configured", configured: confirmed }),
    reset: clear, retry: () => { setError(null); setRetryIndex((n) => n + 1); },
  };
}

export type LiveInvestigationController = ReturnType<typeof useLiveInvestigation>;
