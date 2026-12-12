import io
import os
import torch
import torch.nn as nn
import torch.nn.functional as F
from torchvision import transforms, models
from PIL import Image

BASE_AI_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_MODEL_PATH = os.path.join(BASE_AI_DIR, "models", "efficientnet_b0_desi.pth")

PRETTY_NAMES = {
    "bittergroud": "Bitter Gourd (করলা)",
    "okra": "Okra (ঢেঁড়স)",
    "banana": "Banana (কলা)",
    "tomato": "Tomato (টমেটো)",
    "cucumber": "Cucumber (শসা)",
    "capsicum": "Capsicum (ক্যাপসিকাম)",
    "potato": "Potato (আলু)",
    "oranges": "Oranges (কমলা)",
    "apples": "Apples (আপেল)",
}

INFER_TRANSFORM = transforms.Compose([
    transforms.Resize((224, 224)),
    transforms.ToTensor(),
    transforms.Normalize([0.485, 0.456, 0.406], [0.229, 0.224, 0.225]),
])


class ProduceGrader:
    def __init__(self, model_path=DEFAULT_MODEL_PATH, device=None):
        model_path = model_path or DEFAULT_MODEL_PATH
        if not os.path.exists(model_path):
            raise FileNotFoundError(f"Model file not found at: {model_path}")

        self.device = device or torch.device("cuda" if torch.cuda.is_available() else "cpu")
        checkpoint = torch.load(model_path, map_location=self.device, weights_only=False)
        self.classes = checkpoint["classes"]

        self.model = models.efficientnet_b0(weights=None)
        self.model.classifier[1] = nn.Linear(self.model.classifier[1].in_features, len(self.classes))
        self.model.load_state_dict(checkpoint["model_state_dict"])
        self.model.to(self.device)
        self.model.eval()
        
    def _predict_tensor(self, tensor, grade_a_thresh=0.80, grade_b_thresh=0.50):
        with torch.no_grad():
            logits = self.model(tensor.to(self.device))
            probs = F.softmax(logits, dim=1)[0]
            conf, idx = torch.max(probs, dim=0)

        raw_label = self.classes[idx.item()]
        conf_val = float(conf.item())

        if raw_label.startswith("fresh") or raw_label.startswith("Fresh"):
            condition = "Fresh"
            crop_key = raw_label.replace("fresh", "", 1).replace("Fresh", "", 1).lower()
        else:
            condition = "Rotten"
            crop_key = raw_label.replace("rotten", "", 1).replace("Rotten", "", 1).lower()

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

    def predict(self, image_path, grade_a_thresh=0.80, grade_b_thresh=0.50):
        if not os.path.exists(image_path):
            raise FileNotFoundError(f"Image file not found at: {image_path}")

        with Image.open(image_path) as img:
            tensor = INFER_TRANSFORM(img.convert("RGB")).unsqueeze(0)

        info = self._predict_tensor(tensor, grade_a_thresh, grade_b_thresh)
        return {
            "produce": info["produce"],
            "condition": info["condition"],
            "confidence": info["confidence_pct"],
            "grade": info["grade_label"],
            "raw_class": info["raw_class"],
        }

    def predict_bytes(self, image_bytes: bytes, grade_a_thresh=0.80, grade_b_thresh=0.50) -> dict:
        with Image.open(io.BytesIO(image_bytes)) as img:
            tensor = INFER_TRANSFORM(img.convert("RGB")).unsqueeze(0)

        info = self._predict_tensor(tensor, grade_a_thresh, grade_b_thresh)
        return {
            "predicted_class": info["raw_class"],
            "grade": info["django_grade"],
            "confidence": info["confidence_norm"],
            "model_version": "efficientnet_b0_desi",
        }