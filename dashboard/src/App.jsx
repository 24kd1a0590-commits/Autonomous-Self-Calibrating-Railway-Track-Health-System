import React, { useState, useEffect, useCallback, useRef } from "react";
import Header from "./components/Header";
import HeroSection from "./components/HeroSection";
import LiveUploadPanel from "./components/LiveUploadPanel";
import CompletePipeline from "./components/CompletePipeline";
import MetricCards from "./components/MetricCards";
import SelfCalibrationPanel from "./components/SelfCalibrationPanel";
import ReliabilityPanel from "./components/ReliabilityPanel";
import DecisionSupportPanel from "./components/DecisionSupportPanel";
import BatchOverview from "./components/BatchOverview";
import InspectionHistoryTable from "./components/InspectionHistoryTable";
import Footer from "./components/Footer";

import {
  fetchHealth,
  fetchInspectionById,
  fetchInspections,
  fetchTestImages,
  inspectImageFile,
  inspectTestImage,
} from "./services/api";
import "./App.css";

const HISTORY_PAGE_SIZE = 15;
const INITIAL_HISTORY_FILTERS = {
  condition: "ALL",
  risk_level: "ALL",
  source_type: "ALL",
  defect_type: "ALL",
  date_from: "",
  date_to: "",
};

function hasActiveHistoryFilter(filters) {
  return (
    filters.condition !== "ALL" ||
    filters.risk_level !== "ALL" ||
    filters.source_type !== "ALL" ||
    filters.defect_type !== "ALL" ||
    Boolean(filters.date_from) ||
    Boolean(filters.date_to)
  );
}

function buildSummaryEntry(result) {
  const defectType = result.defect_type || "None";
  return {
    id: result.id,
    created_at: result.created_at || new Date().toISOString(),
    filename: result.filename,
    image: result.filename,
    shortName: result.shortName || (result.filename || "").split(".")[0].slice(0, 20),
    source_type: result.source_type || "dataset",
    quality_before: result.quality_before,
    quality_after: result.quality_after,
    quality_gain: result.quality_gain,
    calibration_status: result.calibration?.reverted
      ? "REVERTED"
      : result.calibration?.applied
        ? "APPLIED"
        : "OPTIMAL",
    calibration_applied: Boolean(result.calibration?.applied),
    calibration_reverted: Boolean(result.calibration?.reverted),
    stability: result.stability,
    stability_pct: result.stability_pct,
    defects: result.defects,
    raw_defects: result.raw_detection?.defect_count || 0,
    defect_type: defectType,
    defect_classes: defectType !== "None" && result.defects > 0 ? [defectType] : [],
    confidence: result.confidence,
    reliability: result.reliability?.score,
    reliability_status: result.reliability_status,
    is_trustworthy: result.is_trustworthy,
    thi: result.thi,
    condition: result.condition,
    risk_level: result.risk_level,
    recommendation: result.recommendation,
    priority: result.priority,
    latitude: result.latitude ?? null,
    longitude: result.longitude ?? null,
    image_urls: result.image_urls,
  };
}

