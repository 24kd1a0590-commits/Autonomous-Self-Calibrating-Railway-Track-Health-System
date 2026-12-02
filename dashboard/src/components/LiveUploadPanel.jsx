import React, { useState, useRef, useEffect } from 'react';
import { UploadCloud, Play, RefreshCw, AlertCircle, FileImage, Trash2, Image as ImageIcon, MapPin, Crosshair } from 'lucide-react';
import Tooltip from './Tooltip';
import { resolveMediaUrl } from '../services/api';
import { getQualityBefore, getQualityAfter, getQualityGain, getDefectCount, getConfidence, getReliabilityScore, getReliabilityStatus } from '../utils/formatters';

export default function LiveUploadPanel({ 
  backendOnline, 
  isInspecting, 
  onRunInspection, 
  onSelectTestImage,
  testImages = [],
  uploadError,
  activeInspection,
  onSwitchImageMode,
  geoCoords = { latitude: "", longitude: "" },
  onGeoCoordsChange,
}) {
  const [selectedFile, setSelectedFile] = useState(null);
  const [selectedTestImage, setSelectedTestImage] = useState("");
  const [fileDimensions, setFileDimensions] = useState(null);
  const [imagePreview, setImagePreview] = useState(null);
  const [showLocalPreview, setShowLocalPreview] = useState(false);
  const [imgLoadError, setImgLoadError] = useState(false);
  const [dragOver, setDragOver] = useState(false);
  const [activeTab, setActiveTab] = useState('COMPARE'); // 'COMPARE' | 'FINAL' | 'CALIBRATED' | 'RAW_DETECT' | 'ORIGINAL'
  const [gpsStatus, setGpsStatus] = useState("");
  const [locatingGps, setLocatingGps] = useState(false);
  const fileInputRef = useRef(null);

  useEffect(() => {
    if (activeInspection?.id) {
      setShowLocalPreview(false);
      setImgLoadError(false);
    }
  }, [activeInspection?.id]);

  useEffect(() => {
    setImgLoadError(false);
  }, [activeTab, imagePreview]);

  const handleFileSelect = (file) => {
    if (!file) return;

    const validTypes = ['image/jpeg', 'image/jpg', 'image/png'];
    if (!validTypes.includes(file.type)) {
      alert("Invalid format. Upload JPG or PNG railway track image.");
      return;
    }

    setSelectedFile(file);
    setSelectedTestImage("");
    setShowLocalPreview(true);

    const reader = new FileReader();
    reader.onload = (e) => {
      const dataUrl = e.target.result;
      setImagePreview(dataUrl);

      const img = new Image();
      img.onload = () => {
        setFileDimensions(`${img.width} × ${img.height} px`);
      };
      img.src = dataUrl;
    };
    reader.readAsDataURL(file);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    setDragOver(false);
    if (e.dataTransfer.files && e.dataTransfer.files[0]) {
      handleFileSelect(e.dataTransfer.files[0]);
    }
  };

  const handleClear = () => {
    setSelectedFile(null);
    setSelectedTestImage("");
    setImagePreview(null);
    setShowLocalPreview(false);
    setFileDimensions(null);
    setImgLoadError(false);
    if (fileInputRef.current) fileInputRef.current.value = "";
  };

  const handleRun = () => {
    if (selectedFile) {
      onRunInspection(selectedFile);
    } else if (selectedTestImage) {
      onSelectTestImage(selectedTestImage);
    }
  };

  const handleDatasetChange = (e) => {
    const filename = e.target.value;
    setSelectedTestImage(filename);
    setSelectedFile(null);
    setImagePreview(null);
    setShowLocalPreview(false);
    if (filename) {
      onSelectTestImage(filename);
    }
  };

  const handleCaptureBrowserGps = () => {
    if (!navigator?.geolocation) {
      setGpsStatus("Browser geolocation unavailable — enter coordinates manually.");
      return;
    }
    setLocatingGps(true);
    setGpsStatus("Requesting browser GPS permission...");
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLocatingGps(false);
        const lat = pos.coords.latitude.toFixed(6);
        const lon = pos.coords.longitude.toFixed(6);
        if (onGeoCoordsChange) {
          onGeoCoordsChange({ latitude: lat, longitude: lon });
        }
        setGpsStatus(`GPS acquired (±${Math.round(pos.coords.accuracy)} m)`);
      },
      (err) => {
        setLocatingGps(false);
        const msg =
          err.code === 1
            ? "GPS permission denied — enter coordinates manually or leave blank."
            : "Unable to acquire GPS fix — enter coordinates manually.";
        setGpsStatus(msg);
      },
      { enableHighAccuracy: true, timeout: 10000, maximumAge: 60000 }
    );
  };

  const latNum = geoCoords.latitude === "" ? null : Number(geoCoords.latitude);
  const lonNum = geoCoords.longitude === "" ? null : Number(geoCoords.longitude);
  const coordValidationError =
    (geoCoords.latitude !== "" && geoCoords.longitude === "") ||
    (geoCoords.latitude === "" && geoCoords.longitude !== "")
      ? "Provide both latitude and longitude, or clear both."
      : (latNum !== null && (Number.isNaN(latNum) || latNum < -90 || latNum > 90))
        ? "Latitude must be between -90 and 90."
        : (lonNum !== null && (Number.isNaN(lonNum) || lonNum < -180 || lonNum > 180))
          ? "Longitude must be between -180 and 180."
          : "";

  // Determine current display image URL matching selected tab & inspection state:
  const rawBackendUrl = activeInspection?.image_urls?.original || activeInspection?.original_image;
  const rawAnnotatedUrl = activeInspection?.image_urls?.raw_annotated || activeInspection?.raw_annotated_image || rawBackendUrl;
  const calibratedBackendUrl = activeInspection?.image_urls?.calibrated || activeInspection?.calibrated_image;
  const finalAnnotatedUrl = activeInspection?.image_urls?.annotated || activeInspection?.annotated_image;

  const originalUrlResolved = resolveMediaUrl(rawBackendUrl);
  const finalUrlResolved = resolveMediaUrl(finalAnnotatedUrl);
  const canCompareSideBySide = Boolean(originalUrlResolved && finalUrlResolved && !showLocalPreview && !isInspecting);

  const currentDisplayedImage = isInspecting
    ? null
    : showLocalPreview && imagePreview
    ? imagePreview
    : activeInspection
    ? resolveMediaUrl(
        activeTab === 'ORIGINAL'
          ? rawBackendUrl
          : activeTab === 'RAW_DETECT'
          ? rawAnnotatedUrl
          : activeTab === 'CALIBRATED'
          ? calibratedBackendUrl
          : finalAnnotatedUrl
      )
    : imagePreview || null;

  const qBefore = getQualityBefore(activeInspection).toFixed(1);
  const qualityScore = getQualityAfter(activeInspection).toFixed(1);
  const qGain = getQualityGain(activeInspection);
  const defectsCount = getDefectCount(activeInspection);
  const confidenceVal = getConfidence(activeInspection).toFixed(2);
  const rawDefectsList = activeInspection?.raw_detection?.defects || [];
  const rawDefectCount = activeInspection?.raw_detection?.defect_count ?? rawDefectsList.length;
  const rawConfidenceVal = (activeInspection?.raw_detection?.confidence ?? 0).toFixed(2);
  const calibratedDefectsList = activeInspection?.detection?.defects || [];
  const stabilityPct = activeInspection?.stability_pct ?? Math.round((activeInspection?.stability ?? 1) * 100);
  const calibStatusText = activeInspection?.calibration?.reverted
    ? 'REVERTED'
    : activeInspection?.calibration?.applied
    ? 'CALIBRATED'
    : 'OPTIMAL (PASS)';
  const relScore = getReliabilityScore(activeInspection).toFixed(1);
  const relStatus = getReliabilityStatus(activeInspection);
  const isTrustworthy = activeInspection?.is_trustworthy !== false;


  return (
    <div className="live-inspection-main-wrapper">
      {/* 1. Compact Industrial Upload & Dataset Selector Card */}
      <div className="panel upload-industrial-card">
        <div className="panel-micro-title flex-between">
          <span className="flex-center-gap">
            LIVE INSPECTION
            <Tooltip text="Select a test image from dataset or upload a custom railway track image to run the Python self-calibration & YOLO pipeline." />
          </span>
          <span className={`status-pill-small ${backendOnline ? 'online' : 'offline'}`}>
            {backendOnline ? 'SYSTEM READY' : 'BACKEND OFFLINE'}
          </span>
        </div>

        {uploadError && (
          <div className="upload-error-banner">
            <AlertCircle size={15} />
            <span>{uploadError}</span>
          </div>
        )}

        {/* Dataset Image Dropdown Selector & Real Track Thumbnails */}
        <div className="dataset-selector-box" style={{ marginBottom: '12px' }}>
          <label className="dataset-label font-mono flex-center-gap" style={{ fontSize: '11px', color: 'var(--steel)', marginBottom: '4px', display: 'flex' }}>
            <ImageIcon size={13} /> TEST DATASET ({testImages.length} TRACK IMAGES)
          </label>
          <div style={{ display: 'flex', gap: '8px', alignItems: 'center' }}>
            <select 
              className="dataset-dropdown font-mono" 
              value={selectedTestImage}
              onChange={handleDatasetChange}
              disabled={isInspecting || !backendOnline}
              style={{
                flex: 1,
                minWidth: 0,
                backgroundColor: 'var(--bg-input)',
                color: 'var(--text-main)',
                border: '1px solid var(--border-dim)',
                borderRadius: '6px',
                padding: '8px 12px',
                fontSize: '12px',
                cursor: 'pointer'
              }}
            >
              <option value="">-- Choose a Dataset Test Image --</option>
              {testImages.map((img) => (
                <option key={img.filename} value={img.filename}>
                  {img.filename}
                </option>
              ))}
            </select>
            {selectedTestImage && !selectedFile && (
              <button
                type="button"
                className="btn-run-primary"
                style={{ padding: '8px 12px', whiteSpace: 'nowrap' }}
                onClick={() => onSelectTestImage(selectedTestImage)}
                disabled={isInspecting || !backendOnline}
              >
                <Play size={13} /> RUN
              </button>
            )}
          </div>

          {testImages.length > 0 && (
            <div className="dataset-thumb-strip" style={{ marginTop: '8px' }}>
              {testImages.slice(0, 8).map((img) => {
                const thumbSrc = resolveMediaUrl(img.url);
                const isSelected = selectedTestImage === img.filename;
                return (
                  <button
                    key={img.filename}
                    type="button"
                    className={`dataset-thumb-btn ${isSelected ? 'selected' : ''}`}
                    onClick={() => {
                      setSelectedTestImage(img.filename);
                      setSelectedFile(null);
                      setImagePreview(null);
                      setShowLocalPreview(false);
                      onSelectTestImage(img.filename);
                    }}
                    disabled={isInspecting || !backendOnline}
                    title={`Inspect ${img.filename}`}
                  >
                    {thumbSrc && <img src={thumbSrc} alt={img.shortName || img.filename} loading="lazy" />}
                    <span className="font-mono">{img.shortName || img.filename}</span>
                  </button>
                );
              })}
            </div>
          )}
        </div>

        {!selectedFile ? (
          /* Dropzone state */
          <div 
            className={`compact-dropzone ${dragOver ? 'drag-over' : ''}`}
            onDragOver={(e) => { e.preventDefault(); setDragOver(true); }}
            onDragLeave={(e) => { e.preventDefault(); setDragOver(false); }}
            onDrop={handleDrop}
            onClick={() => fileInputRef.current?.click()}
          >
            <input 
              type="file" 
              ref={fileInputRef} 
              accept="image/jpeg, image/jpg, image/png"
              style={{ display: 'none' }}
              onChange={(e) => e.target.files && handleFileSelect(e.target.files[0])}
            />
            <div className="dropzone-content">
              <UploadCloud size={28} className="upload-icon-cyan" />
              <div className="dropzone-text">
                <span className="drop-main">OR UPLOAD CUSTOM IMAGE</span>
                <span className="drop-sub">[ CLICK TO BROWSE ] or [ DRAG & DROP ]</span>
              </div>
            </div>
          </div>
        ) : (
          /* Selected File Card State */
          <div className="selected-file-card">
            <div className="file-info-col">
              <FileImage size={24} className="text-cyan" />
              <div className="file-details">
                <span className="filename-text font-mono">{selectedFile.name}</span>
                <span className="dimensions-text font-mono">{fileDimensions || 'Calculating dimensions...'}</span>
              </div>
            </div>

            <div className="file-actions-row">
              <button 
                className="btn-clear-action"
                onClick={handleClear}
                disabled={isInspecting}
              >
                <Trash2 size={13} /> CLEAR
              </button>

              <button 
                className="btn-run-inspection"
                onClick={handleRun}
                disabled={(!selectedFile && !selectedTestImage) || isInspecting || !backendOnline}
              >
                {isInspecting ? (
                  <>
                    <RefreshCw size={14} className="spin-icon" /> RUNNING...
                  </>
                ) : (
                  <>
                    <Play size={14} /> RUN INSPECTION
                  </>
                )}
              </button>
            </div>
          </div>
        )}

        {/* Optional GPS Capture & Manual Geolocation Entry */}
        <div className="geo-input-card">
          <div className="geo-input-header">
            <span className="font-mono flex-center-gap">
              <MapPin size={12} className="text-cyan" /> OPTIONAL GPS TAG
            </span>
            <div className="geo-header-actions">
              <button
                type="button"
                className="geo-gps-btn font-mono"
                onClick={handleCaptureBrowserGps}
                disabled={locatingGps || isInspecting}
              >
                <Crosshair size={11} /> {locatingGps ? 'LOCATING...' : 'USE GPS'}
              </button>
              {(geoCoords.latitude !== "" || geoCoords.longitude !== "") && (
                <button
                  type="button"
                  className="geo-clear-btn font-mono"
                  onClick={() => {
                    if (onGeoCoordsChange) onGeoCoordsChange({ latitude: "", longitude: "" });
                    setGpsStatus("");
                  }}
                >
                  CLEAR
                </button>
              )}
            </div>
          </div>

          <div className="geo-fields-row">
            <label className="geo-field">
              <span className="font-mono">LAT</span>
              <input
                type="number"
                step="any"
                min="-90"
                max="90"
                placeholder="-90 to 90"
                value={geoCoords.latitude}
                onChange={(e) => onGeoCoordsChange && onGeoCoordsChange({ ...geoCoords, latitude: e.target.value })}
              />
            </label>
            <label className="geo-field">
              <span className="font-mono">LON</span>
              <input
                type="number"
                step="any"
                min="-180"
                max="180"
                placeholder="-180 to 180"
                value={geoCoords.longitude}
                onChange={(e) => onGeoCoordsChange && onGeoCoordsChange({ ...geoCoords, longitude: e.target.value })}
              />
            </label>
          </div>

          {(coordValidationError || gpsStatus) && (
            <div className={`geo-status-note font-mono ${coordValidationError ? 'text-ruby' : 'text-muted'}`}>
              {coordValidationError || gpsStatus}
            </div>
          )}
        </div>
      </div>

      {/* 2. Visual Center Image Viewer */}
      <div className="panel image-center-viewer-panel" style={{ position: 'relative' }}>
        <div className="image-viewer-header" style={{ flexWrap: 'wrap', gap: '8px' }}>
          <div className="view-tabs">
            <button 
              className={`view-tab-btn ${activeTab === 'COMPARE' ? 'active' : ''}`}
              onClick={() => { setActiveTab('COMPARE'); if (onSwitchImageMode) onSwitchImageMode('COMPARE'); }}
            >
              Side-by-Side
            </button>
            <button 
              className={`view-tab-btn ${activeTab === 'FINAL' ? 'active' : ''}`}
              onClick={() => { setActiveTab('FINAL'); if (onSwitchImageMode) onSwitchImageMode('FINAL'); }}
            >
              Analyzed Photo
            </button>
            <button 
              className={`view-tab-btn ${activeTab === 'CALIBRATED' ? 'active' : ''}`}
              onClick={() => { setActiveTab('CALIBRATED'); if (onSwitchImageMode) onSwitchImageMode('CALIBRATED'); }}
            >
              Adjusted Photo
            </button>
            <button 
              className={`view-tab-btn ${activeTab === 'ORIGINAL' ? 'active' : ''}`}
              onClick={() => { setActiveTab('ORIGINAL'); if (onSwitchImageMode) onSwitchImageMode('ORIGINAL'); }}
            >
              Original Photo
            </button>
            <button 
              className={`view-tab-btn ${activeTab === 'RAW_DETECT' ? 'active' : ''}`}
              onClick={() => { setActiveTab('RAW_DETECT'); if (onSwitchImageMode) onSwitchImageMode('RAW_DETECT'); }}
            >
              Before Adjustment
            </button>
          </div>

          {activeInspection && !showLocalPreview && (
            <div className="image-overlay-chips" style={{ flexWrap: 'wrap' }}>
              {activeTab === 'ORIGINAL' && (
                <>
                  <span className="overlay-chip chip-blue">RAW QUALITY {qBefore}</span>
                  <span className="overlay-chip chip-cyan">UNCALIBRATED FRAME</span>
                </>
              )}
              {activeTab === 'RAW_DETECT' && (
                <>
                  <span className="overlay-chip chip-blue">RAW QUALITY {qBefore}</span>
                  <span className={`overlay-chip ${rawDefectCount > 0 ? 'chip-ruby' : 'chip-emerald'}`}>
                    RAW DEFECTS {rawDefectCount}
                  </span>
                  <span className="overlay-chip chip-cyan">RAW CONF {rawConfidenceVal}</span>
                </>
              )}
              {activeTab === 'CALIBRATED' && (
                <>
                  <span className="overlay-chip chip-cyan">QUALITY {qBefore} → {qualityScore}</span>
                  <span className="overlay-chip chip-blue">GAIN {qGain >= 0 ? `+${qGain.toFixed(1)}` : qGain.toFixed(1)}</span>
                  <span className="overlay-chip chip-emerald">{calibStatusText} • STAB {stabilityPct}%</span>
                </>
              )}
              {activeTab === 'FINAL' && (
                <>
                  <span className="overlay-chip chip-cyan">QUALITY {qualityScore} ({calibStatusText})</span>
                  <span className={`overlay-chip ${defectsCount > 0 ? 'chip-ruby' : 'chip-emerald'}`}>
                    DEFECTS {defectsCount}
                  </span>
                  <span className="overlay-chip chip-blue">CONF {confidenceVal} • REL {relScore}</span>
                  {activeInspection.latitude != null && activeInspection.longitude != null && (
                    <span className="overlay-chip chip-emerald">
                      GPS {Number(activeInspection.latitude).toFixed(4)}, {Number(activeInspection.longitude).toFixed(4)}
                    </span>
                  )}
                </>
              )}
            </div>
          )}
        </div>

        <div className="main-image-viewport" style={{ position: 'relative', minHeight: '380px' }}>
          {isInspecting ? (
            <div className="viewport-placeholder" style={{ display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center' }}>
              <RefreshCw size={44} className="spin-icon text-forest" style={{ marginBottom: '14px' }} />
              <span style={{ fontSize: '16px', fontWeight: '700', color: 'var(--text-main)' }}>
                Checking track photo...
              </span>
              <span style={{ fontSize: '14px', color: 'var(--text-muted)', marginTop: '6px' }}>
                Adjusting photo clarity, spotting track defects, and calculating Track Health Score
              </span>
            </div>
          ) : activeTab === 'COMPARE' && canCompareSideBySide && !imgLoadError ? (
            <div className="ux-compare-grid">
              <div className="ux-compare-pane">
                <span className="ux-compare-label">Original Photo</span>
                <img
                  src={originalUrlResolved}
                  alt="Original railway track photo"
                  className="viewport-img"
                  onError={() => setImgLoadError(true)}
                />
              </div>
              <div className="ux-compare-pane">
                <span className="ux-compare-label">Analyzed Photo (with detected issues)</span>
                <img
                  src={finalUrlResolved}
                  alt="Analyzed railway track photo with defect boxes"
                  className="viewport-img"
                  onError={() => setImgLoadError(true)}
                />
              </div>
            </div>
          ) : currentDisplayedImage && !imgLoadError ? (
            <img 
              src={currentDisplayedImage} 
              alt={`Inspection Visual Stage - ${activeTab}`} 
              className="viewport-img"
              key={currentDisplayedImage}
              onError={() => setImgLoadError(true)}
            />
          ) : imgLoadError ? (
            <div className="viewport-placeholder">
              <AlertCircle size={36} className="text-ruby" />
              <span>Could not load track photo from server.</span>
            </div>
          ) : (
            <div className="viewport-placeholder">
              <UploadCloud size={40} className="text-dim" />
              <span>Upload or select a railway track photo to inspect it.</span>
            </div>
          )}
        </div>

        {activeInspection && !isInspecting && !showLocalPreview && (activeTab === 'COMPARE' || activeTab === 'FINAL' || activeTab === 'RAW_DETECT') && (
          <div style={{
            marginTop: '10px',
            padding: '10px 14px',
            backgroundColor: 'var(--bg-subtle)',
            border: '1px solid var(--border-dim)',
            borderRadius: '6px',
            display: 'flex',
            flexWrap: 'wrap',
            alignItems: 'center',
            justifyContent: 'space-between',
            gap: '8px',
            fontSize: '13px'
          }}>
            <span style={{ color: 'var(--text-muted)', fontWeight: 600 }}>
              {activeTab === 'RAW_DETECT'
                ? `Issues spotted before adjustment: ${rawDefectCount}`
                : `Issues spotted: ${defectsCount} (${isTrustworthy ? relStatus : 'Low photo reliability — verify manually'})`}
            </span>
            <div style={{ display: 'flex', flexWrap: 'wrap', gap: '6px' }}>
              {(activeTab === 'RAW_DETECT' ? rawDefectsList : calibratedDefectsList).length === 0 ? (
                <span className="badge-good">No issues spotted</span>
              ) : (
                (activeTab === 'RAW_DETECT' ? rawDefectsList : calibratedDefectsList).map((d, idx) => (
                  <span key={idx} className="badge-critical">
                    {d.class} • {Math.round(d.confidence * 100)}% confidence
                  </span>
                ))
              )}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}

