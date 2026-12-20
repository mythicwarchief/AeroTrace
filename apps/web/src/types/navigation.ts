export type AppSection = "overview" | "investigation" | "findings" | "evidence";

export const SECTIONS: Array<{ id: AppSection; label: string; description: string }> = [
  { id: "overview", label: "Overview", description: "Scope, status, and key context for the investigation." },
  { id: "investigation", label: "Investigation", description: "Map context, observations, and source coverage." },
  { id: "findings", label: "Findings", description: "Hypotheses and outcome status, shown only when available." },
  { id: "evidence", label: "Evidence Library", description: "Evidence records, relationships, and provenance." },
];
