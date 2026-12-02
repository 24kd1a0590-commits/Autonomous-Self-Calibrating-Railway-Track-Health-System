"""Repository helpers for persisting and querying inspection history."""

from datetime import datetime
from typing import Optional

from sqlalchemy import case, exists, func, select
from sqlalchemy.orm import load_only, selectinload, sessionmaker

from .deterioration import analyze_deterioration
from .models import DefectDetection, Inspection

# Scalar-only column projection for fast paginated inspection summaries.
SUMMARY_COLUMNS = (
    Inspection.id,
    Inspection.created_at,
    Inspection.filename,
    Inspection.source_type,
    Inspection.original_image_path,
    Inspection.raw_annotated_image_path,
    Inspection.calibrated_image_path,
    Inspection.final_result_image_path,
    Inspection.quality_before,
    Inspection.quality_after,
    Inspection.quality_gain,
    Inspection.calibration_status,
    Inspection.calibration_applied,
    Inspection.calibration_reverted,
    Inspection.stability_score,
    Inspection.defect_count,
    Inspection.raw_defect_count,
    Inspection.primary_defect_type,
    Inspection.top_confidence,
    Inspection.reliability_score,
    Inspection.reliability_status,
    Inspection.is_trustworthy,
    Inspection.thi,
    Inspection.condition,
    Inspection.risk_level,
    Inspection.recommendation,
    Inspection.priority,
    Inspection.latitude,
    Inspection.longitude,
)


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
        latitude=float(payload["latitude"]) if payload.get("latitude") is not None else None,
        longitude=float(payload["longitude"]) if payload.get("longitude") is not None else None,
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


def _build_inspection_filters(
    condition: Optional[str] = None,
    risk_level: Optional[str] = None,
    source_type: Optional[str] = None,
    trustworthy: Optional[bool] = None,
    defect_type: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    has_location: Optional[bool] = None,
) -> list:
    filters = []
    if condition:
        filters.append(Inspection.condition == condition.strip().upper())
    if risk_level:
        filters.append(Inspection.risk_level == risk_level.strip().upper())
    if source_type:
        filters.append(Inspection.source_type == source_type.strip().lower())
    if trustworthy is not None:
        filters.append(Inspection.is_trustworthy == trustworthy)
    if defect_type:
        cleaned_defect = defect_type.strip().lower()
        if cleaned_defect == "none":
            filters.append(Inspection.defect_count == 0)
        else:
            filters.append(
                (func.lower(Inspection.primary_defect_type) == cleaned_defect)
                | exists(
                    select(DefectDetection.id).where(
                        DefectDetection.inspection_id == Inspection.id,
                        DefectDetection.stage == "calibrated",
                        func.lower(DefectDetection.class_name) == cleaned_defect,
                    )
                )
            )
    if date_from is not None:
        filters.append(Inspection.created_at >= date_from)
    if date_to is not None:
        filters.append(Inspection.created_at <= date_to)
    if has_location is True:
        filters.append(Inspection.latitude.is_not(None))
        filters.append(Inspection.longitude.is_not(None))
    elif has_location is False:
        filters.append(Inspection.latitude.is_(None) | Inspection.longitude.is_(None))
    return filters


def list_inspections(
    session_factory: sessionmaker,
    limit: int = 20,
    offset: int = 0,
    condition: Optional[str] = None,
    risk_level: Optional[str] = None,
    source_type: Optional[str] = None,
    trustworthy: Optional[bool] = None,
    defect_type: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    has_location: Optional[bool] = None,
    include_summary: bool = True,
) -> tuple[list[Inspection], int, Optional[dict]]:
    """Queries lightweight paginated inspection summaries ordered newest-first."""
    session = session_factory()
    try:
        stmt = select(Inspection).options(load_only(*SUMMARY_COLUMNS))
        count_stmt = select(func.count(Inspection.id))

        filters = _build_inspection_filters(
            condition=condition,
            risk_level=risk_level,
            source_type=source_type,
            trustworthy=trustworthy,
            defect_type=defect_type,
            date_from=date_from,
            date_to=date_to,
            has_location=has_location,
        )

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

        summary = None
        if include_summary:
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


