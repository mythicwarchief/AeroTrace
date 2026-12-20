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

function getCss(name: string, fallback: string): string {
  if (typeof window === "undefined") return fallback;
  const value = getComputedStyle(document.documentElement).getPropertyValue(name).trim();
  return value || fallback;
}

export function AtmosphericChart({ data, meta, embedded = false }: AtmosphericChartProps) {
  const containerRef = useRef<HTMLDivElement | null>(null);
  const chartRef = useRef<echarts.EChartsType | null>(null);

  const summary = useMemo(() => {
    const values = data.map((d) => d.pm25).filter((v): v is number => typeof v === "number");
    const peak = values.length > 0 ? Math.max(...values) : null;
    const missingCount = data.filter((d) => d.pm25 === null).length;
    const cadence = deriveCadenceLabel(data);
    return {
      count: data.length,
      peak,
      peakLabel: peak === null ? "Unavailable" : `${peak} ?g/m?`,
      missingCount,
      cadence,
    };
  }, [data]);

  useEffect(() => {
    const el = containerRef.current;
    if (!el) return;

    const chart = echarts.init(el, undefined, { renderer: "canvas" });
    chartRef.current = chart;

    const observation = getCss("--observation", "#0f8a7a");
    const interpretation = getCss("--interpretation", "#d97706");
    const foreground = getCss("--foreground", "#18212b");
    const muted = getCss("--foreground-muted", "#5b6672");
    const subtle = getCss("--foreground-subtle", "#7a8693");
    const border = getCss("--color-chart-grid", "#dbe6ee");
    const panel = "#ffffff";

    const option: echarts.EChartsCoreOption = {
      animation: false,
      grid: { left: 58, right: 28, top: 34, bottom: 46 },
      tooltip: {
        trigger: "axis",
        confine: true,
        backgroundColor: "rgba(255,255,255,0.96)",
        borderColor: "#cfe0ea",
        borderWidth: 1,
        padding: [10, 12],
        textStyle: { color: foreground, fontSize: 12, fontFamily: "IBM Plex Sans, sans-serif" },
        axisPointer: { lineStyle: { color: "#7a9bb0", type: "dashed" }, crossStyle: { color: "#7a9bb0" } },
        formatter: (params: unknown) => {
          const items = Array.isArray(params) ? params : [];
          const first = items[0] as { axisValue?: number; value?: [number, number | null] } | undefined;
          if (!first || typeof first.axisValue !== "number") return "";
          const label = formatUtcLabel(first.axisValue);
          const value = first.value?.[1];
          const display = value === null || value === undefined ? "Missing (no value)" : `${value} ?g/m?`;
          const color = value === null || value === undefined ? "#7b8a98" : (value > 250 ? "#7a2e6b" : value > 120 ? "#d64545" : value > 90 ? "#e67e22" : value > 60 ? "#e0b400" : "#0f8a7a");
          return `<div style="font-family:IBM Plex Mono,monospace;font-size:11px;color:${muted};margin-bottom:6px">${label}</div><div style="font-size:12px;color:${foreground};margin-bottom:4px">PM2.5 observed: <span style="color:${color};font-weight:700">${display}</span></div><div style="font-size:10px;color:${subtle}">Demo fixture value (synthetic)</div>`;
        },
      },
      xAxis: {
        type: "time",
        axisLine: { lineStyle: { color: "#bfd1dd" } },
        axisTick: { show: false },
        axisLabel: {
          color: subtle,
          fontSize: 11,
          fontFamily: "IBM Plex Mono, monospace",
          hideOverlap: true,
          formatter: (value: number) => formatUtcLabel(value),
        },
        splitLine: { show: false },
      },
      yAxis: {
        type: "value",
        name: "?g/m?",
        nameLocation: "middle",
        nameGap: 42,
        nameTextStyle: { color: subtle, fontSize: 11, fontFamily: "IBM Plex Sans, sans-serif" },
        axisLine: { show: false },
        axisTick: { show: false },
        splitLine: { lineStyle: { color: border, type: "dashed" } },
        axisLabel: { color: subtle, fontSize: 11, fontFamily: "IBM Plex Mono, monospace" },
      },
      series: [
        {
          name: "PM2.5 (demo)",
          type: "line",
          showSymbol: true,
          symbolSize: 6,
          sampling: "lttb",
          connectNulls: false,
          lineStyle: { color: observation, width: 2.5, shadowColor: "rgba(15,138,122,0.18)", shadowBlur: 6 },
          itemStyle: { color: observation, borderColor: panel, borderWidth: 2 },
          emphasis: { focus: "series", scale: true, itemStyle: { borderWidth: 2, shadowBlur: 8, shadowColor: "rgba(15,138,122,0.25)" } },
          areaStyle: {
            color: new echarts.graphic.LinearGradient(0, 0, 0, 1, [
              { offset: 0, color: "rgba(15,138,122,0.28)" },
              { offset: 0.6, color: "rgba(31,122,140,0.10)" },
              { offset: 1, color: "rgba(31,122,140,0.01)" },
            ]),
          },
          markLine: {
            silent: true,
            symbol: ["none", "none"],
            lineStyle: { color: interpretation, type: "solid", width: 1.5, opacity: 0.85 },
            label: {
              show: true,
              formatter: meta.referenceLabel,
              color: "#8a5a00",
              fontSize: 10,
              backgroundColor: "rgba(255,248,232,0.9)",
              padding: [2, 4],
              borderRadius: 3,
              position: "insideEndTop",
            },
            data: [{ yAxis: meta.referenceValue }],
          },
          markArea: {
            silent: true,
            itemStyle: { color: "rgba(214,69,69,0.04)" },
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
      chartRef.current = null;
    };
  }, [data, meta.referenceLabel, meta.referenceValue]);

  const content = (
    <>
      <div className="mb-4 flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <p className="text-[11px] font-semibold uppercase tracking-[0.14em] text-[#1f6f82]">
            Observation time series
          </p>
          <h3 className="mt-1 text-[15px] font-semibold tracking-[-0.01em] text-foreground">
            {meta.title}
          </h3>
          <p className="mt-1 text-[12px] leading-5 text-foreground-muted">{meta.subtitle}</p>
        </div>
        <div className="shrink-0 rounded-lg border border-[#f2d28a] bg-[linear-gradient(180deg,#fffaf0,#fff4dc)] px-3 py-2 sm:text-right">
          <p className="text-[10px] font-medium uppercase tracking-[0.12em] text-[#8a5a00]">Peak observed</p>
          <p className="mt-1 font-mono text-[18px] font-semibold tracking-[-0.01em] text-[#a04a12]">{summary.peakLabel}</p>
          <p className="mt-0.5 text-[11px] text-[#8a6a3a]">{meta.scopeLabel}</p>
        </div>
      </div>

      <div
        ref={containerRef}
        className="h-[320px] w-full min-w-0 rounded-lg border border-[#d7e5ee] bg-[linear-gradient(180deg,#fcfeff_0%,#f6fafc_100%)] sm:h-[360px]"
        role="img"
        aria-label={`Line chart showing ${meta.title} for ${meta.scopeLabel}.`}
      />
      <p className="sr-only">
        Chart summary: {meta.scopeLabel}. {summary.count} sampled points, {summary.missingCount} missing.
        Peak observed value: {summary.peakLabel}. Reference context: {meta.referenceLabel}. {meta.referenceNote}
      </p>
      <div className="mt-3 flex flex-wrap items-center gap-x-5 gap-y-2 border-t border-border pt-3 text-[11px] text-foreground-muted">
        <span className="inline-flex items-center gap-2">
          <span className="inline-block h-0.5 w-4 rounded-full bg-[#0f8a7a]" aria-hidden="true" />
          Observed PM2.5 (demo, synthetic)
        </span>
        <span className="inline-flex items-center gap-2">
          <span className="inline-block h-0.5 w-4 rounded-full bg-[#d97706]" aria-hidden="true" />
          {meta.referenceLabel} (context only)
        </span>
        <span className="inline-flex items-center gap-2">
          <span className="inline-block size-2.5 rounded-sm bg-[#d64545]/15 ring-1 ring-[#d64545]/30" aria-hidden="true" />
          &gt; 120 ?g/m? highlight (visual context)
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
