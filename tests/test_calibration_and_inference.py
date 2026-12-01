"""
Unit and integration tests for inference optimization, model caching,
and adaptive self-calibration / stability fixes.
"""

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np
from starlette.datastructures import UploadFile

import api
import main
from algorithms.image_quality import ImageQualityAssessor
from algorithms.inspection_reliability import AdaptiveCalibrator
from app.inspection_pipeline import RailwayInspectionPipeline
from db import init_db


def _run_coro_sync(coro):
    """Drives a coroutine that completes synchronously without opening OS socketpairs."""
    try:
        coro.send(None)
    except StopIteration as exc:
        return exc.value
    raise RuntimeError("Coroutine yielded unexpectedly during synchronous test execution.")


async def _sync_threadpool(fn, *args, **kwargs):
    return fn(*args, **kwargs)


def _make_det(x1, y1, x2, y2, conf=0.8, class_id=0, class_name="railway-gap"):
    w = max(0.0, x2 - x1)
    h = max(0.0, y2 - y1)
    return {
        "class_id": class_id,
        "class_name": class_name,
        "confidence": conf,
        "bbox_xyxy": [float(x1), float(y1), float(x2), float(y2)],
        "pixel_geometry": {
            "bbox_width_px": w,
            "bbox_height_px": h,
            "bbox_area_px": w * h,
            "aspect_ratio": w / h if h > 0 else 0.0,
            "image_area_ratio": (w * h) / (640.0 * 640.0),
        },
    }


