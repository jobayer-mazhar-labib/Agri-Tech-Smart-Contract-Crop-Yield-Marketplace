
import torch
import torchvision
from torchvision import models, transforms, datasets
from torch.utils.data import DataLoader, WeightedRandomSampler
from pathlib import Path
from collections import Counter
import csv

# Paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "PlantVillage-Dataset" / "raw" / "color"
REPORT_DIR = BASE_DIR / "ai" / "reports"
MODEL_DIR = BASE_DIR / "ai" / "models"

MODEL_DIR.mkdir(exist_ok=True)

# CPU settings
torch.set_num_threads(4)
DEVICE = torch.device("cpu")
BATCH_SIZE = 8
EPOCHS = 1

# Image preprocessing
train_transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.RandomHorizontalFlip(),
    transforms.RandomRotation(15),
    transforms.ColorJitter(brightness=0.15, contrast=0.15),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225]
    )
])

test_transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225]
    )
])

# Load dataset
full_dataset = datasets.ImageFolder(
    DATA_DIR,
    transform=train_transform
)

classes = full_dataset.classes
num_classes = len(classes)

# Read training split
with open(REPORT_DIR / "train.csv", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    train_paths = {row["image_path"] for row in reader}

train_indices = [
    i for i, (path, label) in enumerate(full_dataset.samples)
    if str(Path(path).resolve()) in train_paths
]
import random

random.seed(42)

class_indices = {}

for idx in train_indices:
    label = full_dataset.samples[idx][1]
    class_indices.setdefault(label, []).append(idx)

train_indices = []

for label, indices in class_indices.items():
    random.shuffle(indices)
    train_indices.extend(indices[:20])

print("Quick test images:", len(train_indices))
train_dataset = torch.utils.data.Subset(full_dataset, train_indices)

# Balanced sampling
labels = [full_dataset.samples[i][1] for i in train_indices]
counts = Counter(labels)

weights = [1.0 / counts[label] for label in labels]

sampler = WeightedRandomSampler(
    weights,
    num_samples=len(weights),
    replacement=True
)

train_loader = DataLoader(
    train_dataset,
    batch_size=BATCH_SIZE,
    sampler=sampler,
    num_workers=0
)

# Load MobileNetV2
model = models.mobilenet_v2(
    weights=models.MobileNet_V2_Weights.DEFAULT
)

# Freeze feature extractor initially
for param in model.features.parameters():
    param.requires_grad = False

model.classifier[1] = torch.nn.Linear(
    model.last_channel,
    num_classes
)

model = model.to(DEVICE)

criterion = torch.nn.CrossEntropyLoss()

optimizer = torch.optim.Adam(
    model.classifier.parameters(),
    lr=0.001
)

# Training
for epoch in range(EPOCHS):
    model.train()
    total_loss = 0
    correct = 0
    total = 0

    for images, targets in train_loader:
        images = images.to(DEVICE)
        targets = targets.to(DEVICE)

        optimizer.zero_grad()

        outputs = model(images)
        loss = criterion(outputs, targets)

        loss.backward()
        optimizer.step()

        total_loss += loss.item()
        predictions = outputs.argmax(dim=1)

        correct += (predictions == targets).sum().item()
        total += targets.size(0)

    accuracy = 100 * correct / total

    print(
        f"Epoch [{epoch+1}/{EPOCHS}] "
        f"Loss: {total_loss / len(train_loader):.4f} "
        f"Accuracy: {accuracy:.2f}%"
    )

# Save model
model_path = MODEL_DIR / "mobilenetv2_demo.pth"

torch.save({
    "model_state_dict": model.state_dict(),
    "classes": classes,
    "num_classes": num_classes
}, model_path)

print("\nTraining completed!")
print("Model saved at:", model_path)
