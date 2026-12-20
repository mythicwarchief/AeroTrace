import { useCallback, useState } from "react";
import { AnimatePresence, MotionConfig, motion, useReducedMotion } from "motion/react";

import { AppShell } from "@/components/layout/AppShell";
import { SidebarNav, MobileSectionNav } from "@/components/layout/SidebarNav";
import { PageHeader, MetaItem } from "@/components/layout/PageHeader";
import type { LiveConnectionStatus } from "@/components/layout/ModeToggle";
import { OverviewPage } from "@/components/pages/OverviewPage";
import { InvestigationPage } from "@/components/pages/InvestigationPage";
import { FindingsPage } from "@/components/pages/FindingsPage";
import { EvidenceLibraryPage } from "@/components/pages/EvidenceLibraryPage";
import { getLiveConnectionStatus, useLiveData } from "@/lib/use-live-data";
import { useLiveInvestigation } from "@/lib/use-live-investigation";
import { LiveResultStatus } from "@/components/workspace/LiveResultStatus";
import { getApiOrigin, type ApiMode } from "@/lib/api-client";
import type { AppSection } from "@/types/navigation";
import { SECTIONS } from "@/types/navigation";
import {
  DEMO_INVESTIGATION,
  DEMO_STATIONS,
  DEMO_TIME_SERIES,
  DEMO_TIME_SERIES_META,
} from "@/data/demo-investigation";


function SectionTransition({ sectionKey, children }: { sectionKey: string; children: React.ReactNode }) {
  const reduceMotion = useReducedMotion();
  return (
    <AnimatePresence mode="wait" initial={false}>
      <motion.div
        key={sectionKey}
        initial={reduceMotion ? { opacity: 1 } : { opacity: 0, y: 6 }}
        animate={{ opacity: 1, y: 0 }}
        exit={reduceMotion ? { opacity: 0 } : { opacity: 0, y: -4 }}
        transition={reduceMotion ? { duration: 0.01 } : { duration: 0.22, ease: [0.2, 0.8, 0.2, 1] }}
      >
        {children}
      </motion.div>
    </AnimatePresence>
  );
}

