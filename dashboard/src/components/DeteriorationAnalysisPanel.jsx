import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowDownRight,
  ArrowUpRight,
  CalendarClock,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  Eye,
  Info,
  MapPin,
  Minus,
  RotateCcw,
  ShieldAlert,
  TrendingDown,
  Wrench,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from 'recharts';
import Tooltip from './Tooltip';

const STATUS_BADGE = {
  DETERIORATING: { label: 'DETERIORATING', className: 'badge-critical' },
  IMPROVING: { label: 'IMPROVING', className: 'badge-good' },
  STABLE_ELEVATED: { label: 'STABLE (ELEVATED)', className: 'badge-warning' },
  STABLE: { label: 'STABLE', className: 'badge-good' },
  INSUFFICIENT_HISTORY: { label: 'INSUFFICIENT HISTORY', className: 'badge-muted-tag' },
};

const PRIORITY_BADGE = {
  IMMEDIATE_REVIEW: 'badge-critical',
  HIGH_PRIORITY: 'badge-critical',
  VERIFY_DATA_QUALITY: 'badge-warning',
  SCHEDULED_MONITORING: 'badge-warning',
  ROUTINE_MONITORING: 'badge-good',
};

const EVIDENCE_BADGE = {
  CONFIRMED_DETERIORATION: { label: 'CONFIRMED DETERIORATION', className: 'badge-critical' },
  UNRELIABLE_EVIDENCE: { label: 'UNRELIABLE EVIDENCE', className: 'badge-warning' },
  INSUFFICIENT_HISTORY: { label: 'INSUFFICIENT HISTORY', className: 'badge-muted-tag' },
  STABLE_ELEVATED: { label: 'STABLE (ELEVATED)', className: 'badge-warning' },
  CONFIRMED_IMPROVING: { label: 'CONFIRMED IMPROVING', className: 'badge-good' },
  CONFIRMED_STABLE: { label: 'CONFIRMED STABLE', className: 'badge-good' },
};

const URGENCY_BADGE = {
  IMMEDIATE_INSPECTION: 'badge-critical',
  TARGETED_INSPECTION: 'badge-warning',
  DATA_VERIFICATION: 'badge-warning',
  ROUTINE_MONITORING: 'badge-good',
};

const PRIORITY_META = [
  { key: 'IMMEDIATE_REVIEW', label: 'IMMEDIATE REVIEW', className: 'text-ruby' },
  { key: 'HIGH_PRIORITY', label: 'HIGH PRIORITY', className: 'text-ruby' },
  { key: 'VERIFY_DATA_QUALITY', label: 'VERIFY DATA QUALITY', className: 'text-amber' },
  { key: 'SCHEDULED_MONITORING', label: 'SCHEDULED MONITORING', className: 'text-amber' },
  { key: 'ROUTINE_MONITORING', label: 'ROUTINE MONITORING', className: 'text-emerald' },
];

