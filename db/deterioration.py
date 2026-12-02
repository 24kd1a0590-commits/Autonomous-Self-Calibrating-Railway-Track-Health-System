"""Pure historical track health trend, deterioration, and explainable decision-support analysis."""

from datetime import datetime
from typing import Any, Optional

from .maintenance_intelligence import (
    PRIORITY_ORDER,
    PROTOTYPE_ENGINEERING_DISCLAIMER,
    build_location_maintenance_intelligence,
)

RISK_RANK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}


def _parse_dt(iso_str: str) -> Optional[datetime]:
    if not iso_str:
        return None
    try:
        return datetime.fromisoformat(str(iso_str).replace("Z", "+00:00"))
    except ValueError:
        return None


def analyze_deterioration(chronological_records: list[dict[str, Any]]) -> dict[str, Any]:
    """
    Computes historical trend timelines, same-location deterioration assessments,
    and explainable maintenance priorities from ordered summary records (oldest -> newest).
    """
    timeline = []
    geotagged_groups: dict[tuple[float, float], list[dict[str, Any]]] = {}
    untagged_runs: list[dict[str, Any]] = []

    thi_sum = 0.0
    rel_sum = 0.0
    total_defects = 0

    for item in chronological_records:
        lat = item.get("latitude")
        lon = item.get("longitude")
        has_gps = lat is not None and lon is not None

        thi_val = float(item.get("thi", 0.0))
        rel_val = float(item.get("reliability", 0.0))
        defects_val = int(item.get("defects", 0))

        thi_sum += thi_val
        rel_sum += rel_val
        total_defects += defects_val

        point = {
            "id": item["id"],
            "created_at": item["created_at"],
            "filename": item["filename"],
            "shortName": item.get("shortName") or item["filename"],
            "source_type": item.get("source_type", "dataset"),
            "thi": round(thi_val, 2),
            "defects": defects_val,
            "defect_type": item.get("defect_type", "None"),
            "reliability": round(rel_val, 2),
            "is_trustworthy": bool(item.get("is_trustworthy", True)),
            "condition": item.get("condition", "UNKNOWN"),
            "risk_level": item.get("risk_level", "LOW"),
            "latitude": lat,
            "longitude": lon,
            "has_gps": has_gps,
        }
        timeline.append(point)

        if has_gps:
            cell = (round(float(lat), 3), round(float(lon), 3))
            geotagged_groups.setdefault(cell, []).append(point)
        else:
            untagged_runs.append(point)

    total_analyzed = len(chronological_records)
    locations: list[dict[str, Any]] = []
    deteriorating_count = 0
    insufficient_history_count = 0
    comparable_locations_count = 0

    for (cell_lat, cell_lon), runs in geotagged_groups.items():
        count = len(runs)
        baseline = runs[0]
        latest = runs[-1]
        lat_center = round(sum(float(r["latitude"]) for r in runs) / count, 6)
        lon_center = round(sum(float(r["longitude"]) for r in runs) / count, 6)
        cell_key = f"{cell_lat:.3f},{cell_lon:.3f}"

        steps = []
        for idx, run in enumerate(runs):
            prev = runs[idx - 1] if idx > 0 else None
            steps.append({
                "id": run["id"],
                "created_at": run["created_at"],
                "shortName": run["shortName"],
                "thi": run["thi"],
                "defects": run["defects"],
                "defect_type": run["defect_type"],
                "reliability": run["reliability"],
                "condition": run["condition"],
                "risk_level": run["risk_level"],
                "is_trustworthy": run["is_trustworthy"],
                "thi_delta_prev": round(run["thi"] - prev["thi"], 2) if prev else None,
                "defects_delta_prev": run["defects"] - prev["defects"] if prev else None,
                "thi_delta_baseline": round(run["thi"] - baseline["thi"], 2) if idx > 0 else 0.0,
                "defects_delta_baseline": run["defects"] - baseline["defects"] if idx > 0 else 0,
            })

        if count < 2:
            insufficient_history_count += 1
            deterioration_status = "INSUFFICIENT_HISTORY"
            thi_change = None
            recent_thi_change = None
            defect_change = None
            recent_defect_change = None
            reliability_change = None
            thi_per_day = None
            risk_escalated = False
            elapsed_hours = 0.0
        else:
            comparable_locations_count += 1
            previous = runs[-2]
            thi_change = round(latest["thi"] - baseline["thi"], 2)
            recent_thi_change = round(latest["thi"] - previous["thi"], 2)
            defect_change = int(latest["defects"]) - int(baseline["defects"])
            recent_defect_change = int(latest["defects"]) - int(previous["defects"])
            reliability_change = round(latest["reliability"] - baseline["reliability"], 2)

            dt_start = _parse_dt(baseline["created_at"])
            dt_end = _parse_dt(latest["created_at"])
            elapsed_hours = (
                max(0.0, (dt_end - dt_start).total_seconds() / 3600.0)
                if dt_start and dt_end
                else 0.0
            )
            thi_per_day = (
                round(thi_change / (elapsed_hours / 24.0), 2)
                if elapsed_hours >= 1.0
                else None
            )

            risk_escalated = RISK_RANK.get(latest["risk_level"], 0) > RISK_RANK.get(baseline["risk_level"], 0)
            worsened_thi = thi_change <= -5.0 or recent_thi_change <= -5.0
            worsened_defects = defect_change >= 1 or recent_defect_change >= 1
            if (worsened_thi or worsened_defects or risk_escalated) and (
                latest["thi"] <= baseline["thi"] or worsened_defects or risk_escalated
            ):
                deterioration_status = "DETERIORATING"
                deteriorating_count += 1
            elif thi_change >= 5.0 and defect_change <= 0 and not risk_escalated:
                deterioration_status = "IMPROVING"
            elif latest["risk_level"] in {"MEDIUM", "HIGH", "CRITICAL"}:
                deterioration_status = "STABLE_ELEVATED"
            else:
                deterioration_status = "STABLE"

        decision = build_location_maintenance_intelligence(
            cell_key=cell_key,
            runs=runs,
            latest=latest,
            baseline=baseline,
            deterioration_status=deterioration_status,
            thi_change=thi_change,
            defect_change=defect_change,
            thi_per_day=thi_per_day,
            risk_escalated=risk_escalated,
        )

        locations.append({
            "cell_key": cell_key,
            "latitude": lat_center,
            "longitude": lon_center,
            "inspection_count": count,
            "baseline_inspection_id": baseline["id"],
            "latest_inspection_id": latest["id"],
            "first_inspected_at": baseline["created_at"],
            "last_inspected_at": latest["created_at"],
            "elapsed_hours": round(elapsed_hours, 2),
            "baseline_thi": baseline["thi"],
            "latest_thi": latest["thi"],
            "thi_change": thi_change,
            "recent_thi_change": recent_thi_change,
            "thi_per_day": thi_per_day,
            "baseline_defects": baseline["defects"],
            "latest_defects": latest["defects"],
            "defect_change": defect_change,
            "recent_defect_change": recent_defect_change,
            "baseline_reliability": baseline["reliability"],
            "latest_reliability": latest["reliability"],
            "reliability_change": reliability_change,
            "latest_condition": latest["condition"],
            "latest_risk_level": latest["risk_level"],
            "is_trustworthy": latest["is_trustworthy"],
            "risk_escalated": risk_escalated,
            "deterioration_status": deterioration_status,
            "priority_category": decision["priority_category"],
            "priority_level": decision["priority_level"],
            "advisory_action": decision["advisory_action"],
            "reasons": decision["reasons"],
            "disclaimer": decision["disclaimer"],
            "evidence_status": decision["evidence_status"],
            "evidence_summary": decision["evidence_summary"],
            "defect_categories": decision["defect_categories"],
            "follow_up_schedule": decision["follow_up_schedule"],
            "recommendations": decision["recommendations"],
            "priority_factors": decision["priority_factors"],
            "steps": steps,
        })

    locations.sort(
        key=lambda loc: (
            PRIORITY_ORDER.get(loc["priority_category"], 99),
            0 if loc["deterioration_status"] == "DETERIORATING" else 1,
            -loc["latest_defects"],
            loc["latest_thi"],
        )
    )

    priority_distribution = {key: 0 for key in PRIORITY_ORDER}
    evidence_distribution: dict[str, int] = {
        "CONFIRMED_DETERIORATION": 0,
        "INSUFFICIENT_HISTORY": 0,
        "UNRELIABLE_EVIDENCE": 0,
        "STABLE_ELEVATED": 0,
        "CONFIRMED_STABLE": 0,
        "CONFIRMED_IMPROVING": 0,
    }
    urgency_distribution: dict[str, int] = {
        "IMMEDIATE_INSPECTION": 0,
        "TARGETED_INSPECTION": 0,
        "DATA_VERIFICATION": 0,
        "ROUTINE_MONITORING": 0,
    }
    maintenance_recommendations: list[dict[str, Any]] = []
    seen_rec_keys: set[tuple[str, str]] = set()

    for loc in locations:
        prio = loc["priority_category"]
        if prio in priority_distribution:
            priority_distribution[prio] += 1
        ev = loc["evidence_status"]
        evidence_distribution[ev] = evidence_distribution.get(ev, 0) + 1

        for rec in loc.get("recommendations", []):
            dedup_key = (loc["cell_key"], rec["latest_inspection_id"])
            if dedup_key in seen_rec_keys:
                continue
            seen_rec_keys.add(dedup_key)
            tier = rec["urgency_tier"]
            urgency_distribution[tier] = urgency_distribution.get(tier, 0) + 1
            maintenance_recommendations.append({
                **rec,
                "latitude": loc["latitude"],
                "longitude": loc["longitude"],
                "inspection_count": loc["inspection_count"],
                "latest_thi": loc["latest_thi"],
                "latest_risk_level": loc["latest_risk_level"],
                "latest_reliability": loc["latest_reliability"],
                "deterioration_status": loc["deterioration_status"],
            })

    untagged_high_risk = sum(1 for r in untagged_runs if r["risk_level"] in {"HIGH", "CRITICAL"})
    data_quality_notes: list[str] = []
    if len(untagged_runs) > 0:
        data_quality_notes.append(
            f"{len(untagged_runs)} inspection(s) lack GPS coordinates and are excluded from physical location "
            "deterioration tracking so unrelated segments are not conflated."
        )
    if insufficient_history_count > 0:
        data_quality_notes.append(
            f"{insufficient_history_count} geotagged location(s) currently have only 1 inspection "
            "(INSUFFICIENT_HISTORY); repeat inspections at the same coordinates are needed to confirm trends."
        )
    if priority_distribution["VERIFY_DATA_QUALITY"] > 0:
        data_quality_notes.append(
            f"{priority_distribution['VERIFY_DATA_QUALITY']} location(s) flagged for data quality verification "
            "due to low inspection reliability (<50% or untrustworthy observation)."
        )
    if total_analyzed == 0:
        data_quality_notes.append("No inspections match the selected filters.")

    return {
        "summary": {
            "total_analyzed": total_analyzed,
            "geotagged_count": total_analyzed - len(untagged_runs),
            "untagged_count": len(untagged_runs),
            "location_count": len(locations),
            "comparable_locations_count": comparable_locations_count,
            "insufficient_history_count": insufficient_history_count,
            "deteriorating_locations_count": deteriorating_count,
            "confirmed_deterioration_count": evidence_distribution["CONFIRMED_DETERIORATION"],
            "unreliable_locations_count": evidence_distribution["UNRELIABLE_EVIDENCE"],
            "immediate_or_high_priority_count": sum(
                1 for loc in locations if loc["priority_category"] in {"IMMEDIATE_REVIEW", "HIGH_PRIORITY"}
            ),
            "priority_distribution": priority_distribution,
            "evidence_distribution": evidence_distribution,
            "urgency_distribution": urgency_distribution,
            "avg_thi": round(thi_sum / total_analyzed, 2) if total_analyzed else 0.0,
            "avg_reliability": round(rel_sum / total_analyzed, 2) if total_analyzed else 0.0,
            "total_defects": total_defects,
        },
        "engineering_disclaimer": PROTOTYPE_ENGINEERING_DISCLAIMER,
        "data_quality_notes": data_quality_notes,
        "timeline": timeline,
        "locations": locations,
        "maintenance_recommendations": maintenance_recommendations,
        "untagged_overview": {
            "count": len(untagged_runs),
            "high_risk_count": untagged_high_risk,
            "latest_runs": list(reversed(untagged_runs[-10:])),
        },
    }