function DemoApp({
  mode,
  onModeChange,
  initialSection,
}: {
  mode: ApiMode;
  onModeChange: (mode: ApiMode) => void;
  initialSection: AppSection;
}) {
  const [section, setSection] = useState<AppSection>(initialSection);
  const [selectedEvidenceId, setSelectedEvidenceId] = useState<string | null>(
    DEMO_INVESTIGATION.evidence[0]?.id ?? null,
  );
  const [selectedHypothesisId, setSelectedHypothesisId] = useState<string | null>(
    DEMO_INVESTIGATION.hypotheses[0]?.id ?? null,
  );

  const handleSectionChange = useCallback((next: AppSection) => {
    setSection(next);
    syncUrl(mode, next);
  }, [mode]);

  const page = SECTIONS.find((s) => s.id === section)!;
  const selectedTs = DEMO_TIME_SERIES[DEMO_TIME_SERIES.length - 1]?.timestamp ?? "—";

  return (
    <AppShell
      nav={
        <SidebarNav
          section={section}
          onSectionChange={handleSectionChange}
          mode={mode}
          onModeChange={onModeChange}
          liveStatus="idle"
          contextRegion={DEMO_INVESTIGATION.region}
          contextPollutant={DEMO_INVESTIGATION.pollutant}
        />
      }
      header={
        <div>
          <MobileSectionNav
            section={section}
            onSectionChange={handleSectionChange}
            mode={mode}
            onModeChange={onModeChange}
            liveStatus="idle"
          />
          <PageHeader
            eyebrow="AeroTrace workspace"
            title={page.label}
            description={page.description}
            status={DEMO_INVESTIGATION.workflowStatus}
            isDemoData
            meta={
              <>
                <MetaItem label="Investigation" value={DEMO_INVESTIGATION.investigationId} mono />
                <MetaItem label="Region" value={DEMO_INVESTIGATION.region} />
                <MetaItem label="Pollutant" value={DEMO_INVESTIGATION.pollutant} />
                <MetaItem label="Window (UTC)" value={DEMO_INVESTIGATION.windowLabel} mono />
              </>
            }
          />
        </div>
      }
      footer={
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p>Demo mode shows a static synthetic fixture for layout and evidence-workflow review. No live API data is displayed.</p>
          <p className="font-mono text-[10px] text-foreground-subtle">Selected timestamp: {selectedTs}</p>
        </div>
      }
    >
      <SectionTransition sectionKey={`demo-${section}`}>
        {section === "overview" ? (
          <OverviewPage mode="demo" investigation={DEMO_INVESTIGATION} coverage={null} stations={null} onNavigate={handleSectionChange} />
        ) : null}

        {section === "investigation" ? (
          <InvestigationPage
            mode="demo"
            investigation={DEMO_INVESTIGATION}
            stationsDemo={DEMO_STATIONS}
            series={DEMO_TIME_SERIES}
            seriesMeta={DEMO_TIME_SERIES_META}
            coverage={null}
            stationsLive={null}
            coverageLoading={false}
            stationsLoading={false}
            coverageError={null}
            stationsError={null}
            onRetry={() => {}}
            apiOrigin={getApiOrigin()}
          />
        ) : null}

        {section === "findings" ? <FindingsPage mode="demo" investigation={DEMO_INVESTIGATION} /> : null}

        {section === "evidence" ? (
          <EvidenceLibraryPage
            mode="demo"
            investigation={DEMO_INVESTIGATION}
            selectedEvidenceId={selectedEvidenceId}
            selectedHypothesisId={selectedHypothesisId}
            onSelectEvidence={setSelectedEvidenceId}
            onSelectHypothesis={setSelectedHypothesisId}
          />
        ) : null}
      </SectionTransition>
    </AppShell>
  );
}

