"""
Inference module used by the Django backend (backend/crops/grading.py).

    from agritech_ai.inference import CropGrader
    grader = CropGrader("ai/models/mobilenetv2_plantvillage.pt")
    grader.predict_bytes(open("leaf.jpg", "rb").read())
    -> {"predicted_class": "Tomato___healthy", "grade": "A",
        "confidence": 0.97, "model_version": "mobilenetv2-pv38-..."}

Command line:  python -m agritech_ai.inference --model models/x.pt leaf.jpg
"""
import argparse
import io
import json
import threading
from pathlib import Path

import torch
from PIL import Image, UnidentifiedImageError

from .data import eval_transform, load_rgb
from .grade_mapping import grade_for
from .model import build_model

ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}
MIN_SIDE = 64
MAX_PIXELS = 50_000_000  # ~50 megapixels; anything larger is refused


class InvalidImageError(ValueError):
    """The input is not an image this module accepts."""


class CropGrader:
    def __init__(self, model_path, device: str = "cpu"):
        model_path = Path(model_path)
        if not model_path.is_file():
            raise FileNotFoundError(f"Model file not found: {model_path}")

        # weights_only=True refuses to run arbitrary code hidden in a checkpoint file.
        checkpoint = torch.load(model_path, map_location=device, weights_only=True)
        for key in ("state_dict", "class_names", "model_version"):
            if key not in checkpoint:
                raise ValueError(f"Checkpoint is missing '{key}'. Was it saved by agritech_ai.train?")

        self.class_names = list(checkpoint["class_names"])
        self.model_version = str(checkpoint["model_version"])
        self.device = torch.device(device)
        self.model = build_model(len(self.class_names), pretrained=False)
        self.model.load_state_dict(checkpoint["state_dict"])
        self.model.to(self.device).eval()  # eval(): switch off dropout
        self.transform = eval_transform()
        self._lock = threading.Lock()  # one prediction at a time per process

    def _open(self, image_bytes: bytes) -> Image.Image:
        if not image_bytes:
            raise InvalidImageError("Empty file.")
        try:
            with Image.open(io.BytesIO(image_bytes)) as probe:
                image_format, (width, height) = probe.format, probe.size
                probe.verify()
        except (UnidentifiedImageError, OSError, SyntaxError, Image.DecompressionBombError) as exc:
            raise InvalidImageError(f"Not a readable image: {exc}") from exc
        if image_format not in ALLOWED_FORMATS:
            raise InvalidImageError(f"Unsupported image format '{image_format}'. Use JPEG, PNG or WEBP.")
        if min(width, height) < MIN_SIDE:
            raise InvalidImageError(f"Image is too small ({width}x{height}); minimum side is {MIN_SIDE}px.")
        if width * height > MAX_PIXELS:
            raise InvalidImageError(f"Image is too large ({width}x{height}).")
        try:
            return load_rgb(io.BytesIO(image_bytes))
        except OSError as exc:  # truncated data that verify() did not catch
            raise InvalidImageError(f"Not a readable image: {exc}") from exc

    @torch.inference_mode()
    def predict_bytes(self, image_bytes: bytes) -> dict:
        image = self._open(image_bytes)
        batch = self.transform(image).unsqueeze(0).to(self.device)  # shape [1, 3, 224, 224]
        with self._lock:
            logits = self.model(batch)
        # softmax turns raw scores into probabilities that add up to 1;
        # "confidence" is the probability of the winning class.
        probabilities = torch.softmax(logits, dim=1)[0]
        confidence, index = torch.max(probabilities, dim=0)
        predicted_class = self.class_names[int(index)]
        confidence = round(float(confidence), 4)
        return {
            "predicted_class": predicted_class,
            "grade": grade_for(predicted_class, confidence),
            "confidence": confidence,
            "model_version": self.model_version,
        }

    def predict_path(self, path) -> dict:
        return self.predict_bytes(Path(path).read_bytes())


def main():
    parser = argparse.ArgumentParser(description="Grade one or more leaf photos.")
    parser.add_argument("--model", default="models/mobilenetv2_plantvillage.pt")
    parser.add_argument("images", nargs="+")
    args = parser.parse_args()
    grader = CropGrader(args.model)
    for image in args.images:
        try:
            print(image, json.dumps(grader.predict_path(image)))
        except (InvalidImageError, FileNotFoundError) as exc:
            print(image, "ERROR:", exc)


if __name__ == "__main__":
    main()
