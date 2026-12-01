"""
P1 tests for FastAPI security, upload validation, sanitized error handling,
raw vs. calibrated detection output separation, and dynamic URL configuration.
"""

import io
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np
from fastapi import HTTPException
from starlette.datastructures import UploadFile

import api
import main
from db import init_db


def _run_coro_sync(coro):
    try:
        coro.send(None)
    except StopIteration as exc:
        return exc.value
    raise RuntimeError("Coroutine yielded unexpectedly during synchronous test execution.")


async def _sync_threadpool(fn, *args, **kwargs):
    return fn(*args, **kwargs)


def _jpeg_bytes(width=128, height=128, color=(40, 40, 40)):
    img = np.full((height, width, 3), color, dtype=np.uint8)
    cv2.line(img, (20, 20), (100, 100), (220, 220, 220), 3)
    ok, buf = cv2.imencode(".jpg", img)
    assert ok
    return buf.tobytes()


class _FakeDetector:
    def __init__(self, raw_dets=None, cal_dets=None):
        self.calls = []
        self.raw_dets = raw_dets or []
        self.cal_dets = cal_dets or []

    def detect(self, image_input, conf=None, save_annotated_path=None):
        idx = len(self.calls)
        self.calls.append(image_input)
        dets = self.raw_dets if idx == 0 else self.cal_dets
        h, w = image_input.shape[:2]
        return {
            "image_source": "<fake>",
            "image_dimensions": {"height": h, "width": w, "channels": 3},
            "detections_count": len(dets),
            "detections": dets,
            "annotated_image": image_input.copy(),
            "saved_output_path": None,
        }


