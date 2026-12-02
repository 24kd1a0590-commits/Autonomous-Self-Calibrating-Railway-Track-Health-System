"""Modular P2.4 Predictive Maintenance Intelligence & Inspection Scheduling Support.

Produces explainable maintenance priority intelligence, defect-aware actionable
recommendations, and prototype advisory follow-up inspection intervals from
observed historical inspection records.

IMPORTANT:
- Prototype decision-support outputs only; never replaces professional railway
  engineering judgment or official railway maintenance standards.
- Never fabricates predictions, failure dates, GPS coordinates, or inspections.
"""

from typing import Any, Optional

PRIORITY_ORDER = {
    "IMMEDIATE_REVIEW": 0,
    "HIGH_PRIORITY": 1,
    "VERIFY_DATA_QUALITY": 2,
    "SCHEDULED_MONITORING": 3,
    "ROUTINE_MONITORING": 4,
}

PROTOTYPE_ENGINEERING_DISCLAIMER = (
    "Prototype decision-support advisory based strictly on observed inspections; "
    "does not replace professional railway engineering judgment or official maintenance "
    "standards, and does not predict unverified failure dates."
)

SCHEDULE_ADVISORY_NOTE = (
    "Prototype advisory interval only — not an official railway maintenance standard."
)

# Defect-category guidance templates (prototype advisory only).
_DEFECT_GUIDANCE: dict[str, dict[str, str]] = {
    "railway-gap": {
        "focus": "rail joint / gap widening and fastening integrity",
        "check": "measure joint gap clearance, inspect fishplates, bolts, and adjacent sleepers",
    },
    "crack": {
        "focus": "rail head/web surface cracking or fatigue propagation",
        "check": "perform visual and ultrasonic/NDT crack verification along the affected rail section",
    },
    "broken-rail": {
        "focus": "suspected rail fracture or structural discontinuity",
        "check": "conduct immediate structural continuity check and evaluate temporary speed restriction",
    },
    "missing-fastener": {
        "focus": "missing or loose rail clips/fasteners",
        "check": "inspect fastener torque, clip seating, and tie-plate stability across adjacent sleepers",
    },
    "wear": {
        "focus": "railhead wear or profile degradation",
        "check": "measure railhead profile wear and check gauge/alignment tolerances",
    },
}


def _normalize_defect_categories(runs: list[dict[str, Any]]) -> list[str]:
    """Extracts unique, non-empty defect categories observed across runs in order."""
    seen: set[str] = set()
    categories: list[str] = []
    for run in runs:
        raw = str(run.get("defect_type") or "").strip()
        if not raw or raw.lower() in {"none", "null", "n/a"}:
            continue
        key = raw.lower()
        if key not in seen:
            seen.add(key)
            categories.append(raw)
    return categories


def _assess_evidence_status(
    runs: list[dict[str, Any]],
    deterioration_status: str,
    latest_rel: float,
    trustworthy: bool,
) -> tuple[str, str]:
    """Distinguishes confirmed deterioration from insufficient or unreliable evidence."""
    any_unreliable = any(
        (not bool(r.get("is_trustworthy", True))) or float(r.get("reliability", 0.0)) < 50.0
        for r in runs
    )

    if (not trustworthy) or latest_rel < 50.0:
        return (
            "UNRELIABLE_EVIDENCE",
            f"Latest inspection reliability ({latest_rel:.1f}%) is below the 50% trusted threshold; "
            "image quality/calibration must be verified before confirming deterioration.",
        )

    if deterioration_status == "INSUFFICIENT_HISTORY":
        return (
            "INSUFFICIENT_HISTORY",
            "Only 1 geotagged inspection recorded at this corridor cell; "
            "repeat inspections are required to confirm a deterioration trend.",
        )

    if deterioration_status == "DETERIORATING":
        if any_unreliable:
            return (
                "UNRELIABLE_EVIDENCE",
                "Trend indicates decline, but at least one historical observation had low reliability (<50%); "
                "re-verify historical imagery before finalizing trend severity.",
            )
        return (
            "CONFIRMED_DETERIORATION",
            f"Confirmed deterioration across {len(runs)} trustworthy observations at this location.",
        )

    if deterioration_status == "IMPROVING":
        return (
            "CONFIRMED_IMPROVING",
            f"Observed THI improved without defect increase across {len(runs)} runs.",
        )

    if deterioration_status == "STABLE_ELEVATED":
        return (
            "STABLE_ELEVATED",
            f"Elevated risk persists without further decline across {len(runs)} runs.",
        )

    return (
        "CONFIRMED_STABLE",
        f"Track health indicators remain stable across {len(runs)} observations.",
    )


