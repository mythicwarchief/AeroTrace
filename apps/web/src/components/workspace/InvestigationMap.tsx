import { useEffect, useMemo } from "react";
import { CircleMarker, MapContainer, Marker, Pane, Polyline, Popup, TileLayer, useMap } from "react-leaflet";
import L from "leaflet";
import "leaflet/dist/leaflet.css";
import { Layers, MapPin } from "lucide-react";

import type { Station, StationListResponse } from "@/types/api";
import type { StationMapPoint } from "@/types/investigation";
import { formatUtc } from "@/lib/mappers";
import { cn } from "@/lib/utils";

/**
 * SYNTHETIC DEMO SPATIAL DATA (clearly labeled in UI).
 * Coordinates are approximate Delhi-NCR reference points used only for demo layout/context.
 * They are NOT real-time station locations, not verified observations, and not live measurements.
 */
const DEMO_MAP_CENTER: [number, number] = [28.6139, 77.2090];
const DEMO_MAP_ZOOM = 9;

interface DemoFirePoint {
  id: string;
  name: string;
  lat: number;
  lon: number;
  confidence: "nominal" | "low";
  note: string;
}

/** Synthetic example hotspots for demo visualization only. Not NASA FIRMS observations. */
const DEMO_FIRE_POINTS: DemoFirePoint[] = [
  { id: "demo-fire-1", name: "Example hotspot A (synthetic)", lat: 29.12, lon: 76.42, confidence: "nominal", note: "Synthetic example location for demo layer only." },
  { id: "demo-fire-2", name: "Example hotspot B (synthetic)", lat: 28.98, lon: 76.91, confidence: "low", note: "Synthetic example location for demo layer only." },
  { id: "demo-fire-3", name: "Example hotspot C (synthetic)", lat: 29.41, lon: 76.78, confidence: "nominal", note: "Synthetic example location for demo layer only." },
];

interface DemoWindVector {
  id: string;
  from: [number, number];
  to: [number, number];
  speedLabel: string;
}

/** Synthetic example wind vectors for demo context only. Not measured/model wind. */
const DEMO_WIND_VECTORS: DemoWindVector[] = [
  { id: "w1", from: [28.95, 76.55], to: [28.72, 77.05], speedLabel: "Light-moderate (demo)" },
  { id: "w2", from: [28.75, 76.65], to: [28.58, 77.10], speedLabel: "Light-moderate (demo)" },
  { id: "w3", from: [28.45, 76.90], to: [28.52, 77.28], speedLabel: "Light (demo)" },
];

const DEMO_REGION_BOUNDS: [number, number][] = [
  [28.10, 76.70],
  [28.95, 76.70],
  [28.95, 77.50],
  [28.10, 77.50],
  [28.10, 76.70],
];

export interface MapLayerState {
  stations: boolean;
  wind: boolean;
  fires: boolean;
  boundary: boolean;
  concentration: boolean;
}

interface InvestigationMapProps {
  mode: "demo" | "live";
  demoStations: StationMapPoint[];
  liveStations: StationListResponse | null;
  selectedStationId: string | null;
  onSelectStation: (id: string | null) => void;
  layers: MapLayerState;
  onLayersChange: (layers: MapLayerState) => void;
}

function pm25ToColor(pm25: number | null): string {
  if (pm25 === null) return "#7b8a98";
  // Color by concentration (ug/m3) - visual context only, not AQI category.
  if (pm25 <= 30) return "#2e9b5f";
  if (pm25 <= 60) return "#7fbf3f";
  if (pm25 <= 90) return "#e0b400";
  if (pm25 <= 120) return "#e67e22";
  if (pm25 <= 250) return "#d64545";
  return "#7a2e6b";
}

type StationWithCoords = Station & { latitude: number; longitude: number; city?: string | null; source_name?: string; last_seen_at?: string | null };
function stationHasCoords(s: Station): s is StationWithCoords {
  const rec = s as unknown as Record<string, unknown>;
  return typeof rec.latitude === "number" && typeof rec.longitude === "number" && Number.isFinite(rec.latitude) && Number.isFinite(rec.longitude);
}

function bearingDeg(from: [number, number], to: [number, number]): number {
  const [lat1, lon1] = from.map((v) => (v * Math.PI) / 180);
  const [lat2, lon2] = to.map((v) => (v * Math.PI) / 180);
  const dLon = lon2 - lon1;
  const y = Math.sin(dLon) * Math.cos(lat2);
  const x = Math.cos(lat1) * Math.sin(lat2) - Math.sin(lat1) * Math.cos(lat2) * Math.cos(dLon);
  return ((Math.atan2(y, x) * 180) / Math.PI + 360) % 360;
}