def get_geospatial_analytics(
    session_factory: sessionmaker,
    base_url: str,
    condition: Optional[str] = None,
    risk_level: Optional[str] = None,
    source_type: Optional[str] = None,
    defect_type: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    limit: int = 500,
) -> dict:
    """Returns geotagged inspection markers and spatial hotspot/area analytics."""
    session = session_factory()
    try:
        base_filters = _build_inspection_filters(
            condition=condition,
            risk_level=risk_level,
            source_type=source_type,
            defect_type=defect_type,
            date_from=date_from,
            date_to=date_to,
            has_location=None,
        )
        geo_filters = _build_inspection_filters(
            condition=condition,
            risk_level=risk_level,
            source_type=source_type,
            defect_type=defect_type,
            date_from=date_from,
            date_to=date_to,
            has_location=True,
        )

        # Single aggregate query for both total_inspections and geotagged_count.
        counts_stmt = select(
            func.count(Inspection.id).label("total_count"),
            func.coalesce(
                func.sum(
                    case(
                        (Inspection.latitude.is_not(None) & Inspection.longitude.is_not(None), 1),
                        else_=0,
                    )
                ),
                0,
            ).label("geo_count"),
        )
        geo_stmt = select(Inspection).options(load_only(*SUMMARY_COLUMNS))

        for flt in base_filters:
            counts_stmt = counts_stmt.where(flt)
        for flt in geo_filters:
            geo_stmt = geo_stmt.where(flt)

        counts_row = session.execute(counts_stmt).one()
        total_inspections = int(counts_row.total_count or 0)
        geotagged_count = int(counts_row.geo_count or 0)
        records = list(
            session.scalars(
                geo_stmt.order_by(Inspection.created_at.desc(), Inspection.id.desc()).limit(limit)
            ).all()
        )

        markers = [serialize_inspection_summary(r, base_url) for r in records]
        high_risk_locations = []
        cells: dict[tuple[float, float], dict] = {}

        for m in markers:
            lat = m["latitude"]
            lon = m["longitude"]
            if lat is None or lon is None:
                continue

            if m["risk_level"] in {"HIGH", "CRITICAL"}:
                high_risk_locations.append(m)

            key = (round(lat, 3), round(lon, 3))
            bucket = cells.get(key)
            if bucket is None:
                bucket = {
                    "cell_key": f"{key[0]:.3f},{key[1]:.3f}",
                    "lat_sum": 0.0,
                    "lon_sum": 0.0,
                    "thi_sum": 0.0,
                    "inspection_count": 0,
                    "defect_inspections_count": 0,
                    "total_defects": 0,
                    "high_risk_count": 0,
                    "defect_types": set(),
                    "inspection_ids": [],
                    "risk_breakdown": {"LOW": 0, "MEDIUM": 0, "HIGH": 0, "CRITICAL": 0},
                }
                cells[key] = bucket

            bucket["lat_sum"] += lat
            bucket["lon_sum"] += lon
            bucket["thi_sum"] += float(m["thi"])
            bucket["inspection_count"] += 1
            bucket["total_defects"] += int(m["defects"])
            if int(m["defects"]) > 0:
                bucket["defect_inspections_count"] += 1
            if m["risk_level"] in bucket["risk_breakdown"]:
                bucket["risk_breakdown"][m["risk_level"]] += 1
            if m["risk_level"] in {"HIGH", "CRITICAL"}:
                bucket["high_risk_count"] += 1
            if m["defect_type"] and m["defect_type"] != "None":
                bucket["defect_types"].add(m["defect_type"])
            bucket["inspection_ids"].append(m["id"])

        area_distribution = []
        repeated_defect_hotspots = []
        for bucket in cells.values():
            count = bucket["inspection_count"]
            area_item = {
                "cell_key": bucket["cell_key"],
                "latitude": round(bucket["lat_sum"] / count, 6),
                "longitude": round(bucket["lon_sum"] / count, 6),
                "inspection_count": count,
                "defect_inspections_count": bucket["defect_inspections_count"],
                "total_defects": bucket["total_defects"],
                "avg_thi": round(bucket["thi_sum"] / count, 2),
                "high_risk_count": bucket["high_risk_count"],
                "defect_types": sorted(bucket["defect_types"]),
                "risk_breakdown": bucket["risk_breakdown"],
                "inspection_ids": bucket["inspection_ids"],
            }
            area_distribution.append(area_item)
            if bucket["total_defects"] >= 2 or bucket["defect_inspections_count"] >= 2:
                repeated_defect_hotspots.append(area_item)

        area_distribution.sort(key=lambda c: (-c["inspection_count"], -c["total_defects"], c["avg_thi"]))
        repeated_defect_hotspots.sort(key=lambda c: (-c["total_defects"], -c["defect_inspections_count"], c["avg_thi"]))

        return {
            "total_inspections": total_inspections,
            "geotagged_count": geotagged_count,
            "high_risk_count": len(high_risk_locations),
            "area_count": len(area_distribution),
            "hotspot_count": len(repeated_defect_hotspots),
            "markers": markers,
            "area_distribution": area_distribution,
            "repeated_defect_hotspots": repeated_defect_hotspots,
            "high_risk_locations": high_risk_locations,
        }
    finally:
        session.close()