def _suggest_follow_up_schedule(
    priority_category: str,
    deterioration_status: str,
    evidence_status: str,
    run_count: int,
    thi_per_day: Optional[float],
    latest_risk: str,
) -> dict[str, Any]:
    """Returns prototype advisory follow-up inspection interval without fabricating failure dates."""
    if priority_category == "IMMEDIATE_REVIEW":
        interval_label = "Within 24-48 hours"
        window_days = [1, 2]
        tier = "IMMEDIATE"
        basis = (
            f"Driven by {latest_risk} risk"
            + (f" with confirmed deterioration ({thi_per_day:+.2f} THI/day)" if thi_per_day is not None else " and deteriorating trend")
            + "."
        )
    elif priority_category == "HIGH_PRIORITY":
        interval_label = "Within 3-7 days"
        window_days = [3, 7]
        tier = "PRIORITIZED"
        basis = f"Driven by {latest_risk} risk or significant multi-run decline across {run_count} run(s)."
    elif priority_category == "VERIFY_DATA_QUALITY":
        interval_label = "Re-acquire within 48-72 hours"
        window_days = [2, 3]
        tier = "VERIFICATION"
        basis = "Low inspection reliability requires cleaner image re-acquisition before scheduling maintenance."
    elif priority_category == "SCHEDULED_MONITORING":
        tier = "SCHEDULED"
        if evidence_status == "INSUFFICIENT_HISTORY":
            interval_label = "Follow-up baseline in 14-21 days"
            window_days = [14, 21]
            basis = "Single elevated observation; repeat survey needed to establish longitudinal trend."
        else:
            interval_label = "Within 14-30 days"
            window_days = [14, 30]
            basis = f"Moderate risk or early trend change ({deterioration_status}) across {run_count} run(s)."
    else:
        tier = "ROUTINE"
        if evidence_status == "INSUFFICIENT_HISTORY":
            interval_label = "Baseline follow-up in 30-60 days"
            window_days = [30, 60]
            basis = "Single low-risk baseline run; repeat inspection recommended to establish historical baseline."
        else:
            interval_label = "Routine cycle (60-90 days)"
            window_days = [60, 90]
            basis = f"Stable low-risk condition across {run_count} observations."

    return {
        "interval_label": f"{interval_label} (Prototype Advisory)",
        "suggested_window_days": window_days,
        "schedule_tier": tier,
        "basis": basis,
        "advisory_note": SCHEDULE_ADVISORY_NOTE,
    }


