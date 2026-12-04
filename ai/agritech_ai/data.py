"""
Dataset tools: scan and verify the downloaded images, remove exact duplicates,
and make a stratified train / validation / test split saved to a JSON file.

Expected folder layout (this is how PlantVillage is distributed):

    data/plantvillage/
        Apple___Apple_scab/   image1.jpg ...
        Apple___healthy/      ...
        ...                   (one folder per class)
"""
import hashlib
import json
import random
from collections import Counter, defaultdict
from pathlib import Path

from PIL import Image, ImageOps
from torch.utils.data import Dataset
from torchvision import transforms

from .model import IMAGE_SIZE, IMAGENET_MEAN, IMAGENET_STD

IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".webp", ".bmp"}


def scan_dataset(root) -> dict:
    """Walk the dataset and report what is REALLY there. Nothing is assumed."""
    root = Path(root)
    if not root.is_dir():
        raise FileNotFoundError(f"Dataset folder not found: {root}")
    class_dirs = sorted(d for d in root.iterdir() if d.is_dir())
    if not class_dirs:
        raise ValueError(f"No class folders inside {root}")

    samples, corrupted, duplicates = [], [], []
    seen_hashes = {}
    for label, class_dir in enumerate(class_dirs):
        for path in sorted(class_dir.rglob("*")):
            if path.suffix.lower() not in IMAGE_EXTENSIONS:
                continue
            try:
                with Image.open(path) as image:
                    image.verify()  # detects truncated / broken files
            except Exception as exc:
                corrupted.append({"path": str(path), "error": str(exc)})
                continue
            digest = hashlib.md5(path.read_bytes()).hexdigest()
            if digest in seen_hashes:
                # Byte-identical copy. Keeping both could put the same picture
                # in training AND test, which would inflate test accuracy.
                duplicates.append({"path": str(path), "same_as": seen_hashes[digest]})
                continue
            seen_hashes[digest] = str(path)
            samples.append((str(path), label))

    class_names = [d.name for d in class_dirs]
    counts = Counter(label for _, label in samples)
    return {
        "root": str(root),
        "class_names": class_names,
        "samples": samples,
        "class_counts": {class_names[i]: counts.get(i, 0) for i in range(len(class_names))},
        "corrupted": corrupted,
        "duplicates": duplicates,
    }


def stratified_split(samples, test_fraction=0.20, val_fraction=0.10, max_per_class=None, seed=42) -> dict:
    """80/20 train/test split done separately inside every class ("stratified"),
    so each class keeps the same share in both parts. A validation set is then
    taken out of the TRAINING part only; the test set is never used for any
    decision during training."""
    rng = random.Random(seed)
    by_class = defaultdict(list)
    for path, label in samples:
        by_class[label].append(path)

    split = {"train": [], "val": [], "test": []}
    for label, paths in sorted(by_class.items()):
        paths = sorted(paths)
        rng.shuffle(paths)
        if max_per_class:
            paths = paths[:max_per_class]
        if len(paths) < 3:
            raise ValueError(f"Class {label} has only {len(paths)} usable images; need at least 3.")
        n_test = max(1, round(len(paths) * test_fraction))
        n_val = max(1, round((len(paths) - n_test) * val_fraction))
        split["test"] += [(p, label) for p in paths[:n_test]]
        split["val"] += [(p, label) for p in paths[n_test:n_test + n_val]]
        split["train"] += [(p, label) for p in paths[n_test + n_val:]]

    train, val, test = (set(p for p, _ in split[k]) for k in ("train", "val", "test"))
    assert not (train & test) and not (train & val) and not (val & test), "data leakage between splits"
    return split


def save_manifest(path, class_names, split, seed):
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    Path(path).write_text(json.dumps({"class_names": class_names, "seed": seed, **split}, indent=1))


def load_manifest(path) -> dict:
    return json.loads(Path(path).read_text())


def train_transform():
    return transforms.Compose([
        transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
        transforms.RandomHorizontalFlip(),
        transforms.RandomVerticalFlip(),      # a leaf has no "up", so flipping is safe
        transforms.RandomRotation(20),
        transforms.ColorJitter(brightness=0.2),
        transforms.ToTensor(),
        transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD),
    ])


def eval_transform():
    """No randomness: used for validation, test and real inference."""
    return transforms.Compose([
        transforms.Resize((IMAGE_SIZE, IMAGE_SIZE)),
        transforms.ToTensor(),
        transforms.Normalize(IMAGENET_MEAN, IMAGENET_STD),
    ])


def load_rgb(path_or_file) -> Image.Image:
    image = Image.open(path_or_file)
    image = ImageOps.exif_transpose(image)  # respect phone camera rotation
    return image.convert("RGB")             # grayscale / RGBA -> 3-channel RGB


class LeafDataset(Dataset):
    def __init__(self, samples, transform):
        self.samples = [(str(p), int(label)) for p, label in samples]
        self.transform = transform

    def __len__(self):
        return len(self.samples)

    def __getitem__(self, index):
        path, label = self.samples[index]
        return self.transform(load_rgb(path)), label
