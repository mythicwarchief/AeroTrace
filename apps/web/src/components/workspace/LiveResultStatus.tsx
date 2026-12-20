import { SectionCard } from "@/components/ui/page-primitives";
import type { LiveInvestigationController } from "@/lib/use-live-investigation";

export function LiveResultStatus({ controller }: { controller: LiveInvestigationController }) {
  if (controller.report && !controller.error) return null;
  return <SectionCard title="Live investigation status" description="Uses only the selected API investigation; no demo fallback.">
    <p role="status" className="text-[13px]">
      {controller.submitting ? "Submitting / opening investigation…" :
        controller.reportLoading ? "Retrieving persisted report…" :
        controller.job ? `API job: ${controller.job.status} · ${controller.job.investigation_id}` :
        "No API investigation selected. Use the Investigation workflow to select inputs or open a saved job."}
    </p>
    {controller.error ? <div role="alert" className="mt-3 text-[13px]">
      <p>{controller.error}</p>
      {controller.job && controller.job.status !== "failed" ?
        <button type="button" onClick={controller.retry} className="mt-2 text-accent-brand">Refresh status / report (no new inference)</button> : null}
    </div> : null}
  </SectionCard>;
}
