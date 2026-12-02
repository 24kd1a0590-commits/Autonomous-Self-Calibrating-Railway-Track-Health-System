import React, { useMemo, useState } from 'react';
import {
  AlertTriangle,
  CalendarClock,
  CheckCircle2,
  ChevronDown,
  ClipboardList,
  Eye,
  MapPin,
  ShieldCheck,
} from 'lucide-react';
import { describeRecommendationPlainEnglish } from '../utils/plainLanguage';

const FILTER_TABS = [
  { id: 'ALL', label: 'All Actions' },
  { id: 'IMMEDIATE_INSPECTION', label: 'Needs Urgent Check' },
  { id: 'DATA_VERIFICATION', label: 'Retake Unclear Photo' },
  { id: 'TARGETED_INSPECTION', label: 'Planned Check' },
  { id: 'ROUTINE_MONITORING', label: 'Routine Checks' },
];

const URGENCY_PLAIN_BADGE = {
  IMMEDIATE_INSPECTION: { label: 'Needs Urgent Check', className: 'badge-critical' },
  DATA_VERIFICATION: { label: 'Retake Photo to Confirm', className: 'badge-warning' },
  TARGETED_INSPECTION: { label: 'Planned Check', className: 'badge-warning' },
  ROUTINE_MONITORING: { label: 'Routine Check', className: 'badge-good' },
};

