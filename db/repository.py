"""Repository helpers for persisting and querying inspection history."""

from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import selectinload, sessionmaker

from .models import DefectDetection, Inspection


def _build_defect_rows(inspection_id: str, stage: str, defects: list) -> list[DefectDetection]:
    rows = []
    for item in defects:
        bbox = item.get("bounding_box") or {}
        rows.append(
            DefectDetection(
                inspection_id=inspection_id,
                stage=stage,
                class_name=str(item.get("class", "defect")),
                confidence=float(item.get("confidence", 0.0)),
                x1=float(bbox.get("x1", 0.0)),
                y1=float(bbox.get("y1", 0.0)),
                x2=float(bbox.get("x2", 0.0)),
                y2=float(bbox.get("y2", 0.0)),
            )
        )
    return rows


def save_inspection_record(
    session_factory: sessionmaker,
    payload: dict,
    source_type: str,
    relative_paths: dict,
) -> str:
    """
    Persists an Inspection and its raw + calibrated DefectDetection rows in one transaction.
    Returns ISO-8601 UTC timestamp string.
    """
    calib = payload["calibration"]
    if calib.get("reverted"):
        calib_status = "REVERTED"
    elif calib.get("applied"):
        calib_status = "APPLIED"
    else:
        calib_status = "OPTIMAL"

    raw_defects = payload.get("raw_detection", {}).get("defects", [])
    cal_defects = payload.get("detection", {}).get("defects", [])

    record = Inspection(
        id=str(payload["id"]),
        filename=str(payload["filename"]),
        source_type=source_type,
        original_image_path=str(relative_paths["original"]),
        raw_annotated_image_path=str(relative_paths["raw_annotated"]),
        calibrated_image_path=str(relative_paths["calibrated"]),
        final_result_image_path=str(relative_paths["annotated"]),
        quality_before=float(payload["quality_before"]),
        quality_after=float(payload["quality_after"]),
        quality_gain=float(payload["quality_gain"]),
        quality_status=str(payload["image_quality"].get("status", "GOOD")),
        calibration_status=calib_status,
        calibration_applied=bool(calib.get("applied", False)),
        calibration_reverted=bool(calib.get("reverted", False)),
        calibration_method=str(calib.get("method", "")),
        calibration_operations=list(payload.get("calibration_operations", [])),
        stability_score=float(payload["stability"]),
        defect_count=int(payload["defects"]),
        raw_defect_count=int(payload.get("raw_detection", {}).get("defect_count", 0)),
        primary_defect_type=str(payload.get("defect_type", "None")),
        top_confidence=float(payload.get("confidence", 0.0)),
        raw_top_confidence=float(payload.get("raw_detection", {}).get("confidence", 0.0)),
        reliability_score=float(payload["reliability"]["score"]),
        reliability_status=str(payload["reliability_status"]),
        is_trustworthy=bool(payload["is_trustworthy"]),
        reliability_components=dict(payload.get("components", {})),
        thi=float(payload["thi"]),
        condition=str(payload["condition"]),
        risk_level=str(payload["risk_level"]),
        recommendation=str(payload["recommendation"]),
        priority=str(payload["priority"]),
        reason=str(payload.get("reason", "")),
        latitude=None,
        longitude=None,
    )
    record.detections.extend(_build_defect_rows(record.id, "raw", raw_defects))
    record.detections.extend(_build_defect_rows(record.id, "calibrated", cal_defects))

    session = session_factory()
    try:
        session.add(record)
        session.commit()
        session.refresh(record)
        return record.created_at.isoformat()
    except Exception:
        session.rollback()
        raise
    finally:
        session.close()


def list_inspections(
    session_factory: sessionmaker,
    limit: int = 20,
    offset: int = 0,
    condition: Optional[str] = None,
    risk_level: Optional[str] = None,
    source_type: Optional[str] = None,
    trustworthy: Optional[bool] = None,
) -> tuple[list[Inspection], int, dict]:
    """Queries paginated inspection records ordered newest-first plus aggregate summary counts."""
    session = session_factory()
    try:
        stmt = select(Inspection).options(selectinload(Inspection.detections))
        count_stmt = select(func.count(Inspection.id))

        filters = []
        if condition:
            filters.append(Inspection.condition == condition.strip().upper())
        if risk_level:
            filters.append(Inspection.risk_level == risk_level.strip().upper())
        if source_type:
            filters.append(Inspection.source_type == source_type.strip().lower())
        if trustworthy is not None:
            filters.append(Inspection.is_trustworthy == trustworthy)

        for flt in filters:
            stmt = stmt.where(flt)
            count_stmt = count_stmt.where(flt)

        total = int(session.scalar(count_stmt) or 0)
        records = list(
            session.scalars(
                stmt.order_by(Inspection.created_at.desc(), Inspection.id.desc())
                .offset(offset)
                .limit(limit)
            ).all()
        )

        cond_rows = session.execute(
            select(Inspection.condition, func.count(Inspection.id)).group_by(Inspection.condition)
        ).all()
        risk_rows = session.execute(
            select(Inspection.risk_level, func.count(Inspection.id)).group_by(Inspection.risk_level)
        ).all()
        summary = {
            "condition_counts": {k: int(v) for k, v in cond_rows},
            "risk_counts": {k: int(v) for k, v in risk_rows},
        }
        return records, total, summary
    finally:
        session.close()


def get_inspection_by_id(session_factory: sessionmaker, inspection_id: str) -> Optional[Inspection]:
    """Fetches a single Inspection with its child DefectDetection records."""
    session = session_factory()
    try:
        stmt = (
            select(Inspection)
            .options(selectinload(Inspection.detections))
            .where(Inspection.id == inspection_id)
        )
        return session.scalar(stmt)
    finally:
        session.close()


