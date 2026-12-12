import os
import sys

AI_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
if AI_DIR not in sys.path:
    sys.path.insert(0, AI_DIR)

from agritech_ai.grade_predictor import ProduceGrader

SAMPLE_DIR = os.path.join(AI_DIR, "tests", "Test Sample")
VALID_EXTS = (".png", ".jpg", ".jpeg", ".webp")
MODEL_NAME = "efficientnet_b0_desi"


def _get_model_label(grader: ProduceGrader) -> str:
    for attr in ("model_path", "checkpoint_path", "weights_path", "ckpt_path"):
        val = getattr(grader, attr, None)
        if val:
            return f"{MODEL_NAME} ({os.path.basename(str(val))})"
    return MODEL_NAME


def run_demo():
    grader = ProduceGrader()
    model_label = _get_model_label(grader)

    if not os.path.exists(SAMPLE_DIR):
        print(f"Folder not found: {SAMPLE_DIR}")
        return

    files = sorted(
        f for f in os.listdir(SAMPLE_DIR)
        if f.lower().endswith(VALID_EXTS)
    )

    if not files:
        print(f"No images found in: {SAMPLE_DIR}")
        return

    print("\n" + "=" * 72)
    print("AGRITECH AI - CROP DETECTION REPORT")
    print(f"Model  : {model_label}")
    print(f"Folder : {SAMPLE_DIR}")
    print(f"Total  : {len(files)} image(s)")
    print("=" * 72)

    for idx, fname in enumerate(files, start=1):
        img_path = os.path.join(SAMPLE_DIR, fname)
        res = grader.predict(img_path)

        print(f"\n[{idx}/{len(files)}] File: {fname}")
        print(f"  - Class / Item   : {res.get('produce')}")
        print(f"  - Health / Status  : {res.get('condition')}")
        print(f"  - Quality Grade    : {res.get('grade')}")
        print(f"  - Confidence       : {res.get('confidence')}%")

    print("\n" + "=" * 72 + "\n")


if __name__ == "__main__":
    run_demo()