function createWindArrowIcon(rotationDeg: number) {
  // Large, high-contrast arrowhead. Rotation is geographic bearing (0=north); SVG points "up" by default.
  const size = 34;
  const html = `
    <div style="width:${size}px;height:${size}px;transform:rotate(${rotationDeg}deg);transform-origin:50% 50%;filter:drop-shadow(0 1px 2px rgba(0,0,0,0.45));">
      <svg width="${size}" height="${size}" viewBox="0 0 24 24" aria-hidden="true">
        <path d="M12 2 L20 20 L12 16 L4 20 Z" fill="#22d3ee" stroke="#0b2a3a" stroke-width="1.6" stroke-linejoin="round"/>
        <path d="M12 6 L16.8 17.5 L12 15 L7.2 17.5 Z" fill="#67e8f9" opacity="0.9"/>
      </svg>
    </div>`;
  return L.divIcon({
    className: "aerotrace-wind-arrow",
    html,
    iconSize: [size, size],
    iconAnchor: [size / 2, size / 2],
  });
}

function createFireIcon() {
  const size = 32;
  const html = `
    <div style="width:${size}px;height:${size}px;filter:drop-shadow(0 2px 3px rgba(0,0,0,0.35));">
      <svg width="${size}" height="${size}" viewBox="0 0 24 24" aria-hidden="true">
        <path d="M12 2C12 6 8.5 7.5 8.5 11.2C8.5 13 9.4 14.2 10.4 15.1C10.1 13.9 10.6 12.8 11.6 11.7C12.2 13.4 13.6 14.2 13.6 15.8C13.6 16.7 13.2 17.4 12.7 18C14.9 17.2 16.5 15.2 16.5 12.6C16.5 9.1 14.1 7.4 14.1 4.8C14.1 4 14.4 3 15 2.2C13.9 1.8 12.9 1.8 12 2Z" fill="#f97316" stroke="#7c2d12" stroke-width="1.1"/>
        <path d="M12 9.2C12.8 10.8 14.6 11.8 14.6 14.1C14.6 15.8 13.4 17.1 11.8 17.6C10.1 17.1 9 15.7 9 13.9C9 12.2 10.2 11.1 10.9 9.9C11.2 10.8 11.6 11.2 12 11.7C12.2 10.9 12.1 10 12 9.2Z" fill="#fde68a" />
      </svg>
    </div>`;
  return L.divIcon({
    className: "aerotrace-fire-icon",
    html,
    iconSize: [size, size],
    iconAnchor: [size / 2, size * 0.85],
    popupAnchor: [0, -size * 0.7],
  });
}

function FitToPoints({ points }: { points: [number, number][] }) {
  const map = useMap();
  useEffect(() => {
    if (points.length === 0) return;
    if (points.length === 1) {
      map.setView(points[0], 11);
      return;
    }
    const bounds = L.latLngBounds(points.map((p) => L.latLng(p[0], p[1])));
    map.fitBounds(bounds.pad(0.2), { maxZoom: 11 });
  }, [map, points]);
  return null;
}

