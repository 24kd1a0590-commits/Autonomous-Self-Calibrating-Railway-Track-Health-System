import React, { useEffect, useMemo, useState } from 'react';
import {
  MapContainer,
  TileLayer,
  CircleMarker,
  Popup,
  Tooltip as LeafletTooltip,
  useMap,
} from 'react-leaflet';
import 'leaflet/dist/leaflet.css';
import {
  AlertTriangle,
  Compass,
  Crosshair,
  Eye,
  Flame,
  GitCompareArrows,
  MapPin,
  RotateCcw,
} from 'lucide-react';
import Tooltip from './Tooltip';
import { getTHI, getReliabilityScore, getDefectCount } from '../utils/formatters';

const DEFAULT_CENTER = [20.5937, 78.9629];
const DEFAULT_ZOOM = 4;

const RISK_STYLE_MAP = {
  LOW: { color: '#00f090', fillColor: '#00f090', radius: 8, weight: 2, fillOpacity: 0.78 },
  MEDIUM: { color: '#f59e0b', fillColor: '#f59e0b', radius: 10, weight: 2.5, fillOpacity: 0.8 },
  HIGH: { color: '#ff3b5c', fillColor: '#ff3b5c', radius: 12, weight: 3, fillOpacity: 0.86 },
  CRITICAL: { color: '#ff1f4b', fillColor: '#ff1f4b', radius: 14, weight: 3.5, fillOpacity: 0.9 },
};

function haversineMeters(lat1, lon1, lat2, lon2) {
  const R = 6371000;
  const toRad = (deg) => (deg * Math.PI) / 180;
  const dLat = toRad(lat2 - lat1);
  const dLon = toRad(lon2 - lon1);
  const a =
    Math.sin(dLat / 2) ** 2 +
    Math.cos(toRad(lat1)) * Math.cos(toRad(lat2)) * Math.sin(dLon / 2) ** 2;
  return 2 * R * Math.atan2(Math.sqrt(a), Math.sqrt(1 - a));
}

function formatDistance(meters) {
  if (meters < 1000) return `${Math.round(meters)} m`;
  return `${(meters / 1000).toFixed(2)} km`;
}

function formatDateTime(iso) {
  if (!iso) return 'UNKNOWN';
  return new Date(iso).toLocaleString([], {
    year: 'numeric',
    month: 'short',
    day: '2-digit',
    hour: '2-digit',
    minute: '2-digit',
  });
}

function MapViewportController({ markers, fitSignal, focusTarget }) {
  const map = useMap();

  useEffect(() => {
    if (!focusTarget) return;
    map.flyTo([focusTarget.lat, focusTarget.lon], focusTarget.zoom || 15, { duration: 0.55 });
  }, [focusTarget, map]);

  useEffect(() => {
    if (markers.length === 0) {
      map.setView(DEFAULT_CENTER, DEFAULT_ZOOM);
      return;
    }
    if (markers.length === 1) {
      map.setView([markers[0].latitude, markers[0].longitude], 14);
      return;
    }
    const bounds = markers.map((m) => [m.latitude, m.longitude]);
    map.fitBounds(bounds, { padding: [36, 36], maxZoom: 15 });
  }, [fitSignal, markers, map]);

  return null;
}