function formatShortDate(iso) {
  if (!iso) return 'N/A';
  return new Date(iso).toLocaleString([], {
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function formatSigned(val, decimals = 1) {
  if (val === null || val === undefined) return 'N/A';
  const num = Number(val);
  const text = decimals === 0 ? String(Math.round(num)) : num.toFixed(decimals);
  return num > 0 ? `+${text}` : text;
}

export default function DeteriorationAnalysisPanel({
  data,
  loading = false,
  error = null,
  filters,
  onFilterChange,
  onSelectInspection,
  backendOnline = false,
}) {
  const summary = data?.summary || {
    total_analyzed: 0,
    geotagged_count: 0,
    untagged_count: 0,
    location_count: 0,
    comparable_locations_count: 0,
    insufficient_history_count: 0,
    deteriorating_locations_count: 0,
    immediate_or_high_priority_count: 0,
    avg_thi: 0,
    avg_reliability: 0,
    total_defects: 0,
  };

  const timeline = useMemo(() => data?.timeline || [], [data]);
  const locations = useMemo(() => data?.locations || [], [data]);
  const maintenanceRecommendations = useMemo(() => data?.maintenance_recommendations || [], [data]);
  const dataQualityNotes = useMemo(() => data?.data_quality_notes || [], [data]);
  const untaggedOverview = data?.untagged_overview || { count: 0, high_risk_count: 0, latest_runs: [] };
  const priorityDistribution = useMemo(() => summary.priority_distribution || {}, [summary]);
  const evidenceDistribution = useMemo(() => summary.evidence_distribution || {}, [summary]);
  const engineeringDisclaimer =
    data?.engineering_disclaimer ||
    'Prototype decision-support advisories only; does not replace professional railway engineering judgment or official maintenance standards, and does not predict failure dates.';

  const [selectedCellKey, setSelectedCellKey] = useState(null);
  const [chartScope, setChartScope] = useState('ALL'); // 'ALL' | 'SELECTED_LOCATION'
  const [recUrgencyFilter, setRecUrgencyFilter] = useState('ALL');
  const [showAllLocations, setShowAllLocations] = useState(false);
  const [showAllRecs, setShowAllRecs] = useState(false);

  const filteredRecommendations = useMemo(() => {
    if (recUrgencyFilter === 'ALL') return maintenanceRecommendations;
    return maintenanceRecommendations.filter((rec) => rec.urgency_tier === recUrgencyFilter);
  }, [maintenanceRecommendations, recUrgencyFilter]);

  const displayedRecommendations = useMemo(
    () => (showAllRecs ? filteredRecommendations : filteredRecommendations.slice(0, 30)),
    [filteredRecommendations, showAllRecs]
  );

  const displayedLocations = useMemo(
    () => (showAllLocations ? locations : locations.slice(0, 30)),
    [locations, showAllLocations]
  );

  const selectedLocation = useMemo(() => {
    if (locations.length === 0) return null;
    return locations.find((loc) => loc.cell_key === selectedCellKey) || locations[0];
  }, [locations, selectedCellKey]);

  const defectOptions = useMemo(() => {
    const seen = new Set(['railway-gap', 'none']);
    timeline.forEach((pt) => {
      if (pt.defect_type && pt.defect_type !== 'None') seen.add(pt.defect_type);
    });
    return Array.from(seen);
  }, [timeline]);

  const chartSeries = useMemo(() => {
    if (chartScope === 'SELECTED_LOCATION' && selectedLocation) {
      return (selectedLocation.steps || []).map((step, idx) => ({
        label: `#${idx + 1} ${formatShortDate(step.created_at)}`,
        id: step.id,
        thi: Number(step.thi),
        defects: Number(step.defects),
        reliability: Number(step.reliability),
        condition: step.condition,
        risk_level: step.risk_level,
        gpsNote: `${selectedLocation.latitude.toFixed(4)}, ${selectedLocation.longitude.toFixed(4)}`,
      }));
    }

    // Cap full-corridor chart to latest 120 points to keep SVG rendering responsive on large histories.
    const chartWindow = timeline.length > 120 ? timeline.slice(-120) : timeline;
    const baseOffset = timeline.length - chartWindow.length;
    return chartWindow.map((pt, idx) => ({
      label: `#${baseOffset + idx + 1} ${formatShortDate(pt.created_at)}`,
      id: pt.id,
      thi: Number(pt.thi),
      defects: Number(pt.defects),
      reliability: Number(pt.reliability),
      condition: pt.condition,
      risk_level: pt.risk_level,
      gpsNote: pt.has_gps
        ? `${Number(pt.latitude).toFixed(4)}, ${Number(pt.longitude).toFixed(4)}`
        : 'NO GPS (untracked location)',
    }));
  }, [chartScope, selectedLocation, timeline]);

  const hasActiveFilters = Boolean(
    (filters?.risk_level && filters.risk_level !== 'ALL') ||
      (filters?.source_type && filters.source_type !== 'ALL') ||
      (filters?.defect_type && filters.defect_type !== 'ALL') ||
      filters?.date_from ||
      filters?.date_to
  );

  const updateFilter = (patch) => {
    if (onFilterChange) onFilterChange({ ...filters, ...patch });
  };

  return (
    <div className="det-workspace-shell">
      {/* 1. Header, Filters & Summary KPI Strip */}
      <div className="panel gis-toolbar-panel">
        <div className="gis-toolbar-top flex-between">
          <div className="flex-center-gap">
            <TrendingDown size={17} className="text-cyan" />
            <h2 className="history-title">HISTORICAL TRACK DETERIORATION & DECISION SUPPORT</h2>
            <span className="count-badge font-mono">
              {summary.total_analyzed} RUNS ANALYZED
            </span>
            <Tooltip text="Evaluates longitudinal health trends (THI, defects, reliability, risk) per fixed GPS corridor cell without fabricating missing GPS or unverified failure dates." />
          </div>

          <div className="det-scope-toggle">
            <button
              type="button"
              className={`filter-pill-btn ${chartScope === 'ALL' ? 'active' : ''}`}
              onClick={() => setChartScope('ALL')}
            >
              ALL OBSERVATIONS ({timeline.length})
            </button>
            <button
              type="button"
              className={`filter-pill-btn ${chartScope === 'SELECTED_LOCATION' ? 'active' : ''}`}
              disabled={!selectedLocation}
              onClick={() => setChartScope('SELECTED_LOCATION')}
            >
              SELECTED LOCATION ({selectedLocation ? selectedLocation.inspection_count : 0})
            </button>
          </div>
        </div>

        <div className="history-advanced-filters">
          <label className="history-filter-control">
            <span>RISK</span>
            <select
              value={filters?.risk_level || 'ALL'}
              onChange={(e) => updateFilter({ risk_level: e.target.value })}
            >
              <option value="ALL">ALL</option>
              <option value="LOW">LOW</option>
              <option value="MEDIUM">MEDIUM</option>
              <option value="HIGH">HIGH</option>
              <option value="CRITICAL">CRITICAL</option>
            </select>
          </label>

          <label className="history-filter-control">
            <span>SOURCE</span>
            <select
              value={filters?.source_type || 'ALL'}
              onChange={(e) => updateFilter({ source_type: e.target.value })}
            >
              <option value="ALL">ALL</option>
              <option value="dataset">DATASET</option>
              <option value="upload">UPLOAD</option>
            </select>
          </label>

          <label className="history-filter-control">
            <span>DEFECT</span>
            <select
              value={filters?.defect_type || 'ALL'}
              onChange={(e) => updateFilter({ defect_type: e.target.value })}
            >
              <option value="ALL">ALL</option>
              {defectOptions.map((d) => (
                <option key={d} value={d}>
                  {d}
                </option>
              ))}
            </select>
          </label>

          <label className="history-filter-control">
            <span>FROM</span>
            <input
              type="date"
              value={filters?.date_from || ''}
              onChange={(e) => updateFilter({ date_from: e.target.value })}
            />
          </label>

          <label className="history-filter-control">
            <span>TO</span>
            <input
              type="date"
              value={filters?.date_to || ''}
              onChange={(e) => updateFilter({ date_to: e.target.value })}
            />
          </label>

          {hasActiveFilters && (
            <button
              type="button"
              className="filter-pill-btn history-reset-btn"
              onClick={() =>
                onFilterChange &&
                onFilterChange({
                  risk_level: 'ALL',
                  source_type: 'ALL',
                  defect_type: 'ALL',
                  date_from: '',
                  date_to: '',
                })
              }
            >
              <RotateCcw size={11} /> RESET
            </button>
          )}
        </div>

        <div className="det-kpi-grid font-mono">
          <div className="det-kpi-card">
            <small>COMPARABLE LOCATIONS (2+ RUNS)</small>
            <strong>{summary.comparable_locations_count}</strong>
          </div>
          <div className="det-kpi-card">
            <small>DETERIORATING LOCATIONS</small>
            <strong className={summary.deteriorating_locations_count > 0 ? 'text-ruby' : 'text-emerald'}>
              {summary.deteriorating_locations_count}
            </strong>
          </div>
          <div className="det-kpi-card">
            <small>IMMEDIATE / HIGH PRIORITY</small>
            <strong className={summary.immediate_or_high_priority_count > 0 ? 'text-ruby' : 'text-cyan'}>
              {summary.immediate_or_high_priority_count}
            </strong>
          </div>
          <div className="det-kpi-card">
            <small>INSUFFICIENT HISTORY (&lt;2 RUNS)</small>
            <strong className="text-amber">{summary.insufficient_history_count}</strong>
          </div>
          <div className="det-kpi-card">
            <small>UNTAGGED (NO GPS)</small>
            <strong className="text-muted">{summary.untagged_count}</strong>
          </div>
          <div className="det-kpi-card">
            <small>MEAN THI / RELIABILITY</small>
            <strong className="text-cyan">
              {summary.avg_thi} / {summary.avg_reliability}%
            </strong>
          </div>
        </div>

        {(error || dataQualityNotes.length > 0 || !backendOnline) && (
          <div className={error ? 'upload-error-banner' : 'det-notice-banner'}>
            {error ? <AlertTriangle size={14} /> : <Info size={14} className="text-cyan" />}
            <div className="det-notice-lines">
              {error ? (
                <span>{error}</span>
              ) : !backendOnline ? (
                <span>Backend offline — unable to retrieve longitudinal database analytics.</span>
              ) : (
                dataQualityNotes.map((note, idx) => <span key={idx}>{note}</span>)
              )}
            </div>
          </div>
        )}
      </div>

      {/* 1b. P2.4 Priority Distribution & Evidence Integrity */}
      <div className="panel det-intel-strip">
        <div className="det-intel-header flex-between">
          <span className="panel-micro-title flex-center-gap">
            <ClipboardCheck size={15} className="text-cyan" /> MAINTENANCE PRIORITY DISTRIBUTION &amp; EVIDENCE INTEGRITY
          </span>
          <div className="det-evidence-pills font-mono">
            <span className="risk-tag-sm badge-critical">
              CONFIRMED DETERIORATION: {evidenceDistribution.CONFIRMED_DETERIORATION || 0}
            </span>
            <span className="risk-tag-sm badge-warning">
              UNRELIABLE EVIDENCE: {evidenceDistribution.UNRELIABLE_EVIDENCE || 0}
            </span>
            <span className="risk-tag-sm badge-muted-tag">
              INSUFFICIENT HISTORY: {evidenceDistribution.INSUFFICIENT_HISTORY || 0}
            </span>
          </div>
        </div>

        <div className="det-priority-dist-grid font-mono">
          {PRIORITY_META.map((item) => {
            const count = priorityDistribution[item.key] || 0;
            const pct = summary.location_count > 0 ? Math.round((count / summary.location_count) * 100) : 0;
            return (
              <div key={item.key} className="det-priority-dist-card">
                <div className="flex-between">
                  <small>{item.label}</small>
                  <strong className={count > 0 ? item.className : 'text-muted'}>{count}</strong>
                </div>
                <div className="det-dist-bar-track">
                  <div
                    className={`det-dist-bar-fill ${PRIORITY_BADGE[item.key] || ''}`}
                    style={{ width: `${pct}%` }}
                  />
                </div>
                <span className="det-dist-pct">{pct}% of corridor cells</span>
              </div>
            );
          })}
        </div>

        <div className="det-engineering-banner">
          <AlertTriangle size={13} className="text-amber" />
          <span>{engineeringDisclaimer}</span>
        </div>
      </div>

      {/* 2. Real Data Trend Charts (THI + Reliability, Defect Progression) */}
      <div className="two-charts-grid">
        <div className="panel chart-card">
          <div className="flex-between" style={{ marginBottom: '6px' }}>
            <span className="chart-card-title">
              TRACK HEALTH INDEX (THI) & RELIABILITY TREND{' '}
              {chartScope === 'SELECTED_LOCATION' && selectedLocation
                ? `@ ${selectedLocation.latitude.toFixed(4)}, ${selectedLocation.longitude.toFixed(4)}`
                : '(CHRONOLOGICAL LOG)'}
            </span>
            {chartScope === 'ALL' && summary.untagged_count > 0 && (
              <span className="font-mono text-amber" style={{ fontSize: '10px' }}>
                MIXED / UNTAGGED LOCATIONS SHOWN CHRONOLOGICALLY
              </span>
            )}
          </div>
          <div className="chart-container">
            {loading && chartSeries.length === 0 ? (
              <div className="det-empty-box font-mono">LOADING TREND DATA...</div>
            ) : chartSeries.length === 0 ? (
              <div className="det-empty-box font-mono">NO HISTORICAL INSPECTIONS AVAILABLE</div>
            ) : (
              <ResponsiveContainer width="100%" height={210}>
                <LineChart data={chartSeries}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2dcd0" />
                  <XAxis dataKey="label" stroke="#757e78" tick={{ fontSize: 10 }} />
                  <YAxis domain={[0, 100]} stroke="#757e78" tick={{ fontSize: 10 }} />
                  <RechartsTooltip
                    contentStyle={{ backgroundColor: '#ffffff', borderColor: '#ddd6c8', color: '#1d2420', fontSize: '11px' }}
                    formatter={(value, name) => [value, name === 'thi' ? 'THI' : 'Reliability (%)']}
                    labelFormatter={(label, payload) => {
                      const row = payload?.[0]?.payload;
                      return row ? `${row.id} (${row.gpsNote})` : label;
                    }}
                  />
                  <Line type="monotone" dataKey="thi" stroke="#1f5e3b" strokeWidth={2.5} dot={{ r: 3 }} />
                  <Line type="monotone" dataKey="reliability" stroke="#2e6089" strokeWidth={2} strokeDasharray="4 3" dot={{ r: 2.5 }} />
                </LineChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="panel chart-card">
          <span className="chart-card-title">CALIBRATED DEFECT COUNT TREND</span>
          <div className="chart-container">
            {loading && chartSeries.length === 0 ? (
              <div className="det-empty-box font-mono">LOADING DEFECT TREND...</div>
            ) : chartSeries.length === 0 ? (
              <div className="det-empty-box font-mono">NO HISTORICAL DEFECT RECORDS AVAILABLE</div>
            ) : (
              <ResponsiveContainer width="100%" height={210}>
                <BarChart data={chartSeries}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2dcd0" />
                  <XAxis dataKey="label" stroke="#757e78" tick={{ fontSize: 10 }} />
                  <YAxis allowDecimals={false} stroke="#757e78" tick={{ fontSize: 10 }} />
                  <RechartsTooltip
                    contentStyle={{ backgroundColor: '#ffffff', borderColor: '#ddd6c8', color: '#1d2420', fontSize: '11px' }}
                    formatter={(value) => [value, 'Defects']}
                    labelFormatter={(label, payload) => {
                      const row = payload?.[0]?.payload;
                      return row ? `${row.id} • ${row.risk_level} (${row.gpsNote})` : label;
                    }}
                  />
                  <Bar dataKey="defects" fill="#c2592b" radius={[4, 4, 0, 0]} />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>

      {/* 2b. P2.4 Actionable Maintenance Recommendations & Prototype Inspection Schedule */}
      <div className="panel det-recommendations-panel">
        <div className="det-intel-header flex-between">
          <div className="flex-center-gap">
            <Wrench size={15} className="text-cyan" />
            <span className="panel-micro-title">
              ACTIONABLE MAINTENANCE RECOMMENDATIONS &amp; FOLLOW-UP SCHEDULE
            </span>
            <span className="count-badge font-mono">
              {filteredRecommendations.length} / {maintenanceRecommendations.length} ACTIONS
            </span>
          </div>

          <div className="det-scope-toggle">
            {[
              { id: 'ALL', label: 'ALL' },
              { id: 'IMMEDIATE_INSPECTION', label: 'IMMEDIATE / PRIORITIZED' },
              { id: 'DATA_VERIFICATION', label: 'VERIFY DATA' },
              { id: 'TARGETED_INSPECTION', label: 'SCHEDULED' },
              { id: 'ROUTINE_MONITORING', label: 'ROUTINE' },
            ].map((tab) => (
              <button
                key={tab.id}
                type="button"
                className={`filter-pill-btn ${recUrgencyFilter === tab.id ? 'active' : ''}`}
                onClick={() => setRecUrgencyFilter(tab.id)}
              >
                {tab.label}
              </button>
            ))}
          </div>
        </div>

        {loading && maintenanceRecommendations.length === 0 ? (
          <div className="det-empty-box font-mono">LOADING MAINTENANCE INTELLIGENCE...</div>
        ) : filteredRecommendations.length === 0 ? (
          <div className="det-empty-box font-mono">
            {maintenanceRecommendations.length === 0
              ? 'NO GEOTAGGED MAINTENANCE RECOMMENDATIONS AVAILABLE YET.'
              : 'NO RECOMMENDATIONS MATCH THE SELECTED URGENCY FILTER.'}
          </div>
        ) : (
          <>
          <div className="det-rec-grid">
            {displayedRecommendations.map((rec) => {
              const urgencyClass = URGENCY_BADGE[rec.urgency_tier] || 'badge-good';
              const evidenceInfo = EVIDENCE_BADGE[rec.evidence_status] || EVIDENCE_BADGE.INSUFFICIENT_HISTORY;
              return (
                <div
                  key={rec.id}
                  className={`det-rec-card ${
                    rec.urgency_tier === 'IMMEDIATE_INSPECTION' ? 'det-rec-urgent' : ''
                  }`}
                >
                  <div className="det-rec-top">
                    <div className="det-loc-badges">
                      <span className={`risk-tag-sm ${urgencyClass}`}>{rec.urgency_label}</span>
                      <span className={`risk-tag-sm ${evidenceInfo.className}`}>{evidenceInfo.label}</span>
                    </div>
                    <span className="font-mono det-rec-coords">
                      <MapPin size={11} className="text-cyan" /> {rec.latitude.toFixed(4)}, {rec.longitude.toFixed(4)}
                    </span>
                  </div>

                  <h3 className="det-rec-title">{rec.title}</h3>
                  <details className="det-details-toggle">
                    <summary>Why recommended</summary>
                    <p className="det-rec-rationale" style={{ marginTop: '0.25rem' }}>{rec.rationale}</p>
                  </details>

                  <div className="det-rec-meta font-mono">
                    <span className="det-schedule-pill">
                      <CalendarClock size={12} className="text-cyan" /> {rec.follow_up_interval}
                    </span>
                    {rec.defect_categories && rec.defect_categories.length > 0 ? (
                      <span className="det-defect-pill">
                        DEFECTS: {rec.defect_categories.join(', ')}
                      </span>
                    ) : (
                      <span className="det-defect-pill muted">NO BOUNDING-BOX DEFECTS</span>
                    )}
                  </div>

                  <div className="det-card-footer">
                    <span className="det-disclaimer">
                      Prototype advisory — does not replace engineering judgment.
                    </span>
                    <div className="det-rec-actions">
                      <button
                        type="button"
                        className="gis-btn-secondary"
                        onClick={() => setSelectedCellKey(rec.cell_key)}
                      >
                        FOCUS CELL
                      </button>
                      <button
                        type="button"
                        className="gis-btn-primary"
                        onClick={() =>
                          onSelectInspection &&
                          onSelectInspection({ id: rec.latest_inspection_id }, true)
                        }
                      >
                        <Eye size={12} /> VIEW RECORD
                      </button>
                    </div>
                  </div>
                </div>
              );
            })}
          </div>
          {filteredRecommendations.length > 30 && (
            <div className="history-load-more-wrap">
              <button
                type="button"
                className="filter-pill-btn"
                onClick={() => setShowAllRecs((v) => !v)}
              >
                {showAllRecs
                  ? 'SHOW TOP 30 RECOMMENDATIONS'
                  : `SHOW ALL ${filteredRecommendations.length} RECOMMENDATIONS`}
              </button>
            </div>
          )}
          </>
        )}
      </div>

      {/* 3. Priority Locations Queue & Same-Location Chronological Comparison */}
      <div className="gis-grid-layout">
        {/* Left: Maintenance Priority Locations & Explainable Decisions */}
        <div className="panel det-priority-panel">
          <div className="panel-micro-title flex-between">
            <span className="flex-center-gap">
              <ShieldAlert size={15} className="text-cyan" /> MAINTENANCE PRIORITY LOCATIONS (ADVISORY)
            </span>
            <span className="count-badge font-mono">{locations.length} CORRIDOR CELLS</span>
          </div>

          {loading && locations.length === 0 ? (
            <div className="det-empty-box font-mono">LOADING CORRIDOR CELLS...</div>
          ) : locations.length === 0 ? (
            <div className="det-empty-box font-mono">
              NO GEOTAGGED LOCATIONS RECORDED YET. ADD OPTIONAL GPS COORDINATES ON INSPECTIONS TO ENABLE LOCATION DETERIORATION TRACKING.
            </div>
          ) : (
            <div className="det-location-list">
              {displayedLocations.map((loc) => {
                const isSelected = selectedLocation?.cell_key === loc.cell_key;
                const statusInfo = STATUS_BADGE[loc.deterioration_status] || STATUS_BADGE.INSUFFICIENT_HISTORY;
                const prioClass = PRIORITY_BADGE[loc.priority_category] || 'badge-good';
                const evidenceInfo = EVIDENCE_BADGE[loc.evidence_status] || null;
                const schedule = loc.follow_up_schedule;

                return (
                  <div
                    key={loc.cell_key}
                    className={`det-location-card ${isSelected ? 'card-selected' : ''}`}
                    onClick={() => setSelectedCellKey(loc.cell_key)}
                  >
                    <div className="det-loc-head">
                      <div className="flex-center-gap">
                        <MapPin size={13} className="text-cyan" />
                        <strong className="font-mono">
                          {loc.latitude.toFixed(4)}, {loc.longitude.toFixed(4)}
                        </strong>
                        <span className="count-badge font-mono">{loc.inspection_count} RUNS</span>
                      </div>
                      <div className="det-loc-badges">
                        <span className={`risk-tag-sm ${statusInfo.className}`}>{statusInfo.label}</span>
                        {evidenceInfo && loc.evidence_status !== loc.deterioration_status && (
                          <span className={`risk-tag-sm ${evidenceInfo.className}`}>{evidenceInfo.label}</span>
                        )}
                        <span className={`risk-tag-sm ${prioClass}`}>
                          {loc.priority_category.replace(/_/g, ' ')}
                        </span>
                      </div>
                    </div>

                    <div className="det-loc-metrics font-mono">
                      <div>
                        <small>THI (BASE → LATEST)</small>
                        <span>
                          {loc.baseline_thi.toFixed(1)} → {loc.latest_thi.toFixed(1)}{' '}
                          {loc.thi_change !== null && (
                            <em className={loc.thi_change < 0 ? 'text-ruby' : loc.thi_change > 0 ? 'text-emerald' : 'text-muted'}>
                              ({formatSigned(loc.thi_change)})
                            </em>
                          )}
                        </span>
                      </div>
                      <div>
                        <small>DEFECTS (BASE → LATEST)</small>
                        <span>
                          {loc.baseline_defects} → {loc.latest_defects}{' '}
                          {loc.defect_change !== null && (
                            <em className={loc.defect_change > 0 ? 'text-ruby' : loc.defect_change < 0 ? 'text-emerald' : 'text-muted'}>
                              ({formatSigned(loc.defect_change, 0)})
                            </em>
                          )}
                        </span>
                      </div>
                      <div>
                        <small>LATEST RELIABILITY / RISK</small>
                        <span>
                          {loc.latest_reliability.toFixed(1)}% • {loc.latest_risk_level}
                        </span>
                      </div>
                    </div>

                    <div className="det-advisory-box">
                      <div className="flex-between" style={{ gap: '0.5rem', flexWrap: 'wrap' }}>
                        <span className="det-advisory-title font-mono">{loc.advisory_action}</span>
                        {schedule && (
                          <span className="det-schedule-pill font-mono">
                            <CalendarClock size={11} className="text-cyan" /> {schedule.interval_label}
                          </span>
                        )}
                      </div>
                      {loc.defect_categories && loc.defect_categories.length > 0 && (
                        <div className="det-loc-defects font-mono">
                          DEFECT CATEGORIES: {loc.defect_categories.join(', ')}
                        </div>
                      )}
                      <details className="det-details-toggle" onClick={(e) => e.stopPropagation()}>
                        <summary>Inspection evidence ({(loc.reasons || []).length})</summary>
                        <ul className="det-reasons-list" style={{ marginTop: '0.25rem' }}>
                          {(loc.reasons || []).map((reason, rIdx) => (
                            <li key={rIdx}>{reason}</li>
                          ))}
                        </ul>
                      </details>
                      <div className="det-card-footer">
                        <span className="det-disclaimer">{loc.disclaimer}</span>
                        <button
                          type="button"
                          className="gis-btn-primary"
                          onClick={(e) => {
                            e.stopPropagation();
                            if (onSelectInspection) {
                              onSelectInspection({ id: loc.latest_inspection_id }, true);
                            }
                          }}
                        >
                          <Eye size={12} /> OPEN LATEST
                        </button>
                      </div>
                    </div>
                  </div>
                );
              })}
              {locations.length > 30 && (
                <div className="history-load-more-wrap">
                  <button
                    type="button"
                    className="filter-pill-btn"
                    onClick={() => setShowAllLocations((v) => !v)}
                  >
                    {showAllLocations
                      ? 'SHOW TOP 30 CORRIDOR CELLS'
                      : `SHOW ALL ${locations.length} CORRIDOR CELLS`}
                  </button>
                </div>
              )}
            </div>
          )}
        </div>

        {/* Right: Chronological Same-Location Comparison & Untagged Caveat */}
        <div className="panel det-timeline-panel">
          <div className="panel-micro-title flex-between">
            <span className="flex-center-gap">
              <Clock size={15} className="text-cyan" /> SAME-LOCATION CHRONOLOGICAL COMPARISON
            </span>
          </div>

          {selectedLocation ? (
            <div className="det-drawer-stack">
              <div className="gis-detail-card font-mono">
                <div className="gis-card-title-row">
                  <span className="text-cyan">
                    CORRIDOR {selectedLocation.latitude.toFixed(4)}, {selectedLocation.longitude.toFixed(4)}
                  </span>
                  <span>{selectedLocation.inspection_count} OBSERVATION(S)</span>
                </div>
                {selectedLocation.deterioration_status === 'INSUFFICIENT_HISTORY' ? (
                  <p className="gis-helper-note">
                    Single baseline run only. Perform at least one repeat inspection near these coordinates to compare THI and defect changes over time.
                  </p>
                ) : (
                  <p className="gis-helper-note">
                    Net change across {selectedLocation.inspection_count} chronological runs: THI{' '}
                    {formatSigned(selectedLocation.thi_change)} pts, Defects {formatSigned(selectedLocation.defect_change, 0)}
                    {selectedLocation.thi_per_day !== null
                      ? ` (${formatSigned(selectedLocation.thi_per_day)} THI/day over ${selectedLocation.elapsed_hours}h)`
                      : ' (same-hour interval — rate/day omitted)'}.
                  </p>
                )}
              </div>

              <div className="det-steps-stack">
                {(selectedLocation.steps || []).map((step, idx) => (
                  <div key={step.id} className="det-step-row">
                    <div className="det-step-main font-mono">
                      <div className="det-step-top">
                        <strong>
                          #{idx + 1} {idx === 0 ? '(BASELINE)' : idx === selectedLocation.steps.length - 1 ? '(LATEST)' : ''} {step.id}
                        </strong>
                        <span>{formatShortDate(step.created_at)}</span>
                      </div>
                      <div className="det-step-metrics">
                        <span>THI {step.thi.toFixed(1)}</span>
                        <span>DEF {step.defects}</span>
                        {step.defect_type && step.defect_type !== 'None' && (
                          <span className="text-amber">{step.defect_type}</span>
                        )}
                        <span>REL {step.reliability.toFixed(1)}%</span>
                        <span>{step.risk_level}</span>
                        {step.thi_delta_prev !== null && (
                          <span className={step.thi_delta_prev < 0 ? 'text-ruby' : step.thi_delta_prev > 0 ? 'text-emerald' : 'text-muted'}>
                            {step.thi_delta_prev < 0 ? (
                              <ArrowDownRight size={11} />
                            ) : step.thi_delta_prev > 0 ? (
                              <ArrowUpRight size={11} />
                            ) : (
                              <Minus size={11} />
                            )}
                            ΔTHI {formatSigned(step.thi_delta_prev)}
                          </span>
                        )}
                      </div>
                    </div>
                    <button
                      type="button"
                      className="gis-btn-secondary"
                      onClick={() => onSelectInspection && onSelectInspection({ id: step.id }, true)}
                    >
                      OPEN
                    </button>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <p className="gis-helper-note">Select a geotagged corridor cell to compare chronological inspections.</p>
          )}

          {untaggedOverview.count > 0 && (
            <div className="det-untagged-box">
              <div className="gis-subblock-header">
                <span className="flex-center-gap text-amber">
                  <AlertTriangle size={13} /> UNTAGGED INSPECTIONS WITHOUT GPS ({untaggedOverview.count})
                </span>
                {untaggedOverview.high_risk_count > 0 && (
                  <span className="risk-tag-sm badge-critical">
                    {untaggedOverview.high_risk_count} HIGH/CRIT RISK
                  </span>
                )}
              </div>
              <p className="gis-helper-note">
                Excluded from physical deterioration alerts because missing GPS coordinates may represent unrelated track segments.
              </p>
              <div className="det-steps-stack">
                {(untaggedOverview.latest_runs || []).slice(0, 4).map((run) => (
                  <div key={run.id} className="det-step-row">
                    <div className="det-step-main font-mono">
                      <div className="det-step-top">
                        <strong>{run.shortName || run.id}</strong>
                        <span>{formatShortDate(run.created_at)}</span>
                      </div>
                      <div className="det-step-metrics">
                        <span>THI {run.thi.toFixed(1)}</span>
                        <span>DEF {run.defects}</span>
                        <span>{run.risk_level}</span>
                      </div>
                    </div>
                    <button
                      type="button"
                      className="gis-btn-secondary"
                      onClick={() => onSelectInspection && onSelectInspection({ id: run.id }, true)}
                    >
                      OPEN
                    </button>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
