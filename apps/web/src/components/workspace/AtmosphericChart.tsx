import { useEffect, useMemo, useRef } from "react";
import * as echarts from "echarts/core";
import { LineChart } from "echarts/charts";
import {
  GridComponent,
  TooltipComponent,
  LegendComponent,
  MarkLineComponent,
  MarkAreaComponent,
} from "echarts/components";
import { CanvasRenderer } from "echarts/renderers";

import { useTheme } from "@/lib/theme-context";
import { getThemeColor } from "@/lib/theme-tokens";
import type { TimeSeriesMeta, TimeSeriesPoint } from "@/types/investigation";

echarts.use([
  LineChart,
  GridComponent,
  TooltipComponent,
  LegendComponent,
  MarkLineComponent,
  MarkAreaComponent,
  CanvasRenderer,
]);

interface AtmosphericChartProps {
  data: TimeSeriesPoint[];
  meta: TimeSeriesMeta;
  embedded?: boolean;
}

function formatUtcLabel(value: number | string): string {
  const d = new Date(value);
  const mm = String(d.getUTCMonth() + 1).padStart(2, "0");
  const dd = String(d.getUTCDate()).padStart(2, "0");
  const hh = String(d.getUTCHours()).padStart(2, "0");
  const mi = String(d.getUTCMinutes()).padStart(2, "0");
  return `${mm}-${dd} ${hh}:${mi}Z`;
}

function deriveCadenceLabel(points: TimeSeriesPoint[]): string {
  if (points.length < 2) return "Sampling cadence unavailable";
  const deltas: number[] = [];
  for (let i = 1; i < points.length; i += 1) {
    const a = new Date(points[i - 1].timestamp).getTime();
    const b = new Date(points[i].timestamp).getTime();
    if (Number.isFinite(a) && Number.isFinite(b) && b > a) deltas.push(b - a);
  }
  if (deltas.length === 0) return "Sampling cadence unavailable";
  deltas.sort((x, y) => x - y);
  const medianMs = deltas[Math.floor(deltas.length / 2)];
  const minutes = Math.round(medianMs / 60000);
  if (minutes % 60 === 0) {
    const hours = minutes / 60;
    return `Sampled every ${hours} hour${hours === 1 ? "" : "s"} (UTC)`;
  }
  return `Sampled every ${minutes} minutes (UTC)`;
}

