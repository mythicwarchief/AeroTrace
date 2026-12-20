// Isolated synthetic contract fixtures only. Nothing here creates a persisted API job.
import test from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { parseLiveReport, reportToInvestigation } from "../src/lib/live-report.ts";
import {
  INITIAL_INVESTIGATION_WORKFLOW_STATE,
  reduceInvestigationWorkflow,
} from "../src/types/investigation-workflow.ts";

const source = JSON.parse(readFileSync(new URL("../../../agents/examples/native-analysis-report-example.json", import.meta.url), "utf8"));
function fixture() {
  // Emulate the live wire label and required episode binding in memory, solely for tests.
  // Original committed fixture remains labelled synthetic; never serve this test object.
  const report = structuredClone(source);
  report.synthetic = false;
  report.episode_id = "episode_contract_test";
  return report;
}
function job(report) {
  return { investigation_id: report.investigation_id, analysis_id: report.integrity.backend_analysis.analysis_id,
    dataset_id: report.integrity.backend_analysis.dataset_id, episode_id: report.episode_id, status: "completed" };
}

test("maps only exact accepted facts and original evidence/provenance", () => {
  const raw = fixture();
  const parsed = parseLiveReport(raw);
  assert.equal(parsed.claims.length, raw.claims.length);
  assert.deepEqual(parsed.claims.map(c => c.id), raw.verification.accepted_claim_ids);
  assert.deepEqual(parsed.evidence.map(e => e.id), raw.evidence.map(e => e.evidence_id));
  assert.match(parsed.evidence[0].provenance, /tool_name/);
  assert.equal(reportToInvestigation(parsed, job(raw)).workflowStatus, "completed");
  assert.ok(parsed.hypotheses.every(h => h.outcome === "inconclusive"));
});
test("rejects synthetic or public payloads in Live mode", () => {
  assert.throws(() => parseLiveReport(source), /actual internal-report/);
  const raw = fixture(); raw.publication_status = "published";
  assert.throws(() => parseLiveReport(raw), /actual internal-report/);
});
test("unknown FIRMS and overlap are not converted to zero or false", () => {
  const parsed = parseLiveReport(fixture());
  assert.equal(parsed.firms, "unknown");
  assert.equal(parsed.detectionCount, null);
  assert.equal(parsed.overlap, null);
  assert.equal(parsed.trajectoryAvailable, false);
});
test("explicit confirmed zero and negative overlap stay distinct from unknown", () => {
  const raw = fixture();
  raw.evidence_states.firms = "zero";
  raw.evidence_states.detection_count = 0;
  raw.evidence_states.overlap = false;
  const parsed = parseLiveReport(raw);
  assert.equal(parsed.detectionCount, 0); assert.equal(parsed.overlap, false);
});
test("inconsistent missing-source counts are rejected, not shown as zero", () => {
  const raw = fixture(); raw.evidence_states.detection_count = 0;
  assert.throws(() => parseLiveReport(raw), /Inconsistent FIRMS/);
});
test("partial evidence retains availability instead of a fabricated quality assessment", () => {
  const raw = fixture();
  const parsed = parseLiveReport(raw);
  assert.ok(parsed.evidence.every(e => e.quality === "partial" || e.quality === "available"));
  assert.ok(parsed.evidence.some(e => e.basis === "derived" || e.basis === "model_output"));
});
test("rejects failed/review-required narrative masquerading as a displayed fact", () => {
  for (const status of ["failed", "not_verified"]) {
    const raw = fixture(); raw.claims[0].status = status;
    assert.throws(() => parseLiveReport(raw), /Unverified narrative/);
  }
});
test("rejects accepted/withheld overlap and unresolved evidence", () => {
  const raw = fixture();
  raw.verification.rejected_claim_ids.push(raw.claims[0].claim_id);
  assert.throws(() => parseLiveReport(raw), /withheld/);
  const missing = fixture(); missing.evidence = [];
  assert.throws(() => parseLiveReport(missing), /Unresolved/);
});
test("rejects duplicate claims and metric reference mismatches", () => {
  const raw = fixture();
  raw.verification.accepted_claim_ids.push(raw.verification.accepted_claim_ids[0]);
  assert.throws(() => parseLiveReport(raw), /withheld/);
  const mismatch = fixture(); mismatch.claims[0].metric.evidence_id = "evidence_wrong";
  assert.throws(() => parseLiveReport(mismatch), /mismatch/);
});
test("does not retain audit-only or rejected narrative fields", () => {
  const raw = fixture();
  raw.draft = { reasoning: "DO_NOT_EXPOSE" };
  raw.backend_audit = { narrative: "DO_NOT_EXPOSE" };
  raw.verification.claims = [{ statement: "DO_NOT_EXPOSE" }];
  const output = JSON.stringify(parseLiveReport(raw));
  assert.ok(!output.includes("DO_NOT_EXPOSE"));
});
test("rejects wrong investigation, analysis, dataset and episode bindings", () => {
  const raw = fixture(); const parsed = parseLiveReport(raw);
  for (const key of ["investigation_id", "analysis_id", "dataset_id", "episode_id"]) {
    assert.throws(() => reportToInvestigation(parsed, { ...job(raw), [key]: "wrong" }), /identity/);
  }
});
test("partial/fallback execution is preserved separately from completed API job", () => {
  const raw = fixture(); raw.execution_status = "incomplete"; raw.mode = "deterministic_fallback";
  const parsed = parseLiveReport(raw);
  assert.equal(parsed.executionStatus, "incomplete");
  assert.equal(parsed.mode, "deterministic_fallback");
  assert.equal(reportToInvestigation(parsed, job(raw)).workflowStatus, "completed");
});
test("workflow selection clears stale episode/job/scope", () => {
  let state = reduceInvestigationWorkflow(INITIAL_INVESTIGATION_WORKFLOW_STATE, { type: "select_analysis", analysisId: "analysis_test" });
  state = reduceInvestigationWorkflow(state, { type: "select_episode", episodeId: "episode_test" });
  state = reduceInvestigationWorkflow(state, { type: "set_scope_configured", configured: true });
  state = reduceInvestigationWorkflow(state, { type: "mark_queued", investigationId: "inv_test" });
  state = reduceInvestigationWorkflow(state, { type: "select_analysis", analysisId: "analysis_other" });
  assert.equal(state.selection.episodeId, null); assert.equal(state.investigationId, null);
  assert.equal(state.scope.confirmed, false);
});
test("queued jobs may complete immediately or fail without a fake running transition", () => {
  let state = reduceInvestigationWorkflow(INITIAL_INVESTIGATION_WORKFLOW_STATE, { type: "select_analysis", analysisId: "analysis_test" });
  state = reduceInvestigationWorkflow(state, { type: "select_episode", episodeId: "episode_test" });
  state = reduceInvestigationWorkflow(state, { type: "set_scope_configured", configured: true });
  state = reduceInvestigationWorkflow(state, { type: "mark_queued", investigationId: "inv_test" });
  assert.equal(reduceInvestigationWorkflow(state, { type: "mark_completed", investigationId: "inv_test" }).status, "completed");
  assert.equal(reduceInvestigationWorkflow(state, { type: "mark_failed", investigationId: "inv_test", errorMessage: "Failed" }).status, "failed");
});
