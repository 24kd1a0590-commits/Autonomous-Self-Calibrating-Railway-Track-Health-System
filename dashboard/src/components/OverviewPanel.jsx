import React from 'react';
import {
  AlertTriangle,
  ArrowRight,
  Camera,
  CheckCircle2,
  ClipboardList,
  MapPin,
  ShieldCheck,
} from 'lucide-react';
import Tooltip from './Tooltip';
import { resolveMediaUrl } from '../services/api';
import {
  describeReliability,
  describeTrackHealthScore,
} from '../utils/plainLanguage';

export default function OverviewPanel({
  latestInspection,
  historyTotal = 0,
  deteriorationData = null,
  testImages = [],
  backendOnline = false,
  onNavigate,
  onInspectSample,
}) {
  const detSummary = deteriorationData?.summary || null;
  const totalInspections = detSummary?.total_analyzed ?? historyTotal ?? 0;
  const locationsTracked = detSummary?.location_count ?? 0;
  const locationsNeedingAttention = detSummary?.immediate_or_high_priority_count ?? 0;
  const deterioratingCount = detSummary?.deteriorating_locations_count ?? 0;
  const untaggedCount = detSummary?.untagged_count ?? 0;

  const hasAverageScore = detSummary && detSummary.total_analyzed > 0;
  const headlineScore = hasAverageScore
    ? Number(detSummary.avg_thi)
    : latestInspection?.thi !== undefined
      ? Number(latestInspection.thi)
      : null;

  const healthInfo = describeTrackHealthScore(
    headlineScore,
    hasAverageScore ? null : latestInspection?.condition
  );

  const latestRel = latestInspection
    ? describeReliability(
        latestInspection.reliability?.score ?? latestInspection.reliability_score,
        latestInspection.is_trustworthy
      )
    : null;

  const latestImageUrl = resolveMediaUrl(
    latestInspection?.annotated_url ||
      latestInspection?.calibrated_url ||
      latestInspection?.original_url
  );

  // Natural-language summary built strictly from observed backend data.
  let situationSummary =
    'Connect to the inspection server or upload a railway track photo to begin checking track condition.';
  if (backendOnline && totalInspections === 0 && !latestInspection) {
    situationSummary =
      'No track inspections have been saved yet. Upload a track photo or pick a sample image below to run your first check.';
  } else if (totalInspections > 0 || latestInspection) {
    const parts = [
      `${totalInspections} track inspection${totalInspections === 1 ? ' has' : 's have'} been recorded`,
    ];
    if (locationsTracked > 0) {
      parts[0] += ` across ${locationsTracked} mapped track location${locationsTracked === 1 ? '' : 's'}.`;
    } else {
      parts[0] += '.';
    }

    if (locationsNeedingAttention > 0) {
      parts.push(
        `${locationsNeedingAttention} location${locationsNeedingAttention === 1 ? ' needs' : 's need'} priority follow-up${
          deterioratingCount > 0 ? ` (${deterioratingCount} showing worsening condition)` : ''
        }.`
      );
    } else if (locationsTracked > 0) {
      parts.push('No mapped locations currently require urgent maintenance.');
    }

    if (untaggedCount > 0) {
      parts.push(
        `${untaggedCount} inspection${untaggedCount === 1 ? ' has' : 's have'} no GPS coordinates, so location trends cannot be tracked for those photos.`
      );
    }
    situationSummary = parts.join(' ');
  }

  const topAction = deteriorationData?.maintenance_recommendations?.[0] || null;

  return (
    <div className="ux-overview-shell">
      {/* Main Hero Overview Card */}
      <section className="panel ux-overview-hero">
        <div className="ux-overview-left">
          <div className="ux-eyebrow">
            <span>OVERALL TRACK CONDITION</span>
            <Tooltip text="Track Health Score (internally Track Health Index / THI) summarizes rail condition from 0 (critical) to 100 (excellent) based on detected defects and photo clarity." />
          </div>

          <div className="ux-score-headline-row">
            <div className={`ux-score-pill ux-tone-${healthInfo.tone}`}>
              <span className="ux-score-number">
                {headlineScore !== null ? headlineScore.toFixed(0) : '--'}
              </span>
              <span className="ux-score-denom">/ 100</span>
            </div>

            <div className="ux-score-meaning">
              <h2>{healthInfo.label}</h2>
              <p>{healthInfo.meaning}</p>
            </div>
          </div>

          <div className="ux-plain-summary-box">
            <p>{situationSummary}</p>
          </div>

          <div className="ux-overview-facts">
            <div className="ux-fact-item">
              <CheckCircle2 size={18} className="text-emerald" />
              <div>
                <strong>{totalInspections}</strong>
                <span>Inspections completed</span>
              </div>
            </div>

            <div className="ux-fact-item">
              <AlertTriangle
                size={18}
                className={locationsNeedingAttention > 0 ? 'text-ruby' : 'text-emerald'}
              />
              <div>
                <strong>{locationsNeedingAttention}</strong>
                <span>Locations needing attention</span>
              </div>
            </div>

            <div className="ux-fact-item">
              <MapPin size={18} className="text-steel" />
              <div>
                <strong>{locationsTracked}</strong>
                <span>Mapped track locations</span>
              </div>
            </div>
          </div>

          <div className="ux-overview-actions">
            <button
              type="button"
              className="btn-run-primary ux-btn-lg"
              onClick={() => onNavigate('INSPECT')}
            >
              <Camera size={17} /> Inspect a Track Photo
            </button>

            <button
              type="button"
              className="ux-btn-outline"
              onClick={() => onNavigate('ACTIONS')}
            >
              <ClipboardList size={17} /> View Maintenance Actions
              <ArrowRight size={15} />
            </button>
          </div>
        </div>

        {/* Right: Authentic Latest Railway Track Inspection Visual */}
        <div className="ux-overview-right">
          <div className="ux-photo-card">
            <div className="ux-photo-card-head">
              <span>Latest Inspected Track Photo</span>
              {latestInspection && (
                <span className="ux-photo-meta">
                  {latestInspection.defects ?? 0} defect{(latestInspection.defects ?? 0) === 1 ? '' : 's'} spotted
                </span>
              )}
            </div>

            {latestImageUrl ? (
              <div className="ux-photo-frame">
                <img
                  src={latestImageUrl}
                  alt={latestInspection?.filename || 'Latest railway track inspection'}
                />
              </div>
            ) : (
              <div className="ux-photo-empty">
                <Camera size={28} className="text-muted" />
                <p>No track photo inspected yet.</p>
              </div>
            )}

            {latestInspection && (
              <div className="ux-photo-caption">
                <div>
                  <strong>{latestInspection.recommendation || 'Continue routine checks'}</strong>
                  {latestRel && (
                    <span className="ux-caption-sub">
                      <ShieldCheck size={14} /> {latestRel.label}
                    </span>
                  )}
                </div>
                <button
                  type="button"
                  className="ux-link-btn"
                  onClick={() => onNavigate('INSPECT')}
                >
                  Open full view <ArrowRight size={14} />
                </button>
              </div>
            )}
          </div>
        </div>
      </section>

      {/* Bottom 2-column Human-Centered Guidance: Top Maintenance Action + Quick Sample Track Photos */}
      <section className="ux-overview-secondary">
        <div className="panel ux-guidance-card">
          <div className="ux-section-head">
            <h3>What Needs Attention Next</h3>
            <button
              type="button"
              className="ux-link-btn"
              onClick={() => onNavigate('ACTIONS')}
            >
              All actions <ArrowRight size={14} />
            </button>
          </div>

          {topAction ? (
            <div className="ux-next-action-box">
              <div className="ux-next-action-top">
                <span
                  className={`risk-tag-sm ${
                    topAction.urgency_tier === 'IMMEDIATE_INSPECTION'
                      ? 'badge-critical'
                      : topAction.urgency_tier === 'ROUTINE_MONITORING'
                        ? 'badge-good'
                        : 'badge-warning'
                  }`}
                >
                  {topAction.urgency_label}
                </span>
                <span className="ux-coord-label">
                  Location {Number(topAction.latitude).toFixed(4)}, {Number(topAction.longitude).toFixed(4)}
                </span>
              </div>
              <p className="ux-next-action-title">{topAction.title}</p>
              <p className="ux-next-action-timing">
                Suggested review: <strong>{topAction.follow_up_interval}</strong>
              </p>
            </div>
          ) : (
            <p className="ux-muted-copy">
              {locationsTracked === 0
                ? 'Add GPS coordinates when inspecting a track photo to receive location-based maintenance reminders.'
                : 'No urgent maintenance actions are currently flagged.'}
            </p>
          )}
        </div>

        <div className="panel ux-guidance-card">
          <div className="ux-section-head">
            <h3>Sample Railway Track Photos</h3>
            <span className="ux-muted-copy">Click any photo to inspect it</span>
          </div>

          {testImages.length > 0 ? (
            <div className="ux-sample-grid">
              {testImages.slice(0, 4).map((img) => {
                const thumbUrl = resolveMediaUrl(img.url);
                return (
                  <button
                    key={img.filename}
                    type="button"
                    className="ux-sample-tile"
                    disabled={!backendOnline}
                    onClick={() => {
                      if (onInspectSample) {
                        onInspectSample(img.filename);
                        onNavigate('INSPECT');
                      }
                    }}
                  >
                    {thumbUrl && <img src={thumbUrl} alt={img.shortName || img.filename} loading="lazy" />}
                    <span>{img.shortName || img.filename}</span>
                  </button>
                );
              })}
            </div>
          ) : (
            <p className="ux-muted-copy">Sample track photos will appear when the server is online.</p>
          )}
        </div>
      </section>
    </div>
  );
}
