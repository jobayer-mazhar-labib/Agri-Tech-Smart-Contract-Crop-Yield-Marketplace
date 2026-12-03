
import torch
import matplotlib.pyplot as plt
from torchvision import models, transforms, datasets
from torch.utils.data import DataLoader, Subset
from pathlib import Path
import csv

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "PlantVillage-Dataset" / "raw" / "color"
REPORT_DIR = BASE_DIR / "ai" / "reports"
MODEL_PATH = BASE_DIR / "ai" / "models" / "mobilenetv2_demo.pth"

DEVICE = torch.device("cpu")
BATCH_SIZE = 8

transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225]
    )
])

dataset = datasets.ImageFolder(DATA_DIR, transform=transform)
classes = dataset.classes
num_classes = len(classes)

with open(REPORT_DIR / "test.csv", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    test_paths = {row["image_path"] for row in reader}

test_indices = [
    i for i, (path, label) in enumerate(dataset.samples)
    if str(Path(path).resolve()) in test_paths
]

test_dataset = Subset(dataset, test_indices)

test_loader = DataLoader(
    test_dataset,
    batch_size=BATCH_SIZE,
    shuffle=False,
    num_workers=0
)

checkpoint = torch.load(
    MODEL_PATH,
    map_location=DEVICE,
    weights_only=True
)

model = models.mobilenet_v2(weights=None)
model.classifier[1] = torch.nn.Linear(
    model.last_channel,
    checkpoint["num_classes"]
)

model.load_state_dict(checkpoint["model_state_dict"])
model.to(DEVICE)
model.eval()

confusion = torch.zeros(
    num_classes, num_classes, dtype=torch.int64
)

correct = 0
total = 0

with torch.no_grad():
    for images, labels in test_loader:
        outputs = model(images)
        predictions = outputs.argmax(dim=1)

        correct += (predictions == labels).sum().item()
        total += labels.size(0)

        for actual, predicted in zip(labels, predictions):
            confusion[actual, predicted] += 1

accuracy = 100 * correct / total

print("\nEvaluation completed!")
print("Test images:", total)
print(f"Test Accuracy: {accuracy:.2f}%")

plt.figure(figsize=(20, 18))
plt.imshow(confusion.numpy(), cmap="Blues")
plt.colorbar()

plt.xticks(range(num_classes), classes, rotation=90, fontsize=7)
plt.yticks(range(num_classes), classes, fontsize=7)

plt.xlabel("Predicted Class")
plt.ylabel("Actual Class")
plt.title(f"MobileNetV2 Confusion Matrix (Accuracy: {accuracy:.2f}%)")

plt.tight_layout()

output_path = REPORT_DIR / "confusion_matrix.png"
plt.savefig(output_path, dpi=200, bbox_inches="tight")
plt.close()

print("Confusion Matrix saved at:", output_path)
