import React, { useState } from 'react';
import {
  Activity,
  Camera,
  CheckCircle2,
  ChevronDown,
  ChevronRight,
  Eye,
  Gauge,
  Layers,
  MinusCircle,
  RotateCcw,
  Scan,
  Sliders,
  Sparkles,
  Sun,
  Wrench,
} from 'lucide-react';
import { resolveMediaUrl } from '../services/api';
import {
  getDefectCount,
  getQualityAfter,
  getQualityBefore,
  getReliabilityScore,
  getTHI,
} from '../utils/formatters';

function findOperation(ops, keyword) {
  return ops.find((op) => op.toLowerCase().includes(keyword.toLowerCase())) || null;
}

export default function InspectionJourney({ data, isInspecting, activeStageIndex = 8 }) {
  const [expandedId, setExpandedId] = useState(null);

  if (!data && !isInspecting) return null;

  const ops = data?.calibration_operations || data?.calibration?.operations || [];
  const qBefore = data ? getQualityBefore(data) : null;
  const qAfter = data ? getQualityAfter(data) : null;
  const qStatus = data?.image_quality?.status || data?.quality_status || 'Checked';
  const calibApplied = Boolean(data?.calibration?.applied);
  const calibReverted = Boolean(data?.calibration?.reverted);
  const isOptimalPass = ops.some((op) => op.toLowerCase().includes('quality optimal'));
  const stabilityPct =
    data?.stability_pct ?? Math.round((Number(data?.stability ?? 1) || 0) * 100);

  const brightnessOp = findOperation(ops, 'brightness');
  const claheOp = findOperation(ops, 'clahe');
  const denoiseOp = findOperation(ops, 'denoising');
  const sharpenOp = findOperation(ops, 'sharpening');

  const originalUrl = resolveMediaUrl(data?.image_urls?.original || data?.original_image);
  const rawAnnotatedUrl = resolveMediaUrl(
    data?.image_urls?.raw_annotated || data?.raw_annotated_image
  );
  const calibratedUrl = resolveMediaUrl(
    data?.image_urls?.calibrated || data?.calibrated_image
  );
  const finalUrl = resolveMediaUrl(data?.image_urls?.annotated || data?.annotated_image);

  const defectsCount = data ? getDefectCount(data) : 0;
  const rawDefectsCount = data?.raw_detection?.defect_count ?? defectsCount;
  const thi = data ? getTHI(data) : null;
  const relScore = data ? getReliabilityScore(data) : null;

  const stages = [
    {
      step: 1,
      id: 'upload',
      title: 'Original Photo Loaded',
      techName: 'Input Image Ingestion',
      icon: Camera,
      status: isInspecting && activeStageIndex < 1 ? 'running' : 'done',
      summary: data?.filename ? `Loaded "${data.filename}"` : 'Reading track photo',
      explanation:
        'The system loads the railway track photograph in its original resolution without altering it.',
      previewUrl: originalUrl,
      previewLabel: 'Original uploaded photo',
    },
    {
      step: 2,
      id: 'quality_before',
      title: 'Initial Photo Quality Check',
      techName: 'Image Quality Assessment',
      icon: Activity,
      status: isInspecting && activeStageIndex < 2 ? 'pending' : 'done',
      summary:
        qBefore !== null ? `Score ${qBefore.toFixed(1)} / 100 (${qStatus})` : 'Checking clarity',
      explanation:
        'Measures brightness, contrast, noise, and sharpness to decide whether the photo needs automatic adjustment.',
      previewUrl: originalUrl,
      previewLabel: 'Evaluated original photo',
    },
    {
      step: 3,
      id: 'grayscale',
      title: 'Grayscale Analysis',
      techName: 'Grayscale Conversion (BGR → Gray)',
      icon: Layers,
      status: isInspecting && activeStageIndex < 3 ? 'pending' : 'done',
      summary: 'Converted internally for brightness & edge measurement',
      explanation:
        'Converts the photo to grayscale internally so lighting, contrast, and edge sharpness can be measured accurately.',
    },
    {
      step: 4,
      id: 'brightness',
      title: 'Brightness Adjustment',
      techName: 'Adaptive Brightness Correction',
      icon: Sun,
      status: isInspecting
        ? 'pending'
        : brightnessOp
          ? 'done'
          : 'skipped',
      summary: brightnessOp || 'Skipped — lighting was already balanced',
      explanation: brightnessOp
        ? `Adjusted image brightness toward balanced exposure (${brightnessOp}).`
        : 'Skipped because the original photo brightness met the quality threshold.',
    },
    {
      step: 5,
      id: 'clahe',
      title: 'Contrast Enhancement',
      techName: 'Adaptive CLAHE Contrast Enhancement',
      icon: Sliders,
      status: isInspecting
        ? 'pending'
        : claheOp
          ? 'done'
          : 'skipped',
      summary: claheOp || 'Skipped — rail surface contrast was already clear',
      explanation: claheOp
        ? `Applied local contrast enhancement (${claheOp}) to make rail cracks and gaps easier to see.`
        : 'Skipped because the original photo already had sufficient contrast.',
    },
    {
      step: 6,
      id: 'bilateral',
      title: 'Noise Reduction',
      techName: 'Bilateral Filtering',
      icon: Sparkles,
      status: isInspecting
        ? 'pending'
        : denoiseOp
          ? 'done'
          : 'skipped',
      summary: denoiseOp || 'Skipped — image grain/noise was low',
      explanation: denoiseOp
        ? `Applied edge-preserving bilateral smoothing (${denoiseOp}) to reduce grain without blurring rail edges.`
        : 'Skipped because image noise was already within acceptable limits.',
    },
    {
      step: 7,
      id: 'sharpen',
      title: 'Edge Sharpening',
      techName: 'Controlled Unsharp Masking',
      icon: Eye,
      status: isInspecting
        ? 'pending'
        : sharpenOp
          ? 'done'
          : 'skipped',
      summary: sharpenOp || 'Skipped — sharpness adequate or noise-protected',
      explanation: sharpenOp
        ? `Applied controlled sharpening (${sharpenOp}) to clarify rail edges.`
        : 'Skipped because sharpness was already adequate or sharpening was withheld to avoid amplifying grain.',
    },
    {
      step: 8,
      id: 'quality_after',
      title: 'Photo Quality Re-Check',
      techName: 'Post-Adjustment Quality Reassessment',
      icon: Activity,
      status: isInspecting
        ? 'pending'
        : isOptimalPass
          ? 'skipped'
          : 'done',
      summary: isOptimalPass
        ? 'Skipped — no adjustments were needed'
        : qAfter !== null
          ? `Quality after: ${qAfter.toFixed(1)} / 100 (from ${qBefore?.toFixed(1)})`
          : 'Re-evaluated',
      explanation: isOptimalPass
        ? 'Skipped because the original photo passed without any adjustments.'
        : 'Re-measures photo clarity after adjustments to verify whether quality genuinely improved.',
      previewUrl: !isOptimalPass ? calibratedUrl : null,
      previewLabel: 'Photo after adjustment',
    },
    {
      step: 9,
      id: 'calibration',
      title: 'Adaptive Calibration Guard',
      techName: 'Adaptive Calibration & Detection Stability',
      icon: RotateCcw,
      status: isInspecting
        ? 'pending'
        : calibReverted
          ? 'reverted'
          : 'done',
      summary: calibReverted
        ? `Reverted to original photo (stability ${stabilityPct}%)`
        : calibApplied
          ? `Adjustment kept (stability ${stabilityPct}%)`
          : `Original photo kept (optimal • stability ${stabilityPct}%)`,
      explanation: calibReverted
        ? 'The adjusted photo did not improve quality or detection stability, so the system safely reverted to the original photo.'
        : calibApplied
          ? 'Verified that the adjusted photo improved clarity without destabilizing defect detections.'
          : 'The original photo was already optimal, so no calibration change was kept.',
      previewUrl: calibratedUrl,
      previewLabel: calibReverted ? 'Kept original photo' : 'Calibrated photo',
    },
    {
      step: 10,
      id: 'yolo',
      title: 'Track Defect Detection',
      techName: 'YOLO11 Defect Detection',
      icon: Scan,
      status: isInspecting && activeStageIndex < 4 ? 'pending' : 'done',
      summary: data
        ? `${defectsCount} issue${defectsCount === 1 ? '' : 's'} detected (before adjustment: ${rawDefectsCount})`
        : 'Scanning rail surface',
      explanation:
        'YOLO11 inspects the track photo for rail gaps, cracks, broken rails, or missing fasteners and draws bounding boxes.',
      previewUrl: finalUrl || rawAnnotatedUrl,
      previewLabel: 'Detected defects overlay',
    },
    {
      step: 11,
      id: 'thi',
      title: 'Track Health Score Calculation',
      techName: 'Track Health Index (THI) Calculation',
      icon: Gauge,
      status: isInspecting && activeStageIndex < 6 ? 'pending' : 'done',
      summary:
        thi !== null
          ? `Score ${thi.toFixed(1)} / 100 (${data?.condition || 'Assessed'})`
          : 'Calculating score',
      explanation:
        'Combines detected defect severity, image quality, and detection reliability into a single 0–100 Track Health Score.',
    },
    {
      step: 12,
      id: 'final',
      title: 'Final Inspection Result',
      techName: 'Reliability & Decision Support',
      icon: Wrench,
      status: isInspecting ? 'pending' : 'done',
      summary: data
        ? `${data.recommendation || 'Complete'} • Reliability ${relScore?.toFixed(0)}%`
        : 'Preparing summary',
      explanation:
        'Produces the final annotated inspection image, Result Reliability check, and plain-English maintenance recommendation.',
      previewUrl: finalUrl,
      previewLabel: 'Final inspection image',
    },
  ];

  const statusMeta = {
    done: { label: 'Executed', className: 'ux-step-done', icon: CheckCircle2 },
    skipped: { label: 'Skipped', className: 'ux-step-skipped', icon: MinusCircle },
    reverted: { label: 'Reverted', className: 'ux-step-reverted', icon: RotateCcw },
    running: { label: 'Running', className: 'ux-step-running', icon: Activity },
    pending: { label: 'Pending', className: 'ux-step-skipped', icon: MinusCircle },
  };

  return (
    <section className="panel ux-journey-panel">
      <div className="ux-section-head" style={{ marginBottom: '0.75rem' }}>
        <div>
          <h3>Image Processing Journey (Step-by-Step)</h3>
          <p className="ux-muted-copy">
            Click any step to see what happened to this photo, why some steps were skipped, and actual outputs.
          </p>
        </div>
        <span className="count-badge">
          {isInspecting ? 'Processing...' : '12 Pipeline Stages'}
        </span>
      </div>

      <div className="ux-journey-list">
        {stages.map((st) => {
          const IconComp = st.icon;
          const stMeta = statusMeta[st.status] || statusMeta.done;
          const StatusIcon = stMeta.icon;
          const isOpen = expandedId === st.id;

          return (
            <div key={st.id} className={`ux-journey-item ${stMeta.className}`}>
              <button
                type="button"
                className="ux-journey-row"
                onClick={() => setExpandedId(isOpen ? null : st.id)}
                aria-expanded={isOpen}
              >
                <div className="ux-journey-left">
                  <span className="ux-step-num">{st.step}</span>
                  <IconComp size={16} className="ux-step-icon" />
                  <div className="ux-journey-titles">
                    <strong>{st.title}</strong>
                    <span>{st.summary}</span>
                  </div>
                </div>

                <div className="ux-journey-right">
                  <span className={`ux-step-badge ${stMeta.className}`}>
                    <StatusIcon size={13} /> {stMeta.label}
                  </span>
                  {isOpen ? <ChevronDown size={16} /> : <ChevronRight size={16} />}
                </div>
              </button>

              {isOpen && (
                <div className="ux-journey-detail">
                  <div className="ux-journey-detail-text">
                    <p>{st.explanation}</p>
                    <small className="ux-muted-copy">
                      Technical stage name: <strong>{st.techName}</strong>
                    </small>
                  </div>
                  {st.previewUrl && (
                    <div className="ux-journey-preview">
                      <img src={st.previewUrl} alt={st.previewLabel} loading="lazy" />
                      <span>{st.previewLabel}</span>
                    </div>
                  )}
                </div>
              )}
            </div>
          );
        })}
      </div>
    </section>
  );
}