DETERIORATION_COLUMNS = (
    Inspection.id,
    Inspection.created_at,
    Inspection.filename,
    Inspection.source_type,
    Inspection.thi,
    Inspection.defect_count,
    Inspection.primary_defect_type,
    Inspection.reliability_score,
    Inspection.is_trustworthy,
    Inspection.condition,
    Inspection.risk_level,
    Inspection.latitude,
    Inspection.longitude,
)


def get_deterioration_analytics(
    session_factory: sessionmaker,
    base_url: str,
    condition: Optional[str] = None,
    risk_level: Optional[str] = None,
    source_type: Optional[str] = None,
    defect_type: Optional[str] = None,
    date_from: Optional[datetime] = None,
    date_to: Optional[datetime] = None,
    limit: int = 500,
) -> dict:
    """Loads lightweight chronological inspection summaries and computes deterioration intelligence."""
    del base_url  # Reserved for API parity; deterioration payload uses IDs and scalar metrics only.
    session = session_factory()
    try:
        stmt = select(*DETERIORATION_COLUMNS)
        filters = _build_inspection_filters(
            condition=condition,
            risk_level=risk_level,
            source_type=source_type,
            defect_type=defect_type,
            date_from=date_from,
            date_to=date_to,
            has_location=None,
        )
        for flt in filters:
            stmt = stmt.where(flt)

        # Fetch newest up to limit using lightweight scalar rows, then order oldest -> newest.
        rows = session.execute(
            stmt.order_by(Inspection.created_at.desc(), Inspection.id.desc()).limit(limit)
        ).all()
        rows.reverse()
        serialized = [
            {
                "id": row.id,
                "created_at": row.created_at.isoformat(),
                "filename": row.filename,
                "shortName": row.filename.split(".")[0][:20],
                "source_type": row.source_type,
                "thi": round(float(row.thi), 2),
                "defects": int(row.defect_count),
                "defect_type": row.primary_defect_type,
                "reliability": round(float(row.reliability_score), 2),
                "is_trustworthy": bool(row.is_trustworthy),
                "condition": row.condition,
                "risk_level": row.risk_level,
                "latitude": float(row.latitude) if row.latitude is not None else None,
                "longitude": float(row.longitude) if row.longitude is not None else None,
            }
            for row in rows
        ]
        return analyze_deterioration(serialized)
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
    """Serializes a lightweight persisted Inspection without lazy-loading detections."""
    original_url = _resolve_url(base_url, record.original_image_path)
    raw_annotated_url = _resolve_url(base_url, record.raw_annotated_image_path)
    calibrated_url = _resolve_url(base_url, record.calibrated_image_path)
    annotated_url = _resolve_url(base_url, record.final_result_image_path)
    primary = record.primary_defect_type or "None"
    defect_classes = [primary] if primary != "None" and record.defect_count > 0 else []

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
        "defect_type": primary,
        "defect_classes": defect_classes,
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
