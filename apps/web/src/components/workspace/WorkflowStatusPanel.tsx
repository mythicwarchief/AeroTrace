import { AlertCircle, CheckCircle2, Circle, LoaderCircle } from "lucide-react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { cn } from "@/lib/utils";
import type { InvestigationWorkflowStepStatus } from "@/types/investigation-workflow";
import { workflowStatusLabel } from "@/types/investigation-workflow";

const STEPS: Array<{ status: InvestigationWorkflowStepStatus; label: string; note: string }> = [
  { status: "analysis_selected", label: "Analysis selected", note: "A persisted analysis run is chosen." },
  { status: "episode_selected", label: "Episode selected", note: "An episode from that analysis is chosen." },
  { status: "configured", label: "Scope configured", note: "Investigation scope is confirmed before creation." },
  { status: "queued", label: "Queued", note: "Investigation accepted by the API (not executed)." },
  { status: "running", label: "Running", note: "Backend workflow is executing." },
  { status: "completed", label: "Completed", note: "Results/report available for retrieval." },
];

function stepState(
  step: InvestigationWorkflowStepStatus,
  current: InvestigationWorkflowStepStatus,
): "done" | "current" | "pending" | "failed" {
  const order: InvestigationWorkflowStepStatus[] = [
    "idle",
    "analysis_selected",
    "episode_selected",
    "configured",
    "queued",
    "running",
    "completed",
  ];
  if (current === "failed") {
    const currentIdx = order.indexOf("configured"); // failure happens after configured/queued/running
    const stepIdx = order.indexOf(step);
    if (step === "running" || step === "queued" || step === "configured") return "failed";
    return stepIdx <= currentIdx ? "done" : "pending";
  }
  const currentIdx = order.indexOf(current);
  const stepIdx = order.indexOf(step);
  if (stepIdx < currentIdx) return "done";
  if (stepIdx === currentIdx) return "current";
  return "pending";
}

export function WorkflowStatusPanel({
  status,
  investigationId,
  errorMessage,
}: {
  status: InvestigationWorkflowStepStatus;
  investigationId: string | null;
  errorMessage: string | null;
}) {
  const isTerminalFailed = status === "failed";
  return (
    <Card className="min-w-0">
      <CardHeader className="px-5 py-4">
        <div>
          <CardTitle className="text-[15px] font-semibold tracking-[-0.01em] text-foreground">
            Workflow status
          </CardTitle>
          <CardDescription className="mt-1 text-[12px] leading-5">
            Progress of the investigation workflow. States reflect real backend status only when connected.
          </CardDescription>
        </div>
        <span
          className={cn(
            "inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-[11px] font-medium",
            status === "completed"
              ? "border-observation-border bg-observation-muted text-observation-foreground"
              : status === "failed"
                ? "border-suspect-border bg-suspect-muted text-suspect-foreground"
                : status === "running" || status === "queued"
                  ? "border-interpretation-border bg-interpretation-muted text-interpretation-foreground"
                  : "border-border bg-surface-muted text-foreground-muted",
          )}
        >
          {status === "running" ? <LoaderCircle className="size-3 animate-spin" aria-hidden="true" /> : null}
          {workflowStatusLabel(status)}
        </span>
      </CardHeader>
      <CardContent className="px-5 py-4">
        <ol className="space-y-3">
          {STEPS.map((step) => {
            const s = stepState(step.status, status);
            return (
              <li key={step.status} className="flex items-start gap-3">
                <span className="mt-0.5">
                  {s === "done" ? (
                    <CheckCircle2 className="size-4 text-observation" aria-hidden="true" />
                  ) : s === "current" && (status === "running" || status === "queued") ? (
                    <LoaderCircle className="size-4 animate-spin text-interpretation" aria-hidden="true" />
                  ) : s === "current" ? (
                    <Circle className="size-4 fill-accent-brand-muted text-accent-brand" aria-hidden="true" />
                  ) : s === "failed" ? (
                    <AlertCircle className="size-4 text-suspect" aria-hidden="true" />
                  ) : (
                    <Circle className="size-4 text-border-strong" aria-hidden="true" />
                  )}
                </span>
                <div className="min-w-0">
                  <p className={cn("text-[13px]", s === "pending" ? "text-foreground-subtle" : "text-foreground", s === "current" && "font-medium")}>
                    {step.label}
                  </p>
                  <p className="text-[11px] leading-5 text-foreground-muted">{step.note}</p>
                </div>
              </li>
            );
          })}
        </ol>

        {investigationId ? (
          <div className="mt-4 rounded-md border border-border bg-surface-muted/30 px-3 py-2">
            <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-foreground-subtle">Investigation ID</p>
            <p className="mt-1 font-mono text-[11px] text-foreground-muted">{investigationId}</p>
          </div>
        ) : (
          <p className="mt-4 text-[11px] leading-5 text-foreground-subtle">
            No investigation has been created. The workflow will create one via the API when integrated.
          </p>
        )}

        {isTerminalFailed ? (
          <div className="mt-4 rounded-md border border-suspect-border bg-suspect-muted/30 px-3 py-3">
            <p className="text-[11px] font-semibold uppercase tracking-[0.12em] text-suspect-foreground">Workflow failed</p>
            <p className="mt-1 text-[12px] leading-6 text-foreground-muted">
              {errorMessage ?? "The investigation failed. No error details were provided."}
            </p>
          </div>
        ) : null}

        {status === "idle" ? (
          <p className="mt-4 text-[12px] leading-6 text-foreground-muted">
            Select a persisted analysis run to begin. This UI does not fetch or assume analysis records until the backend contract is wired.
          </p>
        ) : null}
      </CardContent>
    </Card>
  );
}