export function InvestigationMap({
  mode,
  demoStations,
  liveStations,
  selectedStationId,
  onSelectStation,
  layers,
  onLayersChange,
}: InvestigationMapProps) {
  const isDemo = mode === "demo";

  const liveGeoStations = useMemo(
    () => (liveStations?.items ?? []).filter(stationHasCoords),
    [liveStations],
  );

  const center: [number, number] = isDemo ? DEMO_MAP_CENTER : (liveGeoStations[0] ? [liveGeoStations[0].latitude, liveGeoStations[0].longitude] : DEMO_MAP_CENTER);
  const fitPoints: [number, number][] = isDemo
    ? demoStations.map((s) => [s.latitude, s.longitude])
    : liveGeoStations.map((s) => [s.latitude, s.longitude]);

  return (
    <div className="flex min-h-[460px] flex-col overflow-hidden rounded-xl border border-[#9fb8ca] bg-[#dfeaf0] shadow-[0_10px_28px_rgba(16,42,67,0.10)]">
      <div className="flex flex-wrap items-center justify-between gap-3 border-b border-[#b8ccd9] bg-[linear-gradient(180deg,#f9fcfe_0%,#edf4f8_100%)] px-4 py-3">
        <div className="min-w-0">
          <div className="flex items-center gap-2">
            <div className="flex size-7 items-center justify-center rounded-md bg-[#163a5a] text-[#7fe3d6]">
              <MapPin className="size-3.5" aria-hidden="true" />
            </div>
            <div>
              <p className="text-[13px] font-semibold text-[#163a5a]">Geographic investigation map</p>
              <p className="text-[11px] text-[#5f7385]">
                {isDemo ? "Demo: synthetic station/context layers for layout review" : "Live: real basemap; only API-provided station coordinates shown"}
              </p>
            </div>
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className={cn(
            "inline-flex items-center rounded-md border px-2 py-1 text-[10px] font-semibold uppercase tracking-[0.08em]",
            isDemo ? "border-[#9fd0da] bg-[#e6f4f7] text-[#166477]" : "border-[#c9dbe6] bg-white text-[#5f7385]"
          )}>
            {isDemo ? "Demo layers" : "Live map"}
          </span>
        </div>
      </div>

      <div className="grid min-h-0 flex-1 gap-0 lg:grid-cols-[minmax(0,1fr)_300px]">
        <div className="relative min-h-[420px]">
          <MapContainer
            center={center}
            zoom={DEMO_MAP_ZOOM}
            className="aerotrace-map absolute inset-0 h-full w-full"
            scrollWheelZoom={true}
          >
            <TileLayer
              attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a> contributors'
              url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
            />
            {fitPoints.length > 0 ? <FitToPoints points={fitPoints} /> : null}

            {/* Pane ordering: keep environmental overlays/markers above tiles and readable */}
            <Pane name="boundaryPane" style={{ zIndex: 350 }} />
            <Pane name="concentrationPane" style={{ zIndex: 410 }} />
            <Pane name="windPane" style={{ zIndex: 430 }} />
            <Pane name="stationHaloPane" style={{ zIndex: 450 }} />
            <Pane name="stationPane" style={{ zIndex: 460 }} />
            <Pane name="firePane" style={{ zIndex: 470 }} />
            <Pane name="selectedPane" style={{ zIndex: 480 }} />

            {layers.boundary && isDemo ? (
              <>
                <Polyline pane="boundaryPane" positions={DEMO_REGION_BOUNDS} pathOptions={{ color: "#083344", weight: 6, opacity: 0.35, dashArray: "10 8" }} />
                <Polyline pane="boundaryPane" positions={DEMO_REGION_BOUNDS} pathOptions={{ color: "#22d3ee", weight: 3, opacity: 0.95, dashArray: "10 8", fill: true, fillColor: "#22d3ee", fillOpacity: 0.05 }} />
              </>
            ) : null}

            {isDemo && layers.wind ? (
              <>
                {DEMO_WIND_VECTORS.map((v) => {
                  const rot = bearingDeg(v.from, v.to);
                  return [
                    <Polyline key={`${v.id}-shadow`} pane="windPane" positions={[v.from, v.to]} pathOptions={{ color: "#082f49", weight: 6, opacity: 0.55, lineCap: "round" }} />,
                    <Polyline key={`${v.id}-line`} pane="windPane" positions={[v.from, v.to]} pathOptions={{ color: "#22d3ee", weight: 3.5, opacity: 0.98, lineCap: "round" }} />,
                    <Marker key={`${v.id}-head`} pane="windPane" position={v.to} icon={createWindArrowIcon(rot)} interactive={false} />,
                  ];
                })}
              </>
            ) : null}

            {isDemo && layers.concentration ? (
              demoStations.filter((s) => s.latestPm25 !== null).map((s) => (
                <CircleMarker
                  key={`conc-${s.stationId}`}
                  pane="concentrationPane"
                  center={[s.latitude, s.longitude]}
                  radius={Math.max(20, (s.latestPm25 ?? 0) / 3)}
                  pathOptions={{ color: pm25ToColor(s.latestPm25), fillColor: pm25ToColor(s.latestPm25), fillOpacity: 0.14, weight: 1.5, opacity: 0.55 }}
                />
              ))
            ) : null}

            {isDemo && layers.fires ? (
              DEMO_FIRE_POINTS.map((f) => (
                <Marker key={f.id} pane="firePane" position={[f.lat, f.lon]} icon={createFireIcon()}>
                  <Popup>
                    <div style={{ padding: 12, fontFamily: "IBM Plex Sans, sans-serif" }}>
                      <div style={{ fontSize: 10, fontWeight: 700, color: "#c2410c", textTransform: "uppercase", letterSpacing: "0.08em" }}>Synthetic demo hotspot</div>
                      <div style={{ fontSize: 13, fontWeight: 600, color: "#142230", marginTop: 4 }}>{f.name}</div>
                      <div style={{ fontSize: 11, color: "#556676", marginTop: 6, lineHeight: 1.5 }}>{f.note}</div>
                      <div style={{ fontSize: 11, color: "#556676", marginTop: 6 }}>Confidence: {f.confidence} (demo label)</div>
                      <div style={{ fontSize: 10, color: "#7a2e2e", marginTop: 8, lineHeight: 1.5 }}>Not a real fire detection. Do not interpret as observed fire activity.</div>
                    </div>
                  </Popup>
                </Marker>
              ))
            ) : null}

            {layers.stations && isDemo ? (
              demoStations.map((s) => {
                const selected = selectedStationId === s.stationId;
                const fill = pm25ToColor(s.latestPm25);
                return [
                  <CircleMarker
                    key={`${s.stationId}-halo`}
                    pane={selected ? "selectedPane" : "stationHaloPane"}
                    center={[s.latitude, s.longitude]}
                    radius={selected ? 14 : 11}
                    pathOptions={{ color: "#ffffff", fillColor: "#ffffff", fillOpacity: 1, weight: 2, opacity: 1 }}
                    eventHandlers={{ click: () => onSelectStation(s.stationId) }}
                  />,
                  <CircleMarker
                    key={`${s.stationId}-core`}
                    pane={selected ? "selectedPane" : "stationPane"}
                    center={[s.latitude, s.longitude]}
                    radius={selected ? 10 : 8}
                    pathOptions={{
                      color: selected ? "#083344" : "#163a5a",
                      fillColor: fill,
                      fillOpacity: 1,
                      weight: selected ? 3 : 2.25,
                    }}
                    eventHandlers={{ click: () => onSelectStation(s.stationId) }}
                  >
                    <Popup>
                      <StationPopupDemo station={s} />
                    </Popup>
                  </CircleMarker>,
                  selected ? (
                    <CircleMarker
                      key={`${s.stationId}-ring`}
                      pane="selectedPane"
                      center={[s.latitude, s.longitude]}
                      radius={18}
                      pathOptions={{ color: "#22d3ee", fillColor: "#22d3ee", fillOpacity: 0.08, weight: 2.5, opacity: 0.95 }}
                      interactive={false}
                    />
                  ) : null,
                ];
              })
            ) : null}

            {layers.stations && !isDemo ? (
              liveGeoStations.map((s) => {
                const selected = selectedStationId === s.station_id;
                return [
                  <CircleMarker
                    key={`${s.station_id}-halo`}
                    pane={selected ? "selectedPane" : "stationHaloPane"}
                    center={[s.latitude, s.longitude]}
                    radius={selected ? 13 : 10}
                    pathOptions={{ color: "#ffffff", fillColor: "#ffffff", fillOpacity: 1, weight: 2, opacity: 1 }}
                    eventHandlers={{ click: () => onSelectStation(s.station_id) }}
                  />,
                  <CircleMarker
                    key={`${s.station_id}-core`}
                    pane={selected ? "selectedPane" : "stationPane"}
                    center={[s.latitude, s.longitude]}
                    radius={selected ? 9 : 7}
                    pathOptions={{ color: selected ? "#083344" : "#163a5a", fillColor: "#1f7a8c", fillOpacity: 1, weight: selected ? 3 : 2.25 }}
                    eventHandlers={{ click: () => onSelectStation(s.station_id) }}
                  >
                    <Popup>
                      <StationPopupLive station={s} />
                    </Popup>
                  </CircleMarker>,
                  selected ? (
                    <CircleMarker
                      key={`${s.station_id}-ring`}
                      pane="selectedPane"
                      center={[s.latitude, s.longitude]}
                      radius={17}
                      pathOptions={{ color: "#22d3ee", fillColor: "#22d3ee", fillOpacity: 0.08, weight: 2.5, opacity: 0.95 }}
                      interactive={false}
                    />
                  ) : null,
                ];
              })
            ) : null}
          </MapContainer>

          <div className="pointer-events-none absolute left-3 top-3 z-[500] rounded-md border border-[#b8ccd9] bg-white/94 px-2.5 py-2 shadow-sm backdrop-blur">
            <p className="text-[10px] font-semibold uppercase tracking-[0.12em] text-[#5f7385]">Scope</p>
            <p className="mt-0.5 text-[12px] font-medium text-[#163a5a]">Delhi-NCR {isDemo ? "(demo)" : "(live metadata)"}</p>
          </div>
        </div>

        <div className="border-t border-[#c9dbe6] bg-[#fbfdff] lg:border-l lg:border-t-0">
          <div className="border-b border-[#dbe7ef] px-4 py-3">
            <p className="flex items-center gap-2 text-[11px] font-semibold uppercase tracking-[0.14em] text-[#5f7385]">
              <Layers className="size-3.5" aria-hidden="true" /> Map layers
            </p>
            <div className="mt-3 space-y-2">
              <LayerToggle label="Monitoring stations" checked={layers.stations} onChange={(v) => onLayersChange({ ...layers, stations: v })} />
              <LayerToggle label="Investigation boundary" checked={layers.boundary} onChange={(v) => onLayersChange({ ...layers, boundary: v })} disabled={!isDemo} note={!isDemo ? "Demo only" : undefined} />
              <LayerToggle label="PM2.5 concentration context" checked={layers.concentration} onChange={(v) => onLayersChange({ ...layers, concentration: v })} disabled={!isDemo} note={!isDemo ? "No live surface" : "Synthetic demo"} />
              <LayerToggle label="Wind context" checked={layers.wind} onChange={(v) => onLayersChange({ ...layers, wind: v })} disabled={!isDemo} note={!isDemo ? "Unavailable" : "Synthetic demo"} />
              <LayerToggle label="Fire hotspot context" checked={layers.fires} onChange={(v) => onLayersChange({ ...layers, fires: v })} disabled={!isDemo} note={!isDemo ? "Unavailable" : "Synthetic demo"} />
            </div>
          </div>

          <div className="border-b border-[#dbe7ef] px-4 py-3">
            <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#5f7385]">Legend</p>
            <div className="mt-2 space-y-1.5 text-[11px] text-[#41586d]">
              <LegendRow color="#2e9b5f" label="PM2.5 ? 30 ?g/m? (good/low)" />
              <LegendRow color="#7fbf3f" label="31?60 ?g/m?" />
              <LegendRow color="#e0b400" label="61?90 ?g/m?" />
              <LegendRow color="#e67e22" label="91?120 ?g/m?" />
              <LegendRow color="#d64545" label="121?250 ?g/m?" />
              <LegendRow color="#7a2e6b" label="> 250 ?g/m? (severe)" />
              <LegendRow color="#7b8a98" label="Missing / unavailable" />
              <div className="flex items-center gap-2 pt-1">
                <span className="inline-flex h-3 w-7 items-center" aria-hidden="true">
                  <span className="h-[3px] w-5 rounded-full bg-[#22d3ee] shadow-[0_0_0_1px_#083344]" />
                </span>
                <span>Wind direction vector (synthetic demo)</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="inline-flex size-4 items-center justify-center" aria-hidden="true">
                  <svg width="14" height="14" viewBox="0 0 24 24"><path d="M12 2C12 6 8.5 7.5 8.5 11.2C8.5 13 9.4 14.2 10.4 15.1C10.1 13.9 10.6 12.8 11.6 11.7C12.2 13.4 13.6 14.2 13.6 15.8C13.6 16.7 13.2 17.4 12.7 18C14.9 17.2 16.5 15.2 16.5 12.6C16.5 9.1 14.1 7.4 14.1 4.8C14.1 4 14.4 3 15 2.2C13.9 1.8 12.9 1.8 12 2Z" fill="#f97316" stroke="#7c2d12" strokeWidth="1.1"/></svg>
                </span>
                <span>Fire hotspot (synthetic demo, not FIRMS)</span>
              </div>
              <div className="flex items-center gap-2">
                <span className="inline-block h-0 w-6 border-t-[3px] border-dashed border-[#22d3ee]" aria-hidden="true" />
                <span>Investigation boundary (demo)</span>
              </div>
            </div>
            <p className="mt-2 text-[10px] leading-4 text-[#6b7f90]">Colors show PM2.5 concentration context (?g/m?), not CPCB AQI index values. Marker direction/values are not altered for styling.</p>
          </div>

          <div className="px-4 py-3">
            <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#5f7385]">Selection</p>
            {isDemo ? (
              <DemoSelectionDetail stations={demoStations} selectedStationId={selectedStationId} />
            ) : (
              <LiveSelectionDetail stations={liveStations} selectedStationId={selectedStationId} />
            )}
          </div>
        </div>
      </div>
    </div>
  );
}

