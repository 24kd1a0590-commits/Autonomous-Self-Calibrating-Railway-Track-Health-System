import React from 'react';
import {
  AlertTriangle,
  CheckCircle2,
  ChevronDown,
  ShieldCheck,
  Sliders,
  Wrench,
} from 'lucide-react';
import Tooltip from './Tooltip';
import CompletePipeline from './CompletePipeline';
import InspectionJourney from './InspectionJourney';
import {
  describeDefectPlainEnglish,
  describeReliability,
  describeTrackHealthScore,
} from '../utils/plainLanguage';
import {
  getDefectCount,
  getQualityAfter,
  getQualityBefore,
  getReliabilityScore,
  getTHI,
} from '../utils/formatters';

export default function InspectResultSummary({ data, isInspecting, activeStageIndex = 8 }) {
  if (!data && !isInspecting) return null;

  const thi = data ? getTHI(data) : null;
  const relScore = data ? getReliabilityScore(data) : null;
  const healthInfo = describeTrackHealthScore(thi, data?.condition);
  const relInfo = describeReliability(relScore, data?.is_trustworthy);

  const defects = data?.detection?.defects || data?.detections || [];
  const defectCount = data ? getDefectCount(data) : 0;
  const qBefore = data ? getQualityBefore(data) : 0;
  const qAfter = data ? getQualityAfter(data) : 0;
  const stabilityPct = data?.stability_pct ?? Math.round((Number(data?.stability ?? 1) || 0) * 100);
  const calibApplied = Boolean(data?.calibration?.applied);
  const calibReverted = Boolean(data?.calibration?.reverted);

  let adjustmentText = 'No photo adjustment was needed — the original photo was already clear.';
  if (calibReverted) {
    adjustmentText =
      'Automatic Detection Adjustment was tested and reverted to keep the original photo accurate.';
  } else if (calibApplied) {
    adjustmentText = `Automatic Detection Adjustment improved photo clarity from ${qBefore.toFixed(0)} to ${qAfter.toFixed(0)}.`;
  }

  return (
    <div className="ux-inspect-summary-shell">
      {data && (
        <>
          {/* 1. Plain-English Result Trio: Health Score, Reliability, Next Action */}
          <div className="ux-result-trio">
            <div className="panel ux-result-card">
              <div className="ux-card-label">
                <span>Track Health Score</span>
                <Tooltip text="Internal metric: Track Health Index (THI), scored 0–100 from defect severity and photo reliability." />
              </div>
              <div className="ux-result-score-row">
                <strong className={`ux-big-score ux-text-${healthInfo.tone}`}>
                  {thi !== null ? thi.toFixed(0) : '--'}
                </strong>
                <span className="ux-score-out-of">/ 100</span>
                <span className={`ux-pill ux-pill-${healthInfo.tone}`}>{healthInfo.label}</span>
              </div>
              <p className="ux-card-meaning">{healthInfo.meaning}</p>
            </div>

            <div className="panel ux-result-card">
              <div className="ux-card-label">
                <span>Result Reliability</span>
                <Tooltip text="Internal metric: Inspection Reliability Score, based on image clarity and detection stability." />
              </div>
              <div className="ux-result-score-row">
                <strong className="ux-big-score">{relScore !== null ? `${relScore.toFixed(0)}%` : '--'}</strong>
                <span className={`ux-pill ux-pill-${relInfo.tone}`}>
                  <ShieldCheck size={14} /> {relInfo.label}
                </span>
              </div>
              <p className="ux-card-meaning">{relInfo.meaning}</p>
            </div>

            <div className="panel ux-result-card ux-action-highlight">
              <div className="ux-card-label">
                <span>Recommended Next Action</span>
                <Tooltip text="Prototype decision-support suggestion based on Track Health Score, defects, and photo reliability. Does not replace engineering judgment." />
              </div>
              <div className="ux-action-headline">
                <Wrench size={18} className="text-forest" />
                <strong>{data.recommendation || 'Continue routine checks'}</strong>
              </div>
              <p className="ux-card-meaning">
                {data.reason ||
                  'Use this suggestion alongside standard railway inspection judgment.'}
              </p>
            </div>
          </div>

          {/* 2. Detected Defects in Plain English */}
          <div className="panel ux-defects-panel">
            <div className="ux-section-head">
              <h3>
                {defectCount > 0
                  ? `${defectCount} Track Issue${defectCount === 1 ? '' : 's'} Spotted in Photo`
                  : 'No Track Defects Spotted in Photo'}
              </h3>
              <span className="ux-muted-copy">
                <Sliders size={14} style={{ verticalAlign: 'middle', marginRight: 4 }} />
                {adjustmentText}
              </span>
            </div>

            {defectCount > 0 && defects.length > 0 ? (
              <div className="ux-defect-list">
                {defects.map((det, idx) => {
                  const name = det.class || det.class_name || data.defect_type || 'Track issue';
                  const confPct = Math.round(Number(det.confidence ?? data.confidence ?? 0) * 100);
                  return (
                    <div key={idx} className="ux-defect-item">
                      <div className="ux-defect-item-head">
                        <span className="ux-defect-name">
                          <AlertTriangle size={16} className="text-terracotta" />
                          <strong>{name}</strong>
                        </span>
                        <span
                          className="ux-confidence-tag"
                          title="Detection Confidence (YOLO11 model confidence)"
                        >
                          Detection Confidence: <strong>{confPct}%</strong>
                        </span>
                      </div>
                      <p className="ux-defect-plain-desc">{describeDefectPlainEnglish(name)}</p>
                    </div>
                  );
                })}
              </div>
            ) : defectCount > 0 ? (
              <div className="ux-defect-item">
                <div className="ux-defect-item-head">
                  <span className="ux-defect-name">
                    <AlertTriangle size={16} className="text-terracotta" />
                    <strong>{data.defect_type || 'Track issue'}</strong>
                  </span>
                  <span className="ux-confidence-tag">
                    Detection Confidence: <strong>{Math.round(Number(data.confidence ?? 0) * 100)}%</strong>
                  </span>
                </div>
                <p className="ux-defect-plain-desc">
                  {describeDefectPlainEnglish(data.defect_type)}
                </p>
              </div>
            ) : (
              <div className="ux-no-defects-box">
                <CheckCircle2 size={18} className="text-emerald" />
                <span>
                  The automated check did not spot rail gaps, cracks, or missing fasteners in this photo.
                </span>
              </div>
            )}
          </div>
        </>
      )}

      {/* 3. Complete Interactive 12-Stage Image Processing Journey */}
      <InspectionJourney data={data} isInspecting={isInspecting} activeStageIndex={activeStageIndex} />

      {/* 4. Expandable Technical Details (preserves original technical terms & 9-stage pipeline) */}
      <details className="panel ux-tech-details" open={isInspecting}>
        <summary className="ux-tech-summary">
          <span>
            <ChevronDown size={16} /> Technical Details (THI, Automatic Detection Adjustment / Calibration &amp; 9-Stage Pipeline)
          </span>
          <span className="ux-muted-copy">For engineering review</span>
        </summary>
        <div className="ux-tech-body">
          {data && (
            <div className="ux-tech-kv-grid">
              <div>
                <small>Track Health Index (THI)</small>
                <strong>{thi !== null ? thi.toFixed(2) : '--'} ({data.condition})</strong>
              </div>
              <div>
                <small>Inspection Reliability Score</small>
                <strong>{relScore !== null ? `${relScore.toFixed(1)}%` : '--'} ({data.reliability_status})</strong>
              </div>
              <div>
                <small>Adaptive Calibration (Quality Before → After)</small>
                <strong>{qBefore.toFixed(1)} → {qAfter.toFixed(1)} (Stability {stabilityPct}%)</strong>
              </div>
              <div>
                <small>Risk Level &amp; Priority</small>
                <strong>{data.risk_level} / {data.priority}</strong>
              </div>
            </div>
          )}
          <CompletePipeline data={data} isInspecting={isInspecting} activeStageIndex={activeStageIndex} />
        </div>
      </details>
    </div>
  );
}