def _serialize_defects_for_stage(detections: list[DefectDetection], stage: str) -> list[dict]:
    return [
        {
            "id": d.id,
            "stage": d.stage,
            "class": d.class_name,
            "confidence": float(d.confidence),
            "bounding_box": {
                "x1": round(float(d.x1), 1),
                "y1": round(float(d.y1), 1),
                "x2": round(float(d.x2), 1),
                "y2": round(float(d.y2), 1),
            },
        }
        for d in detections
        if d.stage == stage
    ]


def _resolve_url(base_url: str, rel_path: str) -> str:
    clean_rel = rel_path if rel_path.startswith("/") else f"/{rel_path}"
    return f"{base_url.rstrip('/')}{clean_rel}" if base_url else clean_rel


def serialize_inspection_summary(record: Inspection, base_url: str) -> dict:
    """Serializes a persisted Inspection for paginated list responses."""
    cal_defects = _serialize_defects_for_stage(record.detections, "calibrated")
    original_url = _resolve_url(base_url, record.original_image_path)
    raw_annotated_url = _resolve_url(base_url, record.raw_annotated_image_path)
    calibrated_url = _resolve_url(base_url, record.calibrated_image_path)
    annotated_url = _resolve_url(base_url, record.final_result_image_path)

    return {
        "id": record.id,
        "created_at": record.created_at.isoformat(),
        "filename": record.filename,
        "image": record.filename,
        "shortName": record.filename.split(".")[0][:20],
        "source_type": record.source_type,
        "quality_before": record.quality_before,
        "quality_after": record.quality_after,
        "quality_gain": record.quality_gain,
        "calibration_status": record.calibration_status,
        "calibration_applied": record.calibration_applied,
        "calibration_reverted": record.calibration_reverted,
        "stability": record.stability_score,
        "stability_pct": round(record.stability_score * 100, 1),
        "defects": record.defect_count,
        "raw_defects": record.raw_defect_count,
        "defect_type": record.primary_defect_type,
        "defect_classes": sorted({d["class"] for d in cal_defects}),
        "confidence": record.top_confidence,
        "reliability": record.reliability_score,
        "reliability_status": record.reliability_status,
        "is_trustworthy": record.is_trustworthy,
        "thi": record.thi,
        "condition": record.condition,
        "risk_level": record.risk_level,
        "recommendation": record.recommendation,
        "priority": record.priority,
        "latitude": record.latitude,
        "longitude": record.longitude,
        "image_urls": {
            "original": original_url,
            "raw_annotated": raw_annotated_url,
            "calibrated": calibrated_url,
            "annotated": annotated_url,
        },
    }


def serialize_inspection_detail(record: Inspection, base_url: str) -> dict:
    """Serializes a complete persisted Inspection matching POST /api/inspect response shape."""
    raw_defects = _serialize_defects_for_stage(record.detections, "raw")
    cal_defects = _serialize_defects_for_stage(record.detections, "calibrated")

    original_url = _resolve_url(base_url, record.original_image_path)
    raw_annotated_url = _resolve_url(base_url, record.raw_annotated_image_path)
    calibrated_url = _resolve_url(base_url, record.calibrated_image_path)
    annotated_url = _resolve_url(base_url, record.final_result_image_path)

    return {
        "success": True,
        "persisted": True,
        "id": record.id,
        "created_at": record.created_at.isoformat(),
        "filename": record.filename,
        "image": record.filename,
        "shortName": record.filename.split(".")[0][:20],
        "source_type": record.source_type,
        "original_image": original_url,
        "raw_annotated_image": raw_annotated_url,
        "calibrated_image": calibrated_url,
        "annotated_image": annotated_url,
        "raw_detection": {
            "detected": record.raw_defect_count > 0,
            "defect_count": record.raw_defect_count,
            "confidence": record.raw_top_confidence,
            "defects": raw_defects,
        },
        "detection": {
            "detected": record.defect_count > 0,
            "defect_count": record.defect_count,
            "defects": cal_defects,
        },
        "image_quality": {
            "score": record.quality_after,
            "score_before": record.quality_before,
            "gain": record.quality_gain,
            "status": record.quality_status,
        },
        "calibration": {
            "status": record.calibration_status,
            "applied": record.calibration_applied,
            "reverted": record.calibration_reverted,
            "method": record.calibration_method,
            "improvement": record.quality_gain,
            "operations": list(record.calibration_operations or []),
            "stability_score": record.stability_score,
        },
        "reliability": {
            "score": record.reliability_score,
            "status": record.reliability_status,
            "is_trustworthy": record.is_trustworthy,
            "confidence": record.top_confidence,
        },
        "quality_before": record.quality_before,
        "quality_after": record.quality_after,
        "quality_gain": record.quality_gain,
        "stability": record.stability_score,
        "stability_pct": round(record.stability_score * 100, 1),
        "defects": record.defect_count,
        "defect_type": record.primary_defect_type,
        "confidence": record.top_confidence,
        "reliability_status": record.reliability_status,
        "is_trustworthy": record.is_trustworthy,
        "thi": record.thi,
        "condition": record.condition,
        "risk_level": record.risk_level,
        "recommendation": record.recommendation,
        "priority": record.priority,
        "reason": record.reason,
        "calibration_operations": list(record.calibration_operations or []),
        "components": dict(record.reliability_components or {}),
        "latitude": record.latitude,
        "longitude": record.longitude,
        "image_urls": {
            "original": original_url,
            "raw_annotated": raw_annotated_url,
            "calibrated": calibrated_url,
            "annotated": annotated_url,
        },
    }
