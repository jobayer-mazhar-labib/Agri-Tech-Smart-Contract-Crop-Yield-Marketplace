import io
import os
from pathlib import Path
import torch
import torch.nn as nn
import torch.nn.functional as F
from torchvision import models, transforms
from PIL import Image, ImageFile

ImageFile.LOAD_TRUNCATED_IMAGES = True

BASE_AI_DIR = Path(__file__).resolve().parent.parent
DEFAULT_RESNET50_PATH = os.environ.get(
    "RESNET50_MODEL_PATH",
    str(BASE_AI_DIR / "models" / "resnet50_full_freshness.pth"),
)

PRETTY_NAMES = {
    "apple": "Apple (আপেল)",
    "banana": "Banana (কলা)",
    "bellpepper": "Bell Pepper (বেলপেপার)",
    "bittergourd": "Bitter Gourd (করলা)",
    "bittergroud": "Bitter Gourd (করলা)",
    "capsicum": "Capsicum (ক্যাপসিকাম)",
    "capciscum": "Capsicum (ক্যাপসিকাম)",
    "carrot": "Carrot (গাজর)",
    "cucumber": "Cucumber (শসা)",
    "mango": "Mango (আম)",
    "okra": "Okra (ঢেঁড়স)",
    "okara": "Okra (ঢেঁড়স)",
    "orange": "Orange (কমলা)",
    "potato": "Potato (আলু)",
    "strawberry": "Strawberry (স্ট্রবেরি)",
    "tomato": "Tomato (টমেটো)",
}

RESNET50_TRANSFORM = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
])


class ResNet50FreshnessPredictor:
    def __init__(self, model_path: str = DEFAULT_RESNET50_PATH, device=None):
        resolved_path = model_path or DEFAULT_RESNET50_PATH
        path_obj = Path(resolved_path)
        if not path_obj.exists():
            raise FileNotFoundError(f"ResNet50 model not found at: {path_obj}")

        self.device = device or torch.device("cuda" if torch.cuda.is_available() else "cpu")
        checkpoint = torch.load(path_obj, map_location=self.device, weights_only=True)

        self.classes = checkpoint["classes"]
        self.model = models.resnet50(weights=None)
        self.model.fc = nn.Linear(self.model.fc.in_features, len(self.classes))
        self.model.load_state_dict(checkpoint["model_state_dict"])
        self.model.to(self.device)
        self.model.eval()

    def _prepare_tensor(self, img: Image.Image) -> torch.Tensor:
        if img.mode in ("P", "LA"):
            img = img.convert("RGBA")
        return RESNET50_TRANSFORM(img.convert("RGB")).unsqueeze(0).to(self.device)

    def _predict_tensor(self, tensor: torch.Tensor, grade_a_thresh: float = 0.80, grade_b_thresh: float = 0.50) -> dict:
        with torch.no_grad():
            logits = self.model(tensor)
            probs = F.softmax(logits, dim=1)[0]
            conf, idx = torch.max(probs, dim=0)

        raw_label = self.classes[idx.item()]
        conf_val = float(conf.item())

        if raw_label.startswith("Fresh"):
            condition = "Fresh"
            crop_key = raw_label[len("Fresh"):].lower()
        elif raw_label.startswith("Rotten"):
            condition = "Rotten"
            crop_key = raw_label[len("Rotten"):].lower()
        else:
            condition = "Unknown"
            crop_key = raw_label.lower()

        produce_name = PRETTY_NAMES.get(crop_key, crop_key.capitalize())

        if condition == "Fresh" and conf_val >= grade_a_thresh:
            grade_label = "Grade A"
            django_grade = "A"
        elif condition == "Fresh" and conf_val >= grade_b_thresh:
            grade_label = "Grade B"
            django_grade = "B"
        else:
            grade_label = "Grade C"
            django_grade = "DISCARD"

        return {
            "produce": produce_name,
            "condition": condition,
            "confidence_pct": round(conf_val * 100, 2),
            "confidence_norm": round(conf_val, 4),
            "grade_label": grade_label,
            "django_grade": django_grade,
            "raw_class": raw_label,
        }

    def predict(self, image_path: str, grade_a_thresh: float = 0.80, grade_b_thresh: float = 0.50) -> dict:
        img_path = Path(image_path)
        if not img_path.exists():
            raise FileNotFoundError(f"Image not found at: {img_path}")

        with Image.open(img_path) as img:
            tensor = self._prepare_tensor(img)

        info = self._predict_tensor(tensor, grade_a_thresh, grade_b_thresh)
        return {
            "model": "resnet50",
            "produce": info["produce"],
            "condition": info["condition"],
            "confidence": info["confidence_pct"],
            "grade": info["grade_label"],
            "raw_class": info["raw_class"],
        }

    def predict_bytes(self, image_bytes: bytes, grade_a_thresh: float = 0.80, grade_b_thresh: float = 0.50) -> dict:
        with Image.open(io.BytesIO(image_bytes)) as img:
            tensor = self._prepare_tensor(img)

        info = self._predict_tensor(tensor, grade_a_thresh, grade_b_thresh)
        return {
            "predicted_class": info["raw_class"],
            "grade": info["django_grade"],
            "confidence": info["confidence_norm"],
            "model_version": "resnet50-full-freshness-26cls",
        }