export default function MaintenanceActionsPanel({
  data,
  loading = false,
  error = null,
  onSelectInspection,
  backendOnline = false,
}) {
  const recommendations = useMemo(() => data?.maintenance_recommendations || [], [data]);
  const summary = data?.summary || {};
  const urgencyDist = summary.urgency_distribution || {};
  const [activeFilter, setActiveFilter] = useState('ALL');
  const [showAll, setShowAll] = useState(false);

  const filtered = useMemo(() => {
    if (activeFilter === 'ALL') return recommendations;
    return recommendations.filter((r) => r.urgency_tier === activeFilter);
  }, [recommendations, activeFilter]);

  const displayed = useMemo(
    () => (showAll ? filtered : filtered.slice(0, 24)),
    [filtered, showAll]
  );

  return (
    <div className="ux-actions-shell">
      <div className="panel">
        <div className="ux-section-head" style={{ marginBottom: '0.75rem' }}>
          <div>
            <h2 className="ux-page-title">
              <ClipboardList size={20} className="text-forest" /> Maintenance Actions
            </h2>
            <p className="ux-muted-copy">
              Clear next steps for track staff based on observed track photos and past inspections.
            </p>
          </div>

          <div className="ux-action-counts">
            <span className="risk-tag-sm badge-critical">
              Urgent: {urgencyDist.IMMEDIATE_INSPECTION || 0}
            </span>
            <span className="risk-tag-sm badge-warning">
              Planned / Verify: {(urgencyDist.TARGETED_INSPECTION || 0) + (urgencyDist.DATA_VERIFICATION || 0)}
            </span>
            <span className="risk-tag-sm badge-good">
              Routine: {urgencyDist.ROUTINE_MONITORING || 0}
            </span>
          </div>
        </div>

        <div className="det-scope-toggle" style={{ marginBottom: '0.75rem' }}>
          {FILTER_TABS.map((tab) => (
            <button
              key={tab.id}
              type="button"
              className={`filter-pill-btn ${activeFilter === tab.id ? 'active' : ''}`}
              onClick={() => setActiveFilter(tab.id)}
            >
              {tab.label}
            </button>
          ))}
        </div>

        <div className="det-engineering-banner">
          <AlertTriangle size={16} className="text-amber" />
          <span>
            Prototype guidance only: suggested check times help organize patrols and do not replace professional railway engineering judgment or official maintenance standards.
          </span>
        </div>

        {error && (
          <div className="upload-error-banner" style={{ marginTop: '0.75rem' }}>
            <AlertTriangle size={16} />
            <span>{error}</span>
          </div>
        )}
        {!backendOnline && !error && (
          <div className="det-notice-banner" style={{ marginTop: '0.75rem' }}>
            <span>Server is offline — unable to load maintenance recommendations.</span>
          </div>
        )}
      </div>

      {loading && recommendations.length === 0 ? (
        <div className="panel det-empty-box">Loading maintenance actions...</div>
      ) : displayed.length === 0 ? (
        <div className="panel det-empty-box">
          {recommendations.length === 0
            ? 'No location-based maintenance actions yet. Inspect a track photo with GPS coordinates to generate action cards.'
            : 'No maintenance actions match this filter.'}
        </div>
      ) : (
        <div className="ux-actions-grid">
          {displayed.map((rec) => {
            const plain = describeRecommendationPlainEnglish(rec);
            const badge = URGENCY_PLAIN_BADGE[rec.urgency_tier] || URGENCY_PLAIN_BADGE.ROUTINE_MONITORING;

            return (
              <article
                key={rec.id}
                className={`panel ux-action-card ${
                  rec.urgency_tier === 'IMMEDIATE_INSPECTION' ? 'ux-action-card-urgent' : ''
                }`}
              >
                <div className="ux-action-card-top">
                  <span className={`risk-tag-sm ${badge.className}`}>{badge.label}</span>
                  <span className="ux-coord-label">
                    <MapPin size={14} className="text-steel" />
                    {Number(rec.latitude).toFixed(4)}, {Number(rec.longitude).toFixed(4)}
                  </span>
                </div>

                <h3 className="ux-action-card-title">{plain.recommendedAction}</h3>

                <dl className="ux-five-questions">
                  <div className="ux-q-row">
                    <dt>What was observed?</dt>
                    <dd>{plain.observed}</dd>
                  </div>
                  <div className="ux-q-row">
                    <dt>Why does it matter?</dt>
                    <dd>{plain.whyItMatters}</dd>
                  </div>
                  <div className="ux-q-row">
                    <dt>How soon to review?</dt>
                    <dd>
                      <CalendarClock size={14} style={{ verticalAlign: 'middle', marginRight: 5 }} />
                      <strong>{plain.reviewTiming}</strong>{' '}
                      <span className="ux-muted-copy">(prototype suggestion)</span>
                    </dd>
                  </div>
                  <div className="ux-q-row">
                    <dt>How reliable is the evidence?</dt>
                    <dd>
                      <ShieldCheck size={14} style={{ verticalAlign: 'middle', marginRight: 5 }} />
                      {plain.evidenceReliability}
                    </dd>
                  </div>
                </dl>

                <details className="det-details-toggle">
                  <summary>
                    <ChevronDown size={14} style={{ verticalAlign: 'middle' }} /> Technical reasoning &amp; codes
                  </summary>
                  <div className="ux-tech-reasoning-box">
                    <p>
                      <strong>Internal priority:</strong> {rec.priority_category} •{' '}
                      <strong>Evidence status:</strong> {rec.evidence_status}
                    </p>
                    <p>{rec.rationale}</p>
                    <p className="ux-muted-copy">{rec.engineering_disclaimer}</p>
                  </div>
                </details>

                <div className="ux-action-card-footer">
                  <button
                    type="button"
                    className="btn-run-primary"
                    onClick={() =>
                      onSelectInspection && onSelectInspection({ id: rec.latest_inspection_id }, true)
                    }
                  >
                    <Eye size={15} /> View Track Photo
                  </button>
                </div>
              </article>
            );
          })}
        </div>
      )}

      {filtered.length > 24 && (
        <div className="history-load-more-wrap">
          <button
            type="button"
            className="filter-pill-btn"
            onClick={() => setShowAll((v) => !v)}
          >
            {showAll ? 'Show fewer actions' : `Show all ${filtered.length} actions`}
          </button>
        </div>
      )}
    </div>
  );
}
