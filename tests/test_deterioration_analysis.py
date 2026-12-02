"""
Automated tests for P2.3 Historical Track Deterioration Analysis & Explainable Decision Support.
"""

import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import api
from db import init_db, save_inspection_record
from db.deterioration import analyze_deterioration


def _run_coro_sync(coro):
    try:
        coro.send(None)
    except StopIteration as exc:
        return exc.value
    raise RuntimeError("Coroutine yielded unexpectedly during synchronous test execution.")


async def _sync_threadpool(fn, *args, **kwargs):
    return fn(*args, **kwargs)


def _sample_record(
    insp_id: str,
    created_at: datetime,
    thi: float,
    defects: int,
    risk_level: str,
    condition: str,
    reliability: float = 82.0,
    is_trustworthy: bool = True,
    latitude=None,
    longitude=None,
):
    return {
        "id": insp_id,
        "created_at": created_at.isoformat(),
        "filename": f"{insp_id}.jpg",
        "shortName": insp_id,
        "source_type": "upload",
        "thi": thi,
        "defects": defects,
        "defect_type": "railway-gap" if defects > 0 else "None",
        "reliability": reliability,
        "is_trustworthy": is_trustworthy,
        "condition": condition,
        "risk_level": risk_level,
        "latitude": latitude,
        "longitude": longitude,
    }


