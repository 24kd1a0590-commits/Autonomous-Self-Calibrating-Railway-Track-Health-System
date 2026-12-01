# PROJECT PROGRESS AUDIT — Autonomous Self-Calibrating Railway Track Health Monitoring System

**Audit Date:** 2026-11-29  
**Project Root:** `e:\Tinkering\Railway_Track_Health_System`  
**Audit Scope:** Full read-only inspection of repository structure, source code, datasets, trained models, frontend dashboard, evaluation outputs, and executable checks.

---

## 1. Complete Project Inspection

### 1.1 Directory Structure & File Inventory

The workspace contains an active project at the root alongside an older/untracked duplicate clone (`Autonomous-Self-Calibrating-Railway-Track-Health-System/`) and several build/output directories:

- **Root Entrypoints & Scripts**
  - `api.py` (261 lines) — Active FastAPI backend server (`/api/health`, `/api/test-images`, `/api/inspect`, static mounts for `/outputs` and `/datasets`).
  - `app.py` (140 lines) — Older/duplicate FastAPI server (missing `/api/test-images`, overwrites shared `outputs/live_inspection/` files, contains `uvicorn.run("api:app", ...)`).
  - `main.py` (503 lines) — CLI 7-step inspection pipeline (`run_pipeline`).
  - `train_model.py` (14 lines) — YOLO11n training script (**currently broken with syntax error `)4` on line 14**).
  - `run_all_tests.py` (285 lines) — Batch CLI runner across the 84 dataset test images.
  - `test_5_images.py` (100 lines) — End-to-end FastAPI `TestClient` test over 5 dataset images.
  - `test_day6.py` (98 lines) — Module test for `TrackHealthAssessor` and `DecisionSupportSystem` using simulated detection data.
  - `requirements.txt` (8 lines), `.gitignore` (19 lines), `package-lock.json` (6 lines, empty root artifact), `yolo11n.pt`.
- **Core Algorithms (`algorithms/`)**
  - `algorithms/__init__.py` (16 lines)
  - `algorithms/image_quality.py` (103 lines) — `ImageQualityAssessor`
  - `algorithms/image_enhancement.py` (65 lines) — `ImageEnhancer`
  - `algorithms/self_calibration.py` (124 lines) — `SelfCalibrator` (fixed-rule calibration)
  - `algorithms/inspection_reliability.py` (277 lines) — `AdaptiveCalibrator`, `InspectionReliabilityEvaluator`, `compute_bbox_iou`
  - `algorithms/track_detector.py` (108 lines) — `TrackDetector` (Ultralytics YOLO wrapper)
  - `algorithms/health_assessor.py` (310 lines) — `TrackHealthAssessor` (THI, severity, condition, risk)
  - `algorithms/decision_support.py` (129 lines) — `DecisionSupportSystem`
  - `algorithms/track_condition.py` (153 lines) — `TrackConditionEvaluator` (legacy/parallel TCI calculator)
  - `algorithms/robustness_test.py` (194 lines) — `RobustnessTester` (synthetic image degradations)
- **Pipeline Wrapper (`app/`)**
  - `app/__init__.py` (0 bytes)
  - `app/inspection_pipeline.py` (189 lines) — `RailwayInspectionPipeline` (uses `TrackConditionEvaluator`, unused by `api.py`/`main.py`).
- **Experiment & Evaluation Scripts (`scripts/`)**
  - `scripts/run_robustness_test.py` (144 lines)
  - `scripts/run_baseline_vs_calibrated.py` (398 lines)
  - `scripts/run_day5_adaptive_experiments.py` (486 lines)
  - `scripts/test_final_pipeline.py` (171 lines)
  - `scripts/analyze_results.py` (0 bytes, empty)
- **Frontend Dashboard (`dashboard/`)**
  - `dashboard/package.json`, `dashboard/vite.config.js`, `dashboard/index.html`, `dashboard/.oxlintrc.json`, `dashboard/README.md`
  - `dashboard/src/App.jsx` (198 lines), `dashboard/src/main.jsx`, `dashboard/src/App.css` (1,527 lines), `dashboard/src/index.css` (65 lines)
  - `dashboard/src/services/api.js` (58 lines)
  - `dashboard/src/utils/formatters.js` (75 lines)
  - `dashboard/src/data/inspectionData.js` (3,164 lines — static JS snapshot of 84 batch results)
  - `dashboard/src/components/` — 17 JSX files (12 actively rendered, 5 unused/dead: `DefectDetectionPanel.jsx`, `MainInspectionView.jsx`, `PipelineProgressModal.jsx`, `TrackHealthGauge.jsx`, `WhySelfCalibration.jsx`)
  - `dashboard/public/outputs/` and `dashboard/dist/` (prebuilt bundle dated `2026-08-24`)
  - `dashboard/dashboard/` — Stray nested folder containing five 0-byte files (`App.css`, `App.jsx`, `Header.jsx`, `LiveUploadPanel.jsx`, `PipelineProgressModal.jsx`)
- **Models & Datasets**
  - `datasets/railway_dataset/` — Roboflow v19 YOLOv11 dataset (`nc: 1`, `names: ['railway-gap']`): 1,869 train, 209 valid, 84 test images + YOLO `.txt` labels, plus `datasets/Railway Crack Detection.v19i.yolov11.zip`.
  - `all_test_images/` — Untracked folder containing 2,315 files.
  - `models/railway_crack_detector/` — `args.yaml`, `results.csv` (15 epochs logged out of 50 configured), `weights/best.pt`, `weights/last.pt`.
  - `models/railway_crack_detector2/` — Incomplete training folder with no `weights/` directory.
- **Generated Outputs (`outputs/`)**
  - `outputs/calibration_tests/` (10 original/calibrated pairs + `quality_calibration_report.csv`)
  - `outputs/robustness_tests/` (121 files: 20 test images x 6 degradations + `robustness_dataset.csv`)
  - `outputs/day4_evaluation/` (3 CSVs + `baseline_vs_calibrated.png`)
  - `outputs/day5_evaluation/` (4 CSVs + 2 PNG charts)
  - `outputs/day7_integration/` (`all_test_results.csv` with 84 rows + sample report/images)
  - `outputs/live_uploads/` (72 files) and `outputs/live_inspection/` (68 `run_*` folders + 3 root files)
