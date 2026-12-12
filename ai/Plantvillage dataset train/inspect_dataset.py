"""
Step 1: look at the dataset you actually downloaded, then create the split.

    python -m agritech_ai.inspect_dataset --data data/plantvillage --max-per-class 120

Writes:
    reports/dataset_report.json   real counts, corrupted files, duplicates
    reports/split.json            the train/val/test file lists used by train.py
"""
import argparse
import json
from pathlib import Path

from .data import save_manifest, scan_dataset, stratified_split
from .grade_mapping import CLASS_SEVERITY, crop_of


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data", required=True, help="Folder with one sub-folder per class")
    parser.add_argument("--reports", default="reports")
    parser.add_argument("--max-per-class", type=int, default=None,
                        help="Use at most this many images per class (keeps Colab runs short)")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()

    scan = scan_dataset(args.data)
    counts = scan["class_counts"]
    total = sum(counts.values())
    crops = sorted({crop_of(name) for name in scan["class_names"]})
    unmapped = [name for name in scan["class_names"] if name not in CLASS_SEVERITY]

    print(f"Dataset folder     : {scan['root']}")
    print(f"Usable images      : {total}")
    print(f"Classes            : {len(scan['class_names'])}")
    print(f"Crop species       : {len(crops)}  ({', '.join(crops)})")
    print(f"Corrupted files    : {len(scan['corrupted'])}")
    print(f"Exact duplicates   : {len(scan['duplicates'])} (removed)")
    print(f"Smallest class     : {min(counts, key=counts.get)} = {min(counts.values())}")
    print(f"Largest class      : {max(counts, key=counts.get)} = {max(counts.values())}")
    if max(counts.values()) > 3 * max(1, min(counts.values())):
        print("NOTE: classes are imbalanced (largest > 3x smallest). Look at per-class "
              "precision/recall, not only overall accuracy, or train with --class-weights.")
    if unmapped:
        print(f"WARNING: {len(unmapped)} classes have no entry in grade_mapping.py and will be "
              f"treated conservatively: {unmapped}")

    split = stratified_split(scan["samples"], max_per_class=args.max_per_class, seed=args.seed)
    reports = Path(args.reports)
    reports.mkdir(parents=True, exist_ok=True)
    save_manifest(reports / "split.json", scan["class_names"], split, args.seed)
    (reports / "dataset_report.json").write_text(json.dumps({
        "root": scan["root"], "usable_images": total, "num_classes": len(scan["class_names"]),
        "crop_species": crops, "class_counts": counts, "corrupted": scan["corrupted"],
        "duplicates_removed": scan["duplicates"], "unmapped_classes": unmapped,
        "max_per_class": args.max_per_class, "seed": args.seed,
        "split_sizes": {k: len(v) for k, v in split.items()},
    }, indent=1))
    print(f"Split              : train={len(split['train'])}  val={len(split['val'])}  test={len(split['test'])}")
    print(f"Saved              : {reports / 'dataset_report.json'}, {reports / 'split.json'}")


if __name__ == "__main__":
    main()
