/** Allowlisted internal-report-v1 display projection. Never retain a raw audit envelope. */
import type { InvestigationJobDTO } from "@/types/api";
import type { EvidenceItem, EvidenceRelationship, InvestigationSummary } from "@/types/investigation";

export interface LiveClaim {
  id: string;
  statement: string;
  evidenceId: string;
  field: string;
  value: string | number | boolean;
  unit: string | null;
  method: string | null;
  version: string | null;
}

export interface LiveReport {
  investigationId: string;
  episodeId: string;
  analysisId: string;
  datasetId: string;
  region: string;
  windowLabel: string;
  executionStatus: string;
  mode: string;
  verificationStatus: string;
  summary: string;
  conclusion: string;
  claims: LiveClaim[];
  evidence: EvidenceItem[];
  hypotheses: InvestigationSummary["hypotheses"];
  stages: { agentId: string; status: string; error: string | null; modelCalls: number | null }[];
  rejectedIds: string[];
  reviewIds: string[];
  missing: string[];
  limitations: string[];
  firms: string;
  detectionCount: number | null;
  overlap: boolean | null;
  trajectoryAvailable: boolean;
}

function isRecord(value: unknown): value is Record<string, unknown> {
  return typeof value === "object" && value !== null && !Array.isArray(value);
}
function record(value: unknown): Record<string, unknown> {
  if (!isRecord(value)) throw new Error("Invalid report object.");
  return value;
}
function text(value: unknown): string {
  if (typeof value !== "string") throw new Error("Invalid report text.");
  return value;
}
function nullableText(value: unknown): string | null {
  return value === null ? null : text(value);
}
function list(value: unknown): unknown[] {
  if (!Array.isArray(value)) throw new Error("Invalid report array.");
  return value;
}
function strings(value: unknown): string[] { return list(value).map(text); }
function count(value: unknown): number | null {
  if (value === null) return null;
  if (typeof value !== "number" || !Number.isFinite(value) || value < 0) throw new Error("Invalid report count.");
  return value;
}
function boolean(value: unknown): boolean {
  if (typeof value !== "boolean") throw new Error("Invalid report boolean.");
  return value;
}
function allowed(value: unknown, choices: string[]): string {
  const result = text(value);
  if (!choices.includes(result)) throw new Error("Unsupported report status.");
  return result;
}