export default function RailwayMapSection({
  geoData,
  loading = false,
  error = null,
  filters,
  onFilterChange,
  onSelectInspection,
  activeInspectionId,
  backendOnline = false,
}) {
  const markers = useMemo(() => geoData?.markers || [], [geoData]);
  const areaDistribution = useMemo(() => geoData?.area_distribution || [], [geoData]);
  const hotspots = geoData?.repeated_defect_hotspots || [];
  const highRiskLocations = geoData?.high_risk_locations || [];
  const totalInspections = geoData?.total_inspections ?? 0;
  const geotaggedCount = geoData?.geotagged_count ?? markers.length;

  const [selectedMarkerId, setSelectedMarkerId] = useState(null);
  const [selectedZone, setSelectedZone] = useState('ALL');
  const [compareIds, setCompareIds] = useState([]);
  const [drawerTab, setDrawerTab] = useState('INSPECTOR'); // 'INSPECTOR' | 'HOTSPOTS' | 'HIGH_RISK'
  const [focusTarget, setFocusTarget] = useState(null);
  const [fitSignal, setFitSignal] = useState(0);

  const visibleMarkers = useMemo(() => {
    if (selectedZone === 'ALL') return markers;
    const zone = areaDistribution.find((a) => a.cell_key === selectedZone);
    if (!zone) return markers;
    const zoneIds = new Set(zone.inspection_ids || []);
    return markers.filter((m) => zoneIds.has(m.id));
  }, [markers, selectedZone, areaDistribution]);

  const selectedMarker = useMemo(() => {
    if (visibleMarkers.length === 0) return null;
    return (
      visibleMarkers.find((m) => m.id === selectedMarkerId) ||
      visibleMarkers.find((m) => m.id === activeInspectionId) ||
      visibleMarkers[0]
    );
  }, [visibleMarkers, selectedMarkerId, activeInspectionId]);

  const nearbyMarkers = useMemo(() => {
    if (!selectedMarker) return [];
    return markers
      .filter((m) => m.id !== selectedMarker.id)
      .map((m) => ({
        ...m,
        distanceMeters: haversineMeters(
          selectedMarker.latitude,
          selectedMarker.longitude,
          m.latitude,
          m.longitude
        ),
      }))
      .sort((a, b) => a.distanceMeters - b.distanceMeters)
      .slice(0, 6);
  }, [markers, selectedMarker]);

  const comparedPair = useMemo(() => {
    if (compareIds.length < 2) return null;
    const first = markers.find((m) => m.id === compareIds[0]);
    const second = markers.find((m) => m.id === compareIds[1]);
    if (!first || !second) return null;
    const distanceMeters = haversineMeters(
      first.latitude,
      first.longitude,
      second.latitude,
      second.longitude
    );
    return {
      first,
      second,
      distanceMeters,
      thiDelta: Number((getTHI(second) - getTHI(first)).toFixed(2)),
      defectDelta: getDefectCount(second) - getDefectCount(first),
      relDelta: Number((getReliabilityScore(second) - getReliabilityScore(first)).toFixed(2)),
    };
  }, [compareIds, markers]);

  const defectOptions = useMemo(() => {
    const seen = new Set(['railway-gap', 'none']);
    markers.forEach((m) => {
      if (m.defect_type && m.defect_type !== 'None') seen.add(m.defect_type);
    });
    return Array.from(seen);
  }, [markers]);

  const hasActiveFilters = Boolean(
    selectedZone !== 'ALL' ||
      (filters?.risk_level && filters.risk_level !== 'ALL') ||
      (filters?.defect_type && filters.defect_type !== 'ALL') ||
      filters?.date_from ||
      filters?.date_to
  );

  const handleToggleCompare = (markerId) => {
    setCompareIds((prev) => {
      if (prev.includes(markerId)) return prev.filter((id) => id !== markerId);
      if (prev.length >= 2) return [prev[1], markerId];
      return [...prev, markerId];
    });
    setDrawerTab('INSPECTOR');
  };

  const handleFocusCoords = (lat, lon, markerId = null) => {
    if (markerId) setSelectedMarkerId(markerId);
    setFocusTarget({ lat, lon, zoom: 15, ts: Date.now() });
  };

  const updateFilter = (patch) => {
    if (onFilterChange) onFilterChange({ ...filters, ...patch });
  };

  return (
    <div className="gis-workspace-shell">
      {/* Top GIS Telemetry & Filter Bar */}
      <div className="panel gis-toolbar-panel">
        {error && (
          <div className="upload-error-banner" style={{ marginBottom: '0.5rem' }}>
            <AlertTriangle size={14} /> <span>{error}</span>
          </div>
        )}
        <div className="gis-toolbar-top flex-between">
          <div className="flex-center-gap">
            <Compass size={17} className="text-cyan" />
            <h2 className="history-title">RAILWAY INSPECTION GIS MAP</h2>
            <span className="count-badge font-mono">
              {geotaggedCount} GEOTAGGED / {totalInspections} TOTAL
            </span>
            <Tooltip text="Interactive GIS intelligence map showing inspection markers by risk, repeated defect hotspots, and location-based historical comparisons." />
          </div>

          <div className="gis-legend-row font-mono">
            <span className="gis-legend-chip">
              <span className="legend-dot" style={{ backgroundColor: '#00f090' }} /> LOW
            </span>
            <span className="gis-legend-chip">
              <span className="legend-dot" style={{ backgroundColor: '#f59e0b' }} /> MEDIUM
            </span>
            <span className="gis-legend-chip">
              <span className="legend-dot" style={{ backgroundColor: '#ff3b5c' }} /> HIGH / CRITICAL
            </span>
            <button
              type="button"
              className="filter-pill-btn"
              onClick={() => setFitSignal((s) => s + 1)}
              disabled={markers.length === 0}
            >
              <Crosshair size={11} /> FIT BOUNDS
            </button>
          </div>
        </div>

        <div className="gis-filters-and-kpis">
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
              <span>AREA</span>
              <select
                value={selectedZone}
                onChange={(e) => {
                  const val = e.target.value;
                  setSelectedZone(val);
                  if (val !== 'ALL') {
                    const zone = areaDistribution.find((a) => a.cell_key === val);
                    if (zone) handleFocusCoords(zone.latitude, zone.longitude, zone.inspection_ids?.[0]);
                  }
                }}
              >
                <option value="ALL">ALL ZONES ({areaDistribution.length})</option>
                {areaDistribution.map((area) => (
                  <option key={area.cell_key} value={area.cell_key}>
                    {area.latitude.toFixed(3)}, {area.longitude.toFixed(3)} ({area.inspection_count})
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
                onClick={() => {
                  setSelectedZone('ALL');
                  if (onFilterChange) {
                    onFilterChange({ risk_level: 'ALL', defect_type: 'ALL', date_from: '', date_to: '' });
                  }
                }}
              >
                <RotateCcw size={11} /> RESET
              </button>
            )}
          </div>

          <div className="gis-kpi-strip font-mono">
            <span className="gis-kpi-badge">AREAS: {areaDistribution.length}</span>
            <span className={`gis-kpi-badge ${hotspots.length > 0 ? 'kpi-warn' : ''}`}>
              HOTSPOTS: {hotspots.length}
            </span>
            <span className={`gis-kpi-badge ${highRiskLocations.length > 0 ? 'kpi-danger' : ''}`}>
              HIGH RISK: {highRiskLocations.length}
            </span>
          </div>
        </div>
      </div>

      {/* Main Responsive 2-Column GIS Grid */}
      <div className="gis-grid-layout">
        {/* Left: Uncluttered Interactive Leaflet Map */}
        <div className="panel gis-map-panel">
          <div className="gis-map-frame">
            <MapContainer
              center={DEFAULT_CENTER}
              zoom={DEFAULT_ZOOM}
              scrollWheelZoom={true}
              className="railway-leaflet-map"
            >
              <TileLayer
                attribution='&copy; <a href="https://www.openstreetmap.org/copyright">OpenStreetMap</a>'
                url="https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png"
                className="gis-dark-tiles"
              />
              <MapViewportController markers={visibleMarkers} fitSignal={fitSignal} focusTarget={focusTarget} />

              {/* Hotspot perimeter rings for repeated defect zones */}
              {hotspots.map((spot) => (
                <CircleMarker
                  key={`hotspot-${spot.cell_key}`}
                  center={[spot.latitude, spot.longitude]}
                  radius={22}
                  pathOptions={{
                    color: spot.high_risk_count > 0 ? '#ff3b5c' : '#f59e0b',
                    weight: 1.5,
                    dashArray: '4 4',
                    fillColor: spot.high_risk_count > 0 ? '#ff3b5c' : '#f59e0b',
                    fillOpacity: 0.12,
                  }}
                >
                  <LeafletTooltip direction="top">
                    Repeated Defect Zone ({spot.total_defects} defects across {spot.inspection_count} runs)
                  </LeafletTooltip>
                </CircleMarker>
              ))}

              {/* Individual geotagged inspection markers */}
              {visibleMarkers.map((marker) => {
                const riskKey = (marker.risk_level || 'LOW').toUpperCase();
                const style = RISK_STYLE_MAP[riskKey] || RISK_STYLE_MAP.LOW;
                const isSelected = selectedMarker?.id === marker.id;

                return (
                  <CircleMarker
                    key={marker.id}
                    center={[marker.latitude, marker.longitude]}
                    radius={isSelected ? style.radius + 3 : style.radius}
                    pathOptions={{
                      ...style,
                      color: isSelected ? '#00f0ff' : style.color,
                      weight: isSelected ? 3.5 : style.weight,
                    }}
                    eventHandlers={{
                      click: () => {
                        setSelectedMarkerId(marker.id);
                        setDrawerTab('INSPECTOR');
                      },
                    }}
                  >
                    <Popup className="gis-dark-popup">
                      <div className="gis-popup-card">
                        <div className="gis-popup-header">
                          <span className="font-mono">{marker.id}</span>
                          <span className={`risk-tag-sm ${riskKey === 'LOW' ? 'badge-good' : riskKey === 'MEDIUM' ? 'badge-warning' : 'badge-critical'}`}>
                            {riskKey}
                          </span>
                        </div>
                        <div className="gis-popup-grid font-mono">
                          <span>DATE:</span>
                          <span>{formatDateTime(marker.created_at)}</span>
                          <span>COORDS:</span>
                          <span>
                            {marker.latitude.toFixed(5)}, {marker.longitude.toFixed(5)}
                          </span>
                          <span>DEFECTS:</span>
                          <span>
                            {getDefectCount(marker)} ({marker.defect_type || 'None'})
                          </span>
                          <span>THI:</span>
                          <span>{getTHI(marker).toFixed(1)}</span>
                          <span>RELIABILITY:</span>
                          <span>{getReliabilityScore(marker).toFixed(1)}%</span>
                        </div>
                        <div className="gis-popup-actions">
                          <button
                            type="button"
                            className="gis-btn-primary"
                            onClick={() => onSelectInspection && onSelectInspection(marker, true)}
                          >
                            <Eye size={12} /> OPEN STORED
                          </button>
                          <button
                            type="button"
                            className="gis-btn-secondary"
                            onClick={() => handleToggleCompare(marker.id)}
                          >
                            <GitCompareArrows size={12} />{' '}
                            {compareIds.includes(marker.id) ? 'COMPARING' : 'COMPARE'}
                          </button>
                        </div>
                      </div>
                    </Popup>
                  </CircleMarker>
                );
              })}
            </MapContainer>

            {markers.length === 0 && (
              <div className="gis-empty-overlay">
                <MapPin size={22} className="text-cyan" />
                <div className="gis-empty-text">
                  <strong>
                    {!backendOnline
                      ? 'BACKEND OFFLINE — CANNOT LOAD GEOTAGGED RUNS'
                      : loading
                        ? 'LOADING GEOSPATIAL MARKERS...'
                        : 'NO GEOTAGGED INSPECTIONS MATCH FILTERS'}
                  </strong>
                  <span>
                    Run an inspection in LIVE INSPECTION with optional browser GPS or manual latitude/longitude to plot real markers here.
                  </span>
                </div>
              </div>
            )}
          </div>
        </div>

        {/* Right: Compact Tabbed GIS Intelligence & Location Comparison Drawer */}
        <div className="panel gis-drawer-panel">
          <div className="gis-drawer-tabs">
            <button
              type="button"
              className={`filter-pill-btn ${drawerTab === 'INSPECTOR' ? 'active' : ''}`}
              onClick={() => setDrawerTab('INSPECTOR')}
            >
              MARKER & COMPARE
            </button>
            <button
              type="button"
              className={`filter-pill-btn ${drawerTab === 'HOTSPOTS' ? 'active' : ''}`}
              onClick={() => setDrawerTab('HOTSPOTS')}
            >
              HOTSPOTS ({hotspots.length})
            </button>
            <button
              type="button"
              className={`filter-pill-btn ${drawerTab === 'HIGH_RISK' ? 'active' : ''}`}
              onClick={() => setDrawerTab('HIGH_RISK')}
            >
              HIGH RISK ({highRiskLocations.length})
            </button>
          </div>

          {drawerTab === 'INSPECTOR' && (
            <div className="gis-drawer-body">
              {selectedMarker ? (
                <>
                  <div className="gis-detail-card">
                    <div className="gis-card-title-row">
                      <span className="font-mono text-cyan">{selectedMarker.id}</span>
                      <span
                        className={`risk-tag-sm ${
                          selectedMarker.risk_level === 'LOW'
                            ? 'badge-good'
                            : selectedMarker.risk_level === 'MEDIUM'
                              ? 'badge-warning'
                              : 'badge-critical'
                        }`}
                      >
                        {selectedMarker.risk_level}
                      </span>
                    </div>
                    <div className="gis-detail-stats font-mono">
                      <div>
                        <small>FILE</small>
                        <span>{selectedMarker.shortName || selectedMarker.filename}</span>
                      </div>
                      <div>
                        <small>DATE</small>
                        <span>{formatDateTime(selectedMarker.created_at)}</span>
                      </div>
                      <div>
                        <small>LAT / LON</small>
                        <span>
                          {selectedMarker.latitude.toFixed(5)}, {selectedMarker.longitude.toFixed(5)}
                        </span>
                      </div>
                      <div>
                        <small>THI</small>
                        <span>{getTHI(selectedMarker).toFixed(1)}</span>
                      </div>
                      <div>
                        <small>DEFECTS</small>
                        <span>{getDefectCount(selectedMarker)}</span>
                      </div>
                      <div>
                        <small>RELIABILITY</small>
                        <span>{getReliabilityScore(selectedMarker).toFixed(1)}%</span>
                      </div>
                    </div>
                    <div className="gis-popup-actions">
                      <button
                        type="button"
                        className="gis-btn-primary"
                        onClick={() => onSelectInspection && onSelectInspection(selectedMarker, true)}
                      >
                        <Eye size={12} /> OPEN STORED RECORD
                      </button>
                      <button
                        type="button"
                        className="gis-btn-secondary"
                        onClick={() => handleToggleCompare(selectedMarker.id)}
                      >
                        <GitCompareArrows size={12} />{' '}
                        {compareIds.includes(selectedMarker.id) ? 'IN COMPARE' : 'ADD TO COMPARE'}
                      </button>
                    </div>
                  </div>

                  {/* Location-Based Comparison */}
                  <div className="gis-subblock">
                    <div className="gis-subblock-header">
                      <span>LOCATION-BASED COMPARISON</span>
                      {compareIds.length > 0 && (
                        <button
                          type="button"
                          className="filter-pill-btn"
                          onClick={() => setCompareIds([])}
                        >
                          CLEAR ({compareIds.length}/2)
                        </button>
                      )}
                    </div>

                    {comparedPair ? (
                      <div className="gis-compare-card font-mono">
                        <div className="gis-compare-head">
                          <span>{comparedPair.first.shortName} vs {comparedPair.second.shortName}</span>
                          <span className="text-cyan">Δ DIST {formatDistance(comparedPair.distanceMeters)}</span>
                        </div>
                        <div className="gis-compare-metrics">
                          <div>
                            <small>THI DELTA</small>
                            <span className={comparedPair.thiDelta >= 0 ? 'text-emerald' : 'text-ruby'}>
                              {comparedPair.thiDelta >= 0 ? `+${comparedPair.thiDelta}` : comparedPair.thiDelta}
                            </span>
                          </div>
                          <div>
                            <small>DEFECTS DELTA</small>
                            <span className={comparedPair.defectDelta <= 0 ? 'text-emerald' : 'text-ruby'}>
                              {comparedPair.defectDelta >= 0 ? `+${comparedPair.defectDelta}` : comparedPair.defectDelta}
                            </span>
                          </div>
                          <div>
                            <small>REL DELTA</small>
                            <span>
                              {comparedPair.relDelta >= 0 ? `+${comparedPair.relDelta}` : comparedPair.relDelta}%
                            </span>
                          </div>
                        </div>
                        <div className="gis-popup-actions">
                          <button
                            type="button"
                            className="gis-btn-secondary"
                            onClick={() => onSelectInspection && onSelectInspection(comparedPair.first, true)}
                          >
                            OPEN A ({getTHI(comparedPair.first).toFixed(1)})
                          </button>
                          <button
                            type="button"
                            className="gis-btn-secondary"
                            onClick={() => onSelectInspection && onSelectInspection(comparedPair.second, true)}
                          >
                            OPEN B ({getTHI(comparedPair.second).toFixed(1)})
                          </button>
                        </div>
                      </div>
                    ) : (
                      <p className="gis-helper-note">
                        Select any 2 nearby or mapped inspections below to compare condition & defect progression from stored history.
                      </p>
                    )}

                    {nearbyMarkers.length > 0 && (
                      <div className="gis-list-stack">
                        {nearbyMarkers.map((near) => (
                          <div key={near.id} className="gis-list-item">
                            <div
                              className="gis-list-main"
                              onClick={() => handleFocusCoords(near.latitude, near.longitude, near.id)}
                            >
                              <strong className="font-mono">{near.shortName || near.id}</strong>
                              <span className="font-mono text-muted">
                                {formatDistance(near.distanceMeters)} • THI {getTHI(near).toFixed(1)} • {getDefectCount(near)} def
                              </span>
                            </div>
                            <button
                              type="button"
                              className={`filter-pill-btn ${compareIds.includes(near.id) ? 'active' : ''}`}
                              onClick={() => handleToggleCompare(near.id)}
                            >
                              {compareIds.includes(near.id) ? 'SELECTED' : 'COMPARE'}
                            </button>
                          </div>
                        ))}
                      </div>
                    )}
                  </div>
                </>
              ) : (
                <p className="gis-helper-note">No geotagged inspections loaded yet.</p>
              )}
            </div>
          )}

          {drawerTab === 'HOTSPOTS' && (
            <div className="gis-drawer-body">
              <div className="gis-subblock">
                <div className="gis-subblock-header">
                  <span className="flex-center-gap">
                    <Flame size={13} className="text-amber" /> REPEATED DEFECT HOTSPOTS
                  </span>
                </div>
                {hotspots.length === 0 ? (
                  <p className="gis-helper-note">No locations with 2+ defects detected under current filters.</p>
                ) : (
                  <div className="gis-list-stack">
                    {hotspots.map((spot) => (
                      <div
                        key={spot.cell_key}
                        className="gis-list-item clickable"
                        onClick={() => handleFocusCoords(spot.latitude, spot.longitude, spot.inspection_ids?.[0])}
                      >
                        <div className="gis-list-main">
                          <strong className="font-mono text-amber">
                            {spot.latitude.toFixed(4)}, {spot.longitude.toFixed(4)}
                          </strong>
                          <span className="font-mono text-muted">
                            {spot.total_defects} defects • {spot.inspection_count} runs • AVG THI {spot.avg_thi}
                          </span>
                        </div>
                        <span className="risk-tag-sm badge-warning">HOTSPOT</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>

              <div className="gis-subblock">
                <div className="gis-subblock-header">
                  <span>AREA DISTRIBUTION ({areaDistribution.length} ZONES)</span>
                </div>
                {areaDistribution.length === 0 ? (
                  <p className="gis-helper-note">No geographic zones recorded yet.</p>
                ) : (
                  <div className="gis-list-stack">
                    {areaDistribution.map((area) => (
                      <div
                        key={area.cell_key}
                        className="gis-list-item clickable"
                        onClick={() => handleFocusCoords(area.latitude, area.longitude, area.inspection_ids?.[0])}
                      >
                        <div className="gis-list-main">
                          <strong className="font-mono">
                            {area.latitude.toFixed(4)}, {area.longitude.toFixed(4)}
                          </strong>
                          <span className="font-mono text-muted">
                            {area.inspection_count} runs • AVG THI {area.avg_thi} • {area.total_defects} defects
                          </span>
                        </div>
                        <span className="count-badge font-mono">{area.inspection_count}</span>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}

          {drawerTab === 'HIGH_RISK' && (
            <div className="gis-drawer-body">
              <div className="gis-subblock">
                <div className="gis-subblock-header">
                  <span className="flex-center-gap">
                    <AlertTriangle size={13} className="text-ruby" /> HIGH & CRITICAL LOCATIONS
                  </span>
                </div>
                {highRiskLocations.length === 0 ? (
                  <p className="gis-helper-note">No HIGH or CRITICAL geotagged inspections match filters.</p>
                ) : (
                  <div className="gis-list-stack">
                    {highRiskLocations.map((loc) => (
                      <div key={loc.id} className="gis-list-item">
                        <div
                          className="gis-list-main clickable"
                          onClick={() => handleFocusCoords(loc.latitude, loc.longitude, loc.id)}
                        >
                          <strong className="font-mono text-ruby">
                            {loc.shortName || loc.id} ({loc.latitude.toFixed(4)}, {loc.longitude.toFixed(4)})
                          </strong>
                          <span className="font-mono text-muted">
                            THI {getTHI(loc).toFixed(1)} • {getDefectCount(loc)} defects • {formatDateTime(loc.created_at)}
                          </span>
                        </div>
                        <button
                          type="button"
                          className="gis-btn-secondary"
                          onClick={() => onSelectInspection && onSelectInspection(loc, true)}
                        >
                          OPEN
                        </button>
                      </div>
                    ))}
                  </div>
                )}
              </div>
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