class TestAPISecurityAndValidation(unittest.TestCase):
    def test_rejects_path_traversal_on_test_image(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            ds_dir = Path(tmpdir) / "images"
            ds_dir.mkdir(parents=True)
            (ds_dir / "valid.jpg").write_bytes(_jpeg_bytes())
            (Path(tmpdir) / "secret.jpg").write_bytes(_jpeg_bytes())

            with patch.object(api, "DATASETS_DIR", ds_dir):
                for bad in ["../secret.jpg", "..\\secret.jpg", "sub/valid.jpg", "", "valid.txt"]:
                    with self.assertRaises(HTTPException) as ctx:
                        api._resolve_dataset_image(bad)
                    self.assertEqual(ctx.exception.status_code, 400)

                with self.assertRaises(HTTPException) as ctx_404:
                    api._resolve_dataset_image("missing.jpg")
                self.assertEqual(ctx_404.exception.status_code, 404)

                resolved = api._resolve_dataset_image("valid.jpg")
                self.assertEqual(resolved, (ds_dir / "valid.jpg").resolve())

    def test_rejects_invalid_corrupt_empty_and_oversized_uploads_with_cleanup(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            uploads_dir = tmp / "uploads"
            inspect_dir = tmp / "inspect"
            uploads_dir.mkdir()
            inspect_dir.mkdir()

            fake_req = SimpleNamespace(app=api.app, base_url="http://127.0.0.1:8000/")

            with patch.object(api, "UPLOADS_DIR", uploads_dir), \
                 patch.object(api, "LIVE_INSPECT_DIR", inspect_dir), \
                 patch.object(api, "run_in_threadpool", side_effect=_sync_threadpool), \
                 patch("starlette.datastructures.run_in_threadpool", side_effect=_sync_threadpool):

                # 1. Invalid extension
                up_ext = UploadFile(filename="payload.exe", file=io.BytesIO(b"MZ"))
                with self.assertRaises(HTTPException) as ctx_ext:
                    _run_coro_sync(api.inspect_image(request=fake_req, file=up_ext, test_image=None))
                self.assertEqual(ctx_ext.exception.status_code, 400)

                # 2. Empty file
                up_empty = UploadFile(filename="empty.jpg", file=io.BytesIO(b""))
                with self.assertRaises(HTTPException) as ctx_empty:
                    _run_coro_sync(api.inspect_image(request=fake_req, file=up_empty, test_image=None))
                self.assertEqual(ctx_empty.exception.status_code, 400)
                self.assertEqual(list(uploads_dir.iterdir()), [])

                # 3. Spoofed/corrupt JPEG bytes
                up_bad = UploadFile(filename="spoof.jpg", file=io.BytesIO(b"not-an-image"))
                with self.assertRaises(HTTPException) as ctx_bad:
                    _run_coro_sync(api.inspect_image(request=fake_req, file=up_bad, test_image=None))
                self.assertEqual(ctx_bad.exception.status_code, 400)
                self.assertEqual(list(uploads_dir.iterdir()), [])

                # 4. Oversized upload
                with patch.object(api, "MAX_UPLOAD_BYTES", 64), patch.object(api, "MAX_UPLOAD_MB", 1):
                    up_big = UploadFile(filename="big.jpg", file=io.BytesIO(_jpeg_bytes()))
                    with self.assertRaises(HTTPException) as ctx_big:
                        _run_coro_sync(api.inspect_image(request=fake_req, file=up_big, test_image=None))
                    self.assertEqual(ctx_big.exception.status_code, 413)
                    self.assertEqual(list(uploads_dir.iterdir()), [])

    def test_sanitizes_filename_and_hides_internal_500_details(self):
        self.assertEqual(api._sanitize_filename("../../evil name?.png"), "evil_name.png")

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            uploads_dir = tmp / "uploads"
            inspect_dir = tmp / "inspect"
            uploads_dir.mkdir()
            inspect_dir.mkdir()
            fake_req = SimpleNamespace(app=api.app, base_url="http://127.0.0.1:8000/")

            with patch.object(api, "UPLOADS_DIR", uploads_dir), \
                 patch.object(api, "LIVE_INSPECT_DIR", inspect_dir), \
                 patch.object(api, "run_in_threadpool", side_effect=_sync_threadpool), \
                 patch("starlette.datastructures.run_in_threadpool", side_effect=_sync_threadpool), \
                 patch.object(api, "get_cached_detector", side_effect=RuntimeError("SECRET_INTERNAL_PATH")):
                up = UploadFile(filename="track.jpg", file=io.BytesIO(_jpeg_bytes()))
                with self.assertRaises(HTTPException) as ctx_500:
                    _run_coro_sync(api.inspect_image(request=fake_req, file=up, test_image=None))
                self.assertEqual(ctx_500.exception.status_code, 500)
                self.assertNotIn("SECRET_INTERNAL_PATH", ctx_500.exception.detail)
                # Failed run directory should be cleaned up
                self.assertEqual(list(inspect_dir.iterdir()), [])


class TestRawVsCalibratedAndDynamicURLs(unittest.TestCase):
    def test_dynamic_base_url_and_raw_vs_calibrated_payload(self):
        raw_det = [{
            "class_id": 0,
            "class_name": "railway-gap",
            "confidence": 0.31,
            "bbox_xyxy": [10.0, 10.0, 40.0, 40.0],
        }]
        cal_det = [
            {
                "class_id": 0,
                "class_name": "railway-gap",
                "confidence": 0.72,
                "bbox_xyxy": [12.0, 11.0, 42.0, 41.0],
            },
            {
                "class_id": 0,
                "class_name": "railway-gap",
                "confidence": 0.64,
                "bbox_xyxy": [70.0, 70.0, 100.0, 100.0],
            },
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            uploads_dir = tmp / "uploads"
            inspect_dir = tmp / "inspect"
            ds_dir = tmp / "datasets"
            uploads_dir.mkdir()
            inspect_dir.mkdir()
            ds_dir.mkdir()
            (ds_dir / "track_a.jpg").write_bytes(_jpeg_bytes())

            fake_det = _FakeDetector(raw_dets=raw_det, cal_dets=cal_det)
            fake_req = SimpleNamespace(app=api.app, base_url="https://railway.example.com:8443/")
            db_engine, db_factory = init_db(f"sqlite:///{(tmp / 'test_urls.db').as_posix()}")
            api.app.state.db_engine = db_engine
            api.app.state.db_session_factory = db_factory

            try:
                with patch.object(api, "DATASETS_DIR", ds_dir), \
                     patch.object(api, "UPLOADS_DIR", uploads_dir), \
                     patch.object(api, "LIVE_INSPECT_DIR", inspect_dir), \
                     patch.object(api, "PUBLIC_BASE_URL", ""), \
                     patch.object(api, "run_in_threadpool", side_effect=_sync_threadpool), \
                     patch("starlette.datastructures.run_in_threadpool", side_effect=_sync_threadpool), \
                     patch.object(api, "get_cached_detector", return_value=fake_det):

                    list_resp = api.get_test_images(fake_req)
                    self.assertEqual(
                        list_resp["images"][0]["url"],
                        "https://railway.example.com:8443/datasets/railway_dataset/test/images/track_a.jpg",
                    )

                    up = UploadFile(filename="track_a.jpg", file=io.BytesIO(_jpeg_bytes()))
                    resp = _run_coro_sync(api.inspect_image(request=fake_req, file=up, test_image=None))

                    self.assertTrue(resp["original_image"].startswith("https://railway.example.com:8443/outputs/"))
                    self.assertTrue(resp["raw_annotated_image"].startswith("https://railway.example.com:8443/outputs/"))
                    self.assertTrue(resp["calibrated_image"].startswith("https://railway.example.com:8443/outputs/"))
                    self.assertTrue(resp["annotated_image"].startswith("https://railway.example.com:8443/outputs/"))

                    # Raw vs Calibrated detections are clearly separated
                    self.assertEqual(resp["raw_detection"]["defect_count"], 1)
                    self.assertAlmostEqual(resp["raw_detection"]["confidence"], 0.31, places=4)
                    self.assertEqual(resp["detection"]["defect_count"], 2)
                    self.assertAlmostEqual(resp["confidence"], 0.72, places=4)

                    # Both raw_inspection_result.jpg and final_inspection_result.jpg were generated
                    run_dir = inspect_dir / resp["id"]
                    self.assertTrue((run_dir / "raw_inspection_result.jpg").is_file())
                    self.assertTrue((run_dir / "calibrated_image.jpg").is_file())
                    self.assertTrue((run_dir / "final_inspection_result.jpg").is_file())
            finally:
                db_engine.dispose()
                api.app.state.db_engine = None
                api.app.state.db_session_factory = None


if __name__ == "__main__":
    unittest.main()