def _build_defect_aware_recommendations(
    cell_key: str,
    latest: dict[str, Any],
    run_count: int,
    deterioration_status: str,
    evidence_status: str,
    priority_category: str,
    defect_categories: list[str],
    thi_change: Optional[float],
    defect_change: Optional[int],
    follow_up_schedule: dict[str, Any],
) -> list[dict[str, Any]]:
    """Generates deduplicated, explainable recommendations for a corridor cell."""
    latest_id = str(latest["id"])
    latest_thi = float(latest.get("thi", 0.0))
    latest_defects = int(latest.get("defects", 0))
    latest_risk = str(latest.get("risk_level", "LOW")).upper()
    latest_cond = str(latest.get("condition", "UNKNOWN")).upper()
    latest_rel = float(latest.get("reliability", 0.0))

    if priority_category == "VERIFY_DATA_QUALITY":
        urgency_tier = "DATA_VERIFICATION"
        urgency_label = "DATA VERIFICATION"
        action_code = "REACQUIRE_AND_VERIFY"
        title = "Re-acquire clear inspection imagery & manually verify track section"
        rationale = (
            f"Latest run ({latest_id}) recorded {latest_rel:.1f}% reliability "
            f"(THI {latest_thi:.1f}, {latest_risk} risk). Automated trend conclusions are withheld "
            "until image quality and calibration stability are verified."
        )
    elif priority_category in {"IMMEDIATE_REVIEW", "HIGH_PRIORITY"}:
        urgency_tier = "IMMEDIATE_INSPECTION"
        urgency_label = "IMMEDIATE INSPECTION" if priority_category == "IMMEDIATE_REVIEW" else "PRIORITIZED INSPECTION"
        if defect_categories:
            primary_cat = defect_categories[0].lower()
            guidance = _DEFECT_GUIDANCE.get(
                primary_cat,
                {
                    "focus": f"detected {defect_categories[0]} anomaly",
                    "check": "conduct targeted on-site visual and dimensional inspection of the defect zone",
                },
            )
            action_code = f"INSPECT_{primary_cat.upper().replace('-', '_')}"
            title = f"Field inspection for {guidance['focus']}"
            trend_clause = (
                f"THI shifted {thi_change:+.1f} pts and defects changed {defect_change:+d} across {run_count} runs"
                if thi_change is not None and defect_change is not None
                else f"single {latest_risk} risk observation"
            )
            rationale = (
                f"Detected {', '.join(defect_categories)} ({latest_defects} defect(s) in latest run) "
                f"with {latest_cond} condition (THI {latest_thi:.1f}, {latest_risk} risk; {trend_clause}). "
                f"Recommended check: {guidance['check']}."
            )
        else:
            action_code = "URGENT_CONDITION_REVIEW"
            title = "On-site engineering review for low Track Health Index"
            rationale = (
                f"THI is {latest_thi:.1f} ({latest_cond}, {latest_risk} risk) even without explicit bounding-box defects; "
                "verify trackbed, ballast, and alignment conditions on site."
            )
    elif priority_category == "SCHEDULED_MONITORING":
        urgency_tier = "TARGETED_INSPECTION"
        urgency_label = "SCHEDULED INSPECTION"
        if defect_categories:
            primary_cat = defect_categories[0].lower()
            guidance = _DEFECT_GUIDANCE.get(
                primary_cat,
                {
                    "focus": f"observed {defect_categories[0]} defect",
                    "check": "include defect measurement in next scheduled corridor patrol",
                },
            )
            action_code = f"MONITOR_{primary_cat.upper().replace('-', '_')}"
            title = f"Scheduled follow-up for {guidance['focus']}"
            rationale = (
                f"Observed {', '.join(defect_categories)} with {latest_risk} risk (THI {latest_thi:.1f}). "
                f"Suggested check: {guidance['check']}."
            )
        else:
            action_code = "SCHEDULED_BASELINE_SURVEY"
            title = "Schedule targeted corridor re-survey to track condition"
            rationale = (
                f"Corridor is at {latest_risk} risk (THI {latest_thi:.1f}, status {deterioration_status}); "
                "repeat geotagged inspection will confirm whether condition is stabilizing or declining."
            )
    else:
        urgency_tier = "ROUTINE_MONITORING"
        urgency_label = "ROUTINE MONITORING"
        if evidence_status == "INSUFFICIENT_HISTORY":
            action_code = "ESTABLISH_BASELINE"
            title = "Capture repeat geotagged inspection to establish baseline trend"
            rationale = (
                f"Single low-risk observation (THI {latest_thi:.1f}, {latest_defects} defects). "
                "No immediate intervention indicated; capture a repeat pass during routine patrol."
            )
        else:
            action_code = "ROUTINE_PATROL"
            title = "Continue routine automated corridor monitoring"
            rationale = (
                f"Stable track health across {run_count} runs (THI {latest_thi:.1f}, {latest_defects} defects, "
                f"{latest_rel:.1f}% reliability). No acute deterioration detected."
            )

    return [
        {
            "id": f"{cell_key}:{latest_id}:{action_code}",
            "cell_key": cell_key,
            "latest_inspection_id": latest_id,
            "action_code": action_code,
            "title": title,
            "urgency_tier": urgency_tier,
            "urgency_label": urgency_label,
            "priority_category": priority_category,
            "evidence_status": evidence_status,
            "defect_categories": defect_categories,
            "rationale": rationale,
            "follow_up_interval": follow_up_schedule["interval_label"],
            "engineering_disclaimer": PROTOTYPE_ENGINEERING_DISCLAIMER,
        }
    ]


