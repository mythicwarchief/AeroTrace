/**
 * UI-only workflow state model, driven by the live investigation controller.
 *
 * IMPORTANT: This file intentionally does NOT define backend request/response DTOs.
 * API DTOs live in types/api.ts; the controller maps validated job states here.
 * Keep analysis/episode/scope selection states distinct from backend job status.
 */

export type InvestigationWorkflowStepStatus =
  | "idle" // no analysis selected
  | "analysis_selected"
  | "episode_selected"
  | "configured"
  | "queued"
  | "running"
  | "completed"
  | "failed";

export interface WorkflowSelection {
  /** Opaque ID from GET /api/v1/analysis/runs (format not assumed here). */
  analysisId: string | null;
  /** Opaque episode ID from GET /api/v1/analysis/runs/{analysis_id} (format not assumed here). */
  episodeId: string | null;
}

/**
 * Explicit confirmation of the selected persisted inputs, not a new scientific scope.
 * The controller submits the original analysis/episode IDs; metrics are not rescoped.
 */
export interface InvestigationScopeDraft {
  confirmed: boolean;
}

export interface InvestigationWorkflowState {
  status: InvestigationWorkflowStepStatus;
  selection: WorkflowSelection;
  scope: InvestigationScopeDraft;
  /** Opaque ID from POST /api/v1/investigations response; unknown until integrated. */
  investigationId: string | null;
  /** Human-readable message for terminal/error display; set by integration layer only. */
  errorMessage: string | null;
}

export const INITIAL_INVESTIGATION_WORKFLOW_STATE: InvestigationWorkflowState = {
  status: "idle",
  selection: { analysisId: null, episodeId: null },
  scope: { confirmed: false },
  investigationId: null,
  errorMessage: null,
};

export type InvestigationWorkflowAction =
  | { type: "select_analysis"; analysisId: string }
  | { type: "clear_analysis" }
  | { type: "select_episode"; episodeId: string }
  | { type: "clear_episode" }
  | { type: "set_scope_configured"; configured: boolean }
  | { type: "mark_queued"; investigationId: string }
  | { type: "mark_running"; investigationId: string }
  | { type: "mark_completed"; investigationId: string }
  | { type: "mark_failed"; investigationId: string; errorMessage: string | null }
  | { type: "reset" };

export function reduceInvestigationWorkflow(
  state: InvestigationWorkflowState,
  action: InvestigationWorkflowAction,
): InvestigationWorkflowState {
  switch (action.type) {
    case "select_analysis":
      return {
        status: "analysis_selected",
        selection: { analysisId: action.analysisId, episodeId: null },
        scope: { confirmed: false },
        investigationId: null,
        errorMessage: null,
      };
    case "clear_analysis":
      return INITIAL_INVESTIGATION_WORKFLOW_STATE;
    case "select_episode":
      if (!state.selection.analysisId) return state;
      return {
        status: "episode_selected",
        selection: { analysisId: state.selection.analysisId, episodeId: action.episodeId },
        scope: { confirmed: false },
        investigationId: null,
        errorMessage: null,
      };
    case "clear_episode":
      if (!state.selection.analysisId) return state;
      return {
        ...state,
        status: "analysis_selected",
        selection: { analysisId: state.selection.analysisId, episodeId: null },
        scope: { confirmed: false },
        investigationId: null,
        errorMessage: null,
      };
    case "set_scope_configured":
      if (!state.selection.analysisId || !state.selection.episodeId) return state;
      return {
        ...state,
        status: action.configured ? "configured" : "episode_selected",
        scope: { confirmed: action.configured },
        investigationId: null,
        errorMessage: null,
      };
    case "mark_queued":
      if (state.status !== "configured" && state.status !== "failed") return state;
      return { ...state, status: "queued", investigationId: action.investigationId, errorMessage: null };
    case "mark_running":
      if (state.status !== "queued" && state.status !== "running") return state;
      return { ...state, status: "running", investigationId: action.investigationId, errorMessage: null };
    case "mark_completed":
      if (state.status !== "running" && state.status !== "queued") return state;
      return { ...state, status: "completed", investigationId: action.investigationId, errorMessage: null };
    case "mark_failed":
      if (state.status !== "running" && state.status !== "queued" && state.status !== "configured") return state;
      return { ...state, status: "failed", investigationId: action.investigationId, errorMessage: action.errorMessage };
    case "reset":
      return INITIAL_INVESTIGATION_WORKFLOW_STATE;
    default:
      return state;
  }
}

export function workflowStatusLabel(status: InvestigationWorkflowStepStatus): string {
  switch (status) {
    case "idle":
      return "No analysis selected";
    case "analysis_selected":
      return "Analysis selected";
    case "episode_selected":
      return "Episode selected";
    case "configured":
      return "Investigation configured";
    case "queued":
      return "Queued";
    case "running":
      return "Running";
    case "completed":
      return "Completed";
    case "failed":
      return "Failed";
  }
}
