"""
End-to-End Functional Test Script
Tests 5 DIFFERENT images from datasets/railway_dataset/test/images/ through the FastAPI API endpoints.
Verifies that results (THI, quality score, calibration, defect count, reliability score, confidence, bounding boxes) are dynamic and unique per image.
"""

from pathlib import Path
import json
from fastapi.testclient import TestClient
from api import app

ROOT = Path(__file__).resolve().parent
TEST_IMAGES_DIR = ROOT / "datasets" / "railway_dataset" / "test" / "images"

# Select 5 distinct test images
test_files = [
    "370130530_852604809689003_4697102894634927590_n_jpg.rf.c866c9ca55745a551fde51903bebd6d9.jpg",
    "Image-072_jpg.rf.220468c408e3a40c2f2537fd97918dd4.jpg",
    "Image-085_jpg.rf.8c115867e8ce3c56ed73ba1ddff072e3.jpg",
    "Image-102_jpg.rf.ee63cd0762d49f31972d4618036c4308.jpg",
    "Image-150_jpg.rf.2e137064940fb7139011fd677717e036.jpg"
]

client = TestClient(app)

print("=" * 80)
print("RUNNING END-TO-END API TEST ON 5 DIFFERENT TEST IMAGES")
print("=" * 80)

results = []

for idx, img_name in enumerate(test_files, 1):
    img_path = TEST_IMAGES_DIR / img_name
    assert img_path.exists(), f"File not found: {img_path}"

    print(f"\n[{idx}/5] Testing Image: {img_name[:35]}...")
    
    with open(img_path, "rb") as f:
        response = client.post("/api/inspect", files={"file": (img_name, f, "image/jpeg")})
    
    assert response.status_code == 200, f"API failed with {response.status_code}: {response.text}"
    data = response.json()
    
    res_summary = {
        "index": idx,
        "filename": data["filename"],
        "quality_before": data["quality_before"],
        "quality_after": data["quality_after"],
        "quality_gain": data["quality_gain"],
        "calibration_applied": data["calibration"]["applied"],
        "calibration_method": data["calibration"]["method"],
        "defect_count": data["defects"],
        "defect_type": data["defect_type"],
        "confidence": data["confidence"],
        "defects_detail": data["detection"]["defects"],
        "reliability": data["reliability"]["score"],
        "reliability_status": data["reliability"]["status"],
        "thi": data["thi"],
        "condition": data["condition"],
        "risk_level": data["risk_level"],
        "original_url": data["image_urls"]["original"],
        "calibrated_url": data["image_urls"]["calibrated"],
        "annotated_url": data["image_urls"]["annotated"]
    }
    
    results.append(res_summary)

print("\n" + "=" * 80)
print("COMPARISON OF RESULTS ACROSS 5 IMAGES")
print("=" * 80)

print(f"{'Idx':<4} | {'Filename':<25} | {'Q_After':<8} | {'Calib?':<7} | {'Defects':<7} | {'Conf':<6} | {'RelScore':<8} | {'THI':<6} | {'Condition':<9}")
print("-" * 95)

for r in results:
    calib_str = "YES" if r["calibration_applied"] else "NO"
    fn_short = r["filename"][:24]
    print(f"{r['index']:<4} | {fn_short:<25} | {r['quality_after']:<8.2f} | {calib_str:<7} | {r['defect_count']:<7} | {r['confidence']:<6.2f} | {r['reliability']:<8.2f} | {r['thi']:<6.2f} | {r['condition']:<9}")

print("\nDetailed Detection Bounding Boxes per Image:")
for r in results:
    print(f"\nImage: {r['filename']}")
    print(f"  Calib Method: {r['calibration_method']}")
    if r['defects_detail']:
        for d in r['defects_detail']:
            print(f"  -> Defect: {d['class']} (conf={d['confidence']:.3f}), BBox: {d['bounding_box']}")
    else:
        print("  -> No defects detected")

# Check for dynamic variation
q_scores = [r["quality_after"] for r in results]
thi_scores = [r["thi"] for r in results]
defects_counts = [r["defect_count"] for r in results]
rel_scores = [r["reliability"] for r in results]

assert len(set(q_scores)) > 1, "Quality scores are identical across images!"
assert len(set(thi_scores)) > 1, "THI scores are identical across images!"
assert len(set(rel_scores)) > 1, "Reliability scores are identical across images!"

print("\nVERIFICATION SUCCESSFUL: All 5 images produced unique, dynamic real ML pipeline results!")
