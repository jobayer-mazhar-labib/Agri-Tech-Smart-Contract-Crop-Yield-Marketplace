import sys
from pathlib import Path

AI_ROOT = Path(__file__).resolve().parent.parent
PKG_DIR = AI_ROOT / "agritech_ai"

for p in (str(AI_ROOT), str(PKG_DIR)):
    if p not in sys.path:
        sys.path.insert(0, p)

from resnet50_predictor import ResNet50FreshnessPredictor

DEFAULT_TEST_FOLDER = Path(__file__).resolve().parent / "Test Sample"
SUPPORTED_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp", ".bmp"}


def _collect_images(target_path: Path):
    if target_path.is_file():
        return [target_path], target_path.parent
    if target_path.is_dir():
        files = sorted(
            [
                p
                for p in target_path.iterdir()
                if p.is_file() and p.suffix.lower() in SUPPORTED_EXTENSIONS
            ],
            key=lambda p: p.name.lower(),
        )
        return files, target_path
    raise FileNotFoundError(f"Path not found: {target_path}")


def main():
    raw_target = sys.argv[1] if len(sys.argv) >= 2 else str(DEFAULT_TEST_FOLDER)
    target_path = Path(raw_target)

    images, folder_display = _collect_images(target_path)
    predictor = ResNet50FreshnessPredictor()

    print("=" * 72)
    print("AGRITECH AI - CROP DETECTION REPORT")
    print("Model  : resnet50_predictor.py")
    print(f"Folder : {folder_display}")
    print(f"Total  : {len(images)} image(s)")
    print("=" * 72)
    print()

    for idx, img_path in enumerate(images, start=1):
        res = predictor.predict(str(img_path))
        print(f"[{idx}/{len(images)}] File: {img_path.name}")
        print(f"- Class / Item   : {res['produce']}")
        print(f"- Health / Status  : {res['condition']}")
        print(f"- Quality Grade    : {res['grade']}")
        print(f"- Confidence       : {res['confidence']}%")
        print()

    print("=" * 72)


if __name__ == "__main__":
    main()