- **Redundant Nested Copy**
  - `Autonomous-Self-Calibrating-Railway-Track-Health-System/` — Untracked older snapshot of the project (differs in `app.py` [0 bytes], `requirements.txt`, `algorithms/health_assessor.py`, `algorithms/inspection_reliability.py`, `dashboard/src/App.jsx`, etc.).

### 1.2 Architecture, Workflow, & Tech Stack

- **Intended System Workflow (`main.py` & `api.py`):**  
  `Image Input (Upload or Dataset File)` -> `ImageQualityAssessor` -> `AdaptiveCalibrator` (enhancements + IoU detection stability check) -> `TrackDetector` (YOLO11n inference) -> `InspectionReliabilityEvaluator` -> `TrackHealthAssessor` (Severity + THI) -> `DecisionSupportSystem` -> `JSON Report + Annotated/Calibrated JPGs` -> `React Dashboard`.
- **Languages & Frameworks:** Python 3.13.5, FastAPI, Uvicorn (installed, missing from `requirements.txt`), Ultralytics YOLO11n, OpenCV (`cv2`), Pillow, NumPy, Pandas, Matplotlib; React 19.2.8, Vite 8.2.0, Recharts 3.10.1, Lucide React 1.31.0, Oxlint 1.75.0.
- **Component Inventory:**
  - **Frontend:** `dashboard/` (React SPA)
  - **Backend:** `api.py`, `main.py`, `algorithms/`, `app/`
  - **Database:** None implemented
  - **Hardware / Sensors:** None implemented

---

## 2. Feature-by-Feature Progress Analysis & Code-Level Verification

### 1. Frontend Development and User Interface
- **Status:** **Partially Completed**
- **Relevant Files:** `dashboard/src/App.jsx`, `dashboard/src/components/*.jsx`, `dashboard/src/App.css`, `dashboard/src/index.css`, `dashboard/src/utils/formatters.js`
- **Implemented:** Dark-themed control-center UI (`LIVE INSPECTION` and `HISTORY` modes), file drag-and-drop & dataset dropdown (`LiveUploadPanel.jsx`), 9-stage pipeline view (`CompletePipeline.jsx`), 4 KPI cards (`MetricCards.jsx`), semi-circular THI gauge (`HeroSection.jsx`), reliability bars (`ReliabilityPanel.jsx`), before/after calibration view (`SelfCalibrationPanel.jsx`), decision badge panel (`DecisionSupportPanel.jsx`), batch charts (`BatchOverview.jsx`), and filterable table (`InspectionHistoryTable.jsx`).
- **Issues / Incomplete / Simulated:**
  - `App.jsx` imports `DefectDetectionPanel` (line 9) but never renders it; 5 components (`DefectDetectionPanel.jsx`, `MainInspectionView.jsx`, `PipelineProgressModal.jsx`, `TrackHealthGauge.jsx`, `WhySelfCalibration.jsx`) are dead/unreferenced code.
  - `dashboard/dashboard/src/` contains 5 empty (0-byte) files.
  - `MetricCards.jsx` (line 82) tooltip claims `"BRISQUE image quality assessment"`, which is false (backend uses custom Laplacian/mean/std/median heuristics).
  - `CompletePipeline.jsx` progress animation is driven by a blind 400–450 ms `setInterval` in `App.jsx` (lines 69–71, 98–100) rather than actual backend stage events.
  - `BatchOverview.jsx` (lines 14, 17) displays `"85 FRAMES"` / `"85-image"`, whereas `summaryStats.totalInspections` in `inspectionData.js` is `84`.
- **Execution / Verification:** `npm run lint` (`oxlint`) executed during audit: passed with **0 errors and 10 warnings** (unused imports/variables and a `useEffect` missing dependency warning on `selectedInspection` in `App.jsx:59`). Live browser rendering was not executed.

### 2. Backend Development and Server Configuration
- **Status:** **Partially Completed**
- **Relevant Files:** `api.py`, `app.py`, `main.py`, `requirements.txt`
- **Implemented:** FastAPI app in `api.py` with CORS middleware, static mounts (`/outputs`, `/datasets`), `/api/health`, `/api/test-images`, and `/api/inspect` (plus `/health`, `/test-images`, `/predict` aliases), delegating to `main.run_pipeline()`.
- **Issues / Incomplete / Bugs:**
  - Duplicate server file `app.py` (which even calls `uvicorn.run("api:app", ...)` in `__main__` and overwrites shared files in `outputs/live_inspection/`).
  - `requirements.txt` omits `fastapi`, `uvicorn`, and `python-multipart` required by `api.py`, while listing unused `streamlit`.
  - `main.run_pipeline()` instantiates `TrackDetector(model_path=str(model_path))` on **every request** (lines 119–121), reloading YOLO weights from disk each time instead of caching a singleton.
  - `async def inspect_image` runs blocking CPU-heavy OpenCV + PyTorch inference directly on the async event loop without `run_in_threadpool` or background workers.
  - Hardcoded `base_url = "http://127.0.0.1:8000"` in `api.py` (lines 67, 170).
  - Unbounded disk growth: `outputs/live_uploads/` (72 files) and `outputs/live_inspection/` (68 `run_*` directories) are never cleaned up.
- **Execution / Verification:** `python -m py_compile` succeeded on `api.py`, `app.py`, and `main.py`. `test_5_images.py` and 68 `outputs/live_inspection/run_*` directories show prior runs, while an in-audit `TestClient` invocation hung/timed out in the sandbox due to Ultralytics AppData lock/initialization.

### 3. Database Configuration and Connectivity
- **Status:** **Not Started**
- **Relevant Files:** None (intended/simulated in `dashboard/src/data/inspectionData.js` and `dashboard/src/components/InspectionHistoryTable.jsx`)
- **Implemented:** None. Although `sqlalchemy` is installed in the Python environment, no database engine, connection config, ORM models, migrations, or DB queries exist anywhere in the codebase.
- **Placeholder / Dummy State:** `InspectionHistoryTable.jsx` (line 29) describes itself as `"Database of historical inspection runs"`, but reads a static 3,164-line JS file (`inspectionData.js`) generated offline from `outputs/day7_integration/all_test_results.csv` (dated `2026-08-16`). Live inspections are only written as per-run JSON files under `outputs/live_inspection/run_*/inspection_report.json` and are never indexed or queried.