class TestDeteriorationAnalysis(unittest.TestCase):
    def test_detects_same_location_deterioration_and_isolates_unrelated_or_untagged_runs(self):
        t0 = datetime(2026, 11, 1, 10, 0, tzinfo=timezone.utc)
        t1 = t0 + timedelta(days=5)
        t2 = t1 + timedelta(days=5)

        records = [
            # Corridor A (28.6139, 77.2090): 3 chronological runs declining from 86 -> 44 with +2 defects
            _sample_record("run_a1", t0, thi=86.0, defects=0, risk_level="LOW", condition="GOOD", latitude=28.6139, longitude=77.2090),
            _sample_record("run_a2", t1, thi=66.0, defects=1, risk_level="MEDIUM", condition="MODERATE", latitude=28.61391, longitude=77.20902),
            _sample_record("run_a3", t2, thi=44.0, defects=2, risk_level="HIGH", condition="POOR", latitude=28.61392, longitude=77.20901),
            # Corridor B (19.0760, 72.8777): single run -> MUST be INSUFFICIENT_HISTORY
            _sample_record("run_b1", t1, thi=91.0, defects=0, risk_level="LOW", condition="EXCELLENT", latitude=19.0760, longitude=72.8777),
            # Untagged run (no GPS): MUST NOT trigger physical corridor deterioration
            _sample_record("run_u1", t2, thi=25.0, defects=4, risk_level="CRITICAL", condition="CRITICAL", latitude=None, longitude=None),
        ]

        result = analyze_deterioration(records)
        summary = result["summary"]

        self.assertEqual(summary["total_analyzed"], 5)
        self.assertEqual(summary["geotagged_count"], 4)
        self.assertEqual(summary["untagged_count"], 1)
        self.assertEqual(summary["location_count"], 2)
        self.assertEqual(summary["comparable_locations_count"], 1)
        self.assertEqual(summary["insufficient_history_count"], 1)
        self.assertEqual(summary["deteriorating_locations_count"], 1)
        self.assertEqual(summary["immediate_or_high_priority_count"], 1)

        corridor_a = result["locations"][0]
        self.assertEqual(corridor_a["deterioration_status"], "DETERIORATING")
        self.assertEqual(corridor_a["priority_category"], "IMMEDIATE_REVIEW")
        self.assertAlmostEqual(corridor_a["thi_change"], -42.0, places=2)
        self.assertEqual(corridor_a["defect_change"], 2)
        self.assertIsNotNone(corridor_a["thi_per_day"])
        self.assertAlmostEqual(corridor_a["thi_per_day"], -4.2, places=2)
        self.assertEqual(len(corridor_a["steps"]), 3)
        self.assertIn("advisory", corridor_a["disclaimer"].lower())
        self.assertTrue(any("declined" in r.lower() for r in corridor_a["reasons"]))

        corridor_b = result["locations"][1]
        self.assertEqual(corridor_b["deterioration_status"], "INSUFFICIENT_HISTORY")
        self.assertEqual(corridor_b["priority_category"], "ROUTINE_MONITORING")
        self.assertIsNone(corridor_b["thi_change"])
        self.assertIsNone(corridor_b["defect_change"])

        # Missing GPS is isolated cleanly
        self.assertEqual(result["untagged_overview"]["count"], 1)
        self.assertEqual(result["untagged_overview"]["high_risk_count"], 1)
        self.assertTrue(any("lack gps" in note.lower() for note in result["data_quality_notes"]))

    def test_low_reliability_requires_data_verification_and_rapid_runs_omit_daily_rate(self):
        t0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
        t1 = t0 + timedelta(minutes=5)

        records = [
            _sample_record("r1", t0, thi=85.0, defects=0, risk_level="LOW", condition="GOOD", reliability=88.0, latitude=12.9716, longitude=77.5946),
            _sample_record("r2", t1, thi=55.0, defects=1, risk_level="MEDIUM", condition="POOR", reliability=41.0, is_trustworthy=False, latitude=12.9716, longitude=77.5946),
        ]

        result = analyze_deterioration(records)
        loc = result["locations"][0]
        self.assertEqual(loc["priority_category"], "VERIFY_DATA_QUALITY")
        self.assertIsNone(loc["thi_per_day"])
        self.assertTrue(any("reliability" in r.lower() for r in loc["reasons"]))

    def test_deterioration_api_endpoint_reads_sqlite_without_detector_or_lazy_loads(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            tmp = Path(tmpdir)
            db_engine, db_factory = init_db(f"sqlite:///{(tmp / 'det_api.db').as_posix()}")
            api.app.state.db_engine = db_engine
            api.app.state.db_session_factory = db_factory
            fake_req = SimpleNamespace(app=api.app, base_url="http://127.0.0.1:8000/")

            try:
                rel_paths = {
                    "original": "/outputs/live_uploads/a.jpg",
                    "raw_annotated": "/outputs/live_inspection/run_1/raw.jpg",
                    "calibrated": "/outputs/live_inspection/run_1/cal.jpg",
                    "annotated": "/outputs/live_inspection/run_1/fin.jpg",
                }
                for idx, (thi, defects, risk, cond) in enumerate([
                    (88.0, 0, "LOW", "GOOD"),
                    (62.0, 1, "MEDIUM", "MODERATE"),
                ]):
                    payload = {
                        "id": f"run_det_{idx}",
                        "filename": f"seg_{idx}.jpg",
                        "quality_before": 72.0,
                        "quality_after": 78.0,
                        "quality_gain": 6.0,
                        "image_quality": {"status": "GOOD"},
                        "calibration": {"applied": False, "reverted": False, "method": "None"},
                        "calibration_operations": ["None (Quality Optimal)"],
                        "stability": 1.0,
                        "defects": defects,
                        "defect_type": "railway-gap" if defects > 0 else "None",
                        "confidence": 0.72 if defects > 0 else 0.0,
                        "raw_detection": {"defect_count": defects, "confidence": 0.7 if defects > 0 else 0.0, "defects": []},
                        "detection": {"defect_count": defects, "defects": []},
                        "reliability": {"score": 82.0},
                        "reliability_status": "HIGH",
                        "is_trustworthy": True,
                        "components": {},
                        "thi": thi,
                        "condition": cond,
                        "risk_level": risk,
                        "recommendation": "SCHEDULE DETAILED INSPECTION",
                        "priority": risk,
                        "reason": "test",
                        "latitude": 13.0827,
                        "longitude": 80.2707,
                    }
                    save_inspection_record(db_factory, payload, "dataset", rel_paths)

                with patch.object(api, "run_in_threadpool", side_effect=_sync_threadpool), \
                     patch.object(api, "get_cached_detector", side_effect=AssertionError("Detector must not run")):
                    out = _run_coro_sync(api.get_deterioration_intelligence(request=fake_req))

                self.assertEqual(out["summary"]["total_analyzed"], 2)
                self.assertEqual(out["summary"]["comparable_locations_count"], 1)
                self.assertEqual(out["summary"]["deteriorating_locations_count"], 1)
                self.assertEqual(out["locations"][0]["deterioration_status"], "DETERIORATING")
            finally:
                db_engine.dispose()
                api.app.state.db_engine = None
                api.app.state.db_session_factory = None

    def test_p24_maintenance_intelligence_recommendations_scheduling_and_dedup(self):
        t0 = datetime(2026, 11, 10, 9, 0, tzinfo=timezone.utc)
        t1 = t0 + timedelta(days=4)

        records = [
            # Confirmed deterioration with railway-gap defects
            _sample_record("g1", t0, thi=84.0, defects=0, risk_level="LOW", condition="GOOD", reliability=85.0, latitude=28.6139, longitude=77.2090),
            _sample_record("g2", t1, thi=42.0, defects=2, risk_level="HIGH", condition="POOR", reliability=84.0, latitude=28.6139, longitude=77.2090),
            # Single baseline run -> insufficient history & routine monitoring
            _sample_record("s1", t1, thi=90.0, defects=0, risk_level="LOW", condition="EXCELLENT", reliability=90.0, latitude=19.0760, longitude=72.8777),
            # Low reliability run -> unreliable evidence & data verification
            _sample_record("u1", t0, thi=80.0, defects=0, risk_level="LOW", condition="GOOD", reliability=86.0, latitude=12.9716, longitude=77.5946),
            _sample_record("u2", t1, thi=50.0, defects=1, risk_level="MEDIUM", condition="POOR", reliability=38.0, is_trustworthy=False, latitude=12.9716, longitude=77.5946),
        ]

        result = analyze_deterioration(records)
        summary = result["summary"]

        self.assertEqual(summary["confirmed_deterioration_count"], 1)
        self.assertEqual(summary["unreliable_locations_count"], 1)
        self.assertEqual(summary["priority_distribution"]["IMMEDIATE_REVIEW"], 1)
        self.assertEqual(summary["priority_distribution"]["VERIFY_DATA_QUALITY"], 1)
        self.assertEqual(summary["priority_distribution"]["ROUTINE_MONITORING"], 1)

        # Deduplicated recommendations: one per geotagged location + latest inspection
        recs = result["maintenance_recommendations"]
        self.assertEqual(len(recs), 3)
        rec_keys = [(r["cell_key"], r["latest_inspection_id"]) for r in recs]
        self.assertEqual(len(rec_keys), len(set(rec_keys)))

        urgent_rec = recs[0]
        self.assertEqual(urgent_rec["urgency_tier"], "IMMEDIATE_INSPECTION")
        self.assertIn("railway-gap", urgent_rec["defect_categories"])
        self.assertIn("prototype advisory", urgent_rec["follow_up_interval"].lower())
        self.assertIn("engineering judgment", urgent_rec["engineering_disclaimer"].lower())
        self.assertNotIn("predicted_failure_date", urgent_rec)

        routine_rec = [r for r in recs if r["priority_category"] == "ROUTINE_MONITORING"][0]
        self.assertEqual(routine_rec["urgency_tier"], "ROUTINE_MONITORING")
        self.assertEqual(routine_rec["evidence_status"], "INSUFFICIENT_HISTORY")

        verify_rec = [r for r in recs if r["priority_category"] == "VERIFY_DATA_QUALITY"][0]
        self.assertEqual(verify_rec["urgency_tier"], "DATA_VERIFICATION")
        self.assertEqual(verify_rec["evidence_status"], "UNRELIABLE_EVIDENCE")


if __name__ == "__main__":
    unittest.main()
