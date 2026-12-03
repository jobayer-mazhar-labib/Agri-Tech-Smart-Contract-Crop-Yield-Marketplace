
from pathlib import Path
import random
import matplotlib.pyplot as plt
from PIL import Image

BASE_DIR = Path(__file__).resolve().parents[2]
DATA_DIR = BASE_DIR / "PlantVillage-Dataset" / "raw" / "color"
REPORT_DIR = BASE_DIR / "ai" / "reports"

REPORT_DIR.mkdir(parents=True, exist_ok=True)

random.seed(42)

class_folders = sorted(
    folder for folder in DATA_DIR.iterdir()
    if folder.is_dir()
)

# Select 12 different classes
selected_classes = random.sample(class_folders, 12)

fig, axes = plt.subplots(3, 4, figsize=(16, 12))
axes = axes.flatten()

for ax, class_folder in zip(axes, selected_classes):

    images = [
        file for file in class_folder.iterdir()
        if file.suffix.lower() in [".jpg", ".jpeg", ".png"]
    ]

    image_path = random.choice(images)

    image = Image.open(image_path).convert("RGB")

    ax.imshow(image)
    ax.set_title(class_folder.name, fontsize=8)
    ax.axis("off")

plt.suptitle(
    "PlantVillage Dataset - Sample Leaf Images",
    fontsize=16
)

plt.tight_layout()

output_path = REPORT_DIR / "sample_leaf_images.png"

plt.savefig(output_path, dpi=200, bbox_inches="tight")
plt.close()

print("Sample image visualization completed!")
print("Classes displayed:", len(selected_classes))
print("Saved at:", output_path)
