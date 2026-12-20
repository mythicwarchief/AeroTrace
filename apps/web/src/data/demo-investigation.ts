import type {
  InvestigationSummary,
  StationMapPoint,
  TimeSeriesMeta,
  TimeSeriesPoint,
} from "@/types/investigation"

/**
 * DEMO DATA — static fixture for frontend evidence-intelligence layout.
 * Not real observations, not API data, and not an agent finding.
 * Hypothesis names and evidence entries are explicitly labelled as candidate/synthetic.
 */
const HYP_STAGNATION = "hyp_demo_stagnation"
const HYP_LOCAL = "hyp_demo_local_accumulation"
const HYP_TRANSPORT = "hyp_demo_transport_influence"

export const DEMO_INVESTIGATION: InvestigationSummary = {
  investigationId: "inv_demo_001",
  episodeId: "episode_demo_001",
  region: "Delhi-NCR (demo)",
  pollutant: "PM2.5",
  windowLabel: "2026-12-15 00:00Z – 2026-12-17 00:00Z (demo window)",
  workflowStatus: "completed",
  statusNote:
    "DEMO DATA: static synthetic snapshot for UI layout. Workflow status is a fixture value, not a live backend state or an analysis result.",
  hypotheses: [
    {
      id: HYP_STAGNATION,
      name: "Atmospheric stagnation (candidate)",
      outcome: "inconclusive",
      rationale:
        "Synthetic fixture. Relationship signals are mixed and transport evidence is unavailable; no conclusion is asserted.",
    },
    {
      id: HYP_LOCAL,
      name: "Local emission accumulation (candidate)",
      outcome: "inconclusive",
      rationale:
        "Synthetic fixture. Observation context is present, but source attribution and causal mechanism are not established.",
    },
    {
      id: HYP_TRANSPORT,
      name: "Long-range transport influence (candidate)",
      outcome: "inconclusive",
      rationale:
        "Synthetic fixture. Verified trajectory evidence is unavailable; absence of trajectories is not evidence of no transport.",
    },
  ],
  evidence: [
    {
      id: "ev_demo_pm25",
      title: "PM2.5 observation context (example)",
      summary:
        "Synthetic fixture entry representing an observation label. No measured value is asserted in this record.",
      sourceLabel: "OpenAQ/CPCB (demo fixture)",
      timestampUtc: "2026-12-17T00:00Z",
      basis: "observation",
      geographicScope: "Station A (demo), Delhi-NCR",
      measurement: null,
      unit: "µg/m³",
      quality: "missing",
      provenance: "Static demo fixture; not connected to a live station record.",
      limitations:
        "No real measurement is attached. A concentration label alone cannot identify a mechanism or source.",
      relationships: {
        [HYP_STAGNATION]: "supporting",
        [HYP_LOCAL]: "supporting",
        [HYP_TRANSPORT]: "contextual",
      },
    },
    {
      id: "ev_demo_wind",
      title: "Low-wind diagnostic (example)",
      summary:
        "Synthetic ERA5-style diagnostic label. Reanalysis output is not a direct station observation.",
      sourceLabel: "ERA5 (demo fixture)",
      timestampUtc: "2026-12-16T06:00Z",
      basis: "model_output",
      geographicScope: "Delhi-NCR reanalysis grid (demo)",
      measurement: null,
      unit: "m s⁻¹",
      quality: "missing",
      provenance: "Static demo fixture; no reanalysis value was loaded.",
      limitations:
        "No numeric diagnostic is asserted. Reanalysis output cannot establish local causal attribution.",
      relationships: {
        [HYP_STAGNATION]: "supporting",
        [HYP_LOCAL]: "contextual",
        [HYP_TRANSPORT]: "contradictory",
      },
    },
    {
      id: "ev_demo_blh",
      title: "Boundary-layer recovery signal (example)",
      summary:
        "Synthetic ERA5-style diagnostic label indicating a conflicting signal for continued stagnation.",
      sourceLabel: "ERA5 (demo fixture)",
      timestampUtc: "2026-12-16T12:00Z",
      basis: "model_output",
      geographicScope: "Delhi-NCR reanalysis grid (demo)",
      measurement: null,
      unit: "m",
      quality: "missing",
      provenance: "Static demo fixture; no reanalysis value was loaded.",
      limitations:
        "No numeric diagnostic is asserted. A single reanalysis signal does not resolve a hypothesis.",
      relationships: {
        [HYP_STAGNATION]: "contradictory",
        [HYP_LOCAL]: "contextual",
        [HYP_TRANSPORT]: "contextual",
      },
    },
    {
      id: "ev_demo_firms",
      title: "FIRMS thermal anomalies (example)",
      summary:
        "Synthetic satellite-detection label. Thermal anomalies are contextual and do not establish PM2.5 causation.",
      sourceLabel: "NASA FIRMS (demo fixture)",
      timestampUtc: "2026-12-16T10:00Z",
      basis: "observation",
      geographicScope: "Delhi-NCR bounding box (demo)",
      measurement: null,
      unit: "detections",
      quality: "missing",
      provenance: "Static demo fixture; no detection record is attached.",
      limitations:
        "No fire count or location is asserted. Fire detections alone do not prove pollution causation or source attribution.",
      relationships: {
        [HYP_STAGNATION]: "contextual",
        [HYP_LOCAL]: "contextual",
        [HYP_TRANSPORT]: "contextual",
      },
    },
    {
      id: "ev_demo_hysplit",
      title: "HYSPLIT trajectory evidence",
      summary: "Synthetic fixture entry for transport evidence that is not available.",
      sourceLabel: "NOAA HYSPLIT (not connected)",
      basis: "missing",
      geographicScope: "Unavailable",
      measurement: null,
      quality: "missing",
      provenance: "No trajectory tool invocation in this fixture.",
      limitations:
        "Missing trajectory evidence is not evidence of no transport; absence must remain missing.",
      relationships: {
        [HYP_STAGNATION]: "missing",
        [HYP_LOCAL]: "missing",
        [HYP_TRANSPORT]: "missing",
      },
    },
    {
      id: "ev_demo_gap",
      title: "Station coverage gap",
      summary: "Synthetic fixture entry for absent station records.",
      sourceLabel: "Ingestion QA (demo fixture)",
      basis: "missing",
      geographicScope: "Station C (demo), Delhi-NCR",
      measurement: null,
      quality: "missing",
      provenance: "Static demo fixture; no station record is attached.",
      limitations:
        "Missing records must never be zero-filled. Coverage gaps limit all hypothesis assessments.",
      relationships: {
        [HYP_STAGNATION]: "missing",
        [HYP_LOCAL]: "missing",
        [HYP_TRANSPORT]: "missing",
      },
    },
  ],
}

