"""
Step 2: train MobileNetV2 with transfer learning.

    python -m agritech_ai.train --split reports/split.json --head-epochs 5 --finetune-epochs 5

Phase 1 ("head"):      backbone frozen, only the new final layer learns (lr 1e-3)
Phase 2 ("fine-tune"): last backbone blocks unfrozen, small learning rate (lr 1e-4)

The best checkpoint (highest VALIDATION accuracy) is saved to
models/mobilenetv2_plantvillage.pt. The test set is not touched here.
"""
import argparse
import hashlib
import json
import time
from datetime import date
from pathlib import Path

import torch
from torch import nn
from torch.utils.data import DataLoader

from .data import LeafDataset, eval_transform, load_manifest, train_transform
from .model import (
    IMAGE_SIZE, build_model, freeze_backbone, get_device, trainable_parameters, unfreeze_last_blocks,
)


def run_epoch(model, loader, criterion, device, optimizer=None):
    """One pass over the data. With an optimizer it trains; without, it only measures."""
    training = optimizer is not None
    model.train(training)
    total_loss, correct, seen = 0.0, 0, 0
    with torch.set_grad_enabled(training):
        for images, labels in loader:
            images, labels = images.to(device), labels.to(device)
            logits = model(images)
            loss = criterion(logits, labels)
            if training:
                optimizer.zero_grad()
                loss.backward()   # compute gradients
                optimizer.step()  # update weights
            total_loss += loss.item() * labels.size(0)
            correct += (logits.argmax(dim=1) == labels).sum().item()
            seen += labels.size(0)
    return total_loss / seen, correct / seen


def save_checkpoint(path, model, class_names, extra):
    state = {k: v.detach().cpu() for k, v in model.state_dict().items()}
    digest = hashlib.sha256()
    for key in sorted(state):
        digest.update(state[key].numpy().tobytes())
    version = f"mobilenetv2-pv{len(class_names)}-{date.today():%Y%m%d}-{digest.hexdigest()[:8]}"
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    torch.save({"state_dict": state, "class_names": list(class_names), "model_version": version,
                "image_size": IMAGE_SIZE, **extra}, path)
    return version


def plot_history(history, path):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    epochs = [h["epoch"] for h in history]
    figure, (left, right) = plt.subplots(1, 2, figsize=(11, 4))
    left.plot(epochs, [h["train_loss"] for h in history], label="train")
    left.plot(epochs, [h["val_loss"] for h in history], label="validation")
    left.set(title="Loss", xlabel="epoch"); left.legend()
    right.plot(epochs, [h["train_acc"] for h in history], label="train")
    right.plot(epochs, [h["val_acc"] for h in history], label="validation")
    right.set(title="Accuracy", xlabel="epoch"); right.legend()
    figure.tight_layout(); figure.savefig(path, dpi=120); plt.close(figure)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--split", default="reports/split.json")
    parser.add_argument("--out", default="models/mobilenetv2_plantvillage.pt")
    parser.add_argument("--reports", default="reports")
    parser.add_argument("--head-epochs", type=int, default=5)
    parser.add_argument("--finetune-epochs", type=int, default=5)
    parser.add_argument("--batch-size", type=int, default=32)
    parser.add_argument("--workers", type=int, default=2)
    parser.add_argument("--class-weights", action="store_true", help="Weight the loss to counter class imbalance")
    parser.add_argument("--no-pretrained", action="store_true",
                        help="Start from random weights (only for offline smoke tests; accuracy will be poor)")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    torch.manual_seed(args.seed)
    device = get_device()
    manifest = load_manifest(args.split)
    class_names = manifest["class_names"]
    print(f"Device: {device} | classes: {len(class_names)} | train: {len(manifest['train'])} | val: {len(manifest['val'])}")

    train_loader = DataLoader(LeafDataset(manifest["train"], train_transform()),
                              batch_size=args.batch_size, shuffle=True, num_workers=args.workers)
    val_loader = DataLoader(LeafDataset(manifest["val"], eval_transform()),
                            batch_size=args.batch_size, num_workers=args.workers)

    model = build_model(len(class_names), pretrained=not args.no_pretrained).to(device)

    weight = None
    if args.class_weights:
        counts = torch.zeros(len(class_names))
        for _, label in manifest["train"]:
            counts[label] += 1
        weight = (counts.sum() / (len(class_names) * counts.clamp(min=1))).to(device)
    criterion = nn.CrossEntropyLoss(weight=weight)

    history, best_acc, version = [], -1.0, None
    phases = [("head", args.head_epochs, 1e-3), ("finetune", args.finetune_epochs, 1e-4)]
    epoch = 0
    for phase, epochs, learning_rate in phases:
        if epochs <= 0:
            continue
        if phase == "head":
            freeze_backbone(model)
        else:
            unfreeze_last_blocks(model, blocks=4)
        optimizer = torch.optim.Adam(trainable_parameters(model), lr=learning_rate)
        for _ in range(epochs):
            epoch += 1
            started = time.time()
            train_loss, train_acc = run_epoch(model, train_loader, criterion, device, optimizer)
            val_loss, val_acc = run_epoch(model, val_loader, criterion, device)
            history.append({"epoch": epoch, "phase": phase, "train_loss": train_loss, "train_acc": train_acc,
                            "val_loss": val_loss, "val_acc": val_acc})
            print(f"[{phase}] epoch {epoch}: train loss {train_loss:.4f} acc {train_acc:.4f} | "
                  f"val loss {val_loss:.4f} acc {val_acc:.4f} | {time.time() - started:.0f}s")
            if val_acc > best_acc:
                best_acc = val_acc
                version = save_checkpoint(args.out, model, class_names, {
                    "val_accuracy": val_acc, "epoch": epoch, "pretrained": not args.no_pretrained,
                })

    reports = Path(args.reports)
    reports.mkdir(parents=True, exist_ok=True)
    (reports / "training_history.json").write_text(json.dumps(
        {"model_version": version, "best_val_accuracy": best_acc, "history": history}, indent=1))
    plot_history(history, reports / "training_curves.png")
    print(f"Best validation accuracy: {best_acc:.4f}")
    print(f"Saved model: {args.out}  (version {version})")
    print("Next: python -m agritech_ai.evaluate  to measure accuracy on the untouched test set.")


if __name__ == "__main__":
    main()
