
import torch
import random
import csv
import time
import numpy as np
import matplotlib.pyplot as plt

from torchvision import models, transforms, datasets
from torch.utils.data import DataLoader, Subset
from pathlib import Path
from collections import defaultdict

from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    ConfusionMatrixDisplay
)

# =========================
# PATHS
# =========================

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "PlantVillage-Dataset" / "raw" / "color"
REPORT_DIR = BASE_DIR / "ai" / "reports"
MODEL_DIR = BASE_DIR / "ai" / "models"

REPORT_DIR.mkdir(parents=True, exist_ok=True)
MODEL_DIR.mkdir(parents=True, exist_ok=True)

# =========================
# SETTINGS
# =========================

torch.set_num_threads(4)
DEVICE = torch.device("cpu")

BATCH_SIZE = 8
EPOCHS = 5
VALIDATION_RATIO = 0.10

random.seed(42)
torch.manual_seed(42)
np.random.seed(42)

# =========================
# TRANSFORMS
# =========================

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

eval_transform = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize(
        mean=[0.485, 0.456, 0.406],
        std=[0.229, 0.224, 0.225]
    )
])

# =========================
# LOAD DATASETS
# =========================

print("Loading datasets...", flush=True)

train_full = datasets.ImageFolder(
    DATA_DIR,
    transform=train_transform
)

val_full = datasets.ImageFolder(
    DATA_DIR,
    transform=eval_transform
)

test_full = datasets.ImageFolder(
    DATA_DIR,
    transform=eval_transform
)

classes = train_full.classes
num_classes = len(classes)

# Read original splits
def read_paths(filename):
    with open(REPORT_DIR / filename, encoding="utf-8") as f:
        return {
            str(Path(row["image_path"]).resolve())
            for row in csv.DictReader(f)
        }

train_paths = read_paths("train.csv")
test_paths = read_paths("test.csv")

# Create training and validation split
class_indices = defaultdict(list)

for idx, (path, label) in enumerate(train_full.samples):
    if str(Path(path).resolve()) in train_paths:
        class_indices[label].append(idx)

training_indices = []
validation_indices = []

for label, indices in class_indices.items():
    random.shuffle(indices)

    split_point = int(
        len(indices) * (1 - VALIDATION_RATIO)
    )

    training_indices.extend(indices[:split_point])
    validation_indices.extend(indices[split_point:])

# Test indices remain untouched
test_indices = [
    idx for idx, (path, label) in enumerate(test_full.samples)
    if str(Path(path).resolve()) in test_paths
]

print("Classes:", num_classes)
print("Training:", len(training_indices))
print("Validation:", len(validation_indices))
print("Test:", len(test_indices), flush=True)

train_dataset = Subset(train_full, training_indices)
val_dataset = Subset(val_full, validation_indices)
test_dataset = Subset(test_full, test_indices)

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

test_loader = DataLoader(
    test_dataset,
    batch_size=BATCH_SIZE,
    shuffle=False,
    num_workers=0
)

# =========================
# MODEL
# =========================

print("\nLoading MobileNetV2...", flush=True)

model = models.mobilenet_v2(
    weights=models.MobileNet_V2_Weights.DEFAULT
)

model.classifier[1] = torch.nn.Linear(
    model.last_channel,
    num_classes
)

model = model.to(DEVICE)

criterion = torch.nn.CrossEntropyLoss()

history = []
best_val_accuracy = -1

checkpoint_path = MODEL_DIR / "mobilenetv2_all.pth"

# =========================
# TRAINING FUNCTION
# =========================

def train_phase(phase_name, optimizer, epochs):

    global best_val_accuracy

    print(f"\nStarting {phase_name}", flush=True)

    for epoch in range(epochs):

        start_time = time.time()

        model.train()

        running_loss = 0.0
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

            if batch_idx % 250 == 0:
                print(
                    f"{phase_name} | Epoch {epoch+1}/{epochs} "
                    f"| Batch {batch_idx}/{len(train_loader)}",
                    flush=True
                )

        train_loss = running_loss / len(train_loader)
        train_accuracy = 100 * correct / total

        # Validation
        model.eval()

        val_loss = 0.0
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

        elapsed = (time.time() - start_time) / 60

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
            f"\nValidation Accuracy: {val_accuracy:.2f}%"
            f"\nTime: {elapsed:.1f} minutes\n",
            flush=True
        )

        # Save best checkpoint
        if val_accuracy > best_val_accuracy:

            best_val_accuracy = val_accuracy

            torch.save({
                "model_state_dict": model.state_dict(),
                "classes": classes,
                "num_classes": num_classes,
                "best_val_accuracy": best_val_accuracy
            }, checkpoint_path)

            print("Best model checkpoint saved!", flush=True)


