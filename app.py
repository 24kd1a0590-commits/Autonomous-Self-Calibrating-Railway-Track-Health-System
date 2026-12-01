import os
import shutil
import time
from pathlib import Path
from fastapi import FastAPI, File, UploadFile, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles

# Import existing pipeline function from main.py
from main import run_pipeline, DEFAULT_MODEL

ROOT = Path(__file__).resolve().parent
OUTPUTS_DIR = ROOT / "outputs"
UPLOADS_DIR = OUTPUTS_DIR / "live_uploads"
LIVE_INSPECT_DIR = OUTPUTS_DIR / "live_inspection"

# Ensure directories exist
UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
LIVE_INSPECT_DIR.mkdir(parents=True, exist_ok=True)

app = FastAPI(
    title="Autonomous Railway Track Health Intelligence API",
    description="Backend API running self-validating computer vision inspection pipeline",
    version="1.0.0"
)

# Enable CORS for React Vite frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Mount static files to serve generated output images directly
app.mount("/outputs", StaticFiles(directory=str(OUTPUTS_DIR)), name="outputs")


@app.get("/api/health")
def health_check():
    return {
        "status": "online",
        "system": "Autonomous Self-Calibrating Railway Track Health Intelligence System",
        "timestamp": time.time()
    }


@app.post("/api/inspect")
async def inspect_image(file: UploadFile = File(...)):
    # Validate file extension
    allowed_extensions = {".jpg", ".jpeg", ".png"}
    file_ext = Path(file.filename).suffix.lower()
    
    if file_ext not in allowed_extensions:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid file type '{file_ext}'. Allowed formats: JPG, JPEG, PNG."
        )

    # Save uploaded file
    safe_filename = f"upload_{int(time.time())}_{file.filename}"
    upload_file_path = UPLOADS_DIR / safe_filename

    try:
        with open(upload_file_path, "wb") as buffer:
            shutil.copyfileobj(file.file, buffer)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to save upload: {str(e)}")

    # Run existing Python pipeline
    try:
        report = run_pipeline(
            image_path=upload_file_path,
            model_path=DEFAULT_MODEL,
            output_dir=LIVE_INSPECT_DIR
        )
    except Exception as e:
        raise HTTPException(
            status_code=500,
            detail=f"Inspection pipeline failure: {str(e)}"
        )

    # Parse and format result for dashboard state
    q_before = float(report["image_quality"]["before"])
    q_after = float(report["image_quality"]["after"])
    q_gain = round(q_after - q_before, 2)
    
    stability = float(report["calibration"]["stability_score"])
    detections = report.get("detections", [])
    defect_count = len(detections)
    defect_type = detections[0]["class_name"] if defect_count > 0 else "None"
    confidence = float(detections[0]["confidence"]) if defect_count > 0 else 0.0

    reliability = float(report["inspection_reliability"]["reliability_score"])
    reliability_status = report["inspection_reliability"]["reliability_status"]
    is_trustworthy = bool(report["inspection_reliability"]["is_trustworthy"])

    health = report["health_assessment"]
    decision = report["decision_support"]

    timestamp_qs = int(time.time())
    base_url = "http://127.0.0.1:8000"

    response_payload = {
        "id": safe_filename,
        "image": file.filename,
        "shortName": file.filename.split('.')[0][:18],
        "quality_before": q_before,
        "quality_after": q_after,
        "quality_gain": q_gain,
        "stability": stability,
        "stability_pct": round(stability * 100, 1),
        "defects": defect_count,
        "defect_type": defect_type,
        "confidence": confidence,
        "reliability": reliability,
        "reliability_status": reliability_status,
        "is_trustworthy": is_trustworthy,
        "thi": float(health["thi"]),
        "condition": str(health["condition"]),
        "risk_level": str(health["risk_level"]),
        "recommendation": str(decision["recommendation"]),
        "priority": str(decision["priority"]),
        "reason": str(decision.get("reason", "")),
        "calibration_operations": report["calibration"].get("operations", []),
        "components": report["inspection_reliability"].get("components", {}),
        "image_urls": {
            "original": f"{base_url}/outputs/live_uploads/{safe_filename}",
            "calibrated": f"{base_url}/outputs/live_inspection/calibrated_image.jpg?t={timestamp_qs}",
            "annotated": f"{base_url}/outputs/live_inspection/final_inspection_result.jpg?t={timestamp_qs}"
        }
    }

    return response_payload


if __name__ == "__main__":
    import uvicorn
    uvicorn.run("api:app", host="127.0.0.1", port=8000, reload=True)