function LiveApp({
  mode,
  onModeChange,
  initialSection,
}: {
  mode: ApiMode;
  onModeChange: (mode: ApiMode) => void;
  initialSection: AppSection;
}) {
  const [section, setSection] = useState<AppSection>(initialSection);
  const { health, version, coverage, stations, refresh } = useLiveData();
  const controller = useLiveInvestigation();
  const [liveEvidenceId, setLiveEvidenceId] = useState<string | null>(null);
  const [liveHypothesisId, setLiveHypothesisId] = useState<string | null>(null);
  const apiOrigin = getApiOrigin();

  const connectionStatus: LiveConnectionStatus = getLiveConnectionStatus([health, version, coverage, stations]);
  const refreshing = coverage.loading || stations.loading || health.loading || version.loading;
  const handleSectionChange = useCallback((next: AppSection) => {
    setSection(next);
    syncUrl(mode, next);
  }, [mode]);
  const page = SECTIONS.find((s) => s.id === section)!;


  return (
    <AppShell
      nav={
        <SidebarNav
          section={section}
          onSectionChange={handleSectionChange}
          mode={mode}
          onModeChange={onModeChange}
          liveStatus={connectionStatus}
          onRefresh={refresh}
          refreshing={refreshing}
          apiOrigin={apiOrigin}
          contextRegion="Delhi-NCR"
          contextPollutant="PM2.5"
        />
      }
      header={
        <div>
          <MobileSectionNav
            section={section}
            onSectionChange={handleSectionChange}
            mode={mode}
            onModeChange={onModeChange}
            liveStatus={connectionStatus}
            onRefresh={refresh}
            refreshing={refreshing}
            apiOrigin={apiOrigin}
          />
          <PageHeader
            eyebrow="AeroTrace workspace"
            title={page.label}
            description={page.description}
            status={controller.job?.status ?? null}
            isDemoData={false}
            meta={
              <>
                <MetaItem label="Scope" value="Delhi-NCR ? PM2.5" />
                <MetaItem label="API" value={apiOrigin} mono />
                <MetaItem
                  label="Service"
                  value={health.data ? `${health.data.service} v${health.data.version}` : health.error ? "Unavailable" : "Checking..."}
                />
                <MetaItem
                  label="Contract"
                  value={version.data ? version.data.contract_version : version.error ? "Unavailable" : "Checking..."}
                  mono
                />
              </>
            }
          />
        </div>
      }
      footer={
        <div className="flex flex-wrap items-center justify-between gap-2">
          <p>Live mode shows only responses from the configured AeroTrace API. Missing values remain unavailable and demo fixtures are never shown as live data.</p>
          <p className="font-mono text-[10px] text-foreground-subtle">Connection: {connectionStatus}</p>
        </div>
      }
    >
      <SectionTransition sectionKey={`live-${section}`}>
        {section === "findings" || section === "evidence" ? <LiveResultStatus controller={controller} /> : null}
        {section === "overview" ? (
          <OverviewPage mode="live" investigation={null} coverage={coverage.data} stations={stations.data} onNavigate={handleSectionChange} />
        ) : null}

        {section === "investigation" ? (
          <InvestigationPage
            mode="live"
            investigation={null}
            stationsDemo={[]}
            series={[]}
            seriesMeta={DEMO_TIME_SERIES_META}
            coverage={coverage.data}
            stationsLive={stations.data}
            coverageLoading={coverage.loading}
            stationsLoading={stations.loading}
            coverageError={coverage.error}
            stationsError={stations.error}
            onRetry={refresh}
            apiOrigin={apiOrigin}
            controller={controller}
          />
        ) : null}

        {section === "findings" ? <FindingsPage mode="live" investigation={controller.investigation} report={controller.report} /> : null}

        {section === "evidence" ? (
          <EvidenceLibraryPage
            mode="live"
            investigation={controller.investigation}
            report={controller.report}
            selectedEvidenceId={liveEvidenceId}
            selectedHypothesisId={liveHypothesisId}
            onSelectEvidence={setLiveEvidenceId}
            onSelectHypothesis={setLiveHypothesisId}
          />
        ) : null}
      </SectionTransition>

      {connectionStatus === "error" ? (
        <div className="sr-only" role="status">Live API connection error.</div>
      ) : null}
    </AppShell>
  );
}

function readInitialMode(): ApiMode {
  if (typeof window === "undefined") return "demo";
  const value = new URLSearchParams(window.location.search).get("mode");
  return value === "live" ? "live" : "demo";
}

function readInitialSection(): AppSection {
  if (typeof window === "undefined") return "overview";
  const value = new URLSearchParams(window.location.search).get("section");
  if (value === "investigation" || value === "findings" || value === "evidence" || value === "overview") return value;
  return "overview";
}

function syncUrl(mode: ApiMode, section: AppSection) {
  if (typeof window === "undefined") return;
  const url = new URL(window.location.href);
  url.searchParams.set("mode", mode);
  url.searchParams.set("section", section);
  window.history.replaceState(null, "", url.toString());
}

function App() {
  const [mode, setMode] = useState<ApiMode>(readInitialMode);

  const handleModeChange = useCallback((next: ApiMode) => {
    // Preserve the current section (URL is the source of truth for section across mode remounts).
    const currentSection = readInitialSection();
    syncUrl(next, currentSection);
    setMode(next);
  }, []);

  const sectionForMount = readInitialSection();

  return (
    <MotionConfig reducedMotion="user">
      {mode === "demo" ? (
        <DemoApp mode={mode} onModeChange={handleModeChange} initialSection={sectionForMount} />
      ) : (
        <LiveApp mode={mode} onModeChange={handleModeChange} initialSection={sectionForMount} />
      )}
    </MotionConfig>
  );
}

export default App;