export function parseLiveReport(payload: unknown): LiveReport {
  const r = record(payload);
  if (r.schema_version !== "internal-report-v1" || r.publication_status !== "internal_only" || r.synthetic !== false) {
    throw new Error("Live mode requires an actual internal-report-v1 report; synthetic/public/audit payloads are not accepted.");
  }
  const native = record(record(r.integrity).backend_analysis);
  const scope = record(r.scope);
  const window = record(scope.time_window);
  const verification = record(r.verification);
  const accepted = strings(verification.accepted_claim_ids);
  const rejectedIds = strings(verification.rejected_claim_ids);
  const reviewIds = strings(verification.review_required_claim_ids);
  const claims = list(r.claims).map((item): LiveClaim => {
    const c = record(item);
    if (c.status !== "verified" || c.origin !== "backend_snapshot") throw new Error("Unverified narrative in report claims.");
    const m = record(c.metric);
    const value = m.value;
    if (typeof value !== "string" && typeof value !== "boolean" && (typeof value !== "number" || !Number.isFinite(value))) {
      throw new Error("Invalid verified metric.");
    }
    const evidenceId = text(m.evidence_id);
    const refs = strings(c.evidence_ids);
    if (refs.length !== 1 || refs[0] !== evidenceId) throw new Error("Claim/evidence mismatch.");
    return {
      id: text(c.claim_id), statement: text(c.statement), evidenceId,
      field: text(m.field), value, unit: nullableText(m.unit),
      method: nullableText(m.calculation_method), version: nullableText(m.calculation_version),
    };
  });
  if (new Set(accepted).size !== accepted.length || claims.length !== accepted.length ||
      claims.some((c, i) => c.id !== accepted[i] || rejectedIds.includes(c.id) || reviewIds.includes(c.id))) {
    throw new Error("Accepted and withheld report claims do not match.");
  }
  const hypothesisRecords = Object.entries(record(r.hypotheses)).map(([id, value]) => {
    const h = record(value);
    if (h.outcome !== "inconclusive" || h.confidence !== null || h.evidence_strength !== null) {
      throw new Error("Unqualified agent hypothesis in internal report.");
    }
    return { id, name: text(h.name), supporting: strings(h.supporting_evidence_ids),
      contradictory: strings(h.contradictory_evidence_ids), context: strings(h.context_evidence_ids) };
  });
  const evidence = list(r.evidence).map((value): EvidenceItem => {
    const e = record(value);
    const id = text(e.evidence_id);
    const category = text(e.source_category);
    const status = allowed(e.status, ["available", "partial"]);
    const facts = claims.filter((c) => c.evidenceId === id);
    const relationships: Record<string, EvidenceRelationship> = {};
    for (const h of hypothesisRecords) {
      relationships[h.id] = h.contradictory.includes(id) ? "contradictory" :
        h.supporting.includes(id) ? "supporting" : h.context.includes(id) ? "contextual" : "missing";
    }
    // Native embedded provenance only: never stringify arbitrary metadata/audit objects.
    const provenance = list(e.provenance).map((p) => {
      const item = record(p);
      return ["tool_name", "tool_version", "computed_at", "processing_version", "dataset", "ingestion_run_id"]
        .flatMap((key) => typeof item[key] === "string" ? [`${key}: ${item[key]}`] : [])
        .concat(["source_datasets", "ingestion_run_ids"].flatMap((key) =>
          Array.isArray(item[key]) ? strings(item[key]).map((ref) => `${key}: ${ref}`) : []))
        .join("; ");
    }).filter(Boolean);
    const evidenceScope = record(e.scope);
    return {
      id, title: facts.map((c) => c.field).join(", ") || text(e.evidence_type),
      summary: facts.map((c) => c.statement).join(" ") || "Eligible reference; no verified metric displayed.",
      sourceLabel: `${category} (${status})`,
      basis: category === "reanalysis" || category.includes("model") ? "model_output" :
        text(e.evidence_type) === "observation" ? "observation" : "derived",
      geographicScope: typeof evidenceScope.geographic_scope === "object" ?
        JSON.stringify(evidenceScope.geographic_scope) : "See original analysis scope",
      timestampUtc: typeof evidenceScope.start === "string" ? evidenceScope.start : undefined,
      measurement: facts.length ? facts.map((c) => `${c.field}: ${c.value}${c.unit ? ` ${c.unit}` : ""}`).join("; ") : null,
      quality: status === "available" ? "available" : "partial",
      provenance: [...strings(e.provenance_ids), ...provenance].join("; ") || "No separate provenance record supplied.",
      limitations: ["Partial availability is not calibrated evidence strength.",
        ...facts.map((c) => `Method: ${c.method ?? "not supplied"}; version: ${c.version ?? "not supplied"}`)].join(" "),
      relationships,
    };
  });
  if (new Set(evidence.map((e) => e.id)).size !== evidence.length ||
      claims.some((c) => !evidence.some((e) => e.id === c.evidenceId))) throw new Error("Unresolved evidence references.");
  const states = record(r.evidence_states);
  const firms = allowed(states.firms, ["unknown", "zero", "positive"]);
  const detectionCount = count(states.detection_count);
  if ((firms === "unknown" && detectionCount !== null) || (firms === "zero" && detectionCount !== 0) ||
      (firms === "positive" && (detectionCount === null || detectionCount <= 0))) {
    throw new Error("Inconsistent FIRMS availability and detection count.");
  }
  return {
    investigationId: text(r.investigation_id), episodeId: text(r.episode_id),
    analysisId: text(native.analysis_id), datasetId: text(native.dataset_id), region: text(scope.region),
    windowLabel: `${text(window.start_time)} to ${text(window.end_time)} [start, end)`,
    executionStatus: allowed(r.execution_status, ["completed", "incomplete", "failed", "blocked", "cancelled"]),
    mode: allowed(r.mode, ["qualified", "verified_facts", "deterministic_fallback"]),
    verificationStatus: allowed(verification.status, ["passed", "passed_with_rejections", "review_required", "failed"]),
    summary: text(r.summary), conclusion: text(r.conclusion), claims, evidence,
    hypotheses: hypothesisRecords.map((h) => ({ id: h.id, name: h.name, outcome: "inconclusive",
      rationale: "Scientific review required; confidence and evidence strength are not calibrated. Context is not causal support." })),
    stages: list(r.findings).map((value) => {
      const stage = record(value);
      return { agentId: text(stage.agent_id), status: allowed(stage.status, ["completed", "failed", "skipped"]),
        error: nullableText(stage.error), modelCalls: count(stage.model_calls) };
    }),
    rejectedIds, reviewIds, missing: strings(r.missing_evidence),
    limitations: [...strings(r.uncertainties), ...strings(r.limitations)],
    firms, detectionCount,
    overlap: states.overlap === null ? null : boolean(states.overlap),
    trajectoryAvailable: boolean(states.trajectory_available),
  };
}

export function reportToInvestigation(report: LiveReport, job: InvestigationJobDTO): InvestigationSummary {
  if (job.investigation_id !== report.investigationId || job.analysis_id !== report.analysisId ||
      job.dataset_id !== report.datasetId || job.episode_id !== report.episodeId) {
    throw new Error("Report identity does not match the selected API job.");
  }
  return {
    investigationId: report.investigationId, episodeId: report.episodeId, region: report.region,
    pollutant: "PM2.5", windowLabel: report.windowLabel, workflowStatus: job.status,
    statusNote: report.summary, hypotheses: report.hypotheses, evidence: report.evidence,
  };
}