export const DEMO_TIME_SERIES: TimeSeriesPoint[] = [
  { timestamp: "2026-12-15T00:00:00Z", pm25: 92 },
  { timestamp: "2026-12-15T06:00:00Z", pm25: 118 },
  { timestamp: "2026-12-15T12:00:00Z", pm25: 141 },
  { timestamp: "2026-12-15T18:00:00Z", pm25: 167 },
  { timestamp: "2026-12-16T00:00:00Z", pm25: 185 },
  { timestamp: "2026-12-16T06:00:00Z", pm25: 176 },
  { timestamp: "2026-12-16T12:00:00Z", pm25: 159 },
  { timestamp: "2026-12-16T18:00:00Z", pm25: null },
  { timestamp: "2026-12-17T00:00:00Z", pm25: 148 },
]

export const DEMO_TIME_SERIES_META: TimeSeriesMeta = {
  pollutant: "PM2.5",
  unit: "ug/m3",
  title: "PM2.5 concentration",
  subtitle: "Demo station time series for the selected window. Values are synthetic fixture data.",
  scopeLabel: "Station A (demo) - single-station observation series",
  cadenceLabel: "6-hour samples (as provided)",
  referenceLabel: "CPCB 24h standard (60 ug/m3)",
  referenceValue: 60,
  referenceNote:
    "Reference line shows the CPCB 24-hour PM2.5 standard for context only. Individual 6-hourly samples are not directly comparable to a 24-hour mean standard.",
}

export const DEMO_STATIONS: StationMapPoint[] = [
  {
    stationId: "station_demo_001",
    name: "Station A (demo)",
    latitude: 28.6139,
    longitude: 77.209,
    latestPm25: 148,
    quality: "valid",
    latestObservationAt: "2026-12-17T00:00:00Z",
  },
  {
    stationId: "station_demo_002",
    name: "Station B (demo)",
    latitude: 28.5355,
    longitude: 77.391,
    latestPm25: 162,
    quality: "suspect",
    latestObservationAt: "2026-12-16T18:00:00Z",
  },
  {
    stationId: "station_demo_003",
    name: "Station C (demo)",
    latitude: 28.7041,
    longitude: 77.1025,
    latestPm25: null,
    quality: "missing",
    latestObservationAt: undefined,
  },
]