### 4. Railway Track Sensor Data Collection
- **Status:** **Not Started**
- **Relevant Files:** None (synthetic test perturbation exists in `algorithms/robustness_test.py`)
- **Implemented:** None. There is no integration with cameras (RTSP/USB/CSI), accelerometers, vibration sensors, ultrasonic sensors, LiDAR, wheel encoders, GPS, serial ports, or MQTT/telemetry brokers.
- **Simulated Data:** `RobustnessTester` (`algorithms/robustness_test.py`) applies synthetic Gaussian blur, brightness shifts, low contrast, and Gaussian noise to static JPEGs. Per audit rules, synthetic/file-based test inputs do not constitute sensor/hardware integration.

### 5. Sensor Data Processing and Preprocessing
- **Status:** **Partially Completed**
- **Relevant Files:** `algorithms/image_quality.py`, `algorithms/image_enhancement.py`
- **Implemented:** `ImageQualityAssessor` measures Laplacian variance (sharpness), grayscale mean (brightness), grayscale std (contrast), and median-blur residual std (noise), producing weighted heuristic scores (0–100). `ImageEnhancer` provides brightness/contrast scaling (`cv2.convertScaleAbs`), LAB-space CLAHE, bilateral denoising, and unsharp-mask sharpening.
- **Issues / Incomplete:**
  - Image-only preprocessing; no time-series/vibration/telemetry signal filtering, alignment, or spatial calibration (no pixels-to-mm conversion).
  - Assumes 3-channel BGR `numpy.ndarray` when an array is passed directly (`cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)` in `image_quality.py:49` will crash on grayscale 2D arrays or mis-handle RGBA/RGB arrays).
  - `ImageQualityAssessor` quality thresholds (`ideal_brightness=128.0`, `ideal_contrast_std=55.0`, `sharpness_target_var=250.0`) are fixed heuristics; docstrings acknowledge they do not reflect an industry standard.

### 6. Autonomous Self-Calibration Mechanism
- **Status:** **Partially Completed**
- **Relevant Files:** `algorithms/self_calibration.py`, `algorithms/inspection_reliability.py`
- **Implemented:**
  - `SelfCalibrator` (`self_calibration.py`): Fixed-threshold selective enhancement with quality-score regression rollback.
  - `AdaptiveCalibrator` (`inspection_reliability.py`): Continuous parameter scaling (brightness target 128, dynamic CLAHE `clip_limit` 1.2–3.5, bilateral filter `d`/`sigma`, noise-inhibited sharpening when `noise_score >= 50`), IoU detection stability check (`compute_detection_stability`), and rollback if `overall_score` does not improve or `stability_score < 0.2`.
- **Issues / Bugs / Experimental Evidence:**
  - **Empirical regression in Day 5 evaluation (`outputs/day5_evaluation/day5_overall_comparison.csv`, 120 degraded images):**
    - `Baseline`: Precision `0.7284`, Recall `0.3933`, **F1 `0.5108`**
    - `Fixed-Rule` (`SelfCalibrator`): Precision `0.7083`, Recall `0.4533`, **F1 `0.5528`**
    - `Adaptive + Reliability` (`AdaptiveCalibrator` + confidence filter): Precision `0.7571`, Recall `0.3533`, **F1 `0.4818`** (worse than uncalibrated Baseline; e.g., on `gaussian_blur`, F1 fell from `0.6363` to `0.3889`).
  - **Redundant inference:** `AdaptiveCalibrator.calibrate()` runs `detector.detect()` twice (raw + calibrated, lines 121–122), and `main.py` runs `detector.detect()` a third time (line 174).
  - **Flawed stability metric:** `compute_detection_stability()` returns `0.5` when one frame has detections and the other has none (`inspection_reliability.py:160-161`), which always clears the `< 0.2` revert threshold (`line 129`), and ignores unmatched extra false positives in `calibrated_detections` (only iterates over `raw_detections`).
  - **Scope gap:** Only performs post-capture pixel filtering; no feedback loop to camera/sensor parameters (exposure, gain, shutter, focus) or geometric/extrinsic recalibration.
- **Execution / Verification:** Previously executed in `scripts/run_day5_adaptive_experiments.py` and `run_all_tests.py` (artifacts exist in `outputs/`). Not re-executed during this audit.

### 7. Track Condition Monitoring
- **Status:** **Partially Completed**
- **Relevant Files:** `algorithms/health_assessor.py`, `algorithms/track_condition.py`, `app/inspection_pipeline.py`
- **Implemented:** Two separate evaluators exist: `TrackHealthAssessor` (used by `main.py`/`api.py`) computes `thi`, `condition`, and `risk_level`; `TrackConditionEvaluator` (used by `app/inspection_pipeline.py` and `scripts/test_final_pipeline.py`) computes `track_condition_index` (`TCI`), `condition`, and `maintenance_priority`.
- **Issues / Bugs:**
  - **Duplicate conflicting logic:** `TrackHealthAssessor` (THI) and `TrackConditionEvaluator` (TCI) use completely different formulas and condition labels (`MODERATE` vs `FAIR`, `URGENT` vs `CRITICAL`).
  - **Formula bug in `TrackConditionEvaluator` (`track_condition.py:105`):** `self.w_confidence * (100.0 - confidence_score)` *reduces* TCI when detection confidence is high (even when there are 0 defects, `confidence_score = 100.0` contributes `0` instead of `20` points!). Also `crack_penalty` scales raw pixel area by `/ 100000.0`, which varies arbitrarily with image resolution.
  - **No continuous monitoring:** Operates per static image without track section IDs, milepost/GPS coordinates, or temporal degradation tracking.