function LayerToggle({ label, checked, onChange, disabled, note }: { label: string; checked: boolean; onChange: (v: boolean) => void; disabled?: boolean; note?: string }) {
  return (
    <label className={cn("flex items-center justify-between gap-3 text-[12px]", disabled ? "text-[#8a9aa8]" : "text-[#2c4358]")}>
      <span className="flex items-center gap-2">
        <input type="checkbox" checked={checked} disabled={disabled} onChange={(e) => onChange(e.target.checked)} className="size-3.5 accent-[#1f7a8c]" />
        <span>{label}</span>
      </span>
      {note ? <span className="text-[10px] text-[#7a8b9a]">{note}</span> : null}
    </label>
  );
}

function LegendRow({ color, label }: { color: string; label: string }) {
  return (
    <div className="flex items-center gap-2">
      <span className="inline-block size-2.5 rounded-full border border-[#163a5a]/30" style={{ backgroundColor: color }} aria-hidden="true" />
      <span>{label}</span>
    </div>
  );
}

function DemoSelectionDetail({ stations, selectedStationId }: { stations: StationMapPoint[]; selectedStationId: string | null }) {
  const s = stations.find((x) => x.stationId === selectedStationId) ?? stations[0] ?? null;
  if (!s) return <p className="mt-2 text-[12px] text-[#6b7f90]">No station selected.</p>;
  return (
    <div className="mt-2 rounded-lg border border-[#bfd4e2] bg-white p-3 shadow-sm">
      <div className="flex items-start justify-between gap-2">
        <p className="text-[13px] font-medium text-[#163a5a]">{s.name}</p>
        <span className="inline-flex size-3 rounded-full border border-[#163a5a]/30" style={{ backgroundColor: pm25ToColor(s.latestPm25) }} aria-hidden="true" />
      </div>
      <p className="mt-1 font-mono text-[10px] text-[#6b7f90]">{s.latitude.toFixed(4)}, {s.longitude.toFixed(4)}</p>
      <div className="mt-3 grid grid-cols-2 gap-2 text-[11px]">
        <div><p className="text-[#6b7f90]">PM2.5 (demo)</p><p className="font-mono font-medium text-[#163a5a]">{s.latestPm25 === null ? "Missing" : `${s.latestPm25} ?g/m?`}</p></div>
        <div><p className="text-[#6b7f90]">Quality</p><p className="font-medium text-[#163a5a]">{s.quality}</p></div>
      </div>
      <p className="mt-2 text-[10px] leading-4 text-[#6b7f90]">Timestamp: <span className="font-mono">{s.latestObservationAt ? formatUtc(s.latestObservationAt) : "Unavailable"}</span></p>
      <p className="mt-2 rounded bg-[#fff8e8] px-2 py-1 text-[10px] leading-4 text-[#8a5a00]">Synthetic demo value. Not a real observation.</p>
    </div>
  );
}

