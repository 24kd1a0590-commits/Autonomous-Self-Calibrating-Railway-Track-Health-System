# SELF-CALIBRATION & YOLO INFERENCE INVESTIGATION

**Investigation Date:** 2026-11-29  
**Project:** Autonomous Self-Calibrating Railway Track Health Monitoring System  
**Scope:** Read-only code audit and controlled in-memory reproduction/decomposition of [algorithms/self_calibration.py](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/self_calibration.py), [algorithms/inspection_reliability.py](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/inspection_reliability.py), [algorithms/track_detector.py](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/track_detector.py), [algorithms/health_assessor.py](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/health_assessor.py), [algorithms/track_condition.py](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/track_condition.py), [main.py](file:///e:/Tinkering/Railway_Track_Health_System/main.py), [api.py](file:///e:/Tinkering/Railway_Track_Health_System/api.py), [app/inspection_pipeline.py](file:///e:/Tinkering/Railway_Track_Health_System/app/inspection_pipeline.py), [scripts/run_day5_adaptive_experiments.py](file:///e:/Tinkering/Railway_Track_Health_System/scripts/run_day5_adaptive_experiments.py), and [outputs/day5_evaluation/](file:///e:/Tinkering/Railway_Track_Health_System/outputs/day5_evaluation/day5_overall_comparison.csv).

---

## 1. Existing Implementation & End-to-End Data Flow

### 1.1 Production API & CLI Pipeline ([api.py](file:///e:/Tinkering/Railway_Track_Health_System/api.py) -> [main.py](file:///e:/Tinkering/Railway_Track_Health_System/main.py))

1. **Request Ingestion ([api.py:81-146](file:///e:/Tinkering/Railway_Track_Health_System/api.py#L81-L146)):**
   `POST /api/inspect` saves an uploaded image or copies a dataset image into `outputs/live_uploads/`, then calls `main.run_pipeline(image_path, DEFAULT_MODEL, run_output_dir)`.
2. **Quality Assessment ([main.py:101-103](file:///e:/Tinkering/Railway_Track_Health_System/main.py#L101-L103), [algorithms/image_quality.py:26-103](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/image_quality.py#L26-L103)):**
   `ImageQualityAssessor.evaluate()` computes 4 heuristic metrics on grayscale:
   - `sharpness_score = clip((Laplacian_var / 250.0) * 100, 0, 100)` (weight `0.35`)
   - `contrast_score = clip((gray_std / 55.0) * 100, 0, 100)` (weight `0.30`)
   - `brightness_score = clip(100 - (|mean - 128.0| / 128.0) * 100, 0, 100)` (weight `0.20`)
   - `noise_score = clip(100 - (median_residual_std / 15.0) * 100, 0, 100)` (weight `0.15`)
3. **Model Instantiation ([main.py:119-121](file:///e:/Tinkering/Railway_Track_Health_System/main.py#L119-L121), [algorithms/track_detector.py:14-20](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/track_detector.py#L14-L20)):**
   `TrackDetector(model_path=str(model_path))` loads `YOLO("models/railway_crack_detector/weights/best.pt")` from disk **inside `run_pipeline()` on every single invocation** (`conf_threshold = 0.25`).
4. **Adaptive Self-Calibration ([main.py:123-130](file:///e:/Tinkering/Railway_Track_Health_System/main.py#L123-L130), [algorithms/inspection_reliability.py:50-150](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/inspection_reliability.py#L50-L150)):**
   `AdaptiveCalibrator.calibrate(image, detector=detector)`:
   - Applies continuous-parameter enhancements when sub-threshold:
     - `brightness_score < 70.0`: `adjust_brightness_contrast(..., target_mean=128.0)` (`alpha` clamped to `[0.6, 1.8]`)
     - `contrast_score < 70.0`: `apply_clahe(..., clip_limit=clip(1.5 + (70 - score)/25, 1.2, 3.5))`
     - `noise_score < 65.0`: `cv2.bilateralFilter(..., d=5 or 7, sigma=clip(35 + (65 - score)*1.2, 35, 80))`
     - `sharpness_score < 70.0 and noise_score >= 50.0`: `apply_sharpening(..., amount=clip(0.3 + (70 - score)/100, 0.2, 0.7))`
   - Evaluates post-calibration quality (`final_eval`).
   - Runs **YOLO Inference #1** on `img` (`raw_dets`) and **YOLO Inference #2** on `current_img` (`cal_dets`) to compute `stability_score` (`compute_detection_stability`).
   - Reverts to `img` if `not improved` or `stability_score < 0.2`.
   - **Discards `raw_dets` and `cal_dets`**, returning only metadata + `calibrated_image`.
5. **Post-Calibration Detection ([main.py:174-178](file:///e:/Tinkering/Railway_Track_Health_System/main.py#L174-L178)):**
   Runs **YOLO Inference #3**: `detector.detect(calibrated_image)`.
6. **Inspection Reliability ([main.py:201-226](file:///e:/Tinkering/Railway_Track_Health_System/main.py#L201-L226), [algorithms/inspection_reliability.py:197-277](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/inspection_reliability.py#L197-L277)):**
   `InspectionReliabilityEvaluator.evaluate_reliability()` computes a 0–100 score:
   - `0.35 * quality_after`
   - `+ 0.20 * clip(50.0 + (quality_after - quality_before) * 2.5, 0, 100)`
   - `+ 0.25 * clip(stability_score * 100, 0, 100)`
   - `+ 0.20 * (mean_conf * 100 if detections else 50.0)`
   - `- penalty` (`(40 - noise_score)*0.5` if `noise_score < 40`, plus `(30 - sharpness_score)*0.5` if `sharpness_score < 30`)
   - Status: `HIGH` (`>= 75`, trustworthy), `MODERATE` (`>= 50`, trustworthy), `LOW / UNTRUSTWORTHY` (`< 50`).
7. **Health Assessment & Decision Support ([main.py:246-289](file:///e:/Tinkering/Railway_Track_Health_System/main.py#L246-L289), [algorithms/health_assessor.py](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/health_assessor.py), [algorithms/decision_support.py](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/decision_support.py)):**
   `TrackHealthAssessor` calculates per-defect severity and Track Health Index (`thi`); `DecisionSupportSystem` outputs action/priority (forcing `MANUAL VERIFICATION REQUIRED` if `reliability_score < 50`).

### 1.2 Parallel / Divergent Modules Found

- **Fixed-Rule Calibrator ([algorithms/self_calibration.py](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/self_calibration.py)):** Uses fixed thresholds (`< 65.0` brightness/contrast/sharpness, `< 60.0` noise, fixed `clip_limit=2.0`, `d=5, sigma=25.0`, `amount=0.7`) and no `detector` stability check.
- **Duplicate Condition Scorer ([algorithms/track_condition.py](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/track_condition.py), used only by [app/inspection_pipeline.py](file:///e:/Tinkering/Railway_Track_Health_System/app/inspection_pipeline.py)):** Computes a different index (`TCI`) with an inverted confidence term at line 105: `self.w_confidence * (100.0 - confidence_score)`, which penalizes high detection confidence (and penalizes 0-defect frames because `confidence_score = 100.0` contributes `0` instead of `20`). It is not used by `main.py`, `api.py`, or Day 4/5 evaluations.

---

## 2. Investigation of the F1 Score Regression (`0.4818` vs `0.5528` vs `0.5108`)

### 2.1 Evaluation Dataset & Consistency Check

- **Manifest ([outputs/robustness_tests/robustness_dataset.csv](file:///e:/Tinkering/Railway_Track_Health_System/outputs/robustness_tests/robustness_dataset.csv)):** 120 degraded images derived from **20 unique test images** (`datasets/railway_dataset/test/images/`) × **6 synthetic degradations** (`gaussian_blur`, `low_brightness`, `high_brightness`, `low_contrast`, `gaussian_noise`, `combined`).
- **Ground Truth Labels:** 25 `railway-gap` boxes across the 20 source images (1 image has 0 GT boxes, 14 have 1, 4 have 2, 1 has 3), totaling **150 GT boxes across 120 images**.
- **Consistency & Data Leakage Check:** All three pipelines in [scripts/run_day5_adaptive_experiments.py](file:///e:/Tinkering/Railway_Track_Health_System/scripts/run_day5_adaptive_experiments.py) were evaluated on the exact same 120 images, identical GT labels, `conf=0.25`, and `IoU >= 0.5`. No train/test data leakage was found. However, **there IS an experimental methodology inconsistency between Exp A/B and Exp C**:
  - Exp A (`Baseline`) and Exp B (`Fixed-Rule`) kept all YOLO predictions (`conf >= 0.25`).
  - Exp C (`Adaptive + Reliability`) introduced an ad-hoc post-detection confidence filter (`scripts/run_day5_adaptive_experiments.py:252-259`) that **does not exist in [main.py](file:///e:/Tinkering/Railway_Track_Health_System/main.py) or [api.py](file:///e:/Tinkering/Railway_Track_Health_System/api.py)**, and never separated `AdaptiveCalibrator` alone from the reliability confidence filter.

### 2.2 Isolating the Cause: Measured 4-Way Decomposition

To separate the effect of `AdaptiveCalibrator` from the reliability confidence filter, we executed a read-only, in-memory 4-way benchmark on the exact same 120 images from `robustness_dataset.csv`:

1. **Baseline** (no calibration)
2. **Fixed-Rule** (`SelfCalibrator`)
3. **Adaptive (Unfiltered)** (`AdaptiveCalibrator` alone, keeping all `conf >= 0.25` detections just like `main.py`)
4. **Adaptive + Reliability** (`AdaptiveCalibrator` + Day 5 filter from `run_day5_adaptive_experiments.py:255-257`)

**Measured Overall Results (120 images, 150 GT boxes):**

| Pipeline | TP | FP | FN | Precision | Recall | F1 Score | Mean Latency (ms/img) |
|---|---:|---:|---:|---:|---:|---:|---:|
| 1. Baseline | 59 | 22 | 91 | 0.7284 | 0.3933 | 0.5108 | 225.7 |
| 2. Fixed-Rule | 68 | 28 | 82 | 0.7083 | 0.4533 | 0.5528 | 651.5 |
| 3. **Adaptive (Unfiltered)** | **73** | **28** | **77** | **0.7228** | **0.4867** | **0.5817** | 1217.2 |
| 4. Adaptive + Reliability | 53 | 17 | 97 | 0.7571 | 0.3533 | 0.4818 | 1217.5 |

*(Note: Pipelines 1, 2, and 4 reproduced [day5_overall_comparison.csv](file:///e:/Tinkering/Railway_Track_Health_System/outputs/day5_evaluation/day5_overall_comparison.csv) to all 4 decimal places.)*

### 2.3 Root Causes Proven by Code & Measurements

#### Root Cause 1 (Primary — −0.0999 F1 Crash): Aggressive Post-Detection Confidence Filtering on Low-Confidence Model Outputs
In [scripts/run_day5_adaptive_experiments.py:252-259](file:///e:/Tinkering/Railway_Track_Health_System/scripts/run_day5_adaptive_experiments.py#L252-L259):
```python
if not is_trustworthy or r_score < 60.0:
    if det["confidence"] >= 0.33:
        filtered_preds_c.append(det)
```
- **Why this destroys Recall:** The trained YOLO11n model ([results.csv](file:///e:/Tinkering/Railway_Track_Health_System/models/railway_crack_detector/results.csv)) stopped at epoch 15/50 (`mAP50 = 0.39–0.49`) and emits most of its valid detections in the `[0.25, 0.33)` confidence band:
  - In `Baseline`: **36 of 59 True Positives (61.0%)** have `confidence < 0.33` (`TP=36, FP=17` below `0.33` vs `TP=23, FP=5` at `>= 0.33`).
  - In `Fixed-Rule`: **32 of 68 True Positives (47.1%)** have `confidence < 0.33` (`TP=32, FP=24` below `0.33` vs `TP=36, FP=4` at `>= 0.33`).
- **How often the filter triggered ([day5_reliability_metrics.csv](file:///e:/Tinkering/Railway_Track_Health_System/outputs/day5_evaluation/day5_reliability_metrics.csv)):** **42 out of 120 images (35.0%)** had `reliability_score < 60.0` (including **18 of 20 `gaussian_blur` images**, `8/20` `low_contrast`, `6/20` `gaussian_noise`, `5/20` `low_brightness`, `5/20` `combined`).
- **Net Effect (`Adaptive Unfiltered` -> `Adaptive + Reliability`):** Filtering removed **11 False Positives** (`28 -> 17`) at the cost of **20 True Positives** (`73 -> 53`), crashing Recall from `0.4867` to `0.3533` and F1 from **`0.5817` to `0.4818`**. On `gaussian_blur` alone, F1 collapsed from `0.6222` to **`0.3889`** (`TP: 14 -> 7`).

#### Root Cause 2 (Reliability Coupling): Reliability Score Penalizes Unrecoverable Blur & Low-Confidence Models
In [algorithms/inspection_reliability.py:217-253](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/inspection_reliability.py#L217-L253):
- On `gaussian_blur`, unsharp masking cannot recover high frequencies lost to a `15x15, sigma=3.0` Gaussian blur (`mean quality_before = 58.07 -> quality_after = 61.83`, `delta_q = +3.75`).
- `InspectionReliabilityEvaluator` gives `q_comp = 61.83` (`0.35` weight), `gain_comp ~ 59.4` (`0.20` weight), `conf_comp ~ 32–50` (`0.20` weight), and subtracts up to `15` points of `sharpness_score < 30` penalty. Consequently, `gaussian_blur` averages `reliability_score = 54.16` even though `stability_score = 0.97` and `Adaptive (Unfiltered)` still detects `14/25` GTs.
- Using `reliability_score < 60` to suppress detections conflates *image quality metadata* with *detector confidence pruning*.

#### Root Cause 3 (Secondary — `high_brightness` Degradation): Over-Aggressive Bilateral Denoising & Thresholds in `AdaptiveCalibrator`
Per-degradation breakdown shows `Adaptive (Unfiltered)` outperformed or tied `Baseline` and `Fixed-Rule` in 5 of 6 categories (`combined` F1 `0.4118`, `low_contrast` `0.5641`, `low_brightness` `0.6818`, `gaussian_noise` `0.6383`, `gaussian_blur` `0.6222`), **except `high_brightness`**:
- `high_brightness`: Baseline `0.5455` (`TP=12, FP=7`), Fixed-Rule `0.5714` (`TP=12, FP=5`), `Adaptive (Unfiltered)` **`0.5238`** (`TP=11, FP=6`).
- Why: `AdaptiveCalibrator` sets a higher noise trigger (`noise_score < 65.0` vs `60.0` in `SelfCalibrator`) and uses `d=7, sigmaColor=sigmaSpace=80.0` (vs `d=5, sigma=25.0` in `SelfCalibrator`). Measured on `high_brightness` samples (e.g., `398024305_888098062432239`), `AdaptiveCalibrator` ran `Adaptive Denoising (d=7, sigma=80.0)`, which boosts the pixel-smoothness `noise_score` (`83.75` vs `81.35`) while blurring thin `railway-gap` edge gradients.

#### Root Cause 4 (Logic & Stability Bugs in `AdaptiveCalibrator`)
1. **Missing no-op guard on revert ([inspection_reliability.py:129](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/inspection_reliability.py#L129)):** Unlike `SelfCalibrator` ([self_calibration.py:95](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/self_calibration.py#L95)), `AdaptiveCalibrator` omits `operations_applied[0] != "None (Quality Optimal)"`. When an image is optimal (`improved == False` because scores are equal), it logs `"None (Quality Optimal) | Reverted to Original (Score/Stability Insufficient)"`.
2. **Asymmetric `compute_detection_stability()` ([inspection_reliability.py:153-174](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/inspection_reliability.py#L153-L174)):**
   - Returns `0.5` when one frame has detections and the other has none (`line 161`), so `stability_score < 0.2` never triggers a revert when calibration erases all detections or hallucinates new ones.
   - Loops only over `raw_detections`, so extra false-positive boxes introduced in `calibrated_detections` do not lower `stability_score` at all.

---

## 3. Investigation of Repeated YOLO Inference & Weight Reloading

### 3.1 Why YOLO Executes 3 Times Per Image

| Call # | Location | Input Image | Purpose |
|---:|---|---|---|
| **1** | `AdaptiveCalibrator.calibrate()` ([inspection_reliability.py:121](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/inspection_reliability.py#L121)) | `img` (raw) | Obtain `raw_dets` for `compute_detection_stability()` |
| **2** | `AdaptiveCalibrator.calibrate()` ([inspection_reliability.py:122](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/inspection_reliability.py#L122)) | `current_img` (enhanced) | Obtain `cal_dets` for `compute_detection_stability()` |
| **3** | `main.py:174`, `app/inspection_pipeline.py:102`, `run_day5_adaptive_experiments.py:234` | `calibrated_image` (`current_img` or reverted `img`) | Obtain final `detections` for downstream reporting |

- **Call #3 is 100% redundant:** `calibrated_image` is *either* `current_img` (already inferred in Call #2) *or* `img` (already inferred in Call #1 if reverted). `AdaptiveCalibrator.calibrate()` simply threw away `raw_dets` and `cal_dets` instead of returning the selected detection result.
- **Even worse for optimal images:** When `operations_applied == ["None (Quality Optimal)"]`, `current_img` is byte-for-byte identical to `img`, yet Calls #1, #2, and #3 all run on identical pixels.
- **Measured CPU Latency Impact (20-image subset, warm model):**
  - Current **3x** pipeline: **`1513.2 ms/img`**
  - **2x** (reusing `cal_dets`/`raw_dets` from `AdaptiveCalibrator`): **`1152.1 ms/img`** (−23.9%, **exact same detections**)
  - **1x** (no `detector` in `calibrate()`, or when `None (Quality Optimal)`): **`862.6 ms/img`** (−43.0%)

### 3.2 Per-Request Weight Reloading in FastAPI

- In [main.py:119-121](file:///e:/Tinkering/Railway_Track_Health_System/main.py#L119-L121), `run_pipeline()` creates `detector = TrackDetector(model_path=str(model_path))` from scratch on every call.
- **Measured Model Load Penalty:** Loading `best.pt` via `TrackDetector(...)` took **`4.3214 s`** (`4,321 ms`) in the benchmark (`4.355 s` in the standalone check). On every `POST /api/inspect` request, ~4.3 seconds are wasted reloading the exact same static weights before a single pixel is analyzed, and concurrent requests risk redundant memory allocation (`~2–3x` RAM spikes) and blocking the FastAPI `async` event loop.

### 3.3 Recommended FastAPI Detector Initialization & Caching Strategy

1. **Application Lifespan Singleton:** Initialize `TrackDetector` (along with stateless `ImageQualityAssessor`, `AdaptiveCalibrator`, `InspectionReliabilityEvaluator`, `TrackHealthAssessor`, `DecisionSupportSystem`) once during FastAPI `lifespan` startup on `app.state`.
2. **Dependency Injection / Optional Parameter in `run_pipeline()`:** Update `run_pipeline(image_path, model_path, output_dir, detector=None)` to accept a preloaded `detector` (falling back to instantiating `TrackDetector` only when called standalone from CLI).
3. **Thread-Safe Non-Blocking Execution:** Run `run_pipeline()` via FastAPI `run_in_threadpool` (or `asyncio.to_thread`) and protect `model.predict()` with a `threading.Lock` (or thread-local predictor if multiple workers are used) while keeping `uvicorn` workers explicitly configured (`workers=1` for low-RAM CPU hosts).

---

## 4. Improvement Proposal

| Problem | Root Cause | Recommended Correction | Expected Benefit | Potential Risks |
|---|---|---|---|---|
| **1. F1 Drop (`0.5817 -> 0.4818`)** | `run_day5_adaptive_experiments.py:255-257` raises `conf >= 0.33` when `r_score < 60`, discarding 20 valid TPs in `[0.25, 0.33)`. | Remove hard confidence suppression from `Adaptive + Reliability`; use reliability to flag `is_trustworthy` / `MANUAL VERIFICATION REQUIRED` (matching `main.py`). Optionally test confidence *re-weighting* or *lowering* threshold on clean frames rather than raising it on blurry frames. | Restores F1 from `0.4818` to **`>= 0.5817`** (+0.0709 over Baseline, +0.0289 over Fixed-Rule) in evaluation. | Retaining `[0.25, 0.33)` predictions on noisy frames leaves FP count at ~28 instead of 17 unless model training/NMS is improved. |
| **2. `high_brightness` F1 Dip (`0.5238` vs `0.5714`)** | `AdaptiveCalibrator` triggers strong bilateral smoothing (`d=7, sigma=80`) at `noise_score < 65`, blurring fine edges. | Cap adaptive bilateral `sigma` to `<= 45.0` (or `d=5`) when `sharpness_score` is moderate/low, and keep `noise_score` trigger aligned (`<= 60.0`) or gate denoising when `brightness_correction` was applied. | Recovers `high_brightness` TP/F1 without sacrificing `low_contrast`/`combined` gains. | Slightly higher residual noise score on very noisy frames; requires re-running 120-image benchmark to verify. |
| **3. Triple YOLO Inference** | `AdaptiveCalibrator` runs raw + calibrated detection and discards results; `main.py` runs a 3rd detection; optimal images still run 2+1 times. | Short-circuit `AdaptiveCalibrator` when `operations_applied == ["None (Quality Optimal)"]` (return `stability_score=1.0` and reuse single detection), return `selected_detections` / `raw_detections` / `calibrated_detections` from `calibrate()`, and pass them to `main.py` step 4. | Identical detection outputs; cuts inference latency by **~24–43%** (`1513ms -> 1152ms` or `863ms` when optimal). | Minor schema addition in `calibrate()` return dict (must preserve backward-compatible keys). |
| **4. Per-Request Weight Reload (`4.32s`)** | `main.run_pipeline()` instantiates `TrackDetector()` on every call. | Cache `TrackDetector` in FastAPI `app.state` via `lifespan`, pass `detector=` into `run_pipeline()`, and execute in `run_in_threadpool`. | Eliminates **~4.3 s** overhead per API call; unblocks `/api/health` polling. | Shared PyTorch model across threads needs a `threading.Lock` around `predict()`. |
| **5. Stability & Revert Logic Bugs** | Missing no-op guard on `inspection_reliability.py:129`; `compute_detection_stability` returns `0.5` on mismatch and ignores extra calibrated FPs. | Add `operations_applied[0] != "None (Quality Optimal)"` guard; compute symmetric IoU stability (harmonic/F1-style matching across both `raw` and `cal`, returning `0.0` when one set is empty and the other non-empty). | Prevents false `"Reverted"` logs on optimal frames and catches FP explosions during calibration. | Stricter stability may revert more aggressively if `0.2` threshold is not tuned simultaneously. |
| **6. Conflicting `TrackConditionEvaluator`** | `track_condition.py:105` has `100 - confidence_score` bug and duplicates `health_assessor.py`. | Deprecate/archive `track_condition.py` or migrate `app/inspection_pipeline.py` to `TrackHealthAssessor`. | Single source of truth for track condition scoring. | Check if external scripts (`scripts/test_final_pipeline.py`) expect `track_condition_index` key. |

### Files Requiring Modification (During Next Implementation Phase)
1. [algorithms/inspection_reliability.py](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/inspection_reliability.py)
2. [main.py](file:///e:/Tinkering/Railway_Track_Health_System/main.py)
3. [api.py](file:///e:/Tinkering/Railway_Track_Health_System/api.py)
4. [scripts/run_day5_adaptive_experiments.py](file:///e:/Tinkering/Railway_Track_Health_System/scripts/run_day5_adaptive_experiments.py)
5. *(Optional cleanup)* [app/inspection_pipeline.py](file:///e:/Tinkering/Railway_Track_Health_System/app/inspection_pipeline.py) / [algorithms/track_condition.py](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/track_condition.py)

### Tests Required to Validate Changes
1. **Equivalence Test:** Assert that `run_pipeline()` with shared cached detections from `AdaptiveCalibrator` produces bit-identical `detections`, `thi`, `reliability_score`, and `decision` as the original 3-call pipeline on test images.
2. **No-Op Short-Circuit Test:** Assert optimal images (`None (Quality Optimal)`) execute `detector.detect()` at most once and do not append `"Reverted to Original"`.
3. **Symmetric Stability Unit Tests:** Test `(empty, empty) -> 1.0`, `(1 box, empty) -> 0.0`, `(empty, 3 FPs) -> 0.0`, `(identical, identical) -> 1.0`.
4. **FastAPI Caching & Concurrency Test:** Verify `TrackDetector.__init__` is called once at startup across multiple `POST /api/inspect` calls and `/api/health` stays responsive.
5. **Full 120-Image 4-Way Benchmark:** Re-run on `robustness_dataset.csv` and verify measured F1, Precision, Recall, FP, FN, and `ms/img`.

---

## 5. Fair 4-Way Evaluation Protocol & Baseline Measurements

To ensure a fair, apples-to-apples comparison:
- **Dataset:** Exact same 120 degraded images listed in `outputs/robustness_tests/robustness_dataset.csv` (20 test images × 6 degradations, 150 total GT `railway-gap` boxes).
- **Conditions:** Same `models/railway_crack_detector/weights/best.pt`, `conf=0.25`, `IoU >= 0.5`, single warm-loaded `TrackDetector`, same CPU host, reporting `Precision`, `Recall`, `F1`, `FP`, `FN`, and `ms/img` (excluding one-time model load).
- **4 Configurations to Compare:**
  1. `Baseline` (raw image -> YOLO)
  2. `Fixed-Rule` (`SelfCalibrator` -> YOLO)
  3. `Adaptive Calibration` (`AdaptiveCalibrator` -> YOLO, unfiltered `conf >= 0.25`)
  4. `Adaptive Calibration + Reliability Assessment` (`AdaptiveCalibrator` + `InspectionReliabilityEvaluator` without destructive `conf >= 0.33` pruning; reporting reliability trustworthiness rate alongside detection metrics — and comparing against the legacy filtered variant)

### Current Measured Baseline (Before Fixes — Executed in This Investigation)

| Configuration | Precision | Recall | F1 Score | False Positives | False Negatives | Inference + Calib Time (ms/img) |
|---|---:|---:|---:|---:|---:|---:|
| 1. Baseline | 0.7284 | 0.3933 | 0.5108 | 22 | 91 | 225.7 |
| 2. Fixed-Rule | 0.7083 | 0.4533 | 0.5528 | 28 | 82 | 651.5 |
| 3. Adaptive Calibration (Unfiltered, 3x YOLO) | 0.7228 | 0.4867 | 0.5817 | 28 | 77 | 1217.2 |
| 4. Adaptive + Reliability (Day 5 Filter, 3x YOLO) | 0.7571 | 0.3533 | 0.4818 | 17 | 97 | 1217.5 |

*(Plus `4,321.4 ms` one-time model load penalty currently incurred on every `api.py` request.)*

---

## 6. Recommended Implementation Plan (Exact Execution Order)

1. **Step 1 — Fix `AdaptiveCalibrator` Return & Stability Logic ([algorithms/inspection_reliability.py](file:///e:/Tinkering/Railway_Track_Health_System/algorithms/inspection_reliability.py)):**
   - Return `raw_detections`, `calibrated_detections`, and `final_detections` (matching the post-revert image) from `calibrate()`.
   - Short-circuit optimal frames (`not operations_applied`) to avoid duplicate detection and fix the missing `operations_applied[0] != "None (Quality Optimal)"` revert guard.
   - Make `compute_detection_stability()` symmetric across `raw_detections` and `calibrated_detections`.
   - Moderately cap bilateral `sigma` (`<= 45.0`) / refine `noise_score` trigger to address `high_brightness` edge blurring.
2. **Step 2 — Eliminate 3rd YOLO Call & Support Injected Detector in [main.py](file:///e:/Tinkering/Railway_Track_Health_System/main.py):**
   - Add `detector: Optional[TrackDetector] = None` to `run_pipeline()`.
   - Reuse `calibration_result["final_detections"]` instead of calling `detector.detect(calibrated_image)` a third time.
3. **Step 3 — Cache `TrackDetector` & Non-Blocking Execution in [api.py](file:///e:/Tinkering/Railway_Track_Health_System/api.py):**
   - Load `TrackDetector` once in FastAPI `lifespan` (`app.state.detector`) with a `threading.Lock` around `predict()`.
   - Execute `run_pipeline(..., detector=app.state.detector)` inside `run_in_threadpool`.
4. **Step 4 — Update Evaluation Script & Run Fair 4-Way Benchmark ([scripts/run_day5_adaptive_experiments.py](file:///e:/Tinkering/Railway_Track_Health_System/scripts/run_day5_adaptive_experiments.py)):**
   - Separate `Adaptive Calibration` from `Adaptive + Reliability Assessment`, remove the destructive `r_score < 60 -> conf >= 0.33` override (keeping reliability as an explicit trustworthiness flag/metric), reuse `final_detections`, and log exact `ms/img` timings across all 120 images.
5. **Step 5 — Add Automated Verification Tests:**
   - Create `tests/` with `pytest` tests verifying detection equivalence, no-op short-circuiting, symmetric stability, and FastAPI singleton caching, and re-run the 4-way benchmark to confirm measured F1 and latency gains.

