
import torch
import torchvision
import matplotlib.pyplot as plt
import random
import csv

from torchvision import models, transforms, datasets
from torch.utils.data import DataLoader, Subset
from pathlib import Path
from collections import defaultdict

# Paths
BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "PlantVillage-Dataset" / "raw" / "color"
REPORT_DIR = BASE_DIR / "ai" / "reports"
MODEL_DIR = BASE_DIR / "ai" / "models"

REPORT_DIR.mkdir(parents=True, exist_ok=True)
MODEL_DIR.mkdir(parents=True, exist_ok=True)

# Settings
torch.set_num_threads(4)
DEVICE = torch.device("cpu")

BATCH_SIZE = 8
IMAGES_PER_CLASS = 100
EPOCHS = 5

random.seed(42)
torch.manual_seed(42)

# Transforms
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

val_transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225]
    )
])

# Load datasets
train_full = datasets.ImageFolder(DATA_DIR, transform=train_transform)
val_full = datasets.ImageFolder(DATA_DIR, transform=val_transform)

classes = train_full.classes
num_classes = len(classes)

# Read original training split
with open(REPORT_DIR / "train.csv", encoding="utf-8") as f:
    reader = csv.DictReader(f)
    train_paths = {row["image_path"] for row in reader}

original_train_indices = [
    i for i, (path, label) in enumerate(train_full.samples)
    if str(Path(path).resolve()) in train_paths
]

# Select 100 images per class
class_indices = defaultdict(list)

for idx in original_train_indices:
    label = train_full.samples[idx][1]
    class_indices[label].append(idx)

training_indices = []
validation_indices = []

for label, indices in class_indices.items():
    random.shuffle(indices)

    selected = indices[:IMAGES_PER_CLASS]

    split_point = int(len(selected) * 0.8)

    training_indices.extend(selected[:split_point])
    validation_indices.extend(selected[split_point:])

print("Classes:", num_classes)
print("Training images:", len(training_indices))
print("Validation images:", len(validation_indices))

train_dataset = Subset(train_full, training_indices)
val_dataset = Subset(val_full, validation_indices)

train_loader = DataLoader(
    train_dataset,
    batch_size=BATCH_SIZE,
    shuffle=True,
    num_workers=0
)

val_loader = DataLoader(
    val_dataset,
    batch_size=BATCH_SIZE,
    shuffle=False,
    num_workers=0
)

# Load pretrained MobileNetV2
model = models.mobilenet_v2(
    weights=models.MobileNet_V2_Weights.DEFAULT
)

# Replace classifier
model.classifier[1] = torch.nn.Linear(
    model.last_channel,
    num_classes
)

model = model.to(DEVICE)

criterion = torch.nn.CrossEntropyLoss()

history = []
best_val_accuracy = -1

