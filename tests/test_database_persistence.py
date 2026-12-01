"""
Automated tests for P2.1 SQLite + SQLAlchemy persistence, inspection & defect
models, paginated retrieval APIs, and database failure resilience.
"""

import io
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import cv2
import numpy as np
from fastapi import HTTPException
from sqlalchemy import create_engine, inspect as sa_inspect, select, text
from starlette.datastructures import UploadFile

import api
from db import DefectDetection, Inspection, init_db, list_inspections, save_inspection_record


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


class _StubDetector:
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
            "image_source": "<stub>",
            "image_dimensions": {"height": h, "width": w, "channels": 3},
            "detections_count": len(dets),
            "detections": dets,
            "annotated_image": image_input.copy(),
            "saved_output_path": None,
        }


class TestDatabasePersistence(unittest.TestCase):
    def test_persists_manual_upload_and_dataset_inspections_with_defects_and_pagination(self):
        raw_det = [{
            "class_id": 0,
            "class_name": "railway-gap",
            "confidence": 0.31,
            "bbox_xyxy": [10.0, 12.0, 40.0, 42.0],
        }]
        cal_det = [
            {
                "class_id": 0,
                "class_name": "railway-gap",
                "confidence": 0.78,
                "bbox_xyxy": [11.0, 13.0, 41.0, 43.0],
            },
            {
                "class_id": 0,
                "class_name": "railway-gap",
                "confidence": 0.65,
                "bbox_xyxy": [60.0, 62.0, 95.0, 97.0],
            },
        ]

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            ds_dir = tmp / "datasets"
            uploads_dir = tmp / "uploads"
            inspect_dir = tmp / "inspect"
            ds_dir.mkdir()
            uploads_dir.mkdir()
            inspect_dir.mkdir()
            (ds_dir / "dataset_track.jpg").write_bytes(_jpeg_bytes())

            db_url = f"sqlite:///{(tmp / 'nested' / 'p21_test.db').as_posix()}"
            fake_req = SimpleNamespace(app=api.app, base_url="http://127.0.0.1:8000/")

            api.app.state.detector = None
            api.app.state.db_engine = None
            api.app.state.db_session_factory = None

            with patch.object(api, "TrackDetector", return_value=_StubDetector(raw_det, cal_det)), \
                 patch.object(api, "init_db", side_effect=lambda *a, **kw: init_db(db_url)), \
                 patch.object(api, "DATASETS_DIR", ds_dir), \
                 patch.object(api, "UPLOADS_DIR", uploads_dir), \
                 patch.object(api, "LIVE_INSPECT_DIR", inspect_dir), \
                 patch.object(api, "PUBLIC_BASE_URL", ""), \
                 patch.object(api, "run_in_threadpool", side_effect=_sync_threadpool), \
                 patch("starlette.datastructures.run_in_threadpool", side_effect=_sync_threadpool):

                ctx = api.lifespan(api.app)
                _run_coro_sync(ctx.__aenter__())
                try:
                    self.assertIsNotNone(api.app.state.db_session_factory)

                    # 1. Manual upload inspection
                    up = UploadFile(filename="manual_track.jpg", file=io.BytesIO(_jpeg_bytes()))
                    res_upload = _run_coro_sync(
                        api.inspect_image(request=fake_req, file=up, test_image=None)
                    )
                    self.assertTrue(res_upload["persisted"])
                    self.assertEqual(res_upload["source_type"], "upload")
                    self.assertIsNone(res_upload["latitude"])
                    self.assertIsNone(res_upload["longitude"])

                    # 2. Predefined dataset image inspection (clean detector -> 0 defects)
                    api.app.state.detector = _StubDetector(raw_dets=[], cal_dets=[])
                    res_dataset = _run_coro_sync(
                        api.inspect_image(request=fake_req, file=None, test_image="dataset_track.jpg")
                    )
                    self.assertTrue(res_dataset["persisted"])
                    self.assertEqual(res_dataset["source_type"], "dataset")

                    # 3. Verify Inspection & DefectDetection rows directly in SQLite
                    session = api.app.state.db_session_factory()
                    try:
                        rows = list(session.scalars(select(Inspection)).all())
                        self.assertEqual(len(rows), 2)
                        det_rows = list(
                            session.scalars(
                                select(DefectDetection).where(
                                    DefectDetection.inspection_id == res_upload["id"]
                                )
                            ).all()
                        )
                        self.assertEqual(len(det_rows), 3)  # 1 raw + 2 calibrated
                        raw_rows = [d for d in det_rows if d.stage == "raw"]
                        cal_rows = [d for d in det_rows if d.stage == "calibrated"]
                        self.assertEqual(len(raw_rows), 1)
                        self.assertEqual(len(cal_rows), 2)
                        self.assertAlmostEqual(cal_rows[0].confidence, 0.78, places=4)
                        self.assertEqual(cal_rows[0].class_name, "railway-gap")
                        self.assertAlmostEqual(cal_rows[0].x1, 11.0, places=1)
                    finally:
                        session.close()

                    # 4. Paginated GET /api/inspections
                    page1 = _run_coro_sync(
                        api.get_inspections(
                            request=fake_req,
                            limit=1,
                            offset=0,
                            condition=None,
                            risk_level=None,
                            source_type=None,
                            trustworthy=None,
                        )
                    )
                    self.assertEqual(page1["total"], 2)
                    self.assertEqual(page1["limit"], 1)
                    self.assertEqual(page1["offset"], 0)
                    self.assertEqual(len(page1["inspections"]), 1)
                    self.assertIn("summary", page1)

                    page2 = _run_coro_sync(
                        api.get_inspections(
                            request=fake_req,
                            limit=1,
                            offset=1,
                            condition=None,
                            risk_level=None,
                            source_type=None,
                            trustworthy=None,
                        )
                    )
                    self.assertEqual(len(page2["inspections"]), 1)
                    self.assertNotEqual(page1["inspections"][0]["id"], page2["inspections"][0]["id"])

                    # Filter by source_type
                    only_upload = _run_coro_sync(
                        api.get_inspections(
                            request=fake_req,
                            limit=10,
                            offset=0,
                            condition=None,
                            risk_level=None,
                            source_type="upload",
                            trustworthy=None,
                        )
                    )
                    self.assertEqual(only_upload["total"], 1)
                    self.assertEqual(only_upload["inspections"][0]["id"], res_upload["id"])

                    # Filter by defect_type, include_summary=False, and verify dataset URL avoids duplicate copy
                    self.assertEqual(
                        res_dataset["image_urls"]["original"],
                        "http://127.0.0.1:8000/datasets/railway_dataset/test/images/dataset_track.jpg",
                    )
                    self.assertEqual(len(list(uploads_dir.iterdir())), 1)

                    only_gap = _run_coro_sync(
                        api.get_inspections(
                            request=fake_req,
                            limit=10,
                            offset=0,
                            defect_type="railway-gap",
                            include_summary=False,
                        )
                    )
                    self.assertEqual(only_gap["total"], 1)
                    self.assertEqual(only_gap["inspections"][0]["id"], res_upload["id"])
                    self.assertNotIn("summary", only_gap)

                    no_defects = _run_coro_sync(
                        api.get_inspections(
                            request=fake_req,
                            limit=10,
                            offset=0,
                            defect_type="none",
                        )
                    )
                    self.assertEqual(no_defects["total"], 1)
                    self.assertEqual(no_defects["inspections"][0]["id"], res_dataset["id"])

                    # 5. GET /api/inspections/{id} retrieves stored result without invoking YOLO detector
                    with patch.object(api, "get_cached_detector", side_effect=AssertionError("Detector must not run")):
                        detail = _run_coro_sync(api.get_inspection_detail(res_upload["id"], fake_req))
                    self.assertEqual(detail["id"], res_upload["id"])
                    self.assertEqual(detail["raw_detection"]["defect_count"], 1)
                    self.assertEqual(detail["detection"]["defect_count"], 2)
                    self.assertIsNone(detail["latitude"])
                    self.assertIsNone(detail["longitude"])
                    self.assertTrue(detail["image_urls"]["calibrated"].startswith("http://127.0.0.1:8000/outputs/"))

                    # 6. 404 for unknown ID and 400 for blank ID
                    with self.assertRaises(HTTPException) as ctx_404:
                        _run_coro_sync(api.get_inspection_detail("run_missing_123", fake_req))
                    self.assertEqual(ctx_404.exception.status_code, 404)

                    with self.assertRaises(HTTPException) as ctx_400:
                        _run_coro_sync(api.get_inspection_detail("   ", fake_req))
                    self.assertEqual(ctx_400.exception.status_code, 400)
                finally:
                    _run_coro_sync(ctx.__aexit__(None, None, None))

    def test_database_failure_does_not_destroy_inference_result_or_images(self):
        cal_det = [{
            "class_id": 0,
            "class_name": "railway-gap",
            "confidence": 0.71,
            "bbox_xyxy": [15.0, 15.0, 50.0, 50.0],
        }]

        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            uploads_dir = tmp / "uploads"
            inspect_dir = tmp / "inspect"
            uploads_dir.mkdir()
            inspect_dir.mkdir()
            db_engine, db_factory = init_db(f"sqlite:///{(tmp / 'fail.db').as_posix()}")
            api.app.state.db_engine = db_engine
            api.app.state.db_session_factory = db_factory

            fake_req = SimpleNamespace(app=api.app, base_url="http://127.0.0.1:8000/")
            try:
                with patch.object(api, "get_cached_detector", return_value=_StubDetector([], cal_det)), \
                     patch.object(api, "UPLOADS_DIR", uploads_dir), \
                     patch.object(api, "LIVE_INSPECT_DIR", inspect_dir), \
                     patch.object(api, "PUBLIC_BASE_URL", ""), \
                     patch.object(api, "save_inspection_record", side_effect=RuntimeError("DB_WRITE_FAILED")), \
                     patch.object(api, "run_in_threadpool", side_effect=_sync_threadpool), \
                     patch("starlette.datastructures.run_in_threadpool", side_effect=_sync_threadpool):

                    up = UploadFile(filename="resilient.jpg", file=io.BytesIO(_jpeg_bytes()))
                    res = _run_coro_sync(api.inspect_image(request=fake_req, file=up, test_image=None))

                self.assertTrue(res["success"])
                self.assertFalse(res["persisted"])
                self.assertEqual(res["detection"]["defect_count"], 1)

                # Generated images and uploaded input MUST still exist on disk
                run_dir = inspect_dir / res["id"]
                self.assertTrue((run_dir / "raw_inspection_result.jpg").is_file())
                self.assertTrue((run_dir / "calibrated_image.jpg").is_file())
                self.assertTrue((run_dir / "final_inspection_result.jpg").is_file())
                self.assertEqual(len(list(uploads_dir.iterdir())), 1)
            finally:
                db_engine.dispose()
                api.app.state.db_engine = None
                api.app.state.db_session_factory = None

    def test_transaction_rolls_back_cleanly_on_error(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            engine, factory = init_db(f"sqlite:///{(tmp / 'rollback.db').as_posix()}")
            try:
                bad_payload = {
                    "id": "run_bad_1",
                    "filename": "bad.jpg",
                    "quality_before": 50.0,
                    "quality_after": 60.0,
                    "quality_gain": 10.0,
                    "image_quality": {"status": "ACCEPTABLE"},
                    "calibration": {"applied": True, "reverted": False, "method": "CLAHE"},
                    "calibration_operations": ["CLAHE"],
                    "stability": 0.9,
                    "defects": 1,
                    "defect_type": "railway-gap",
                    "confidence": 0.5,
                    "raw_detection": {"defect_count": 0, "confidence": 0.0, "defects": []},
                    "detection": {
                        "defect_count": 1,
                        "defects": [{"class": "railway-gap", "confidence": "NOT_A_FLOAT", "bounding_box": {}}],
                    },
                    "reliability": {"score": 70.0},
                    "reliability_status": "MODERATE",
                    "is_trustworthy": True,
                    "components": {},
                    "thi": 60.0,
                    "condition": "MODERATE",
                    "risk_level": "MEDIUM",
                    "recommendation": "SCHEDULE",
                    "priority": "MEDIUM",
                    "reason": "test",
                }
                rel_paths = {
                    "original": "/outputs/live_uploads/a.jpg",
                    "raw_annotated": "/outputs/live_inspection/run_bad_1/raw.jpg",
                    "calibrated": "/outputs/live_inspection/run_bad_1/cal.jpg",
                    "annotated": "/outputs/live_inspection/run_bad_1/fin.jpg",
                }
                with self.assertRaises(ValueError):
                    save_inspection_record(factory, bad_payload, "upload", rel_paths)

                session = factory()
                try:
                    self.assertEqual(list(session.scalars(select(Inspection)).all()), [])
                    self.assertEqual(list(session.scalars(select(DefectDetection)).all()), [])
                finally:
                    session.close()
            finally:
                engine.dispose()

    def test_database_indexes_date_filters_and_upload_deduplication(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            uploads_dir = tmp / "uploads"
            inspect_dir = tmp / "inspect"
            uploads_dir.mkdir()
            inspect_dir.mkdir()

            db_engine, db_factory = init_db(f"sqlite:///{(tmp / 'opt.db').as_posix()}")
            try:
                inspector = sa_inspect(db_engine)
                insp_indexes = {idx["name"] for idx in inspector.get_indexes("inspections")}
                defect_indexes = {idx["name"] for idx in inspector.get_indexes("defect_detections")}
                self.assertIn("ix_inspections_created_id", insp_indexes)
                self.assertIn("ix_inspections_risk_created", insp_indexes)
                self.assertIn("ix_inspections_defect_created", insp_indexes)
                self.assertIn("ix_defects_insp_stage", defect_indexes)

                # Identical custom upload bytes should store only ONE file in uploads_dir
                img_bytes = _jpeg_bytes(color=(70, 70, 70))
                api.app.state.db_engine = db_engine
                api.app.state.db_session_factory = db_factory
                fake_req = SimpleNamespace(app=api.app, base_url="http://127.0.0.1:8000/")

                with patch.object(api, "get_cached_detector", return_value=_StubDetector([], [])), \
                     patch.object(api, "UPLOADS_DIR", uploads_dir), \
                     patch.object(api, "LIVE_INSPECT_DIR", inspect_dir), \
                     patch.object(api, "PUBLIC_BASE_URL", ""), \
                     patch.object(api, "run_in_threadpool", side_effect=_sync_threadpool), \
                     patch("starlette.datastructures.run_in_threadpool", side_effect=_sync_threadpool):
                    up1 = UploadFile(filename="dup1.jpg", file=io.BytesIO(img_bytes))
                    up2 = UploadFile(filename="dup2.jpg", file=io.BytesIO(img_bytes))
                    res1 = _run_coro_sync(api.inspect_image(request=fake_req, file=up1, test_image=None))
                    res2 = _run_coro_sync(api.inspect_image(request=fake_req, file=up2, test_image=None))

                    self.assertEqual(len(list(uploads_dir.iterdir())), 1)
                    self.assertEqual(res1["image_urls"]["original"], res2["image_urls"]["original"])

                    # Date filtering & lightweight summary (no detections loaded)
                    now_utc = datetime.now(timezone.utc)
                    yesterday = (now_utc - timedelta(days=1)).strftime("%Y-%m-%d")
                    today = now_utc.strftime("%Y-%m-%d")

                    out_past = _run_coro_sync(
                        api.get_inspections(
                            request=fake_req,
                            date_from=yesterday,
                            date_to=yesterday,
                        )
                    )
                    self.assertEqual(out_past["total"], 0)

                    out_today = _run_coro_sync(
                        api.get_inspections(
                            request=fake_req,
                            date_from=today,
                            date_to=today,
                            include_summary=False,
                        )
                    )
                    self.assertEqual(out_today["total"], 2)
                    self.assertNotIn("summary", out_today)

                    # Invalid date range raises 400
                    with self.assertRaises(HTTPException):
                        _run_coro_sync(
                            api.get_inspections(request=fake_req, date_from=today, date_to=yesterday)
                        )

                records, _, summary = list_inspections(db_factory, include_summary=False)
                self.assertIsNone(summary)
                self.assertEqual(len(records), 2)
            finally:
                db_engine.dispose()
                api.app.state.db_engine = None
                api.app.state.db_session_factory = None

    def test_geospatial_coordinate_validation_analytics_and_legacy_db_compatibility(self):
        # 1. Coordinate range and pair validation
        self.assertEqual(api._parse_optional_coordinates(None, None), (None, None))
        self.assertEqual(api._parse_optional_coordinates("  ", ""), (None, None))
        lat, lon = api._parse_optional_coordinates("28.6139", "77.2090")
        self.assertAlmostEqual(lat, 28.6139, places=4)
        self.assertAlmostEqual(lon, 77.2090, places=4)

        for bad_lat, bad_lon in [
            ("28.6139", None),
            (None, "77.2090"),
            ("-90.1", "77.2"),
            ("90.1", "77.2"),
            ("28.6", "180.5"),
            ("28.6", "-180.5"),
            ("nan", "77.2"),
            ("abc", "77.2"),
        ]:
            with self.assertRaises(HTTPException) as ctx:
                api._parse_optional_coordinates(bad_lat, bad_lon)
            self.assertEqual(ctx.exception.status_code, 400)

        # 2. Legacy inspections table without latitude/longitude stays compatible after init_db()
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            legacy_db_path = tmp / "legacy.db"
            legacy_engine = create_engine(f"sqlite:///{legacy_db_path.as_posix()}", future=True)
            with legacy_engine.begin() as conn:
                conn.execute(text(
                    "CREATE TABLE inspections ("
                    "id VARCHAR(64) PRIMARY KEY, created_at DATETIME NOT NULL, filename VARCHAR(255) NOT NULL, "
                    "source_type VARCHAR(32) NOT NULL, original_image_path VARCHAR(512) NOT NULL, "
                    "raw_annotated_image_path VARCHAR(512) NOT NULL, calibrated_image_path VARCHAR(512) NOT NULL, "
                    "final_result_image_path VARCHAR(512) NOT NULL, quality_before FLOAT NOT NULL, "
                    "quality_after FLOAT NOT NULL, quality_gain FLOAT NOT NULL, quality_status VARCHAR(32) NOT NULL, "
                    "calibration_status VARCHAR(32) NOT NULL, calibration_applied BOOLEAN NOT NULL, "
                    "calibration_reverted BOOLEAN NOT NULL, calibration_method VARCHAR(255) NOT NULL, "
                    "calibration_operations JSON NOT NULL, stability_score FLOAT NOT NULL, defect_count INTEGER NOT NULL, "
                    "raw_defect_count INTEGER NOT NULL, primary_defect_type VARCHAR(128) NOT NULL, "
                    "top_confidence FLOAT NOT NULL, raw_top_confidence FLOAT NOT NULL, reliability_score FLOAT NOT NULL, "
                    "reliability_status VARCHAR(32) NOT NULL, is_trustworthy BOOLEAN NOT NULL, "
                    "reliability_components JSON NOT NULL, thi FLOAT NOT NULL, condition VARCHAR(32) NOT NULL, "
                    "risk_level VARCHAR(32) NOT NULL, recommendation VARCHAR(255) NOT NULL, "
                    "priority VARCHAR(32) NOT NULL, reason TEXT NOT NULL)"
                ))
            legacy_engine.dispose()

            migrated_engine, migrated_factory = init_db(f"sqlite:///{legacy_db_path.as_posix()}")
            try:
                cols = {c["name"] for c in sa_inspect(migrated_engine).get_columns("inspections")}
                self.assertIn("latitude", cols)
                self.assertIn("longitude", cols)
            finally:
                migrated_engine.dispose()

            # 3. Geospatial persistence + hotspot/high-risk analytics via API
            ds_dir = tmp / "datasets"
            uploads_dir = tmp / "uploads"
            inspect_dir = tmp / "inspect"
            ds_dir.mkdir()
            uploads_dir.mkdir()
            inspect_dir.mkdir()
            (ds_dir / "geo_track.jpg").write_bytes(_jpeg_bytes())

            db_engine, db_factory = init_db(f"sqlite:///{(tmp / 'geo.db').as_posix()}")
            api.app.state.db_engine = db_engine
            api.app.state.db_session_factory = db_factory
            fake_req = SimpleNamespace(app=api.app, base_url="http://127.0.0.1:8000/")

            gap_det = [
                {
                    "class_id": 0,
                    "class_name": "railway-gap",
                    "confidence": 0.85,
                    "bbox_xyxy": [10.0, 10.0, 75.0, 75.0],
                },
                {
                    "class_id": 0,
                    "class_name": "railway-gap",
                    "confidence": 0.78,
                    "bbox_xyxy": [20.0, 20.0, 80.0, 80.0],
                },
            ]

            try:
                with patch.object(api, "DATASETS_DIR", ds_dir), \
                     patch.object(api, "UPLOADS_DIR", uploads_dir), \
                     patch.object(api, "LIVE_INSPECT_DIR", inspect_dir), \
                     patch.object(api, "PUBLIC_BASE_URL", ""), \
                     patch.object(api, "run_in_threadpool", side_effect=_sync_threadpool), \
                     patch("starlette.datastructures.run_in_threadpool", side_effect=_sync_threadpool):

                    # A: High-risk geotagged dataset inspection near 28.6139, 77.2090 (2 defects -> hotspot)
                    with patch.object(api, "get_cached_detector", return_value=_StubDetector(gap_det, gap_det)):
                        res_hot = _run_coro_sync(
                            api.inspect_image(
                                request=fake_req,
                                file=None,
                                test_image="geo_track.jpg",
                                latitude="28.6139",
                                longitude="77.2090",
                            )
                        )
                    self.assertAlmostEqual(res_hot["latitude"], 28.6139, places=4)
                    self.assertAlmostEqual(res_hot["longitude"], 77.2090, places=4)

                    # B: Low-risk geotagged upload far away (19.0760, 72.8777)
                    with patch.object(api, "get_cached_detector", return_value=_StubDetector([], [])):
                        up_ok = UploadFile(filename="clean_zone.jpg", file=io.BytesIO(_jpeg_bytes(color=(120, 120, 120))))
                        res_low = _run_coro_sync(
                            api.inspect_image(
                                request=fake_req,
                                file=up_ok,
                                test_image=None,
                                latitude="19.0760",
                                longitude="72.8777",
                            )
                        )

                    # C: Untagged inspection (must still succeed without GPS!)
                    with patch.object(api, "get_cached_detector", return_value=_StubDetector([], [])):
                        res_untagged = _run_coro_sync(
                            api.inspect_image(request=fake_req, file=None, test_image="geo_track.jpg")
                        )
                    self.assertIsNone(res_untagged["latitude"])
                    self.assertIsNone(res_untagged["longitude"])

                    geo_all = _run_coro_sync(api.get_geospatial_inspections(request=fake_req))
                    self.assertEqual(geo_all["total_inspections"], 3)
                    self.assertEqual(geo_all["geotagged_count"], 2)
                    self.assertEqual(geo_all["area_count"], 2)
                    self.assertEqual(geo_all["hotspot_count"], 1)
                    self.assertGreaterEqual(geo_all["high_risk_count"], 1)
                    self.assertEqual(len(geo_all["markers"]), 2)
                    self.assertEqual(geo_all["repeated_defect_hotspots"][0]["total_defects"], 2)

                    # Filtering by defect_type works on geospatial endpoint
                    geo_gap = _run_coro_sync(
                        api.get_geospatial_inspections(request=fake_req, defect_type="railway-gap")
                    )
                    self.assertEqual(geo_gap["geotagged_count"], 1)
                    self.assertEqual(geo_gap["markers"][0]["id"], res_hot["id"])

                    # Stored detail preserves coordinates without calling detector
                    with patch.object(api, "get_cached_detector", side_effect=AssertionError("Must not re-run YOLO")):
                        saved_low = _run_coro_sync(api.get_inspection_detail(res_low["id"], fake_req))
                    self.assertAlmostEqual(saved_low["latitude"], 19.0760, places=4)
                    self.assertAlmostEqual(saved_low["longitude"], 72.8777, places=4)
            finally:
                db_engine.dispose()
                api.app.state.db_engine = None
                api.app.state.db_session_factory = None


if __name__ == "__main__":
    unittest.main()
