
from pathlib import Path
from collections import Counter
import csv

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "PlantVillage-Dataset" / "raw" / "color"
REPORT_DIR = BASE_DIR / "ai" / "reports"

REPORT_DIR.mkdir(parents=True, exist_ok=True)

class_counts = Counter()

for class_folder in sorted(DATA_DIR.iterdir()):
    if class_folder.is_dir():
        image_count = sum(
            1 for file in class_folder.iterdir()
            if file.suffix.lower() in [".jpg", ".jpeg", ".png"]
        )
        class_counts[class_folder.name] = image_count

total_images = sum(class_counts.values())
total_classes = len(class_counts)

print("DATASET INSPECTION REPORT")
print("-------------------------")
print("Total classes:", total_classes)
print("Total images:", total_images)
print("Largest class:", class_counts.most_common(1)[0])
print("Smallest class:", class_counts.most_common()[-1])

print("\nCLASS-WISE IMAGE COUNTS")

report_path = REPORT_DIR / "dataset_inspection.csv"

with open(report_path, "w", newline="", encoding="utf-8") as f:
    writer = csv.writer(f)
    writer.writerow(["Class Name", "Image Count"])

    for class_name, count in sorted(class_counts.items()):
        writer.writerow([class_name, count])
        print(class_name, ":", count)

print("\nReport saved at:", report_path)
