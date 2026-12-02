/**
 * Plain-language helpers that translate technical railway CV/THI metrics into
 * clear, non-technical guidance while preserving original technical terms
 * for tooltips and expandable technical details.
 */

export function describeTrackHealthScore(score, condition) {
  const num = Number(score);
  const cond = String(condition || "").toUpperCase();

  if (!Number.isFinite(num)) {
    return {
      label: "Not Yet Assessed",
      meaning: "Run or select an inspection to see the Track Health Score.",
      tone: "neutral",
    };
  }

  if (num >= 75 || cond === "EXCELLENT" || cond === "GOOD") {
    return {
      label: "Good Condition",
      meaning: "Track surface and components look healthy. Continue routine checks.",
      tone: "good",
    };
  }
  if (num >= 60 || cond === "MODERATE" || cond === "FAIR") {
    return {
      label: "Fair Condition",
      meaning: "Minor wear or early signs of trouble. Include this spot in scheduled checks.",
      tone: "warning",
    };
  }
  if (num >= 40 || cond === "POOR") {
    return {
      label: "Poor Condition",
      meaning: "Visible track wear or defects detected. Schedule a detailed on-site inspection.",
      tone: "elevated",
    };
  }
  return {
    label: "Critical Condition",
    meaning: "Serious track issue or multiple defects detected. Arrange an urgent engineering review.",
    tone: "critical",
  };
}

export function describeDefectPlainEnglish(defectClass) {
  const key = String(defectClass || "").trim().toLowerCase();
  const map = {
    "railway-gap":
      "A visible gap or separation between rail sections or joints that may affect ride smoothness and joint strength.",
    crack:
      "A surface crack on the rail that can grow under train loads if not checked.",
    "broken-rail":
      "A suspected fracture or break in the rail that requires immediate on-site verification.",
    "missing-fastener":
      "A missing or loose clip/fastener that helps hold the rail securely to the sleeper.",
    wear:
      "Noticeable wear on the rail surface from repeated train traffic.",
  };
  return (
    map[key] ||
    "An unusual rail surface or track component issue was spotted and should be checked visually."
  );
}

export function describeReliability(score, isTrustworthy = true) {
  const num = Number(score);
  if (!Number.isFinite(num)) {
    return {
      label: "Unknown",
      meaning: "Reliability could not be determined for this photo.",
      tone: "neutral",
    };
  }
  if (!isTrustworthy || num < 50) {
    return {
      label: "Low Reliability",
      meaning: "The photo is blurry, too dark, or unclear. Take a clearer photo before acting.",
      tone: "warning",
    };
  }
  if (num >= 75) {
    return {
      label: "High Reliability",
      meaning: "The photo is clear and the automated check is dependable.",
      tone: "good",
    };
  }
  return {
    label: "Moderate Reliability",
    meaning: "The photo is usable, though lighting or focus could be clearer.",
    tone: "info",
  };
}

export function describeTrendLabel(status) {
  switch (String(status || "").toUpperCase()) {
    case "DETERIORATING":
      return { label: "Needs Attention", tone: "critical" };
    case "IMPROVING":
      return { label: "Improving", tone: "good" };
    case "STABLE_ELEVATED":
      return { label: "Stable (Watch)", tone: "warning" };
    case "STABLE":
      return { label: "Stable", tone: "good" };
    case "INSUFFICIENT_HISTORY":
    default:
      return { label: "Not Enough History", tone: "neutral" };
  }
}

export function describeRecommendationPlainEnglish(rec) {
  const defects = (rec.defect_categories || []).filter(Boolean);
  const defectText = defects.length > 0 ? defects.join(", ") : "general track wear";
  const thi = Number(rec.latest_thi ?? 0).toFixed(1);
  const rel = Number(rec.latest_reliability ?? 0).toFixed(0);
  const runs = Number(rec.inspection_count ?? 1);

  let observed = `Track Health Score is ${thi} out of 100 across ${runs} check${runs === 1 ? "" : "s"}`;
  if (defects.length > 0) {
    observed += `, with ${defectText} spotted in the latest photo.`;
  } else {
    observed += ".";
  }

  let whyItMatters =
    "Regular checks help catch small wear early before it affects train safety or comfort.";
  if (rec.urgency_tier === "IMMEDIATE_INSPECTION") {
    whyItMatters =
      "Track condition is low or has worsened over recent checks, so waiting could increase safety or service risk.";
  } else if (rec.urgency_tier === "DATA_VERIFICATION") {
    whyItMatters =
      "The latest photo was not clear enough to confirm whether the track actually worsened.";
  } else if (rec.urgency_tier === "TARGETED_INSPECTION") {
    whyItMatters =
      "Moderate wear or early changes were noticed, so a planned check will confirm if repairs are needed.";
  }

  let recommendedAction = rec.title || "Continue routine visual monitoring.";
  if (rec.urgency_tier === "DATA_VERIFICATION") {
    recommendedAction = "Take a clearer track photo and verify the spot in person.";
  } else if (rec.urgency_tier === "IMMEDIATE_INSPECTION") {
    recommendedAction = `Send track staff to inspect ${defectText} on site.`;
  }

  const reviewTiming = (rec.follow_up_interval || "Routine cycle")
    .replace("(Prototype Advisory)", "")
    .trim();

  let evidenceReliability = `Moderate (${rel}% Result Reliability)`;
  if (rec.evidence_status === "UNRELIABLE_EVIDENCE" || Number(rec.latest_reliability) < 50) {
    evidenceReliability = `Low (${rel}% Result Reliability) — photo quality needs verification`;
  } else if (rec.evidence_status === "INSUFFICIENT_HISTORY") {
    evidenceReliability = `Single check only (${rel}% Result Reliability) — repeat check needed to confirm trend`;
  } else if (rec.evidence_status === "CONFIRMED_DETERIORATION") {
    evidenceReliability = `Confirmed across ${runs} checks (${rel}% Result Reliability)`;
  } else if (Number(rec.latest_reliability) >= 75) {
    evidenceReliability = `High (${rel}% Result Reliability)`;
  }

  return {
    observed,
    whyItMatters,
    recommendedAction,
    reviewTiming,
    evidenceReliability,
  };
}
