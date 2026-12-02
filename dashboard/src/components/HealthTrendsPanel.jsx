import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  Eye,
  Info,
  MapPin,
  RotateCcw,
  TrendingUp,
} from 'lucide-react';
import {
  Bar,
  BarChart,
  CartesianGrid,
  Label,
  Legend,
  Line,
  LineChart,
  ResponsiveContainer,
  Tooltip as RechartsTooltip,
  XAxis,
  YAxis,
} from 'recharts';
import Tooltip from './Tooltip';
import { describeTrendLabel } from '../utils/plainLanguage';

function formatShortDate(iso) {
  if (!iso) return 'Unknown date';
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

export default function HealthTrendsPanel({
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
    location_count: 0,
    deteriorating_locations_count: 0,
    untagged_count: 0,
  };
  const timeline = useMemo(() => data?.timeline || [], [data]);
  const locations = useMemo(() => data?.locations || [], [data]);
  const dataQualityNotes = useMemo(() => data?.data_quality_notes || [], [data]);
  const untaggedOverview = data?.untagged_overview || { count: 0, high_risk_count: 0, latest_runs: [] };

  const [selectedCellKey, setSelectedCellKey] = useState(null);
  const [chartScope, setChartScope] = useState('ALL');
  const [showAllLocations, setShowAllLocations] = useState(false);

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
        gpsNote: `${selectedLocation.latitude.toFixed(4)}, ${selectedLocation.longitude.toFixed(4)}`,
      }));
    }
    const chartWindow = timeline.length > 120 ? timeline.slice(-120) : timeline;
    const baseOffset = timeline.length - chartWindow.length;
    return chartWindow.map((pt, idx) => ({
      label: `#${baseOffset + idx + 1} ${formatShortDate(pt.created_at)}`,
      id: pt.id,
      thi: Number(pt.thi),
      defects: Number(pt.defects),
      reliability: Number(pt.reliability),
      gpsNote: pt.has_gps
        ? `${Number(pt.latitude).toFixed(4)}, ${Number(pt.longitude).toFixed(4)}`
        : 'No GPS coordinates recorded',
    }));
  }, [chartScope, selectedLocation, timeline]);

  const displayedLocations = useMemo(
    () => (showAllLocations ? locations : locations.slice(0, 24)),
    [locations, showAllLocations]
  );

  const selectedTrend = selectedLocation
    ? describeTrendLabel(selectedLocation.deterioration_status)
    : null;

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
    <div className="ux-trends-shell">
      {/* Header & Filters */}
      <div className="panel">
        <div className="ux-section-head" style={{ marginBottom: '0.8rem' }}>
          <div>
            <h2 className="ux-page-title">
              <TrendingUp size={20} className="text-forest" /> Change in Track Condition
              <Tooltip text="Internal module: Longitudinal Deterioration Analysis across same-location GPS inspections." />
            </h2>
            <p className="ux-muted-copy">
              Compare how Track Health Score and spotted issues change over time ({summary.total_analyzed} inspections reviewed).
            </p>
          </div>

          <div className="det-scope-toggle">
            <button
              type="button"
              className={`filter-pill-btn ${chartScope === 'ALL' ? 'active' : ''}`}
              onClick={() => setChartScope('ALL')}
            >
              All Inspections ({timeline.length})
            </button>
            <button
              type="button"
              className={`filter-pill-btn ${chartScope === 'SELECTED_LOCATION' ? 'active' : ''}`}
              disabled={!selectedLocation}
              onClick={() => setChartScope('SELECTED_LOCATION')}
            >
              Selected Location ({selectedLocation ? selectedLocation.inspection_count : 0})
            </button>
          </div>
        </div>

        <div className="history-advanced-filters">
          <label className="history-filter-control">
            <span>Urgency</span>
            <select
              value={filters?.risk_level || 'ALL'}
              onChange={(e) => updateFilter({ risk_level: e.target.value })}
            >
              <option value="ALL">All levels</option>
              <option value="LOW">Low</option>
              <option value="MEDIUM">Medium</option>
              <option value="HIGH">High</option>
              <option value="CRITICAL">Critical</option>
            </select>
          </label>

          <label className="history-filter-control">
            <span>Issue Type</span>
            <select
              value={filters?.defect_type || 'ALL'}
              onChange={(e) => updateFilter({ defect_type: e.target.value })}
            >
              <option value="ALL">All issues</option>
              {defectOptions.map((d) => (
                <option key={d} value={d}>{d}</option>
              ))}
            </select>
          </label>

          <label className="history-filter-control">
            <span>From</span>
            <input
              type="date"
              value={filters?.date_from || ''}
              onChange={(e) => updateFilter({ date_from: e.target.value })}
            />
          </label>

          <label className="history-filter-control">
            <span>To</span>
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
              <RotateCcw size={13} /> Clear Filters
            </button>
          )}
        </div>

        {(error || !backendOnline || dataQualityNotes.length > 0) && (
          <div className={error ? 'upload-error-banner' : 'det-notice-banner'} style={{ marginTop: '0.75rem' }}>
            {error ? <AlertTriangle size={16} /> : <Info size={16} className="text-steel" />}
            <div className="det-notice-lines">
              {error ? (
                <span>{error}</span>
              ) : !backendOnline ? (
                <span>Server is offline — unable to load historical track trends.</span>
              ) : (
                dataQualityNotes.map((note, idx) => <span key={idx}>{note}</span>)
              )}
            </div>
          </div>
        )}
      </div>

      {/* Simplified, Clear Charts */}
      <div className="two-charts-grid">
        <div className="panel chart-card">
          <div className="ux-chart-header">
            <div>
              <h3>Track Health Score Over Time</h3>
              <p className="ux-chart-desc">
                Shows how track condition changed across checks (0 = critical, 100 = excellent).
              </p>
            </div>
            {chartScope === 'SELECTED_LOCATION' && selectedTrend && (
              <span className={`ux-pill ux-pill-${selectedTrend.tone}`}>
                {selectedTrend.label}
              </span>
            )}
          </div>

          <div className="chart-container">
            {loading && chartSeries.length === 0 ? (
              <div className="det-empty-box">Loading trend chart...</div>
            ) : chartSeries.length === 0 ? (
              <div className="det-empty-box">No inspection records match these filters yet.</div>
            ) : (
              <ResponsiveContainer width="100%" height={250}>
                <LineChart data={chartSeries} margin={{ top: 10, right: 16, left: 6, bottom: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2dcd0" />
                  <XAxis dataKey="label" stroke="#525c56" tick={{ fontSize: 12 }} />
                  <YAxis domain={[0, 100]} stroke="#525c56" tick={{ fontSize: 12 }}>
                    <Label
                      value="Score (0–100)"
                      angle={-90}
                      position="insideLeft"
                      style={{ textAnchor: 'middle', fill: '#525c56', fontSize: 12 }}
                    />
                  </YAxis>
                  <RechartsTooltip
                    contentStyle={{
                      backgroundColor: '#ffffff',
                      borderColor: '#ddd6c8',
                      color: '#1d2420',
                      fontSize: '13px',
                    }}
                    formatter={(value, name) => [
                      name === 'thi' ? `${value} / 100` : `${value}%`,
                      name === 'thi' ? 'Track Health Score' : 'Result Reliability',
                    ]}
                    labelFormatter={(label, payload) => {
                      const row = payload?.[0]?.payload;
                      return row ? `${label} • ${row.gpsNote}` : label;
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: '13px', paddingTop: '6px' }} />
                  <Line
                    type="monotone"
                    dataKey="thi"
                    name="Track Health Score"
                    stroke="#1f5e3b"
                    strokeWidth={3}
                    dot={{ r: 4 }}
                  />
                  <Line
                    type="monotone"
                    dataKey="reliability"
                    name="Result Reliability (%)"
                    stroke="#2e6089"
                    strokeWidth={2}
                    strokeDasharray="5 4"
                    dot={{ r: 3 }}
                  />
                </LineChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>

        <div className="panel chart-card">
          <div className="ux-chart-header">
            <div>
              <h3>Track Issues Found Over Time</h3>
              <p className="ux-chart-desc">
                Counts how many rail gaps, cracks, or component issues were spotted in each photo.
              </p>
            </div>
          </div>

          <div className="chart-container">
            {loading && chartSeries.length === 0 ? (
              <div className="det-empty-box">Loading issue counts...</div>
            ) : chartSeries.length === 0 ? (
              <div className="det-empty-box">No defect records match these filters yet.</div>
            ) : (
              <ResponsiveContainer width="100%" height={250}>
                <BarChart data={chartSeries} margin={{ top: 10, right: 16, left: 6, bottom: 10 }}>
                  <CartesianGrid strokeDasharray="3 3" stroke="#e2dcd0" />
                  <XAxis dataKey="label" stroke="#525c56" tick={{ fontSize: 12 }} />
                  <YAxis allowDecimals={false} stroke="#525c56" tick={{ fontSize: 12 }}>
                    <Label
                      value="Issues found"
                      angle={-90}
                      position="insideLeft"
                      style={{ textAnchor: 'middle', fill: '#525c56', fontSize: 12 }}
                    />
                  </YAxis>
                  <RechartsTooltip
                    contentStyle={{
                      backgroundColor: '#ffffff',
                      borderColor: '#ddd6c8',
                      color: '#1d2420',
                      fontSize: '13px',
                    }}
                    formatter={(value) => [`${value} issue(s)`, 'Issues spotted']}
                    labelFormatter={(label, payload) => {
                      const row = payload?.[0]?.payload;
                      return row ? `${label} • ${row.gpsNote}` : label;
                    }}
                  />
                  <Legend wrapperStyle={{ fontSize: '13px', paddingTop: '6px' }} />
                  <Bar
                    dataKey="defects"
                    name="Issues Spotted"
                    fill="#c2592b"
                    radius={[4, 4, 0, 0]}
                  />
                </BarChart>
              </ResponsiveContainer>
            )}
          </div>
        </div>
      </div>

      {/* Location-by-Location Comparison */}
      <div className="gis-grid-layout">
        <div className="panel det-priority-panel">
          <div className="ux-section-head">
            <h3>Mapped Track Locations ({locations.length})</h3>
            <span className="ux-muted-copy">Select a location to compare its past checks</span>
          </div>

          {locations.length === 0 ? (
            <div className="det-empty-box">
              No inspections with GPS coordinates yet. Add optional GPS coordinates when inspecting a photo to track condition changes at that spot.
            </div>
          ) : (
            <div className="det-location-list">
              {displayedLocations.map((loc) => {
                const isSelected = selectedLocation?.cell_key === loc.cell_key;
                const trend = describeTrendLabel(loc.deterioration_status);
                return (
                  <div
                    key={loc.cell_key}
                    className={`det-location-card ${isSelected ? 'card-selected' : ''}`}
                    onClick={() => setSelectedCellKey(loc.cell_key)}
                  >
                    <div className="det-loc-head">
                      <div className="flex-center-gap">
                        <MapPin size={16} className="text-steel" />
                        <strong>
                          {loc.latitude.toFixed(4)}, {loc.longitude.toFixed(4)}
                        </strong>
                        <span className="count-badge">
                          {loc.inspection_count} check{loc.inspection_count === 1 ? '' : 's'}
                        </span>
                      </div>
                      <span className={`ux-pill ux-pill-${trend.tone}`}>{trend.label}</span>
                    </div>

                    <div className="ux-loc-plain-metrics">
                      <div>
                        <small>Track Health Score</small>
                        <strong>
                          {loc.baseline_thi.toFixed(0)} → {loc.latest_thi.toFixed(0)}
                          {loc.thi_change !== null && ` (${formatSigned(loc.thi_change, 0)})`}
                        </strong>
                      </div>
                      <div>
                        <small>Issues Spotted</small>
                        <strong>
                          {loc.baseline_defects} → {loc.latest_defects}
                        </strong>
                      </div>
                      <div>
                        <small>Result Reliability</small>
                        <strong>{loc.latest_reliability.toFixed(0)}%</strong>
                      </div>
                    </div>
                  </div>
                );
              })}

              {locations.length > 24 && (
                <div className="history-load-more-wrap">
                  <button
                    type="button"
                    className="filter-pill-btn"
                    onClick={() => setShowAllLocations((v) => !v)}
                  >
                    {showAllLocations ? 'Show fewer locations' : `Show all ${locations.length} locations`}
                  </button>
                </div>
              )}
            </div>
          )}
        </div>

        <div className="panel det-timeline-panel">
          <div className="ux-section-head">
            <h3>Checks at Selected Location</h3>
          </div>

          {selectedLocation ? (
            <div className="det-drawer-stack">
              <div className="gis-detail-card">
                <strong>
                  Location {selectedLocation.latitude.toFixed(4)}, {selectedLocation.longitude.toFixed(4)}
                </strong>
                <p className="ux-muted-copy" style={{ marginTop: '0.35rem' }}>
                  {selectedLocation.deterioration_status === 'INSUFFICIENT_HISTORY'
                    ? 'Only 1 check recorded here so far. Take another photo at this spot later to see if the track is changing.'
                    : `Across ${selectedLocation.inspection_count} checks, Track Health Score changed by ${formatSigned(
                        selectedLocation.thi_change,
                        1
                      )} points and issues changed by ${formatSigned(selectedLocation.defect_change, 0)}.`}
                </p>
              </div>

              <div className="det-steps-stack">
                {(selectedLocation.steps || []).map((step, idx) => (
                  <div key={step.id} className="det-step-row">
                    <div className="det-step-main">
                      <div className="det-step-top">
                        <strong>
                          Check #{idx + 1} {idx === 0 ? '(First)' : idx === selectedLocation.steps.length - 1 ? '(Latest)' : ''}
                        </strong>
                        <span>{formatShortDate(step.created_at)}</span>
                      </div>
                      <div className="det-step-metrics">
                        <span>Health Score: {step.thi.toFixed(0)}</span>
                        <span>Issues: {step.defects}</span>
                        <span>Reliability: {step.reliability.toFixed(0)}%</span>
                      </div>
                    </div>
                    <button
                      type="button"
                      className="gis-btn-secondary"
                      onClick={() => onSelectInspection && onSelectInspection({ id: step.id }, true)}
                    >
                      <Eye size={14} /> View Photo
                    </button>
                  </div>
                ))}
              </div>
            </div>
          ) : (
            <p className="ux-muted-copy">Select a location on the left to review its past checks.</p>
          )}

          {untaggedOverview.count > 0 && (
            <div className="det-untagged-box">
              <strong>
                {untaggedOverview.count} inspection{untaggedOverview.count === 1 ? '' : 's'} without GPS coordinates
              </strong>
              <p className="ux-muted-copy">
                Excluded from location trends because inspections without GPS could be from different parts of the railway.
              </p>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
