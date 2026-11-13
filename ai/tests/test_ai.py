"""
QA tests for the AI module. Run from the ai/ folder:

    python -m unittest discover -s tests -v

These tests prove that the CODE works (loading, preprocessing, mapping, error
handling, the training loop). They use a tiny randomly-initialised model and
synthetic coloured squares, so they say NOTHING about real accuracy.
"""
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import torch
from PIL import Image

from agritech_ai import grade_mapping
from agritech_ai.data import scan_dataset, stratified_split
from agritech_ai.grade_mapping import CLASS_SEVERITY, grade_for
from agritech_ai.inference import CropGrader, InvalidImageError
from agritech_ai.model import build_model
from agritech_ai.train import save_checkpoint

AI_DIR = Path(__file__).resolve().parent.parent
CLASSES = ["Tomato___Early_blight", "Tomato___Late_blight", "Tomato___healthy"]


def image_bytes(fmt="JPEG", size=(300, 200), color=(30, 150, 60), mode="RGB") -> bytes:
    buffer = io.BytesIO()
    Image.new(mode, size, color if mode == "RGB" else None).save(buffer, fmt)
    return buffer.getvalue()


class GradeMappingTests(unittest.TestCase):
    def test_all_38_plantvillage_classes_are_mapped(self):
        self.assertEqual(len(CLASS_SEVERITY), 38)
        self.assertEqual(len({name.split("___")[0] for name in CLASS_SEVERITY}), 14)  # 14 crop species

    def test_rules(self):
        self.assertEqual(grade_for("Tomato___healthy", 0.95), "A")
        self.assertEqual(grade_for("Tomato___healthy", 0.80), "A")
        self.assertEqual(grade_for("Tomato___healthy", 0.79), "B")        # healthy but not sure enough
        self.assertEqual(grade_for("Tomato___Early_blight", 0.99), "B")   # moderate disease
        self.assertEqual(grade_for("Tomato___Late_blight", 0.99), "DISCARD")  # severe disease
        self.assertEqual(grade_for("Tomato___healthy", 0.49), "DISCARD")  # low confidence
        self.assertEqual(grade_for("Tomato___Early_blight", 0.30), "DISCARD")

    def test_unknown_classes_are_conservative(self):
        self.assertEqual(grade_for("Jute___Stem_rot", 0.99), "DISCARD")
        self.assertEqual(grade_for("Jute___healthy", 0.99), "A")

    def test_only_valid_grades_are_ever_returned(self):
        for name in CLASS_SEVERITY:
            for confidence in (0.0, 0.49, 0.5, 0.79, 0.8, 1.0):
                self.assertIn(grade_for(name, confidence), {"A", "B", "DISCARD"})


class InferenceTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.tmp = tempfile.TemporaryDirectory()
        cls.model_path = Path(cls.tmp.name) / "tiny.pt"
        torch.manual_seed(0)
        cls.version = save_checkpoint(cls.model_path, build_model(len(CLASSES), pretrained=False), CLASSES, {})
        cls.grader = CropGrader(cls.model_path)

    @classmethod
    def tearDownClass(cls):
        cls.tmp.cleanup()

    def test_valid_image_returns_contract_fields(self):
        result = self.grader.predict_bytes(image_bytes())
        self.assertEqual(set(result), {"predicted_class", "grade", "confidence", "model_version"})
        self.assertIn(result["predicted_class"], CLASSES)
        self.assertIn(result["grade"], {"A", "B", "DISCARD"})
        self.assertTrue(0.0 <= result["confidence"] <= 1.0)
        self.assertEqual(result["model_version"], self.version)
        json.dumps(result)  # must be plain JSON

    def test_png_webp_grayscale_and_transparent_images_work(self):
        self.grader.predict_bytes(image_bytes("PNG"))
        self.grader.predict_bytes(image_bytes("WEBP"))
        self.grader.predict_bytes(image_bytes("PNG", mode="L"))
        self.grader.predict_bytes(image_bytes("PNG", mode="RGBA"))

    def test_any_dimensions_are_resized(self):
        for size in [(64, 64), (224, 224), (1000, 300), (300, 1000)]:
            self.grader.predict_bytes(image_bytes(size=size))

    def test_very_large_image(self):
        result = self.grader.predict_bytes(image_bytes(size=(6000, 4000)))  # 24 megapixels
        self.assertIn(result["grade"], {"A", "B", "DISCARD"})

    def test_rejected_inputs(self):
        cases = {
            "empty": b"",
            "corrupted": b"definitely not an image",
            "truncated": image_bytes()[:120],
            "unsupported format": image_bytes("BMP"),
            "too small": image_bytes(size=(32, 32)),
        }
        for label, data in cases.items():
            with self.assertRaises(InvalidImageError, msg=label):
                self.grader.predict_bytes(data)

    def test_missing_model_file(self):
        with self.assertRaises(FileNotFoundError):
            CropGrader(Path(self.tmp.name) / "does-not-exist.pt")

    def test_file_that_is_not_a_checkpoint(self):
        bad = Path(self.tmp.name) / "bad.pt"
        torch.save({"something": 1}, bad)
        with self.assertRaises(ValueError):
            CropGrader(bad)

    def test_repeated_inference_is_deterministic(self):
        data = image_bytes()
        results = [self.grader.predict_bytes(data) for _ in range(5)]
        self.assertTrue(all(r == results[0] for r in results))

    def test_low_confidence_prediction_is_discarded(self):
        # Force every class to score the same -> confidence 1/3 -> below the threshold.
        with torch.no_grad():
            self.grader.model.classifier[1].weight.zero_()
            self.grader.model.classifier[1].bias.zero_()
        try:
            result = self.grader.predict_bytes(image_bytes())
            self.assertLess(result["confidence"], grade_mapping.LOW_CONFIDENCE)
            self.assertEqual(result["grade"], "DISCARD")
        finally:
            type(self).grader = CropGrader(self.model_path)

    def test_every_grade_can_be_produced(self):
        # Push the bias so the model is certain of each class in turn.
        expected = {"Tomato___Early_blight": "B", "Tomato___Late_blight": "DISCARD", "Tomato___healthy": "A"}
        try:
            for index, name in enumerate(CLASSES):
                with torch.no_grad():
                    self.grader.model.classifier[1].weight.zero_()
                    self.grader.model.classifier[1].bias.fill_(-20.0)
                    self.grader.model.classifier[1].bias[index] = 20.0
                result = self.grader.predict_bytes(image_bytes())
                self.assertEqual((result["predicted_class"], result["grade"]), (name, expected[name]))
        finally:
            type(self).grader = CropGrader(self.model_path)