### 8. Track Defect and Fault Detection
- **Status:** **Partially Completed**
- **Relevant Files:** `algorithms/track_detector.py`, `train_model.py`, `datasets/railway_dataset/data.yaml`, `models/railway_crack_detector/`
- **Implemented:** `TrackDetector` loads `models/railway_crack_detector/weights/best.pt` (YOLO11n), runs inference (`conf=0.25`), and returns bounding boxes, confidences, pixel geometry, and annotated images.
- **Issues / Incomplete:**
  - **Single-class limitation:** Trained only on `['railway-gap']` (`nc: 1` in `data.yaml`). Cannot detect cracks, missing fasteners/clips, sleeper defects, or rail alignment faults despite UI tooltips claiming `"surface defects, cracks, missing fasteners, and alignment anomalies"`.
  - **Incomplete training:** `models/railway_crack_detector/args.yaml` specifies `epochs: 50` on `device: cpu`, but `results.csv` stops at **epoch 15** (~11.4 hours elapsed), with `metrics/mAP50(B) = 0.48588` at epoch 14 and `0.38988` at epoch 15 (`mAP50-95 = 0.22459` / `0.19385`). `models/railway_crack_detector2/` has no saved weights.
  - **Broken training script:** `train_model.py` has a syntax error (`)4` on line 14) in the working directory.
  - **Moderate detection recall:** Baseline recall on degraded test sets is `0.3933` (`day5_overall_comparison.csv`).

### 9. Railway Track Health Assessment and Classification
- **Status:** **Partially Completed**
- **Relevant Files:** `algorithms/health_assessor.py`, `algorithms/decision_support.py`, `test_day6.py`
- **Implemented:** `TrackHealthAssessor` computes per-defect severity (`MINIMAL`, `LOW`, `MEDIUM`, `HIGH`) and aggregate `thi` (`EXCELLENT`, `GOOD`, `MODERATE`, `POOR`, `CRITICAL`) plus `risk_level`. `DecisionSupportSystem` maps these + `reliability_score` into recommendations (`MANUAL VERIFICATION REQUIRED`, `URGENT ENGINEERING INSPECTION`, `PRIORITIZE DETAILED INSPECTION`, `SCHEDULE DETAILED INSPECTION`, `CONTINUE ROUTINE MONITORING`).
- **Issues / Incomplete:**
  - All weights (`0.30, 0.25, 0.15, 0.15, 0.15`) and thresholds are uncalibrated prototype heuristics (`health_assessor.py:8-9`: *"NOT official railway safety limits"*).
  - Severity uses raw `area_ratio * 10000.0` without camera/rail spatial calibration, so zoom/distance changes severity.
  - When `detections` is empty (`health_assessor.py:158-163`), `thi = 0.70 * image_quality + 0.30 * reliability_score` can classify a defect-free track image with mediocre lighting as `POOR` or `MODERATE`.
- **Execution / Verification:** `python test_day6.py` executed cleanly during this audit (exit code 0), returning `THI = 33.18`, `Condition = CRITICAL`, `Risk Level = HIGH` on a single simulated `railway-gap` detection.

### 10. Real-Time Data Processing and Monitoring
- **Status:** **Not Started**
- **Relevant Files:** None (simulated UI progress in `dashboard/src/App.jsx` lines 69–71, 98–100)
- **Implemented:** None. No video stream capture (`cv2.VideoCapture`), RTSP ingestion, async worker queue, WebSockets, or SSE exist.
- **Placeholder Behaviour:** `App.jsx` simulates real-time stage progression using `setInterval(..., 450)` while waiting for a single synchronous HTTP POST, and polls `/api/health` every 5 seconds.