def build_location_maintenance_intelligence(
    cell_key: str,
    runs: list[dict[str, Any]],
    latest: dict[str, Any],
    baseline: dict[str, Any],
    deterioration_status: str,
    thi_change: Optional[float],
    defect_change: Optional[int],
    thi_per_day: Optional[float],
    risk_escalated: bool,
) -> dict[str, Any]:
    """Produces explainable P2.4 priority, evidence classification, schedule, and recommendations."""
    run_count = len(runs)
    reasons: list[str] = []
    latest_risk = str(latest.get("risk_level", "LOW")).upper()
    latest_thi = float(latest.get("thi", 0.0))
    latest_defects = int(latest.get("defects", 0))
    latest_rel = float(latest.get("reliability", 0.0))
    trustworthy = bool(latest.get("is_trustworthy", True))

    if deterioration_status == "INSUFFICIENT_HISTORY":
        reasons.append(
            "Only 1 inspection recorded at this coordinate cell; historical deterioration rate cannot be verified."
        )
    elif deterioration_status == "DETERIORATING":
        parts = []
        if thi_change is not None and thi_change < 0:
            parts.append(f"THI declined by {abs(thi_change):.1f} pts ({baseline['thi']:.1f} -> {latest_thi:.1f})")
        if defect_change is not None and defect_change > 0:
            parts.append(f"defect count increased by +{defect_change} ({baseline['defects']} -> {latest_defects})")
        if risk_escalated:
            parts.append(f"risk escalated ({baseline['risk_level']} -> {latest_risk})")
        reasons.append(
            "Observed negative location trend across "
            f"{run_count} inspections: " + "; ".join(parts) + "."
        )
    elif deterioration_status == "IMPROVING":
        reasons.append(
            f"THI improved by +{thi_change:.1f} pts across {run_count} inspections with no defect increase."
        )
    elif deterioration_status == "STABLE_ELEVATED":
        reasons.append(
            f"Condition remains elevated ({latest_risk} risk, THI {latest_thi:.1f}) without additional decline across {run_count} runs."
        )
    else:
        reasons.append(
            f"Observed indicators remain stable (THI {latest_thi:.1f}, {latest_defects} defects) across {run_count} runs."
        )

    reasons.append(
        f"Latest snapshot: THI {latest_thi:.1f} ({latest.get('condition', 'UNKNOWN')}), "
        f"{latest_defects} calibrated defect(s), {latest_risk} risk, reliability {latest_rel:.1f}%."
    )

    if (not trustworthy) or latest_rel < 50.0:
        priority_category = "VERIFY_DATA_QUALITY"
        priority_level = "HIGH" if latest_risk in {"HIGH", "CRITICAL"} else "MEDIUM"
        advisory_action = "MANUAL VERIFICATION & IMAGE RE-ACQUISITION RECOMMENDED"
        reasons.append(
            f"Latest inspection reliability ({latest_rel:.1f}%) is below trusted threshold; "
            "verify image clarity before confirming deterioration."
        )
    elif latest_risk == "CRITICAL" or (deterioration_status == "DETERIORATING" and latest_risk == "HIGH"):
        priority_category = "IMMEDIATE_REVIEW"
        priority_level = "CRITICAL"
        advisory_action = "RECOMMEND URGENT ENGINEERING REVIEW"
    elif latest_risk == "HIGH" or (
        deterioration_status == "DETERIORATING"
        and ((thi_change is not None and thi_change <= -10.0) or (defect_change is not None and defect_change >= 2))
    ):
        priority_category = "HIGH_PRIORITY"
        priority_level = "HIGH"
        advisory_action = "RECOMMEND PRIORITIZED DETAILED INSPECTION"
    elif latest_risk == "MEDIUM" or deterioration_status == "DETERIORATING":
        priority_category = "SCHEDULED_MONITORING"
        priority_level = "MEDIUM"
        advisory_action = "RECOMMEND SCHEDULED CORRIDOR MONITORING"
    else:
        priority_category = "ROUTINE_MONITORING"
        priority_level = "LOW"
        advisory_action = "CONTINUE ROUTINE MONITORING"

    evidence_status, evidence_summary = _assess_evidence_status(
        runs=runs,
        deterioration_status=deterioration_status,
        latest_rel=latest_rel,
        trustworthy=trustworthy,
    )
    defect_categories = _normalize_defect_categories(runs)
    follow_up_schedule = _suggest_follow_up_schedule(
        priority_category=priority_category,
        deterioration_status=deterioration_status,
        evidence_status=evidence_status,
        run_count=run_count,
        thi_per_day=thi_per_day,
        latest_risk=latest_risk,
    )
    recommendations = _build_defect_aware_recommendations(
        cell_key=cell_key,
        latest=latest,
        run_count=run_count,
        deterioration_status=deterioration_status,
        evidence_status=evidence_status,
        priority_category=priority_category,
        defect_categories=defect_categories,
        thi_change=thi_change,
        defect_change=defect_change,
        follow_up_schedule=follow_up_schedule,
    )

    return {
        "priority_category": priority_category,
        "priority_level": priority_level,
        "advisory_action": advisory_action,
        "reasons": reasons,
        "disclaimer": PROTOTYPE_ENGINEERING_DISCLAIMER,
        "evidence_status": evidence_status,
        "evidence_summary": evidence_summary,
        "defect_categories": defect_categories,
        "follow_up_schedule": follow_up_schedule,
        "recommendations": recommendations,
        "priority_factors": {
            "thi_change": thi_change,
            "defect_change": defect_change,
            "latest_thi": latest_thi,
            "latest_reliability": latest_rel,
            "is_trustworthy": trustworthy,
            "latest_risk_level": latest_risk,
            "run_count": run_count,
        },
    }