export function AtmosphericChart({ data, meta, embedded = false }: AtmosphericChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const { theme } = useTheme();

  const summary = useMemo(() => {
    const values = data.map((d) => d.pm25).filter((v): v is number => typeof v === "number");
    const peak = values.length > 0 ? Math.max(...values) : null;
    const missingCount = data.filter((d) => d.pm25 === null).length;
    const cadence = deriveCadenceLabel(data);
    return {
      count: data.length,
      peak,
      peakLabel: peak === null ? "Unavailable" : `${peak} µg/m³`,
      missingCount,
      cadence,
    };
  }, [data]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    // All chart colours are resolved from the active theme's CSS custom properties.
    // Data values remain untouched; only presentation follows light/dark mode.
    const c = {
      observation: getThemeColor("--app-observation", "#0f8a7a"),
      interpretation: getThemeColor("--app-interpretation", "#d97706"),
      foreground: getThemeColor("--app-foreground", "#142230"),
      muted: getThemeColor("--app-foreground-muted", "#556676"),
      subtle: getThemeColor("--app-foreground-subtle", "#708294"),
      grid: getThemeColor("--app-chart-grid", "#dbe6ee"),
      axisLine: getThemeColor("--app-chart-axis-line", "#bfd1dd"),
      pointer: getThemeColor("--app-chart-pointer", "#7a9bb0"),
      panel: getThemeColor("--app-panel", "#ffffff"),
      tooltip: getThemeColor("--app-chart-tooltip", "rgba(255,255,255,0.96)"),
      tooltipBorder: getThemeColor("--app-chart-tooltip-border", "#cfe0ea"),
      lineShadow: getThemeColor("--app-chart-line-shadow", "rgba(15,138,122,0.18)"),
      lineShadowStrong: getThemeColor("--app-chart-line-shadow-strong", "rgba(15,138,122,0.25)"),
      areaTop: getThemeColor("--app-chart-area-top", "rgba(15,138,122,0.28)"),
      areaMid: getThemeColor("--app-chart-area-mid", "rgba(31,122,140,0.10)"),
      areaBottom: getThemeColor("--app-chart-area-bottom", "rgba(31,122,140,0.01)"),
      markArea: getThemeColor("--app-chart-mark-area", "rgba(214,69,69,0.04)"),
      peakFrom: getThemeColor("--app-chart-peak-from", "#fffaf0"),
      peakTo: getThemeColor("--app-chart-peak-to", "#fff4dc"),
      peakBorder: getThemeColor("--app-chart-peak-border", "#f2d28a"),
      peakLabel: getThemeColor("--app-chart-peak-label", "#8a5a00"),
      markLabelBg: getThemeColor("--app-chart-mark-bg", "rgba(255,248,232,0.9)"),
      missing: getThemeColor("--app-aqi-good", "#2e9b5f"),
      severe: getThemeColor("--app-aqi-severe", "#7a2e6b"),
      veryPoor: getThemeColor("--app-aqi-very-poor", "#d64545"),
      poor: getThemeColor("--app-aqi-poor", "#e67e22"),
      moderate: getThemeColor("--app-aqi-moderate", "#e0b400"),
    };

    const thresholdColor = (value?: number | null) => {
      if (value === null || value === undefined) return getThemeColor("--app-missing", "#7b8a98");
      if (value > 250) return c.severe;
      if (value > 120) return c.veryPoor;
      if (value > 90) return c.poor;
      if (value > 60) return c.moderate;
      return c.observation;
    };

    const chart = echarts.init(el, undefined, { renderer: "canvas" });

    const option: echarts.EChartsCoreOption = {
      animation: false,
      grid: { left: 58, right: 28, top: 34, bottom: 46 },
      tooltip: {
        trigger: "axis",
        confine: true,
        backgroundColor: c.tooltip,
        borderColor: c.tooltipBorder,
        borderWidth: 1,
        padding: [10, 12],
        textStyle: { color: c.foreground, fontSize: 12, fontFamily: "IBM Plex Sans, sans-serif" },
        axisPointer: { lineStyle: { color: c.pointer, type: "dashed" }, crossStyle: { color: c.pointer } },
        formatter: (params: unknown) => {
          const items = Array.isArray(params) ? params : [];
          const first = items[0] as { axisValue?: number; value?: [number, number | null] } | undefined;
          if (!first || typeof first.axisValue !== "number") return "";
          const label = formatUtcLabel(first.axisValue);
          const value = first.value?.[1];
          const display = value === null || value === undefined ? "Missing (no value)" : `${value} µg/m³`;
          const color = thresholdColor(value);
          return `<div style="font-family:IBM Plex Mono,monospace;font-size:11px;color:${c.muted};margin-bottom:6px">${label}</div><div style="font-size:12px;color:${c.foreground};margin-bottom:4px">PM2.5 observed: <span style="color:${color};font-weight:700">${display}</span></div><div style="font-size:10px;color:${c.subtle}">Demo fixture value (synthetic)</div>`;
        },
      },
      xAxis: {
        type: "time",
        axisLine: { lineStyle: { color: c.axisLine } },
        axisTick: { show: false },
        axisLabel: {
          color: c.subtle,
          fontSize: 11,
          fontFamily: "IBM Plex Mono, monospace",
          hideOverlap: true,
          formatter: (value: number) => formatUtcLabel(value),
        },
        splitLine: { show: false },
      },
      yAxis: {
        type: "value",
        name: "µg/m³",
        nameLocation: "middle",
        nameGap: 42,
        nameTextStyle: { color: c.subtle, fontSize: 11, fontFamily: "IBM Plex Sans, sans-serif" },
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { lineStyle: { color: c.grid, type: "dashed" } },
        axisLabel: { color: c.subtle, fontSize: 11, fontFamily: "IBM Plex Mono, monospace" },
      },
      series: [
        {
          name: "PM2.5 (demo)",
          type: "line",
          showSymbol: true,
          symbolSize: 6,
          sampling: "lttb",
          connectNulls: false,
          lineStyle: { color: c.observation, width: 2.5, shadowColor: c.lineShadow, shadowBlur: 6 },
          itemStyle: { color: c.observation, borderColor: c.panel, borderWidth: 2 },
          emphasis: { focus: "series", scale: true, itemStyle: { borderWidth: 2, shadowBlur: 8, shadowColor: c.lineShadowStrong } },
          areaStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: c.areaTop },
              { offset: 0.6, color: c.areaMid },
              { offset: 1, color: c.areaBottom },
            ]),
          },
          markLine: {
            silent: true,
            symbol: ["none", "none"],
            lineStyle: { color: c.interpretation, type: "solid", width: 1.5, opacity: 0.85 },
            label: {
              show: true,
              formatter: meta.referenceLabel,
              color: c.peakLabel,
              fontSize: 10,
              backgroundColor: c.markLabelBg,
              padding: [2, 4],
              borderRadius: 3,
              position: "insideEndTop",
            },
            data: [{ yAxis: meta.referenceValue }],
          },
          markArea: {
            silent: true,
            itemStyle: { color: c.markArea },
            data: [[{ yAxis: 120 }, { yAxis: 400 }]],
          },
          data: data.map((point) => [new Date(point.timestamp).getTime(), point.pm25]),
        },
      ],
    };

    chart.setOption(option);

    const ro = new ResizeObserver(() => chart.resize());
    ro.observe(el);

    return () => {
      ro.disconnect();
      chart.dispose();
    };
    // `theme` intentionally re-initialises the canvas so ECharts picks up new tokens.
  }, [data, meta.referenceLabel, meta.referenceValue, theme]);

  const content = (
    <>
      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-accent-brand">
            Observation time series
          </p>
          <h3 className="mt-1 text-[15px] font-semibold tracking-[-0.01em] text-foreground">
            {meta.title}
          </h3>
          <p className="mt-1 text-[12px] leading-5 text-foreground-muted">{meta.subtitle}</p>
        </div>
        <div className="shrink-0 rounded-lg border border-[var(--app-chart-peak-border)] bg-[linear-gradient(180deg,var(--app-chart-peak-from),var(--app-chart-peak-to))] px-3 py-2 sm:text-right">
          <p className="text-[10px] font-medium uppercase tracking-[0.12em] text-[var(--app-chart-peak-label)]">Peak observed</p>
          <p className="mt-1 font-mono text-[18px] font-semibold tracking-[-0.01em] text-[var(--app-chart-peak-value)]">{summary.peakLabel}</p>
          <p className="mt-0.5 text-[11px] text-[var(--app-chart-peak-note)]">{meta.scopeLabel}</p>
        </div>
      </div>

      <div
        ref={containerRef}
        className="h-[320px] w-full min-w-0 rounded-lg border border-[var(--app-map-border)] bg-[linear-gradient(180deg,var(--app-chart-panel-from)_0%,var(--app-chart-panel-to)_100%)] sm:h-[360px]"
        role="img"
        aria-label={`Line chart showing ${meta.title} for ${meta.scopeLabel}.`}
      />
      <p className="sr-only">
        Chart summary: {meta.scopeLabel}. {summary.count} sampled points, {summary.missingCount} missing.
        Peak observed value: {summary.peakLabel}. Reference context: {meta.referenceLabel}. {meta.referenceNote}
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-border pt-3 text-[11px] text-foreground-muted">
        <span className="inline-flex items-center gap-2">
          <span className="inline-block h-0.5 w-4 rounded-full bg-observation" aria-hidden="true" />
          Observed PM2.5 (demo, synthetic)
        </span>
        <span className="inline-flex items-center gap-2">
          <span className="inline-block h-0.5 w-4 rounded-full bg-interpretation" aria-hidden="true" />
          {meta.referenceLabel} (context only)
        </span>
        <span className="inline-flex items-center gap-2">
          <span className="inline-block size-2.5 rounded-sm bg-aqi-very-poor/15 ring-1 ring-aqi-very-poor/30" aria-hidden="true" />
          &gt; 120 µg/m³ highlight (visual context)
        </span>
        <span className="text-foreground-subtle">{summary.cadence}</span>
        <span className="text-foreground-subtle">{summary.missingCount} missing point{summary.missingCount === 1 ? "" : "s"}</span>
      </div>
      <div className="mt-3 rounded-md border border-border bg-surface-muted/40 px-3 py-2 text-[11px] leading-5 text-foreground-muted">
        <span className="font-medium text-foreground">Reference:</span> {meta.referenceNote}{" "}
        <span className="text-foreground-subtle">Values are synthetic demo measurements.</span>
      </div>
    </>
  );

  if (embedded) return <div className="min-w-0">{content}</div>;
  return <div className="min-w-0 rounded-lg border border-border bg-panel p-5">{content}</div>;
}
