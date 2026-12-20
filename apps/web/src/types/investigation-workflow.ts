/**
 * UI-only workflow state model for the future investigation workflow.
 *
 * IMPORTANT: This file intentionally does NOT define backend request/response DTOs.
 * The API contract for analysis runs / investigations is still being integrated.
 * When contracts are confirmed, add mapping code at the API boundary (lib/api-client
 * / a dedicated adapter) and keep these UI states decoupled from wire shapes.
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
 * Placeholder for investigation-creation scope inputs.
 * Fields MUST be added only after POST /api/v1/investigations contract is confirmed.
 * Kept as an explicit empty marker so "configured" is a deliberate user step, not inferred.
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
