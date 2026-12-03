
import random
import csv
from pathlib import Path

# Project paths
PROJECT_DIR = Path(__file__).resolve().parents[2]

DATA_DIR = PROJECT_DIR / "PlantVillage-Dataset" / "raw" / "color"
REPORT_DIR = PROJECT_DIR / "ai" / "reports"
REPORT_DIR.mkdir(parents=True, exist_ok=True)

# Settings
TRAIN_RATIO = 0.80
RANDOM_SEED = 42
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".bmp"}

random.seed(RANDOM_SEED)

train_data = []
test_data = []

# Check dataset folder
if not DATA_DIR.exists():
    raise FileNotFoundError(f"Dataset not found: {DATA_DIR}")

classes = sorted(
    folder for folder in DATA_DIR.iterdir()
    if folder.is_dir()
)

print(f"Found {len(classes)} classes")

# Split images class by class
for class_folder in classes:

    images = [
        str(file.resolve())
        for file in class_folder.iterdir()
        if file.is_file()
        and file.suffix.lower() in IMAGE_EXTENSIONS
    ]

    random.shuffle(images)

    split_index = int(len(images) * TRAIN_RATIO)

    train_images = images[:split_index]
    test_images = images[split_index:]

    train_data.extend(
        [(path, class_folder.name) for path in train_images]
    )

    test_data.extend(
        [(path, class_folder.name) for path in test_images]
    )

    print(
        f"{class_folder.name}: "
        f"Train={len(train_images)}, "
        f"Test={len(test_images)}"
    )

# Save CSV files
def save_csv(filename, data):
    with open(REPORT_DIR / filename, "w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f)
        writer.writerow(["image_path", "label"])
        writer.writerows(data)

save_csv("train.csv", train_data)
save_csv("test.csv", test_data)

print("\nDataset splitting completed!")
print(f"Training images: {len(train_data)}")
print(f"Testing images: {len(test_data)}")
print(f"Total images: {len(train_data) + len(test_data)}")
print(f"Reports saved in: {REPORT_DIR}")