function App() {
  const [activeMode, setActiveMode] = useState("LIVE"); // 'LIVE' | 'HISTORY'
  const [selectedInspection, setSelectedInspection] = useState(null);
  const [testImages, setTestImages] = useState([]);

  const [backendOnline, setBackendOnline] = useState(false);
  const [isInspecting, setIsInspecting] = useState(false);
  const [activeStageIndex, setActiveStageIndex] = useState(8);
  const [uploadError, setUploadError] = useState(null);

  const [historyItems, setHistoryItems] = useState([]);
  const [historyTotal, setHistoryTotal] = useState(0);
  const [historySummary, setHistorySummary] = useState(null);
  const [historyLoading, setHistoryLoading] = useState(false);
  const [historyLoadingMore, setHistoryLoadingMore] = useState(false);
  const [historyFilters, setHistoryFilters] = useState(INITIAL_HISTORY_FILTERS);

  const detailCacheRef = useRef(new Map());
  const filtersRef = useRef(INITIAL_HISTORY_FILTERS);

  const loadHistoryPage = useCallback(async ({ offset = 0, append = false, filters = filtersRef.current } = {}) => {
    if (append) {
      setHistoryLoadingMore(true);
    } else {
      setHistoryLoading(true);
    }

    try {
      const resp = await fetchInspections({
        limit: HISTORY_PAGE_SIZE,
        offset,
        include_summary: !append,
        ...filters,
      });

      const incoming = resp.inspections || [];
      setHistoryTotal(Number(resp.total || 0));
      if (resp.summary) {
        setHistorySummary(resp.summary);
      }

      if (append) {
        setHistoryItems((prev) => {
          const seen = new Set(prev.map((row) => row.id));
          return [...prev, ...incoming.filter((row) => !seen.has(row.id))];
        });
      } else {
        setHistoryItems(incoming);
      }
      return resp;
    } catch (err) {
      console.error("Failed to fetch inspection history:", err);
      return null;
    } finally {
      setHistoryLoading(false);
      setHistoryLoadingMore(false);
    }
  }, []);

  const recordCompletedInspection = useCallback((liveResult) => {
    if (!liveResult?.id) return;
    detailCacheRef.current.set(liveResult.id, liveResult);
    if (liveResult.persisted === false) return;

    setHistorySummary((prev) => {
      const nextCond = { ...(prev?.condition_counts || {}) };
      const nextRisk = { ...(prev?.risk_counts || {}) };
      if (liveResult.condition) {
        nextCond[liveResult.condition] = (nextCond[liveResult.condition] || 0) + 1;
      }
      if (liveResult.risk_level) {
        nextRisk[liveResult.risk_level] = (nextRisk[liveResult.risk_level] || 0) + 1;
      }
      return { condition_counts: nextCond, risk_counts: nextRisk };
    });

    if (hasActiveHistoryFilter(filtersRef.current)) {
      loadHistoryPage({ offset: 0, append: false, filters: filtersRef.current });
      return;
    }

    const summaryEntry = buildSummaryEntry(liveResult);
    setHistoryItems((prev) => [summaryEntry, ...prev.filter((row) => row.id !== liveResult.id)]);
    setHistoryTotal((prev) => prev + 1);
  }, [loadHistoryPage]);

  // Run inspection for uploaded custom image file
  const handleRunLiveInspection = useCallback(async (file) => {
    if (!file) return;

    setUploadError(null);
    setIsInspecting(true);
    setActiveStageIndex(0);

    const stageTimer = setInterval(() => {
      setActiveStageIndex((prev) => (prev < 8 ? prev + 1 : prev));
    }, 450);

    try {
      const liveResult = await inspectImageFile(file);

      clearInterval(stageTimer);
      setActiveStageIndex(8);

      setTimeout(() => {
        setIsInspecting(false);
        setSelectedInspection(liveResult);
        recordCompletedInspection(liveResult);
      }, 200);
    } catch (err) {
      clearInterval(stageTimer);
      setIsInspecting(false);
      setUploadError(err.message || "Failed to execute Python inspection pipeline.");
    }
  }, [recordCompletedInspection]);

  // Run inspection for dataset image by filename
  const runInspectionForDatasetImage = useCallback(async (filename) => {
    if (!filename) return;

    setUploadError(null);
    setIsInspecting(true);
    setActiveStageIndex(0);

    const stageTimer = setInterval(() => {
      setActiveStageIndex((prev) => (prev < 8 ? prev + 1 : prev));
    }, 400);

    try {
      const liveResult = await inspectTestImage(filename);

      clearInterval(stageTimer);
      setActiveStageIndex(8);

      setTimeout(() => {
        setIsInspecting(false);
        setSelectedInspection(liveResult);
        recordCompletedInspection(liveResult);
      }, 200);
    } catch (err) {
      clearInterval(stageTimer);
      setIsInspecting(false);
      setUploadError(err.message || `Failed to process dataset image '${filename}'.`);
    }
  }, [recordCompletedInspection]);

  // Open an existing inspection directly from stored DB results (never re-runs YOLO)
  const handleSelectHistoricalInspection = useCallback(async (item, switchToLive = false) => {
    if (!item) return;

    if (item._isStaticFallback) {
      const imgName = item.filename || item.image || item.id;
      runInspectionForDatasetImage(imgName);
      if (switchToLive) setActiveMode("LIVE");
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }

    setUploadError(null);
    const cached = detailCacheRef.current.get(item.id);
    if (cached) {
      setIsInspecting(false);
      setActiveStageIndex(8);
      setSelectedInspection(cached);
      if (switchToLive) setActiveMode("LIVE");
      window.scrollTo({ top: 0, behavior: "smooth" });
      return;
    }

    try {
      const detail = await fetchInspectionById(item.id);
      detailCacheRef.current.set(item.id, detail);
      setIsInspecting(false);
      setActiveStageIndex(8);
      setSelectedInspection(detail);
      if (switchToLive) setActiveMode("LIVE");
      window.scrollTo({ top: 0, behavior: "smooth" });
    } catch (err) {
      setUploadError(err.message || `Failed to load stored inspection '${item.id}'.`);
    }
  }, [runInspectionForDatasetImage]);

  const handleHistoryFilterChange = useCallback((nextFilters) => {
    filtersRef.current = nextFilters;
    setHistoryFilters(nextFilters);
    if (backendOnline) {
      loadHistoryPage({ offset: 0, append: false, filters: nextFilters });
    }
  }, [backendOnline, loadHistoryPage]);

  const handleLoadMoreHistory = useCallback(() => {
    if (historyLoadingMore || historyItems.length >= historyTotal) return;
    loadHistoryPage({
      offset: historyItems.length,
      append: true,
      filters: filtersRef.current,
    });
  }, [historyLoadingMore, historyItems.length, historyTotal, loadHistoryPage]);

  // Check backend health, fetch test dataset images, and load persisted history once on mount
  useEffect(() => {
    let mounted = true;

    const initBackend = async () => {
      const isOnline = await fetchHealth();
      if (!mounted) return;
      setBackendOnline(isOnline);

      if (isOnline) {
        const [imagesList, historyResp] = await Promise.all([
          fetchTestImages(),
          loadHistoryPage({ offset: 0, append: false, filters: INITIAL_HISTORY_FILTERS }),
        ]);
        if (!mounted) return;
        setTestImages(imagesList);

        const persistedRows = historyResp?.inspections || [];
        if (persistedRows.length > 0) {
          const latestDetail = await fetchInspectionById(persistedRows[0].id).catch(() => null);
          if (!mounted) return;
          if (latestDetail) {
            detailCacheRef.current.set(latestDetail.id, latestDetail);
            setSelectedInspection(latestDetail);
            return;
          }
        }

        // First-ever startup with empty database: run initial dataset baseline once
        if (imagesList.length > 0) {
          runInspectionForDatasetImage(imagesList[0].filename);
        }
      }
    };

    initBackend();
    const interval = setInterval(async () => {
      const isOnline = await fetchHealth();
      if (mounted) setBackendOnline(isOnline);
    }, 5000);

    return () => {
      mounted = false;
      clearInterval(interval);
    };
  }, [loadHistoryPage, runInspectionForDatasetImage]);

  return (
    <div className="app-container">
      <Header 
        activeMode={activeMode} 
        onSwitchMode={setActiveMode} 
        backendOnline={backendOnline} 
      />

      <main className="dashboard-body">
        {activeMode === "LIVE" ? (
          <>
            {/* 1. Main Action: Dropzone & Dataset Selector & Viewport */}
            <LiveUploadPanel
              backendOnline={backendOnline}
              isInspecting={isInspecting}
              onRunInspection={handleRunLiveInspection}
              onSelectTestImage={runInspectionForDatasetImage}
              testImages={testImages}
              uploadError={uploadError}
              activeInspection={selectedInspection}
            />

            {/* 2. Compact 9-Stage Visual Pipeline */}
            <CompletePipeline 
              data={selectedInspection} 
              isInspecting={isInspecting} 
              activeStageIndex={activeStageIndex} 
            />

            {/* 3. Four Main Dominant Metric Cards */}
            <MetricCards data={selectedInspection} />

            {/* 4. Visual 2-Column Grid Row 1: THI Arc Gauge & Reliability Breakdown */}
            <section className="control-grid-2col">
              <HeroSection activeInspection={selectedInspection} />
              <ReliabilityPanel data={selectedInspection} />
            </section>

            {/* 5. Visual 2-Column Grid Row 2: Self-Calibration & Decision Support */}
            <section className="control-grid-2col">
              <SelfCalibrationPanel data={selectedInspection} />
              <DecisionSupportPanel data={selectedInspection} />
            </section>

            {/* 6. Collapsible Inspection History Section at Bottom */}
            <InspectionHistoryTable
              activeId={selectedInspection?.id}
              onSelectInspection={(item) => handleSelectHistoricalInspection(item, false)}
              defaultExpanded={false}
              items={historyItems}
              total={historyTotal}
              loading={historyLoading}
              loadingMore={historyLoadingMore}
              filters={historyFilters}
              onFilterChange={handleHistoryFilterChange}
              onLoadMore={handleLoadMoreHistory}
              backendOnline={backendOnline}
            />
          </>
        ) : (
          /* HISTORY MODE */
          <>
            <BatchOverview
              summary={historySummary}
              totalCount={historyTotal}
              backendOnline={backendOnline}
            />
            <InspectionHistoryTable
              activeId={selectedInspection?.id}
              onSelectInspection={(item) => handleSelectHistoricalInspection(item, true)}
              defaultExpanded={true}
              items={historyItems}
              total={historyTotal}
              loading={historyLoading}
              loadingMore={historyLoadingMore}
              filters={historyFilters}
              onFilterChange={handleHistoryFilterChange}
              onLoadMore={handleLoadMoreHistory}
              backendOnline={backendOnline}
            />
          </>
        )}
      </main>

      <Footer />
    </div>
  );
}

export default App;