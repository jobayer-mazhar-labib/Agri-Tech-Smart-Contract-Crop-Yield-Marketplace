"""
Step 3: measure the trained model.

A) On the untouched PlantVillage test split:
    python -m agritech_ai.evaluate --split reports/split.json

B) On your own field photos (never used for training). Arrange them either
   by PlantVillage class name:        field_photos/Tomato___healthy/img1.jpg
   or by the grade a person assigned: field_photos/A/..., field_photos/B/..., field_photos/DISCARD/...
    python -m agritech_ai.evaluate --field field_photos --labels class
    python -m agritech_ai.evaluate --field field_photos --labels grade

Every number written by this script is computed from real predictions.
"""
import argparse
import csv
import json
from collections import Counter, defaultdict
from pathlib import Path

from sklearn.metrics import accuracy_score, classification_report, confusion_matrix

from .data import IMAGE_EXTENSIONS, load_manifest
from .grade_mapping import crop_of, grade_for
from .inference import CropGrader, InvalidImageError

GRADES = ["A", "B", "DISCARD"]


def plot_confusion(matrix, labels, path, title):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    size = max(6, len(labels) * 0.35)
    figure, axis = plt.subplots(figsize=(size, size))
    axis.imshow(matrix, cmap="Greens")
    axis.set(xticks=range(len(labels)), yticks=range(len(labels)), xlabel="Predicted", ylabel="True", title=title)
    axis.set_xticklabels(labels, rotation=90, fontsize=6)
    axis.set_yticklabels(labels, fontsize=6)
    if len(labels) <= 12:
        for i in range(len(labels)):
            for j in range(len(labels)):
                axis.text(j, i, int(matrix[i][j]), ha="center", va="center", fontsize=8)
    figure.tight_layout(); figure.savefig(path, dpi=130); plt.close(figure)


def collect_field_samples(root: Path):
    samples = []
    for class_dir in sorted(d for d in root.iterdir() if d.is_dir()):
        for path in sorted(class_dir.rglob("*")):
            if path.suffix.lower() in IMAGE_EXTENSIONS:
                samples.append((str(path), class_dir.name))
    return samples


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--model", default="models/mobilenetv2_plantvillage.pt")
    parser.add_argument("--split", default="reports/split.json")
    parser.add_argument("--part", default="test", choices=["train", "val", "test"])
    parser.add_argument("--field", default=None, help="Folder of field photos (see module docstring)")
    parser.add_argument("--labels", default="class", choices=["class", "grade"])
    parser.add_argument("--reports", default="reports")
    args = parser.parse_args()

    grader = CropGrader(args.model)
    class_names = grader.class_names
    reports = Path(args.reports)
    reports.mkdir(parents=True, exist_ok=True)

    if args.field:
        name = "field"
        samples = collect_field_samples(Path(args.field))
        label_mode = args.labels
    else:
        name = args.part
        manifest = load_manifest(args.split)
        samples = [(path, manifest["class_names"][label]) for path, label in manifest[args.part]]
        label_mode = "class"
    if not samples:
        raise SystemExit("No images found to evaluate.")

    rows, unreadable = [], []
    for path, true_label in samples:
        try:
            prediction = grader.predict_path(path)
        except InvalidImageError as exc:
            unreadable.append({"path": path, "error": str(exc)})
            continue
        rows.append({"path": path, "true": true_label, **prediction})

    summary = {"evaluated_on": name, "model_version": grader.model_version,
               "images": len(rows), "unreadable": unreadable}

    if label_mode == "class":
        unknown = sorted({r["true"] for r in rows} - set(class_names))
        if unknown:
            raise SystemExit(f"Folder names that are not model classes: {unknown}")
        y_true = [r["true"] for r in rows]
        y_pred = [r["predicted_class"] for r in rows]
        present = [c for c in class_names if c in set(y_true) | set(y_pred)]
        summary["accuracy"] = accuracy_score(y_true, y_pred)
        summary["per_class"] = classification_report(y_true, y_pred, labels=present, output_dict=True, zero_division=0)
        matrix = confusion_matrix(y_true, y_pred, labels=present)
        plot_confusion(matrix, present, reports / f"{name}_confusion_matrix.png", f"Confusion matrix ({name})")
        with open(reports / f"{name}_confusion_matrix.csv", "w", newline="") as handle:
            writer = csv.writer(handle)
            writer.writerow(["true \\ predicted", *present])
            writer.writerows([label, *row] for label, row in zip(present, matrix.tolist()))
        # Grade-level view: was the A/B/DISCARD decision right, given the true class?
        true_grades = [grade_for(r["true"], 1.0) for r in rows]
        per_crop = defaultdict(lambda: [0, 0])
        for r in rows:
            per_crop[crop_of(r["true"])][0] += r["true"] == r["predicted_class"]
            per_crop[crop_of(r["true"])][1] += 1
        summary["accuracy_by_crop"] = {crop: {"correct": c, "total": t, "accuracy": c / t}
                                       for crop, (c, t) in sorted(per_crop.items())}
        wrong = [r for r in rows if r["true"] != r["predicted_class"]]
    else:
        unknown = sorted({r["true"] for r in rows} - set(GRADES))
        if unknown:
            raise SystemExit(f"With --labels grade the folders must be named A, B, DISCARD. Found: {unknown}")
        true_grades = [r["true"] for r in rows]
        wrong = [r for r in rows if r["true"] != r["grade"]]

    pred_grades = [r["grade"] for r in rows]
    summary["grade_accuracy"] = accuracy_score(true_grades, pred_grades)
    summary["grade_report"] = classification_report(true_grades, pred_grades, labels=GRADES, output_dict=True, zero_division=0)
    grade_matrix = confusion_matrix(true_grades, pred_grades, labels=GRADES)
    summary["grade_confusion_matrix"] = {"labels": GRADES, "matrix": grade_matrix.tolist()}
    plot_confusion(grade_matrix, GRADES, reports / f"{name}_grade_confusion_matrix.png", f"Grade confusion ({name})")

    confidences = sorted(r["confidence"] for r in rows)
    summary["confidence"] = {
        "mean": sum(confidences) / len(confidences), "min": confidences[0],
        "median": confidences[len(confidences) // 2],
        "below_0.50": sum(c < 0.5 for c in confidences),
        "0.50_to_0.80": sum(0.5 <= c < 0.8 for c in confidences),
        "0.80_and_above": sum(c >= 0.8 for c in confidences),
    }
    summary["predicted_grade_counts"] = dict(Counter(pred_grades))
    summary["misclassified"] = len(wrong)

    (reports / f"{name}_metrics.json").write_text(json.dumps(summary, indent=1))
    with open(reports / f"{name}_misclassified.csv", "w", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=["path", "true", "predicted_class", "grade", "confidence", "model_version"])
        writer.writeheader(); writer.writerows(wrong)

    print(f"Evaluated on        : {name} ({len(rows)} images, {len(unreadable)} unreadable)")
    if "accuracy" in summary:
        macro = summary["per_class"]["macro avg"]
        print(f"Class accuracy      : {summary['accuracy']:.4f}")
        print(f"Macro precision/recall/F1: {macro['precision']:.4f} / {macro['recall']:.4f} / {macro['f1-score']:.4f}")
    print(f"Grade accuracy      : {summary['grade_accuracy']:.4f}")
    print(f"Mean confidence     : {summary['confidence']['mean']:.4f}")
    print(f"Misclassified       : {len(wrong)}  (see {reports / f'{name}_misclassified.csv'})")
    print(f"Full report         : {reports / f'{name}_metrics.json'}")


if __name__ == "__main__":
    main()