def _make_optimal_image(width=256, height=256):
    """Creates a clean high-contrast checkerboard-like image that triggers no calibration ops."""
    rng = np.random.default_rng(7)
    base = np.zeros((height, width, 3), dtype=np.uint8)
    for y in range(0, height, 16):
        for x in range(0, width, 16):
            val = 200 if ((x // 16 + y // 16) % 2 == 0) else 56
            base[y:y + 16, x:x + 16] = val
    # Tiny deterministic edge detail without exceeding noise threshold
    _ = rng
    return base


def _make_dark_low_contrast_image(width=256, height=256):
    """Creates a dark, low-contrast image that triggers brightness + CLAHE improvement."""
    img = np.full((height, width, 3), 25, dtype=np.uint8)
    cv2.rectangle(img, (60, 60), (190, 190), (45, 45, 45), thickness=-1)
    cv2.line(img, (125, 40), (125, 210), (15, 15, 15), thickness=4)
    return img


class _MockDetector:
    """Deterministic detector stub counting predict calls."""

    init_count = 0

    def __init__(self, model_path="mock.pt", conf_threshold=0.25, response_fn=None):
        _MockDetector.init_count += 1
        self.model_path = Path(model_path)
        self.conf_threshold = conf_threshold
        self.calls = []
        self.response_fn = response_fn

    def detect(self, image_input, conf=None, save_annotated_path=None):
        idx = len(self.calls)
        self.calls.append(image_input)
        dets = self.response_fn(idx, image_input) if self.response_fn else []
        if isinstance(image_input, np.ndarray):
            h, w = image_input.shape[:2]
            annotated = image_input.copy()
        else:
            h, w = 256, 256
            annotated = np.zeros((h, w, 3), dtype=np.uint8)
        return {
            "image_source": "<mock>",
            "image_dimensions": {"height": h, "width": w, "channels": 3},
            "detections_count": len(dets),
            "detections": dets,
            "annotated_image": annotated,
            "saved_output_path": None,
        }


class TestDetectionStability(unittest.TestCase):
    def test_empty_sets(self):
        self.assertEqual(AdaptiveCalibrator.compute_detection_stability([], []), 1.0)
        self.assertEqual(
            AdaptiveCalibrator.compute_detection_stability([_make_det(10, 10, 50, 50)], []),
            0.0,
        )
        self.assertEqual(
            AdaptiveCalibrator.compute_detection_stability([], [_make_det(10, 10, 50, 50)]),
            0.0,
        )

    def test_penalizes_missing_and_extra_false_positives_symmetrically(self):
        b1 = _make_det(10, 10, 50, 50)
        b2 = _make_det(100, 100, 150, 150)
        fp_extra = _make_det(200, 200, 240, 240)

        # Identical
        self.assertAlmostEqual(
            AdaptiveCalibrator.compute_detection_stability([b1], [b1]),
            1.0,
            places=4,
        )
        # Missing detection (2 raw -> 1 cal)
        missing_score = AdaptiveCalibrator.compute_detection_stability([b1, b2], [b1])
        self.assertAlmostEqual(missing_score, 2.0 / 3.0, places=4)

        # Extra false positive (1 raw -> 3 cal) must also be penalized symmetrically
        extra_fp_score = AdaptiveCalibrator.compute_detection_stability([b1], [b1, b2, fp_extra])
        self.assertAlmostEqual(extra_fp_score, 2.0 / 4.0, places=4)

    def test_class_mismatch_and_greedy_one_to_one(self):
        c0 = _make_det(10, 10, 50, 50, class_id=0)
        c1 = _make_det(10, 10, 50, 50, class_id=1)
        self.assertEqual(AdaptiveCalibrator.compute_detection_stability([c0], [c1]), 0.0)

        # Duplicate raw boxes should only match the single calibrated box once
        dup_score = AdaptiveCalibrator.compute_detection_stability([c0, c0], [c0])
        self.assertAlmostEqual(dup_score, 2.0 / 3.0, places=4)


class TestAdaptiveCalibratorBehavior(unittest.TestCase):
    def setUp(self):
        self.assessor = ImageQualityAssessor()
        self.calibrator = AdaptiveCalibrator(quality_assessor=self.assessor)

    def test_optimal_image_short_circuits_without_revert_and_runs_yolo_once(self):
        img = _make_optimal_image()
        eval_res = self.assessor.evaluate(img)
        # Ensure fixture is truly optimal (all sub-scores >= 70)
        for k, v in eval_res["scores"].items():
            self.assertGreaterEqual(v, 70.0, f"Expected optimal subscore for {k}, got {v}")

        det = _MockDetector(response_fn=lambda i, _: [_make_det(20, 20, 80, 80)])
        res = self.calibrator.calibrate(img, detector=det)

        self.assertEqual(res["operations_applied"], ["None (Quality Optimal)"])
        self.assertFalse(res["improved"])
        self.assertEqual(res["stability_score"], 1.0)
        self.assertEqual(len(det.calls), 1)
        self.assertIsNotNone(res["final_detection_result"])
        self.assertEqual(res["final_detection_result"]["detections_count"], 1)

    def test_preserves_zero_to_one_recovery_and_reverts_on_erasure_or_fp_burst(self):
        img = _make_dark_low_contrast_image()

        # Case A: 0 raw -> 1 calibrated recovery (must be kept, stability=0.0)
        det_recover = _MockDetector(
            response_fn=lambda idx, _: [] if idx == 0 else [_make_det(100, 40, 150, 200)]
        )
        res_rec = self.calibrator.calibrate(img, detector=det_recover)
        self.assertTrue(res_rec["improved"])
        self.assertEqual(res_rec["stability_score"], 0.0)
        self.assertEqual(len(det_recover.calls), 2)
        self.assertEqual(res_rec["final_detection_result"]["detections_count"], 1)
        self.assertFalse(any("Reverted" in op for op in res_rec["operations_applied"]))

        # Case B: 1 raw -> 0 calibrated erasure (must revert and reuse raw detections)
        det_erased = _MockDetector(
            response_fn=lambda idx, _: [_make_det(100, 40, 150, 200)] if idx == 0 else []
        )
        res_erased = self.calibrator.calibrate(img, detector=det_erased)
        self.assertFalse(res_erased["improved"])
        self.assertEqual(res_erased["stability_score"], 0.0)
        self.assertTrue(any("Reverted" in op for op in res_erased["operations_applied"]))
        self.assertEqual(res_erased["final_detection_result"]["detections_count"], 1)

        # Case C: 0 raw -> 4 calibrated FP burst (must revert)
        burst = [_make_det(10 * i, 10, 10 * i + 20, 30) for i in range(4)]
        det_burst = _MockDetector(response_fn=lambda idx, _: [] if idx == 0 else burst)
        res_burst = self.calibrator.calibrate(img, detector=det_burst)
        self.assertFalse(res_burst["improved"])
        self.assertTrue(any("Reverted" in op for op in res_burst["operations_applied"]))
        self.assertEqual(res_burst["final_detection_result"]["detections_count"], 0)

    def test_overexposed_image_uses_post_brightness_noise_and_avoids_d7_blur(self):
        # Create bright textured image that looks noisy only before darkening
        base = _make_optimal_image()
        overexposed = np.clip(base.astype(np.float32) * 1.6 + 30.0, 0, 255).astype(np.uint8)
        res = self.calibrator.calibrate(overexposed, detector=None)
        denoise_ops = [op for op in res["operations_applied"] if "Denoising" in op]
        for op in denoise_ops:
            self.assertNotIn("d=7", op)


class TestPipelineAndAPICaching(unittest.TestCase):
    def test_run_pipeline_reuses_injected_detector_and_skips_third_detect_call(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            img_path = tmp / "sample.jpg"
            cv2.imwrite(str(img_path), _make_dark_low_contrast_image())

            det = _MockDetector(
                response_fn=lambda idx, _: [_make_det(100, 40, 150, 200, conf=0.75)]
            )
            with patch.object(main, "TrackDetector", side_effect=AssertionError("Should not instantiate TrackDetector")):
                report = main.run_pipeline(
                    image_path=img_path,
                    model_path=Path("unused.pt"),
                    output_dir=tmp / "out",
                    detector=det,
                )

            # Only raw + calibrated detection calls inside AdaptiveCalibrator; 0 third call!
            self.assertEqual(len(det.calls), 2)
            self.assertEqual(len(report["detections"]), 1)
            self.assertIn("health_assessment", report)
            self.assertIn("decision_support", report)

    def test_inspection_pipeline_reuses_calibrated_detection_without_third_call(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            img_path = tmp / "sample.jpg"
            cv2.imwrite(str(img_path), _make_dark_low_contrast_image())

            mock_det = _MockDetector(
                response_fn=lambda idx, _: [_make_det(100, 40, 150, 200, conf=0.75)]
            )
            with patch("app.inspection_pipeline.TrackDetector", return_value=mock_det):
                pipeline = RailwayInspectionPipeline(model_path="unused.pt")
                result = pipeline.inspect(str(img_path))

            self.assertEqual(len(mock_det.calls), 2)
            self.assertEqual(result["detection_count"], 1)

    def test_fastapi_caches_detector_once_across_requests_and_preserves_schema(self):
        _MockDetector.init_count = 0
        mock_det = _MockDetector(
            response_fn=lambda idx, _: [_make_det(50, 50, 120, 120, conf=0.68)]
        )

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            uploads_dir = tmp / "uploads"
            inspect_dir = tmp / "inspect"
            uploads_dir.mkdir()
            inspect_dir.mkdir()
            img_bytes_path = tmp / "track.jpg"
            cv2.imwrite(str(img_bytes_path), _make_optimal_image())

            api.app.state.detector = None
            api.app.state.db_engine = None
            api.app.state.db_session_factory = None
            with patch.object(api, "TrackDetector", return_value=mock_det) as ctor_mock, \
                 patch.object(api, "init_db", side_effect=lambda *a, **kw: init_db(f"sqlite:///{(tmp / 'test_cache.db').as_posix()}")), \
                 patch.object(api, "run_in_threadpool", side_effect=_sync_threadpool), \
                 patch("starlette.datastructures.run_in_threadpool", side_effect=_sync_threadpool), \
                 patch.object(api, "UPLOADS_DIR", uploads_dir), \
                 patch.object(api, "LIVE_INSPECT_DIR", inspect_dir):

                # Enter FastAPI lifespan startup -> loads TrackDetector once
                ctx = api.lifespan(api.app)
                _run_coro_sync(ctx.__aenter__())
                try:
                    self.assertEqual(ctor_mock.call_count, 1)
                    self.assertIs(api.app.state.detector, mock_det)

                    fake_request = SimpleNamespace(app=api.app, base_url="http://127.0.0.1:8000/")
                    for _ in range(3):
                        with open(img_bytes_path, "rb") as f:
                            upload = UploadFile(filename="track.jpg", file=f)
                            body = _run_coro_sync(
                                api.inspect_image(request=fake_request, file=upload, test_image=None)
                            )
                        for key in [
                            "success", "id", "filename", "original_image", "calibrated_image",
                            "annotated_image", "detection", "image_quality", "calibration",
                            "reliability", "thi", "condition", "risk_level", "recommendation",
                            "priority", "image_urls"
                        ]:
                            self.assertIn(key, body)
                        self.assertEqual(body["calibration"]["operations"], ["None (Quality Optimal)"])

                    # Still only 1 TrackDetector constructed across startup + 3 requests
                    self.assertEqual(ctor_mock.call_count, 1)
                    # Optimal image across 3 requests => 3 total detect() calls (1 per request, not 3x!)
                    self.assertEqual(len(mock_det.calls), 3)
                finally:
                    _run_coro_sync(ctx.__aexit__(None, None, None))

            self.assertIsNone(api.app.state.detector)


if __name__ == "__main__":
    unittest.main()