function LiveSelectionDetail({ stations, selectedStationId }: { stations: StationListResponse | null; selectedStationId: string | null }) {
  const items = (stations?.items ?? []).filter(stationHasCoords);
  const s = items.find((x) => x.station_id === selectedStationId) ?? items[0] ?? null;
  if (!stations) return <p className="mt-2 text-[12px] text-[#6b7f90]">Station metadata unavailable.</p>;
  if (!s) return <p className="mt-2 text-[12px] text-[#6b7f90]">No station coordinates available from the API. The basemap is shown for geographic context only.</p>;
  return (
    <div className="mt-2 rounded-lg border border-[#bfd4e2] bg-white p-3 shadow-sm">
      <p className="text-[13px] font-medium text-[#163a5a]">{s.name}</p>
      <p className="mt-1 font-mono text-[10px] text-[#6b7f90]">{s.latitude.toFixed(4)}, {s.longitude.toFixed(4)}</p>
      <div className="mt-3 grid grid-cols-2 gap-2 text-[11px]">
        <div><p className="text-[#6b7f90]">Source</p><p className="font-medium text-[#163a5a]">{s.source_name ?? "Unknown"}</p></div>
        <div><p className="text-[#6b7f90]">City</p><p className="font-medium text-[#163a5a]">{s.city ?? "Unavailable"}</p></div>
      </div>
      <p className="mt-2 text-[10px] leading-4 text-[#6b7f90]">Last seen: <span className="font-mono">{s.last_seen_at ? formatUtc(s.last_seen_at) : "Unavailable"}</span></p>
      <p className="mt-2 text-[10px] leading-4 text-[#5f7385] bg-[#f3f7fa] px-2 py-1 rounded">No PM2.5 observation value provided by this endpoint.</p>
    </div>
  );
}

