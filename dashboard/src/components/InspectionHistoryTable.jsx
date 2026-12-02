import React, { useState, useMemo, memo } from 'react';
import { ChevronDown, ChevronUp, History, RotateCcw } from 'lucide-react';
import { allInspections } from '../data/inspectionData';
import Tooltip from './Tooltip';
import { resolveMediaUrl } from '../services/api';
import { getTHI, getReliabilityScore, getDefectCount } from '../utils/formatters';

const DEFAULT_FILTERS = {
  condition: 'ALL',
  risk_level: 'ALL',
  source_type: 'ALL',
  defect_type: 'ALL',
  has_location: 'ALL',
  date_from: '',
  date_to: '',
};

const HistoryRow = memo(function HistoryRow({ item, isSelected, onSelectInspection }) {
  const thi = getTHI(item).toFixed(1);
  const rel = getReliabilityScore(item).toFixed(1);
  const defects = getDefectCount(item);
  const risk = (item.risk_level || 'LOW').toUpperCase();
  const action = (item.recommendation || 'MONITOR').toUpperCase();
  const sourceLabel = (item.source_type || 'dataset').toUpperCase();
  const timestampLabel = item.created_at
    ? new Date(item.created_at).toLocaleString([], { month: 'short', day: '2-digit', hour: '2-digit', minute: '2-digit' })
    : 'BASELINE';

  const condClass = item.condition === 'GOOD' || item.condition === 'EXCELLENT'
    ? 'text-emerald'
    : item.condition === 'POOR'
      ? 'text-amber'
      : item.condition === 'CRITICAL'
        ? 'text-ruby'
        : 'text-cyan';
  const riskClass = risk === 'LOW' ? 'badge-good' : risk === 'MEDIUM' ? 'badge-warning' : 'badge-critical';

  const thumbUrl = resolveMediaUrl(item.annotated_url || item.original_url);

  return (
    <tr
      className={`table-row-item ${isSelected ? 'row-selected' : ''}`}
      onClick={() => onSelectInspection(item)}
    >
      <td className="col-image font-mono">
        <span className="history-thumb-wrap">
          {thumbUrl && (
            <img
              src={thumbUrl}
              alt={item.shortName || item.filename || 'Track'}
              className="history-thumb-img"
              loading="lazy"
            />
          )}
          {isSelected && <span className="active-cyan-dot">●</span>}
          <span>{item.shortName || item.filename || item.image || item.id}</span>
        </span>
      </td>
      <td className="col-meta font-mono">{sourceLabel}</td>
      <td className="col-meta font-mono">{timestampLabel}</td>
      <td className="col-meta font-mono">
        {item.latitude != null && item.longitude != null
          ? `${Number(item.latitude).toFixed(4)}, ${Number(item.longitude).toFixed(4)}`
          : '—'}
      </td>
      <td className={`col-thi font-mono ${condClass}`}>{thi}</td>
      <td className={`col-defects font-mono ${defects > 0 ? 'text-ruby' : 'text-emerald'}`}>
        {defects}
      </td>
      <td className="col-rel font-mono">{rel}</td>
      <td className="col-risk">
        <span className={`risk-tag-sm ${riskClass}`}>{risk}</span>
      </td>
      <td className="col-action text-ellipsis">{action}</td>
    </tr>
  );
});