### 11. Frontend and Backend Integration
- **Status:** **Partially Completed**
- **Relevant Files:** `dashboard/src/services/api.js`, `dashboard/src/App.jsx`, `dashboard/src/components/LiveUploadPanel.jsx`, `api.py`
- **Implemented:** Live inspection mode fetches `/api/health`, populates the dropdown from `/api/test-images`, submits uploaded files or dataset filenames to `/api/inspect`, and renders returned `original`, `calibrated`, and `annotated` URLs plus THI/reliability/decision metrics.
- **Issues / Bugs:**
  - **Custom upload preview bug (`LiveUploadPanel.jsx:85-94`):** When `selectedFile && imagePreview` is set, `currentDisplayedImage` always resolves to `imagePreview` even *after* inspection completes and when clicking `ORIGINAL` / `CALIBRATED` / `FINAL RESULT` tabs, hiding the YOLO-annotated and calibrated backend images until the user clicks `CLEAR`.
  - **Disconnected History mode:** `BatchOverview.jsx` and `InspectionHistoryTable.jsx` read static `inspectionData.js` rather than live backend runs; clicking a history row only re-runs a dataset image by filename (which fails if the history item is not in `datasets/railway_dataset/test/images`).
  - **Ignored defect payload:** `api.py` returns `detection.defects` with `bounding_box` coordinates, but no active UI component displays individual bounding boxes or per-defect severity/confidence details (since `DefectDetectionPanel.jsx` is unused and didn't list boxes anyway).

### 12. API Development and Connectivity
- **Status:** **Partially Completed**
- **Relevant Files:** `api.py`, `app.py`, `test_5_images.py`
- **Implemented:** 3 endpoints in `api.py`: `GET /api/health` (`/health`), `GET /api/test-images` (`/test-images`), `POST /api/inspect` (`/predict`), plus static file routes `/outputs` and `/datasets`.
- **Issues / Missing:**
  - No endpoints for inspection history (`GET /api/inspections`), single report retrieval (`GET /api/inspections/{id}`), deletion, batch inspection, analytics summary, or runtime configuration.
  - No Pydantic `response_model` definitions, OpenAPI error schemas, pagination, or authentication.
  - `test_5_images.py` exists for API testing, and `outputs/live_inspection/` contains 68 prior run directories, confirming past execution; however, in-audit `TestClient` verification hung/timed out in the sandbox while initializing Ultralytics.

### 13. Data Visualization, Charts, and Dashboards
- **Status:** **Partially Completed**
- **Relevant Files:** `dashboard/src/components/HeroSection.jsx`, `MetricCards.jsx`, `ReliabilityPanel.jsx`, `SelfCalibrationPanel.jsx`, `BatchOverview.jsx`, `InspectionHistoryTable.jsx`
- **Implemented:** SVG semi-circular THI radial gauge, metric KPI cards, horizontal component progress bars, side-by-side before/after calibration thumbnails, Recharts `BarChart` (track condition distribution) and `PieChart` (risk distribution) in History mode.
- **Issues / Incomplete:**
  - `BatchOverview.jsx` charts are hardcoded to static `inspectionData.js` (`conditionDistribution`, `riskDistribution`) and never update from live inspections.
  - `qualityGainSamples` exported in `inspectionData.js` (lines 52–125) is unused by any component.
  - No time-series trend charts, calibration parameter history, or interactive bounding-box overlays on the viewport.

### 14. Alert and Notification Mechanisms
- **Status:** **Not Started**
- **Relevant Files:** `dashboard/src/components/DecisionSupportPanel.jsx` (visual status badges only)
- **Implemented:** Visual priority/risk badges (`CRITICAL`, `HIGH PRIORITY`) appear on-screen per frame, but there is no alerting subsystem—no alert queue, acknowledgment state, threshold rules, toast/audio escalation, email/SMTP, SMS, webhook, or push notification service.

### 15. Error Handling and Input Validation
- **Status:** **Partially Completed**
- **Relevant Files:** `api.py`, `main.py`, `algorithms/*.py`, `dashboard/src/components/LiveUploadPanel.jsx`, `dashboard/src/services/api.js`
- **Implemented:** Extension allowlist (`.jpg`, `.jpeg`, `.png`) in `api.py` and MIME check in `LiveUploadPanel.jsx`; 400/404/500 HTTP exceptions in `api.py`; file existence and `cv2.imread(...) is None` checks in `main.py` and `algorithms/`.
- **Issues / Security Gaps:**
  - **Path traversal vulnerability (`api.py:116`):** `target_path = DATASETS_DIR / test_image` does not canonicalize and verify `target_path.resolve().is_relative_to(DATASETS_DIR.resolve())`.
  - **Unsanitized upload filename (`api.py:106`):** `file.filename` is interpolated directly without `Path(file.filename).name` sanitization.
  - **No upload size limit or magic-byte verification:** Arbitrary large files or spoofed extensions can be uploaded.
  - **Raw exception leakage (`api.py:113, 145`):** Internal Python exception strings are returned directly in HTTP 500 `detail`.
  - **Missing `<img>` `onError` handler** in `LiveUploadPanel.jsx` and `SelfCalibrationPanel.jsx`.

### 16. Testing and Debugging
- **Status:** **Partially Completed**
- **Relevant Files:** `test_day6.py`, `test_5_images.py`, `run_all_tests.py`, `scripts/run_robustness_test.py`, `scripts/run_baseline_vs_calibrated.py`, `scripts/run_day5_adaptive_experiments.py`, `scripts/test_final_pipeline.py`, `scripts/analyze_results.py` (0 bytes)
- **Implemented:** Experimental/integration scripts generated CSVs and plots (`outputs/day4_evaluation/`, `outputs/day5_evaluation/`, `outputs/day7_integration/`). Frontend has `oxlint` configured.
- **Issues / Gaps:**
  - **No unit/automated test framework:** `pytest` is not installed in the Python environment; no `tests/` directory, no edge-case unit tests, no API contract tests with mocked inference, no frontend tests (Vitest/RTL/Playwright), and no CI pipeline.
  - `test_day6.py` relies on hardcoded dummy detections (`bbox_xyxy: [400, 300, 650, 450]`).
  - `scripts/analyze_results.py` is empty (0 bytes).
- **Execution / Verification:** During this audit, `python test_day6.py` (exit 0) and `npm run lint` (`oxlint`: 0 errors, 10 warnings) passed, and `py_compile` succeeded on all active Python modules (excluding syntax-broken `train_model.py`).

### 17. Deployment Readiness
- **Status:** **Not Started**
- **Relevant Files:** `requirements.txt`, `api.py`, `dashboard/vite.config.js`, `dashboard/dist/`
- **Implemented:** Local Vite dev/build scripts and local `uvicorn` dev runner (`reload=True`, `127.0.0.1:8000`).
- **Issues / Missing:**
  - No `Dockerfile`, `docker-compose.yml`, `.env.example`, process manager/systemd config, or production ASGI command (multi-worker considerations).
  - Incomplete `requirements.txt` (missing `fastapi`, `uvicorn`, `python-multipart`, `pydantic`).
  - Hardcoded `http://127.0.0.1:8000` in `api.py` and `dashboard/dist/` fallback.
  - Invalid CORS combination in `api.py` (`allow_origins=["*"]` with `allow_credentials=True`).
  - Repository hygiene issues: duplicate `Autonomous-Self-Calibrating-Railway-Track-Health-System/` directory, 2,315 untracked files in `all_test_images/`, 0-byte files in `dashboard/dashboard/`, root `package-lock.json`, uncommitted edits, and broken `train_model.py`.

---

## 3. Overall Progress Report

| S.No | Project Component | Current Status | Work Completed | Remaining Work |
|---|---|---|---|---|
| 1 | Frontend development and user interface | Partially Completed | React 19 + Vite UI built (`Header`, `LiveUploadPanel`, `CompletePipeline`, `MetricCards`, `HeroSection`, `ReliabilityPanel`, `SelfCalibrationPanel`, `DecisionSupportPanel`, `BatchOverview`, `InspectionHistoryTable`); `oxlint` passes (0 errors). | Fix custom-upload preview override bug; remove 5 dead components & empty `dashboard/dashboard/`; fix misleading BRISQUE/`85 FRAMES` copy; connect live defect list & history; add settings/alerts UI. |
| 2 | Backend development and server configuration | Partially Completed | `api.py` FastAPI server with `/api/health`, `/api/test-images`, `/api/inspect`, CORS, static file mounts; `main.py` 7-step CLI pipeline. | Remove duplicate `app.py`; cache `TrackDetector` model in memory instead of reloading per request; offload sync inference from async loop; fix `requirements.txt`; add cleanup/retention for `outputs/`. |
| 3 | Database configuration and connectivity | Not Started | None (static `inspectionData.js` used as a mock history store). | Design DB schema (SQLite/PostgreSQL), add SQLAlchemy models & migrations, persist inspection runs/defects/telemetry, and query history/analytics from DB. |
| 4 | Railway track sensor data collection | Not Started | None (only static image files and OpenCV synthetic degradation simulator `RobustnessTester`). | Implement camera/RTSP video acquisition and physical sensor adapters (vibration/IMU/ultrasonic/GPS/encoder) or edge ingestion interface. |
| 5 | Sensor data processing and preprocessing | Partially Completed | `ImageQualityAssessor` (sharpness, brightness, contrast, noise) and `ImageEnhancer` (brightness, CLAHE, bilateral denoise, unsharp mask). | Add non-visual sensor signal preprocessing, spatial/camera pixel-to-mm calibration, and safe handling for non-BGR/corrupt image arrays. |
| 6 | Autonomous self-calibration mechanism | Partially Completed | `SelfCalibrator` (fixed-rule) and `AdaptiveCalibrator` (continuous tuning + IoU stability + revert) + `InspectionReliabilityEvaluator` implemented & benchmarked. | Fix `Adaptive + Reliability` F1 regression (`0.4818` vs Baseline `0.5108` & Fixed-Rule `0.5528`), remove triple YOLO inference per image, fix `compute_detection_stability`, add sensor/camera feedback loop. |
| 7 | Track condition monitoring | Partially Completed | `TrackHealthAssessor` (THI) and `TrackConditionEvaluator` (TCI) implemented. | Reconcile/deprecate conflicting `TrackConditionEvaluator` (`app/inspection_pipeline.py`) bug, validate weights against domain limits, add spatial/temporal section tracking. |
| 8 | Track defect and fault detection | Partially Completed | `TrackDetector` wraps trained YOLO11n (`best.pt`) for `railway-gap` detection and pixel geometry extraction. | Fix syntax error in `train_model.py`, complete full training (stopped at 15/50 epochs, `mAP50=0.39–0.49`), expand dataset/classes beyond single class `railway-gap`, improve recall (`0.3933`). |
| 9 | Railway track health assessment and classification | Partially Completed | Defect severity, THI (0–100), condition/risk tiers, and `DecisionSupportSystem` recommendations implemented; `test_day6.py` passes. | Calibrate heuristic weights & area scaling with physical measurements, fix 0-defect THI dependency on image quality, validate against expert labels. |
| 10 | Real-time data processing and monitoring | Not Started | None (only simulated 450ms frontend stage timer and 5s health polling). | Implement live frame/stream ingestion, async queue/worker pipeline, WebSocket/SSE live telemetry push, and CPU/GPU inference optimization. |
| 11 | Frontend and backend integration | Partially Completed | `api.js` integrates Live mode with `/api/health`, `/api/test-images`, and `/api/inspect`. | Fix custom-upload tab preview bug, connect History & Analytics tabs to real backend APIs, render `detection.defects` boxes/details, remove hardcoded `127.0.0.1:8000` assumptions. |
| 12 | API development and connectivity | Partially Completed | 3 REST endpoints (`/api/health`, `/api/test-images`, `/api/inspect`) + `/outputs` & `/datasets` static mounts. | Add `/api/inspections` (CRUD/pagination), `/api/analytics`, `/api/batch`, Pydantic `response_model`s, auth, and verify live `TestClient` execution outside sandbox lock. |
| 13 | Data visualization, charts, and dashboards | Partially Completed | THI gauge, metric cards, reliability bars, calibration before/after viewer, Recharts bar & pie charts (static). | Wire charts to live/DB data, implement time-series quality/THI trend charts (replace unused `qualityGainSamples`), render bounding-box inspection overlay/table. |
| 14 | Alert and notification mechanisms | Not Started | Visual priority/risk badges only (`DecisionSupportPanel.jsx`). | Implement alert rule engine, alert persistence/acknowledgment, UI notifications, and external dispatch (email/webhook/SMS). |
| 15 | Error handling and input validation | Partially Completed | Extension checks, 400/404/500 responses, `cv2.imread` null checks, frontend MIME validation. | Fix `test_image` path traversal (`api.py:116`), sanitize `file.filename`, add max upload size & magic-byte checks, hide internal trace/exception text, add `<img>` `onError` handlers. |
| 16 | Testing and debugging | Partially Completed | `test_day6.py` (passed in audit), `oxlint` (0 errors), `run_all_tests.py`, `test_5_images.py`, Day 4/5 evaluation scripts. | Install/configure `pytest`, write unit & mocked API integration tests, add frontend tests (Vitest/Playwright), populate `analyze_results.py`, verify `/api/inspect` under CI. |
| 17 | Deployment readiness | Not Started | Local Vite build (`dashboard/dist/`) and local `uvicorn` dev command. | Complete `requirements.txt`, add `.env` config, Docker/Compose, production ASGI server, CORS hardening, and clean up duplicate/untracked repo clutter. |

### 3.1 Completion Percentage Estimates & Calculation Methodology

To avoid inflated estimates, scores are evaluated against the full scope of the project title (**"Autonomous Self-Calibrating Railway Track Health Monitoring System"**) rather than just an offline single-image prototype:

| Domain | Estimated Completion | Basis of Calculation |
|---|---|---|
| **Frontend Development** | **55%** | Core Live UI & styling (~75%) + static History charts (~40%) − missing live DB history, bounding-box/defect UI, alert/stream views, tests, and active preview bug (~−20%). |
| **Backend Development** | **45%** | Core Python CV/assessment modules (~65%) + 3 basic FastAPI endpoints (~50%), heavily offset by 0% database persistence, 0% real-time streaming, 0% alerting, missing model caching, missing `requirements.txt` deps, and security/validation gaps. |
| **Hardware / Sensor Integration** | **0%** | Zero physical sensor, camera stream, or telemetry code exists. OpenCV synthetic perturbations (`RobustnessTester`) and static Roboflow JPEGs are excluded per audit rules. |
| **Self-Calibration** | **50%** | `SelfCalibrator`, `AdaptiveCalibrator`, and `InspectionReliabilityEvaluator` are implemented and evaluated (~75% prototype), but Day 5 F1 regressed (`0.4818` vs `0.5108` baseline), inference runs 3x per image, stability scoring is flawed, and hardware/camera feedback is absent. |
| **Testing** | **25%** | Batch/experimental scripts (`run_all_tests.py`, Day 4/5 scripts, `test_5_images.py`, `test_day6.py`) and `oxlint` exist, but there is no `pytest` unit test suite, no frontend tests, no CI, and `test_day6.py` uses simulated detections. |
| **Overall Project Completion** | **35%** | Weighted composite: Core ML/Health Engine `60% × 0.20 (12.0%)` + Self-Calibration `50% × 0.15 (7.5%)` + Backend/API/DB/Security `25% × 0.20 (5.0%)` + Frontend/Viz `55% × 0.15 (8.25%)` + Hardware/Real-Time `0% × 0.15 (0.0%)` + Testing/Deployment `12.5% × 0.15 (1.88%)` = **34.6% (~35%)**. |

---

## 4. Missing Work and Priority

### High Priority (Essential Missing Functionality & Critical Fixes)
1. **Fix `AdaptiveCalibrator` F1 Regression & Triple-Inference Bottleneck** (`algorithms/inspection_reliability.py`, `main.py`, `scripts/run_day5_adaptive_experiments.py`) — Resolve why `Adaptive + Reliability` drops F1 below Baseline (`0.4818` vs `0.5108`), fix `compute_detection_stability()` edge cases, and cache `TrackDetector` in `api.py` so YOLO runs once (or twice when comparing) instead of reloading weights per request and running 3x.
2. **Backend Security, Validation & Dependency Fixes** (`api.py`, `requirements.txt`, `train_model.py`) — Fix path traversal on `test_image`, sanitize upload filenames, add file-size/magic-byte checks, offload sync inference off the `async` loop, fix `requirements.txt` (`fastapi`, `uvicorn`, `python-multipart`), and fix syntax error in `train_model.py`.
3. **Database Persistence & History APIs** (New `db/` layer + `api.py`) — Replace static `inspectionData.js` dependency with SQLite/PostgreSQL + SQLAlchemy persistence for inspection runs, detections, calibration ops, and `GET /api/inspections` + `GET /api/analytics` endpoints.
4. **Complete YOLO Model Training & Multi-Defect Expansion** (`train_model.py`, `datasets/`, `models/`) — Finish 50+ epoch training on GPU (currently stopped at epoch 15, `mAP50=0.39–0.49`) and expand dataset/classes beyond `railway-gap` if multi-defect detection is required.
5. **Fix Frontend–Backend Integration Bugs** (`dashboard/src/components/LiveUploadPanel.jsx`, `InspectionHistoryTable.jsx`, `BatchOverview.jsx`) — Fix `currentDisplayedImage` hiding `CALIBRATED`/`FINAL RESULT` after custom file upload, wire History & Analytics to backend DB APIs, and display per-defect bounding boxes/confidences.

### Medium Priority (Important Improvements & Integrations)
6. **Real-Time Stream / Video Inspection Pipeline** — Add OpenCV/RTSP video frame ingestion, frame sampling, background worker queue, and WebSocket/SSE streaming to the dashboard (replacing the fake `setInterval` progress bar).
7. **Alerting & Notification System** — Add configurable THI/severity alert rules, persistent alert records with acknowledgment workflow, and external dispatch (email/webhook).
8. **Hardware / Sensor Ingestion Abstraction** — Build sensor adapter interfaces (camera trigger, GPS/milepost tagging, vibration/IMU telemetry fusion) and spatial pixel-to-mm calibration for physical defect sizing.
9. **Automated Test Suite** — Set up `pytest` unit tests (image quality, calibration invariants, health formulas, API security/validation with mocked YOLO) and frontend Vitest/Playwright tests.
10. **Codebase Consolidation & Cleanup** — Remove `Autonomous-Self-Calibrating-Railway-Track-Health-System/`, `dashboard/dashboard/`, `app.py`, unused components, root `package-lock.json`, and reconcile `TrackHealthAssessor` vs `TrackConditionEvaluator`.

### Low Priority (Optional Enhancements & Polishing)
11. **Deployment Packaging** — Add `Dockerfile`, `docker-compose.yml`, `.env.example`, configurable `VITE_API_URL`, and retention/cleanup cron for `outputs/`.
12. **UI/UX & Telemetry Polish** — Render interactive bounding-box overlays, utilize time-series quality gain charts, clean up the 10 `oxlint` warnings, and update inaccurate UI tooltip copy (remove `"BRISQUE"` and `"85 FRAMES"` mismatches).

### Task Dependencies
- **Task 1 (Calibration/Detector fixes) & Task 2 (Backend security/deps)** must precede **Task 3 (Database/APIs)** and **Task 6 (Real-time streaming)** so persisted data and streaming pipelines use fast, accurate, non-blocking inference.
- **Task 3 (Database & History APIs)** must precede **Task 5 (Frontend History integration)** and **Task 7 (Alert persistence)**.
- **Task 8 (Hardware/Sensor adapters & spatial calibration)** feeds physical coordinates/units into **Task 9 (calibrated THI/severity)** and **Task 6 (Real-time monitoring)**.
- **Task 9 (Automated testing)** should accompany Tasks 1–7, followed by **Task 11 (Deployment packaging)**.

---

## 5. Technical Issues and Recommendations

| Category | Observed Issue | Location | Recommendation |
|---|---|---|---|
| **Calibration Regression** | `Adaptive + Reliability` F1 (`0.4818`) underperforms `Baseline` (`0.5108`) and `Fixed-Rule` (`0.5528`), especially on `gaussian_blur` (`0.3889` vs `0.6363`). | `algorithms/inspection_reliability.py`, `scripts/run_day5_adaptive_experiments.py:255-257` | Decouple reliability scoring from hard confidence filtering, tune sharpening/deblurring parameters on blurred frames, and benchmark per-degradation before enabling auto-filtering. |
| **Performance Bottleneck** | `TrackDetector` reloads YOLO `.pt` weights on every HTTP request; `AdaptiveCalibrator` + `main.py` run YOLO 3x per image; `async def` blocks event loop. | `main.py:119-175`, `api.py:83-141` | Load `TrackDetector` once at FastAPI startup (`lifespan`), reuse raw/calibrated detections without re-running step 4, and execute inference in a worker thread (`run_in_threadpool`). |
| **Security Vulnerabilities** | `test_image` allows path traversal (`DATASETS_DIR / test_image`); unsanitized `file.filename`; no upload size limit or magic-byte check; raw exceptions leaked in HTTP 500; invalid `allow_origins=["*"]` + `allow_credentials=True`. | `api.py:31-37, 97-146` | Enforce `.resolve().is_relative_to(DATASETS_DIR.resolve())`, use UUID-only filenames, validate image bytes via PIL/magic header + max MB limit, sanitize error messages, and restrict CORS origins via env vars. |
| **Frontend State Bug** | Uploading a custom file locks `currentDisplayedImage` to local `imagePreview`, preventing `CALIBRATED` and `FINAL RESULT` views until `CLEAR` is clicked. | `dashboard/src/components/LiveUploadPanel.jsx:85-94` | Once `activeInspection` updates for the submitted file (or when `activeTab !== 'ORIGINAL'`), prefer `activeInspection.image_urls[...]` over `imagePreview`. |
| **Database & History Gap** | History & Analytics UI reads static 84-row JS file (`inspectionData.js`); live runs write isolated JSONs that are never queried. | `dashboard/src/data/inspectionData.js`, `BatchOverview.jsx`, `InspectionHistoryTable.jsx` | Add SQLite/PostgreSQL persistence via SQLAlchemy and expose paginated `/api/inspections` and `/api/analytics` endpoints. |
| **Conflicting Scorers** | Two incompatible health calculators exist (`TrackHealthAssessor` vs `TrackConditionEvaluator`), and `TrackConditionEvaluator` penalizes high confidence (`100 - confidence_score`). | `algorithms/health_assessor.py`, `algorithms/track_condition.py:105`, `app/inspection_pipeline.py` | Standardize on `TrackHealthAssessor` + `DecisionSupportSystem` and deprecate/remove `track_condition.py` or fix its confidence formula. |
| **Model & Script Defects** | `train_model.py` has syntax error `)4`; `railway_crack_detector` stopped at 15/50 epochs (`mAP50=0.39`); single class `railway-gap` only. | `train_model.py:14`, `models/railway_crack_detector/results.csv`, `datasets/railway_dataset/data.yaml` | Fix `train_model.py`, complete GPU training for 50+ epochs, and augment dataset with additional defect classes if required. |
| **Missing Dependencies & Clutter** | `requirements.txt` lacks `fastapi`, `uvicorn`, `python-multipart` and lists unused `streamlit`; duplicate `app.py`, `Autonomous-Self-Calibrating-Railway-Track-Health-System/`, 0-byte files (`scripts/analyze_results.py`, `dashboard/dashboard/`), root `package-lock.json`. | `requirements.txt`, `app.py`, repo root | Update `requirements.txt` (pin versions), consolidate to `api.py`, archive/remove duplicate directories and 0-byte files. |
| **Misleading UI Labels** | Tooltip states `"BRISQUE"`, `BatchOverview` states `"85 FRAMES"` (actually 84), `CompletePipeline` fakes stage progress with `setInterval`. | `MetricCards.jsx:82`, `BatchOverview.jsx:14,17`, `App.jsx:69-71` | Update copy to match actual metrics and counts; drive pipeline progress from backend SSE/WebSocket events or show an honest indeterminate state. |

---

## 6. Step-by-Step Development Roadmap

This roadmap preserves the working `algorithms/` modules, `main.py`, `api.py`, and active `dashboard/src/components/` while systematically closing gaps:

1. **Phase 1 — Stabilize & Clean Existing Codebase (Preserve Working Core)**
   - Fix syntax error in `train_model.py`; remove/archive `app.py`, `Autonomous-Self-Calibrating-Railway-Track-Health-System/`, `dashboard/dashboard/`, root `package-lock.json`, and unused frontend components.
   - Update `requirements.txt` with `fastapi`, `uvicorn`, `python-multipart`, `sqlalchemy`, `pytest`, and clean up the 10 `oxlint` warnings.
2. **Phase 2 — Optimize & Harden Backend + Self-Calibration**
   - Cache `TrackDetector` at FastAPI startup in `api.py`; eliminate triple YOLO inference per image; offload sync pipeline execution via `run_in_threadpool`.
   - Fix security issues in `api.py` (path traversal, filename sanitization, byte/size validation, error sanitization, env-based `base_url`/CORS).
   - Debug and retune `AdaptiveCalibrator` + `InspectionReliabilityEvaluator` so F1 improves over both `Baseline` and `Fixed-Rule` across all 6 degradation categories.
3. **Phase 3 — Model Completion & Physical Calibration**
   - Retrain YOLO11n (or YOLO11s) for full 50+ epochs on GPU using `train_model.py`; evaluate test `mAP50` and recall.
   - Add optional camera/spatial calibration config (mm/pixel) so `TrackHealthAssessor` severity reflects physical defect dimensions.
4. **Phase 4 — Database Persistence & Full REST API**
   - Add SQLite (upgradeable to PostgreSQL) via SQLAlchemy (`inspections`, `defects`, `alerts` tables).
   - Persist every `/api/inspect` run and expose `GET /api/inspections`, `GET /api/inspections/{id}`, `GET /api/analytics`, and retention cleanup for `outputs/`.
5. **Phase 5 — Frontend Integration & Visualization Fixes**
   - Fix `LiveUploadPanel.jsx` preview bug so `CALIBRATED` and `FINAL RESULT` tabs display backend images after custom uploads.
   - Connect `BatchOverview.jsx` and `InspectionHistoryTable.jsx` to `/api/analytics` and `/api/inspections` instead of static `inspectionData.js`.
   - Render `detection.defects` bounding-box list/overlay and time-series THI/quality trend charts.
6. **Phase 6 — Real-Time Monitoring, Hardware Sensors & Alerting**
   - Implement camera/RTSP stream ingestion and sensor adapter interfaces (GPS/milepost, vibration/IMU) with a background worker + WebSocket/SSE updates to the React UI.
   - Add an alert rule engine + notification dispatcher (UI alert center + email/webhook).
7. **Phase 7 — Automated Testing & Deployment Packaging**
   - Add `pytest` unit/API integration tests (mocking YOLO for fast CI) and frontend Vitest/Playwright tests.
   - Add `.env.example`, `Dockerfile`, `docker-compose.yml`, and production build/serving verification.