class DataAndTrainingTests(unittest.TestCase):
    def make_dataset(self, root: Path, per_class=12):
        colors = [(200, 40, 40), (40, 40, 200), (40, 200, 40)]
        for name, color in zip(CLASSES, colors):
            (root / name).mkdir(parents=True)
            for i in range(per_class):
                shade = tuple(min(255, c + i * 3) for c in color)
                Image.new("RGB", (96, 96), shade).save(root / name / f"{i}.jpg")
        (root / CLASSES[0] / "broken.jpg").write_bytes(b"not an image")
        (root / CLASSES[0] / "copy.jpg").write_bytes((root / CLASSES[0] / "0.jpg").read_bytes())

    def test_scan_finds_corrupted_and_duplicate_files(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.make_dataset(Path(tmp))
            scan = scan_dataset(tmp)
            self.assertEqual(scan["class_names"], CLASSES)
            self.assertEqual(len(scan["samples"]), 36)
            self.assertEqual(len(scan["corrupted"]), 1)
            self.assertEqual(len(scan["duplicates"]), 1)

    def test_split_is_stratified_and_has_no_leakage(self):
        samples = [(f"c{label}/{i}.jpg", label) for label in range(3) for i in range(50)]
        split = stratified_split(samples, seed=1)
        self.assertEqual(len(split["test"]), 30)  # 20% of 150
        for part in split.values():
            counts = [sum(1 for _, label in part if label == k) for k in range(3)]
            self.assertEqual(len(set(counts)), 1)  # same number from every class
        paths = [p for part in split.values() for p, _ in part]
        self.assertEqual(len(paths), len(set(paths)))
        self.assertEqual(split, stratified_split(samples, seed=1))  # reproducible

    def test_full_pipeline_runs_end_to_end(self):
        """inspect -> train (random init, 1+1 epochs) -> evaluate -> load in CropGrader."""
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            self.make_dataset(tmp / "data")
            reports, model = tmp / "reports", tmp / "model.pt"

            def run(module, *args):
                done = subprocess.run([sys.executable, "-m", f"agritech_ai.{module}", *map(str, args)],
                                      cwd=AI_DIR, capture_output=True, text=True)
                self.assertEqual(done.returncode, 0, done.stdout + done.stderr)

            run("inspect_dataset", "--data", tmp / "data", "--reports", reports)
            run("train", "--split", reports / "split.json", "--out", model, "--reports", reports,
                "--head-epochs", 1, "--finetune-epochs", 1, "--batch-size", 8, "--workers", 0, "--no-pretrained")
            run("evaluate", "--model", model, "--split", reports / "split.json", "--reports", reports)

            metrics = json.loads((reports / "test_metrics.json").read_text())
            self.assertEqual(metrics["images"], 6)
            self.assertIn("accuracy", metrics)
            for artifact in ["dataset_report.json", "training_history.json", "training_curves.png",
                             "test_confusion_matrix.png", "test_grade_confusion_matrix.png", "test_misclassified.csv"]:
                self.assertTrue((reports / artifact).exists(), artifact)
            self.assertIn(CropGrader(model).predict_bytes(image_bytes())["grade"], {"A", "B", "DISCARD"})


if __name__ == "__main__":
    unittest.main()
