import { useState, type FormEvent } from "react";
import { Activity, Database } from "lucide-react";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type { AnalysisRunCreateDTO } from "@/types/api";

type AnalysisSource = AnalysisRunCreateDTO["sources"][number];

const AVAILABLE_SOURCES: { id: AnalysisSource; label: string; description: string }[] = [
  { id: "openaq", label: "OpenAQ", description: "Ground-level air quality observations" },
  { id: "era5", label: "ERA5", description: "Meteorological reanalysis data" },
  { id: "firms", label: "NASA FIRMS", description: "Satellite fire detections" },
];

export function AnalysisSelectionPanel({
  onCreate,
  loading = false,
  error = null,
  disabled = false,
}: {
  onCreate: (request: AnalysisRunCreateDTO) => void;
  loading?: boolean;
  error?: string | null;
  disabled?: boolean;
}) {
  const [startTime, setStartTime] = useState("");
  const [endTime, setEndTime] = useState("");
  const [region, setRegion] = useState("");
  const [sources, setSources] = useState<AnalysisSource[]>(["openaq", "era5", "firms"]);
  const [validationError, setValidationError] = useState<string | null>(null);

  function toggleSource(source: AnalysisSource) {
    setSources((current) =>
      current.includes(source)
        ? current.filter((item) => item !== source)
        : [...current, source],
    );
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    setValidationError(null);

    if (!startTime || !endTime) {
      setValidationError("Choose both a start and end date/time.");
      return;
    }

    const start = new Date(startTime);
    const end = new Date(endTime);

    if (!Number.isFinite(start.getTime()) || !Number.isFinite(end.getTime())) {
      setValidationError("The selected date/time is invalid.");
      return;
    }

    if (end <= start) {
      setValidationError("The end date/time must be later than the start date/time.");
      return;
    }

    if (sources.length === 0) {
      setValidationError("Select at least one data source.");
      return;
    }

    onCreate({
      start_time: start.toISOString(),
      end_time: end.toISOString(),
      ...(region.trim() ? { region: region.trim() } : {}),
      sources,
    });
  }

  return (
    <Card className="min-w-0">
      <CardHeader className="px-5 py-4">
        <div>
          <CardTitle className="text-[15px] font-semibold tracking-[-0.01em] text-foreground">
            Create analysis
          </CardTitle>
          <CardDescription className="mt-1 text-[12px] leading-5">
            Choose the time window and environmental data sources for a new analysis.
          </CardDescription>
        </div>
        <span className="inline-flex items-center gap-1.5 rounded-md border border-border bg-surface-muted px-2 py-1 text-[10px] font-medium text-foreground-subtle">
          <Database className="size-3" aria-hidden="true" />
          Step 1
        </span>
      </CardHeader>

      <CardContent className="px-5 py-4">
        <form onSubmit={handleSubmit} className="space-y-4">
          <div className="grid gap-3 sm:grid-cols-2">
            <label className="block space-y-1.5">
              <span className="text-[12px] font-medium text-foreground">Start date and time</span>
              <input
                type="datetime-local"
                required
                value={startTime}
                disabled={disabled || loading}
                onChange={(event) => setStartTime(event.target.value)}
                className="min-h-10 w-full rounded-md border border-border bg-panel px-3 text-[12px] text-foreground outline-none transition-colors focus:border-accent-brand disabled:opacity-60"
              />
            </label>

            <label className="block space-y-1.5">
              <span className="text-[12px] font-medium text-foreground">End date and time</span>
              <input
                type="datetime-local"
                required
                value={endTime}
                disabled={disabled || loading}
                onChange={(event) => setEndTime(event.target.value)}
                className="min-h-10 w-full rounded-md border border-border bg-panel px-3 text-[12px] text-foreground outline-none transition-colors focus:border-accent-brand disabled:opacity-60"
              />
            </label>
          </div>

          <label className="block space-y-1.5">
            <span className="text-[12px] font-medium text-foreground">Region <span className="font-normal text-foreground-subtle">(optional)</span></span>
            <input
              type="text"
              value={region}
              placeholder="Enter a region supported by the backend"
              disabled={disabled || loading}
              onChange={(event) => setRegion(event.target.value)}
              className="min-h-10 w-full rounded-md border border-border bg-panel px-3 text-[12px] text-foreground outline-none transition-colors placeholder:text-foreground-subtle focus:border-accent-brand disabled:opacity-60"
            />
          </label>

          <fieldset className="space-y-2">
            <legend className="text-[12px] font-medium text-foreground">Data sources</legend>
            <div className="grid gap-2 sm:grid-cols-3">
              {AVAILABLE_SOURCES.map((source) => {
                const checked = sources.includes(source.id);
                return (
                  <label
                    key={source.id}
                    className={`flex cursor-pointer items-start gap-2.5 rounded-md border px-3 py-3 transition-colors ${
                      checked
                        ? "border-accent-brand-border bg-accent-brand-muted/20"
                        : "border-border bg-panel hover:border-border-strong"
                    } ${disabled || loading ? "cursor-not-allowed opacity-60" : ""}`}
                  >
                    <input
                      type="checkbox"
                      checked={checked}
                      disabled={disabled || loading}
                      onChange={() => toggleSource(source.id)}
                      className="mt-0.5 size-3.5 accent-[var(--accent-brand)]"
                    />
                    <span className="min-w-0">
                      <span className="block text-[12px] font-medium text-foreground">{source.label}</span>
                      <span className="mt-1 block text-[10px] leading-4 text-foreground-muted">{source.description}</span>
                    </span>
                  </label>
                );
              })}
            </div>
          </fieldset>

          {(validationError || error) && (
            <div role="alert" className="rounded-md border border-suspect-border bg-suspect-muted/30 px-3 py-2.5 text-[12px] leading-5 text-suspect-foreground">
              {validationError || error}
            </div>
          )}

          <div className="flex flex-wrap items-center justify-between gap-3 border-t border-border pt-3">
            <p className="text-[10px] leading-5 text-foreground-subtle">
              Times are converted to UTC before submission.
            </p>
            <button
              type="submit"
              disabled={disabled || loading}
              className="press-feedback inline-flex min-h-9 items-center gap-2 rounded-md border border-accent-brand-border bg-accent-brand px-3 py-2 text-[12px] font-semibold text-primary-foreground transition-opacity hover:opacity-90 disabled:cursor-not-allowed disabled:opacity-50"
            >
              <Activity className="size-3.5" aria-hidden="true" />
              {loading ? "Creating analysis..." : "Run analysis"}
            </button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