function StationPopupDemo({ station }: { station: StationMapPoint }) {
  return (
    <div style={{ padding: 12, fontFamily: "IBM Plex Sans, sans-serif", minWidth: 210 }}>
      <div style={{ fontSize: 10, fontWeight: 700, color: "#1f7a8c", textTransform: "uppercase", letterSpacing: "0.08em" }}>Demo station (synthetic)</div>
      <div style={{ fontSize: 13, fontWeight: 600, color: "#142230", marginTop: 4 }}>{station.name}</div>
      <div style={{ marginTop: 8, display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, fontSize: 11 }}>
        <div><div style={{ color: "#6b7f90" }}>PM2.5</div><div style={{ fontFamily: "IBM Plex Mono, monospace", fontWeight: 600, color: pm25ToColor(station.latestPm25) }}>{station.latestPm25 === null ? "Missing" : `${station.latestPm25} ?g/m?`}</div></div>
        <div><div style={{ color: "#6b7f90" }}>Quality</div><div style={{ fontWeight: 500, color: "#163a5a" }}>{station.quality}</div></div>
      </div>
      <div style={{ marginTop: 8, fontSize: 10, color: "#6b7f90" }}>Coords: <span style={{ fontFamily: "IBM Plex Mono, monospace" }}>{station.latitude.toFixed(4)}, {station.longitude.toFixed(4)}</span></div>
      <div style={{ marginTop: 4, fontSize: 10, color: "#6b7f90" }}>Observed: <span style={{ fontFamily: "IBM Plex Mono, monospace" }}>{station.latestObservationAt ? formatUtc(station.latestObservationAt) : "Unavailable"}</span></div>
      <div style={{ marginTop: 8, fontSize: 10, color: "#8a5a00", background: "#fff8e8", padding: "4px 6px", borderRadius: 4 }}>Synthetic demo value for layout/review only.</div>
    </div>
  );
}