# =========================
# PHASE 1
# CLASSIFIER TRAINING
# =========================

for param in model.features.parameters():
    param.requires_grad = False

for param in model.classifier.parameters():
    param.requires_grad = True

optimizer = torch.optim.Adam(
    model.classifier.parameters(),
    lr=0.001
)

train_phase("Classifier Training", optimizer, EPOCHS)

# =========================
# PHASE 2
# FINE TUNING
# =========================

for param in model.features[-2:].parameters():
    param.requires_grad = True

optimizer = torch.optim.Adam(
    filter(lambda p: p.requires_grad, model.parameters()),
    lr=0.0001
)

train_phase("Fine Tuning", optimizer, EPOCHS)

# =========================
# SAVE TRAINING HISTORY
# =========================

history_path = REPORT_DIR / "training_history_all.csv"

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

# =========================
# TRAINING GRAPHS
# =========================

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

graph_path = REPORT_DIR / "training_curves_all.png"
plt.savefig(graph_path, dpi=200)
plt.close()

# =========================
# LOAD BEST MODEL
# =========================

print("\nLoading best model for final testing...", flush=True)

checkpoint = torch.load(
    checkpoint_path,
    map_location=DEVICE,
    weights_only=False
)

model.load_state_dict(checkpoint["model_state_dict"])
model.eval()

# =========================
# FINAL TEST EVALUATION
# =========================

all_predictions = []
all_labels = []

print("\nStarting final test evaluation...", flush=True)

with torch.no_grad():

    for batch_idx, (images, labels) in enumerate(
        test_loader, start=1
    ):

        images = images.to(DEVICE)

        outputs = model(images)

        predictions = outputs.argmax(dim=1)

        all_predictions.extend(predictions.cpu().numpy())
        all_labels.extend(labels.numpy())

        if batch_idx % 250 == 0:
            print(
                f"Test batch {batch_idx}/{len(test_loader)}",
                flush=True
            )

test_accuracy = accuracy_score(
    all_labels,
    all_predictions
) * 100

print("\nFINAL TEST ACCURACY:", round(test_accuracy, 2), "%")

# Classification report
report = classification_report(
    all_labels,
    all_predictions,
    target_names=classes,
    output_dict=True,
    zero_division=0
)

report_path = REPORT_DIR / "classification_report_all.csv"

with open(report_path, "w", newline="", encoding="utf-8") as f:

    writer = csv.writer(f)
    writer.writerow(["Class", "Precision", "Recall", "F1-score", "Support"])

    for class_name in classes:
        row = report[class_name]

        writer.writerow([
            class_name,
            row["precision"],
            row["recall"],
            row["f1-score"],
            row["support"]
        ])

    writer.writerow([
        "Macro Average",
        report["macro avg"]["precision"],
        report["macro avg"]["recall"],
        report["macro avg"]["f1-score"],
        report["macro avg"]["support"]
    ])

    writer.writerow([
        "Weighted Average",
        report["weighted avg"]["precision"],
        report["weighted avg"]["recall"],
        report["weighted avg"]["f1-score"],
        report["weighted avg"]["support"]
    ])

# Confusion matrix
cm = confusion_matrix(all_labels, all_predictions)

fig, ax = plt.subplots(figsize=(22, 20))

display = ConfusionMatrixDisplay(
    confusion_matrix=cm,
    display_labels=classes
)

display.plot(
    ax=ax,
    xticks_rotation=90,
    cmap="Blues",
    colorbar=False
)

plt.title("MobileNetV2 - Full Dataset Test Confusion Matrix")
plt.tight_layout()

cm_path = REPORT_DIR / "confusion_matrix_all.png"
plt.savefig(cm_path, dpi=200)
plt.close()

# =========================
# FINISHED
# =========================

print("\nFULL TRAINING AND TESTING COMPLETED!")
print("Best Validation Accuracy:", best_val_accuracy)
print("Final Test Accuracy:", round(test_accuracy, 2), "%")
print("Model:", checkpoint_path)
print("History:", history_path)
print("Training Graph:", graph_path)
print("Classification Report:", report_path)
print("Confusion Matrix:", cm_path)
