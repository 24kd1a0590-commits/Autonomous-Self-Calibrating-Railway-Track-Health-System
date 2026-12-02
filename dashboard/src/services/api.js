const configuredBase = import.meta.env.VITE_API_URL
  ? import.meta.env.VITE_API_URL.replace(/\/+$/, "")
  : "";

// In Vite dev/preview without VITE_API_URL, use relative paths routed through Vite proxy.
// In standalone production builds without VITE_API_URL, fall back to local backend.
export const API_BASE =
  configuredBase || (import.meta.env.DEV ? "" : "http://127.0.0.1:8000");

export function resolveMediaUrl(url) {
  if (!url) return null;
  if (/^(https?:|data:|blob:)/i.test(url)) return url;
  const normalizedPath = url.startsWith("/") ? url : `/${url}`;
  return API_BASE ? `${API_BASE}${normalizedPath}` : normalizedPath;
}

export async function fetchHealth() {
  try {
    const res = await fetch(`${API_BASE}/api/health`);
    if (!res.ok) return false;
    const data = await res.json();
    return data.status === "online";
  } catch {
    return false;
  }
}

export async function fetchTestImages() {
  try {
    const res = await fetch(`${API_BASE}/api/test-images`);
    if (!res.ok) throw new Error("Failed to fetch test dataset images.");
    const data = await res.json();
    return data.images || [];
  } catch (err) {
    console.error("Failed to load test images:", err);
    return [];
  }
}

export async function inspectImageFile(file, coords = null) {
  const formData = new FormData();
  formData.append("file", file);
  if (coords?.latitude !== null && coords?.latitude !== undefined && coords?.latitude !== "") {
    formData.append("latitude", String(coords.latitude));
    formData.append("longitude", String(coords.longitude));
  }

  const res = await fetch(`${API_BASE}/api/inspect`, {
    method: "POST",
    body: formData,
  });

  if (!res.ok) {
    const errJson = await res.json().catch(() => ({ detail: "Inspection failed." }));
    throw new Error(errJson.detail || `Server error (${res.status}) during inspection.`);
  }

  return await res.json();
}

export async function inspectTestImage(filename, coords = null) {
  const formData = new FormData();
  formData.append("test_image", filename);
  if (coords?.latitude !== null && coords?.latitude !== undefined && coords?.latitude !== "") {
    formData.append("latitude", String(coords.latitude));
    formData.append("longitude", String(coords.longitude));
  }

  const res = await fetch(`${API_BASE}/api/inspect`, {
    method: "POST",
    body: formData,
  });

  if (!res.ok) {
    const errJson = await res.json().catch(() => ({ detail: "Inspection failed." }));
    throw new Error(errJson.detail || `Server error (${res.status}) during inspection.`);
  }

  return await res.json();
}

export async function fetchGeospatialInspections({
  condition,
  risk_level,
  source_type,
  defect_type,
  date_from,
  date_to,
  limit = 200,
} = {}) {
  const params = new URLSearchParams();
  params.set("limit", String(limit));
  if (condition && condition !== "ALL") params.set("condition", condition);
  if (risk_level && risk_level !== "ALL") params.set("risk_level", risk_level);
  if (source_type && source_type !== "ALL") params.set("source_type", source_type);
  if (defect_type && defect_type !== "ALL") params.set("defect_type", defect_type);
  if (date_from) params.set("date_from", date_from);
  if (date_to) params.set("date_to", date_to);

  const res = await fetch(`${API_BASE}/api/inspections/geospatial?${params.toString()}`);
  if (!res.ok) {
    const errJson = await res.json().catch(() => ({ detail: "Failed to fetch geospatial inspections." }));
    throw new Error(errJson.detail || `Server error (${res.status}) fetching geospatial data.`);
  }
  return await res.json();
}

export async function fetchInspections({
  limit = 15,
  offset = 0,
  condition,
  risk_level,
  source_type,
  defect_type,
  date_from,
  date_to,
  has_location,
  include_summary = true,
} = {}) {
  const params = new URLSearchParams();
  params.set("limit", String(limit));
  params.set("offset", String(offset));
  params.set("include_summary", String(include_summary));

  if (condition && condition !== "ALL") params.set("condition", condition);
  if (risk_level && risk_level !== "ALL") params.set("risk_level", risk_level);
  if (source_type && source_type !== "ALL") params.set("source_type", source_type);
  if (defect_type && defect_type !== "ALL") params.set("defect_type", defect_type);
  if (date_from) params.set("date_from", date_from);
  if (date_to) params.set("date_to", date_to);
  if (has_location === true || has_location === "true" || has_location === "GEOTAGGED") {
    params.set("has_location", "true");
  } else if (has_location === false || has_location === "false" || has_location === "UNTAGGED") {
    params.set("has_location", "false");
  }

  const res = await fetch(`${API_BASE}/api/inspections?${params.toString()}`);
  if (!res.ok) {
    const errJson = await res.json().catch(() => ({ detail: "Failed to fetch inspection history." }));
    throw new Error(errJson.detail || `Server error (${res.status}) fetching history.`);
  }
  return await res.json();
}

export async function fetchInspectionById(inspectionId) {
  const res = await fetch(`${API_BASE}/api/inspections/${encodeURIComponent(inspectionId)}`);
  if (!res.ok) {
    const errJson = await res.json().catch(() => ({ detail: "Inspection record not found." }));
    throw new Error(errJson.detail || `Server error (${res.status}) loading inspection.`);
  }
  return await res.json();
}

export async function fetchDeteriorationAnalysis({
  condition,
  risk_level,
  source_type,
  defect_type,
  date_from,
  date_to,
  limit = 500,
} = {}) {
  const params = new URLSearchParams();
  params.set("limit", String(limit));
  if (condition && condition !== "ALL") params.set("condition", condition);
  if (risk_level && risk_level !== "ALL") params.set("risk_level", risk_level);
  if (source_type && source_type !== "ALL") params.set("source_type", source_type);
  if (defect_type && defect_type !== "ALL") params.set("defect_type", defect_type);
  if (date_from) params.set("date_from", date_from);
  if (date_to) params.set("date_to", date_to);

  const res = await fetch(`${API_BASE}/api/inspections/deterioration?${params.toString()}`);
  if (!res.ok) {
    const errJson = await res.json().catch(() => ({ detail: "Failed to load deterioration analysis." }));
    throw new Error(errJson.detail || `Server error (${res.status}) loading deterioration analysis.`);
  }
  return await res.json();
}