export default function InspectionHistoryTable({
  activeId,
  onSelectInspection,
  defaultExpanded = false,
  items = [],
  total = 0,
  loading = false,
  loadingMore = false,
  error = null,
  filters = DEFAULT_FILTERS,
  onFilterChange,
  onLoadMore,
  backendOnline = false,
}) {
  const [isExpanded, setIsExpanded] = useState(defaultExpanded);
  const activeFilters = filters || DEFAULT_FILTERS;

  const hasActiveFilters = useMemo(() => (
    activeFilters.condition !== 'ALL'
    || activeFilters.risk_level !== 'ALL'
    || activeFilters.source_type !== 'ALL'
    || activeFilters.defect_type !== 'ALL'
    || (activeFilters.has_location && activeFilters.has_location !== 'ALL')
    || Boolean(activeFilters.date_from)
    || Boolean(activeFilters.date_to)
  ), [activeFilters]);

  const useBackendHistory = backendOnline && (items.length > 0 || total > 0 || hasActiveFilters);

  const displayedRows = useMemo(() => {
    if (useBackendHistory) return items;

    return allInspections
      .filter((item) => {
        const cond = (item.condition || '').toUpperCase();
        if (activeFilters.condition !== 'ALL') {
          if (activeFilters.condition === 'MODERATE') {
            if (cond !== 'MODERATE' && cond !== 'FAIR') return false;
          } else if (cond !== activeFilters.condition) {
            return false;
          }
        }
        if (activeFilters.risk_level !== 'ALL' && (item.risk_level || '').toUpperCase() !== activeFilters.risk_level) {
          return false;
        }
        return true;
      })
      .map((item) => ({ ...item, _isStaticFallback: true }));
  }, [useBackendHistory, items, activeFilters]);

  const defectOptions = useMemo(() => {
    const seen = new Set(['railway-gap', 'none']);
    items.forEach((row) => {
      if (row.defect_type && row.defect_type !== 'None') {
        seen.add(row.defect_type);
      }
    });
    return Array.from(seen);
  }, [items]);

  const badgeCount = useBackendHistory ? total : displayedRows.length;
  const hasMore = useBackendHistory && items.length < total;

  const updateFilter = (patch) => {
    if (onFilterChange) {
      onFilterChange({ ...activeFilters, ...patch });
    }
  };

  return (
    <div className="panel visual-history-panel">
      <div className="history-header-bar flex-between">
        <div className="flex-center-gap">
          <History size={16} className="text-cyan" />
          <h3 className="history-title">INSPECTION HISTORY</h3>
          <span className="count-badge font-mono">
            {useBackendHistory ? `${items.length}/${badgeCount} LOADED` : `${badgeCount} INSPECTIONS`}
          </span>
          <Tooltip text="Persisted SQLite inspection history. Selecting any row loads saved results without re-running YOLO inference." />
        </div>

        <div className="history-header-actions">
          {isExpanded && (
            <div className="history-filter-pills">
              {['ALL', 'EXCELLENT', 'GOOD', 'MODERATE', 'POOR', 'CRITICAL'].map((cond) => (
                <button
                  key={cond}
                  className={`filter-pill-btn ${activeFilters.condition === cond ? 'active' : ''}`}
                  onClick={() => updateFilter({ condition: cond })}
                >
                  {cond}
                </button>
              ))}
            </div>
          )}

          <button 
            className="btn-toggle-history"
            onClick={() => setIsExpanded(!isExpanded)}
          >
            {isExpanded ? (
              <>
                <ChevronUp size={14} /> HIDE HISTORY
              </>
            ) : (
              <>
                <ChevronDown size={14} /> VIEW HISTORY
              </>
            )}
          </button>
        </div>
      </div>

      {isExpanded && (
        <>
          {useBackendHistory && (
            <div className="history-advanced-filters">
              <label className="history-filter-control">
                <span>RISK</span>
                <select
                  value={activeFilters.risk_level}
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
                  value={activeFilters.source_type}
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
                  value={activeFilters.defect_type}
                  onChange={(e) => updateFilter({ defect_type: e.target.value })}
                >
                  <option value="ALL">ALL</option>
                  {defectOptions.map((d) => (
                    <option key={d} value={d}>{d}</option>
                  ))}
                </select>
              </label>

              <label className="history-filter-control">
                <span>GPS</span>
                <select
                  value={activeFilters.has_location || 'ALL'}
                  onChange={(e) => updateFilter({ has_location: e.target.value })}
                >
                  <option value="ALL">ALL</option>
                  <option value="GEOTAGGED">GEOTAGGED</option>
                  <option value="UNTAGGED">NO GPS</option>
                </select>
              </label>

              <label className="history-filter-control">
                <span>FROM</span>
                <input
                  type="date"
                  value={activeFilters.date_from}
                  onChange={(e) => updateFilter({ date_from: e.target.value })}
                />
              </label>

              <label className="history-filter-control">
                <span>TO</span>
                <input
                  type="date"
                  value={activeFilters.date_to}
                  onChange={(e) => updateFilter({ date_to: e.target.value })}
                />
              </label>

              {hasActiveFilters && (
                <button
                  type="button"
                  className="filter-pill-btn history-reset-btn"
                  onClick={() => onFilterChange && onFilterChange({ ...DEFAULT_FILTERS })}
                >
                  <RotateCcw size={11} /> RESET
                </button>
              )}
            </div>
          )}

          {error && (
            <div className="upload-error-banner" style={{ marginBottom: '0.6rem' }}>
              <span>{error}</span>
            </div>
          )}

          <div className="table-scroll-wrap">
            <table className="compact-control-table">
              <thead>
                <tr>
                  <th>Track Image</th>
                  <th>Source</th>
                  <th>Date &amp; Time</th>
                  <th>Location</th>
                  <th>Health Score</th>
                  <th>Issues</th>
                  <th>Reliability</th>
                  <th>Urgency</th>
                  <th>Recommended Action</th>
                </tr>
              </thead>
              <tbody>
                {loading && displayedRows.length === 0 ? (
                  <tr>
                    <td colSpan={9} className="history-empty-cell font-mono">
                      LOADING INSPECTION HISTORY...
                    </td>
                  </tr>
                ) : displayedRows.length === 0 ? (
                  <tr>
                    <td colSpan={9} className="history-empty-cell font-mono">
                      NO INSPECTIONS MATCH SELECTED FILTERS.
                    </td>
                  </tr>
                ) : (
                  displayedRows.map((item) => (
                    <HistoryRow
                      key={item.id}
                      item={item}
                      isSelected={item.id === activeId}
                      onSelectInspection={onSelectInspection}
                    />
                  ))
                )}
              </tbody>
            </table>
          </div>

          {hasMore && (
            <div className="history-pagination-bar">
              <span className="font-mono history-page-meta">
                SHOWING {items.length} OF {total} INSPECTIONS
              </span>
              <button
                type="button"
                className="btn-load-more"
                disabled={loadingMore}
                onClick={onLoadMore}
              >
                {loadingMore ? 'LOADING...' : 'LOAD MORE'}
              </button>
            </div>
          )}
        </>
      )}
    </div>
  );
}

