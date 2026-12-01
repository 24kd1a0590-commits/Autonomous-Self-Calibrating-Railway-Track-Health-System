from pathlib import Path
import subprocess
import re
import csv


# ---------------------------------------------------------
# PROJECT PATHS
# ---------------------------------------------------------

ROOT = Path(__file__).resolve().parent

TEST_DIR = (
    ROOT
    / "datasets"
    / "railway_dataset"
    / "test"
    / "images"
)

MODEL_PATH = (
    ROOT
    / "models"
    / "railway_crack_detector"
    / "weights"
    / "best.pt"
)

OUTPUT_DIR = (
    ROOT
    / "outputs"
    / "day7_integration"
)

CSV_PATH = OUTPUT_DIR / "all_test_results.csv"


# ---------------------------------------------------------
# EXTRACT RESULT FROM MAIN.PY OUTPUT
# ---------------------------------------------------------

def extract_value(pattern, text, default=""):

    match = re.search(pattern, text)

    if match:
        return match.group(1).strip()

    return default


# ---------------------------------------------------------
# RUN ONE IMAGE
# ---------------------------------------------------------

def process_image(image_path):

    result = subprocess.run(
        [
            "python",
            "main.py",
            "--input",
            str(image_path),
            "--model",
            str(MODEL_PATH),
        ],
        capture_output=True,
        text=True
    )

    output = result.stdout + "\n" + result.stderr

    return_code = result.returncode

    if return_code != 0:
        print(f"\nERROR processing: {image_path.name}")
        print(output)
        return None

    row = {
        "image": image_path.name,

        "quality_before": extract_value(
            r"Quality Before\s*:\s*([0-9.]+)",
            output
        ),

        "quality_after": extract_value(
            r"Quality After\s*:\s*([0-9.]+)",
            output
        ),

        "stability": extract_value(
            r"Stability\s*:\s*([0-9.]+)",
            output
        ),

        "defects": extract_value(
            r"Defects Detected\s*:\s*(\d+)",
            output
        ),

        "reliability": extract_value(
            r"Reliability Score\s*:\s*([0-9.]+)",
            output
        ),

        "thi": extract_value(
            r"Track Health Index\s*:\s*([0-9.]+)",
            output
        ),

        "condition": extract_value(
            r"Condition\s*:\s*(.+)",
            output
        ),

        "risk_level": extract_value(
            r"Risk Level\s*:\s*(.+)",
            output
        ),

        "recommendation": extract_value(
            r"Recommendation\s*:\s*(.+)",
            output
        ),

        "priority": extract_value(
            r"Priority\s*:\s*(.+)",
            output
        ),
    }

    return row


# ---------------------------------------------------------
# MAIN
# ---------------------------------------------------------

def main():

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    images = sorted(
        TEST_DIR.glob("*.jpg")
    )

    print("=" * 70)
    print("RAILWAY TRACK HEALTH - FULL TEST DATASET")
    print("=" * 70)

    print(
        f"\nTest directory : {TEST_DIR}"
    )

    print(
        f"Images found   : {len(images)}"
    )

    print(
        f"Model          : {MODEL_PATH}"
    )

    if not images:

        print(
            "\nERROR: No JPG images found."
        )

        return

    if not MODEL_PATH.exists():

        print(
            "\nERROR: Model file not found."
        )

        return

    results = []

    print("\nStarting test...\n")

    for index, image_path in enumerate(
        images,
        start=1
    ):

        print("=" * 70)

        print(
            f"RUNNING IMAGE {index}/{len(images)}"
        )

        print(
            f"IMAGE: {image_path.name}"
        )

        print("=" * 70)

        row = process_image(
            image_path
        )

        if row is not None:

            results.append(row)

            print(
                f"RESULT: "
                f"THI={row['thi']} | "
                f"Condition={row['condition']} | "
                f"Risk={row['risk_level']} | "
                f"Defects={row['defects']}"
            )

    # -----------------------------------------------------
    # SAVE CSV
    # -----------------------------------------------------

    fieldnames = [
        "image",
        "quality_before",
        "quality_after",
        "stability",
        "defects",
        "reliability",
        "thi",
        "condition",
        "risk_level",
        "recommendation",
        "priority",
    ]

    with open(
        CSV_PATH,
        "w",
        newline="",
        encoding="utf-8"
    ) as f:

        writer = csv.DictWriter(
            f,
            fieldnames=fieldnames
        )

        writer.writeheader()

        writer.writerows(results)

    # -----------------------------------------------------
    # FINAL SUMMARY
    # -----------------------------------------------------

    print("\n" + "=" * 70)

    print(
        "ALL TEST IMAGES PROCESSED"
    )

    print("=" * 70)

    print(
        f"\nSuccessful images : "
        f"{len(results)} / {len(images)}"
    )

    print(
        f"CSV report        : "
        f"{CSV_PATH}"
    )

    print("\n")


# ---------------------------------------------------------
# ENTRY POINT
# ---------------------------------------------------------

if __name__ == "__main__":
    main()