function StationPopupLive({ station }: { station: StationWithCoords }) {
  return (
    <div style={{ padding: 12, fontFamily: "IBM Plex Sans, sans-serif", minWidth: 210 }}>
      <div style={{ fontSize: 10, fontWeight: 700, color: "#1f7a8c", textTransform: "uppercase", letterSpacing: "0.08em" }}>Live station metadata</div>
      <div style={{ fontSize: 13, fontWeight: 600, color: "#142230", marginTop: 4 }}>{station.name}</div>
      <div style={{ marginTop: 8, display: "grid", gridTemplateColumns: "1fr 1fr", gap: 8, fontSize: 11 }}>
        <div><div style={{ color: "#6b7f90" }}>Source</div><div style={{ fontWeight: 500, color: "#163a5a" }}>{station.source_name ?? "Unknown"}</div></div>
        <div><div style={{ color: "#6b7f90" }}>City</div><div style={{ fontWeight: 500, color: "#163a5a" }}>{station.city ?? "Unavailable"}</div></div>
      </div>
      <div style={{ marginTop: 8, fontSize: 10, color: "#6b7f90" }}>Coords: <span style={{ fontFamily: "IBM Plex Mono, monospace" }}>{station.latitude.toFixed(4)}, {station.longitude.toFixed(4)}</span></div>
      <div style={{ marginTop: 4, fontSize: 10, color: "#6b7f90" }}>Last seen: <span style={{ fontFamily: "IBM Plex Mono, monospace" }}>{station.last_seen_at ? formatUtc(station.last_seen_at) : "Unavailable"}</span></div>
      <div style={{ marginTop: 8, fontSize: 10, color: "#5f7385", background: "#f3f7fa", padding: "4px 6px", borderRadius: 4 }}>No PM2.5 observation value provided by this endpoint.</div>
    </div>
  );
}