# Training function
def train_phase(phase_name, optimizer, epochs):

    global best_val_accuracy

    print(f"\nStarting {phase_name}", flush=True)

    for epoch in range(epochs):

        model.train()

        running_loss = 0
        correct = 0
        total = 0

        for batch_idx, (images, labels) in enumerate(
            train_loader, start=1
        ):

            images = images.to(DEVICE)
            labels = labels.to(DEVICE)

            optimizer.zero_grad()

            outputs = model(images)
            loss = criterion(outputs, labels)

            loss.backward()
            optimizer.step()

            running_loss += loss.item()

            predictions = outputs.argmax(dim=1)
            correct += (predictions == labels).sum().item()
            total += labels.size(0)

            if batch_idx % 25 == 0:
                print(
                    f"Epoch {epoch+1}/{epochs} "
                    f"| Batch {batch_idx}/{len(train_loader)}",
                    flush=True
                )

        train_loss = running_loss / len(train_loader)
        train_accuracy = 100 * correct / total

        # Validation
        model.eval()

        val_loss = 0
        val_correct = 0
        val_total = 0

        with torch.no_grad():

            for images, labels in val_loader:

                images = images.to(DEVICE)
                labels = labels.to(DEVICE)

                outputs = model(images)
                loss = criterion(outputs, labels)

                val_loss += loss.item()

                predictions = outputs.argmax(dim=1)

                val_correct += (
                    predictions == labels
                ).sum().item()

                val_total += labels.size(0)

        val_loss /= len(val_loader)
        val_accuracy = 100 * val_correct / val_total

        history.append({
            "phase": phase_name,
            "epoch": epoch + 1,
            "train_loss": train_loss,
            "train_accuracy": train_accuracy,
            "val_loss": val_loss,
            "val_accuracy": val_accuracy
        })

        print(
            f"\n{phase_name} | Epoch {epoch+1}/{epochs}"
            f"\nTrain Loss: {train_loss:.4f}"
            f"\nTrain Accuracy: {train_accuracy:.2f}%"
            f"\nValidation Loss: {val_loss:.4f}"
            f"\nValidation Accuracy: {val_accuracy:.2f}%\n",
            flush=True
        )

        if val_accuracy > best_val_accuracy:

            best_val_accuracy = val_accuracy

            torch.save({
                "model_state_dict": model.state_dict(),
                "classes": classes,
                "num_classes": num_classes,
                "best_val_accuracy": best_val_accuracy
            }, MODEL_DIR / "mobilenetv2_full.pth")

            print("Best model saved!", flush=True)


# PHASE 1: Train classifier only
for param in model.features.parameters():
    param.requires_grad = False

for param in model.classifier.parameters():
    param.requires_grad = True

optimizer = torch.optim.Adam(
    model.classifier.parameters(),
    lr=0.001
)

train_phase("Classifier Training", optimizer, EPOCHS)


# PHASE 2: Fine-tuning last feature blocks
for param in model.features[-2:].parameters():
    param.requires_grad = True

optimizer = torch.optim.Adam(
    filter(lambda p: p.requires_grad, model.parameters()),
    lr=0.0001
)

train_phase("Fine Tuning", optimizer, EPOCHS)


# Save training history
history_path = REPORT_DIR / "training_history.csv"

with open(history_path, "w", newline="", encoding="utf-8") as f:

    writer = csv.DictWriter(
        f,
        fieldnames=[
            "phase",
            "epoch",
            "train_loss",
            "train_accuracy",
            "val_loss",
            "val_accuracy"
        ]
    )

    writer.writeheader()
    writer.writerows(history)


# Create training graphs
epochs_list = range(1, len(history) + 1)

plt.figure(figsize=(14, 5))

plt.subplot(1, 2, 1)

plt.plot(
    epochs_list,
    [x["train_accuracy"] for x in history],
    marker="o",
    label="Training Accuracy"
)

plt.plot(
    epochs_list,
    [x["val_accuracy"] for x in history],
    marker="o",
    label="Validation Accuracy"
)

plt.xlabel("Epoch")
plt.ylabel("Accuracy (%)")
plt.title("Training and Validation Accuracy")
plt.legend()
plt.grid(True)

plt.subplot(1, 2, 2)

plt.plot(
    epochs_list,
    [x["train_loss"] for x in history],
    marker="o",
    label="Training Loss"
)

plt.plot(
    epochs_list,
    [x["val_loss"] for x in history],
    marker="o",
    label="Validation Loss"
)

plt.xlabel("Epoch")
plt.ylabel("Loss")
plt.title("Training and Validation Loss")
plt.legend()
plt.grid(True)

plt.tight_layout()

graph_path = REPORT_DIR / "training_curves.png"
plt.savefig(graph_path, dpi=200)
plt.close()

print("\nTraining completed!")
print("Best validation accuracy:", best_val_accuracy)
print("Model:", MODEL_DIR / "mobilenetv2_full.pth")
print("History:", history_path)
print("Graphs:", graph_path)
