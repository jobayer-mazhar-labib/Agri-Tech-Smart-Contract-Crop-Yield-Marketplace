import importlib.util
import io
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import torch
from PIL import Image

AI_DIR = Path(__file__).resolve().parent.parent
TESTS_DIR = Path(__file__).resolve().parent
LEAF_DIR = AI_DIR / "Plantvillage dataset train"
TEST_SAMPLE_DIR = TESTS_DIR / "Test Sample"

if str(AI_DIR) not in sys.path:
    sys.path.insert(0, str(AI_DIR))

from agritech_ai.grade_predictor import ProduceGrader


def _load_leaf_module(module_name: str):
    file_path = LEAF_DIR / f"{module_name}.py"
    if not file_path.is_file():
        raise FileNotFoundError(f"Missing leaf module file: {file_path}")
    spec = importlib.util.spec_from_file_location(f"leaf_pkg.{module_name}", file_path)
    module = importlib.util.module_from_spec(spec)
    sys.modules[f"leaf_pkg.{module_name}"] = module
    spec.loader.exec_module(module)
    return module


if "leaf_pkg" not in sys.modules:
    pkg_spec = importlib.util.spec_from_loader("leaf_pkg", loader=None, is_package=True)
    pkg_mod = importlib.util.module_from_spec(pkg_spec)
    pkg_mod.__path__ = [str(LEAF_DIR)]
    sys.modules["leaf_pkg"] = pkg_mod

grade_mapping = _load_leaf_module("grade_mapping")
data_mod = _load_leaf_module("data")
model_mod = _load_leaf_module("model")
inference_mod = _load_leaf_module("inference")
train_mod = _load_leaf_module("train")

scan_dataset = data_mod.scan_dataset
stratified_split = data_mod.stratified_split
CLASS_SEVERITY = grade_mapping.CLASS_SEVERITY
grade_for = grade_mapping.grade_for
CropGrader = inference_mod.CropGrader
InvalidImageError = inference_mod.InvalidImageError
build_model = model_mod.build_model
save_checkpoint = train_mod.save_checkpoint

CLASSES = ["Tomato___Early_blight", "Tomato___Late_blight", "Tomato___healthy"]


def image_bytes(fmt="JPEG", size=(300, 200), color=(30, 150, 60), mode="RGB") -> bytes:
    buffer = io.BytesIO()
    Image.new(mode, size, color if mode == "RGB" else None).save(buffer, fmt)
    return buffer.getvalue()


def _find_sample_dir() -> Path | None:
    candidates = [
        TEST_SAMPLE_DIR,
        AI_DIR / "test_sample",
        TESTS_DIR / "test_sample",
    ]
    return next((p for p in candidates if p.is_dir()), None)


class GradeMappingTests(unittest.TestCase):
    def test_all_38_plantvillage_classes_are_mapped(self):
        self.assertEqual(len(CLASS_SEVERITY), 38)
        self.assertEqual(len({name.split("___")[0] for name in CLASS_SEVERITY}), 14)

    def test_rules(self):
        self.assertEqual(grade_for("Tomato___healthy", 0.95), "A")
        self.assertEqual(grade_for("Tomato___healthy", 0.80), "A")
        self.assertEqual(grade_for("Tomato___healthy", 0.79), "B")
        self.assertEqual(grade_for("Tomato___Early_blight", 0.99), "B")
        self.assertEqual(grade_for("Tomato___Late_blight", 0.99), "DISCARD")
        self.assertEqual(grade_for("Tomato___healthy", 0.49), "DISCARD")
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
        json.dumps(result)

    def test_png_webp_grayscale_and_transparent_images_work(self):
        self.grader.predict_bytes(image_bytes("PNG"))
        self.grader.predict_bytes(image_bytes("WEBP"))
        self.grader.predict_bytes(image_bytes("PNG", mode="L"))
        self.grader.predict_bytes(image_bytes("PNG", mode="RGBA"))

    def test_any_dimensions_are_resized(self):
        for size in [(64, 64), (224, 224), (1000, 300), (300, 1000)]:
            self.grader.predict_bytes(image_bytes(size=size))

    def test_very_large_image(self):
        result = self.grader.predict_bytes(image_bytes(size=(6000, 4000)))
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
            self.assertEqual(set(scan["class_names"]), set(CLASSES))
            self.assertEqual(len(scan["class_names"]), len(CLASSES))
            self.assertEqual(len(scan["samples"]), 36)
            self.assertEqual(len(scan["corrupted"]), 1)
            self.assertEqual(len(scan["duplicates"]), 1)

    def test_split_is_stratified_and_has_no_leakage(self):
        samples = [(f"c{label}/{i}.jpg", label) for label in range(3) for i in range(50)]
        split = stratified_split(samples, seed=1)
        self.assertEqual(len(split["test"]), 30)
        for part in split.values():
            counts = [sum(1 for _, label in part if label == k) for k in range(3)]
            self.assertEqual(len(set(counts)), 1)
        paths = [p for part in split.values() for p, _ in part]
        self.assertEqual(len(paths), len(set(paths)))
        self.assertEqual(split, stratified_split(samples, seed=1))

    def test_full_pipeline_runs_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp = Path(tmp)
            self.make_dataset(tmp / "data")
            reports, model = tmp / "reports", tmp / "model.pt"

            bootstrap = (
                "import runpy, sys, types; "
                "pkg = types.ModuleType('leaf_pkg'); "
                "pkg.__path__ = [sys.argv[1]]; "
                "sys.modules['leaf_pkg'] = pkg; "
                "mod_name = 'leaf_pkg.' + sys.argv[2]; "
                "sys.argv = [sys.argv[2] + '.py'] + sys.argv[3:]; "
                "runpy.run_module(mod_name, run_name='__main__')"
            )

            def run(script_name, *args):
                done = subprocess.run(
                    [sys.executable, "-c", bootstrap, str(LEAF_DIR), script_name, *map(str, args)],
                    cwd=LEAF_DIR,
                    capture_output=True,
                    text=True,
                )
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


class ProduceBatchTests(unittest.TestCase):
    def test_batch_detect_produce_from_test_sample(self):
        sample_dir = _find_sample_dir()
        if sample_dir is None:
            self.skipTest("Test Sample folder not found")

        exts = {".jpg", ".jpeg", ".png", ".webp","img","bmp"}
        images = sorted(
            p for p in sample_dir.rglob("*")
            if p.is_file() and p.suffix.lower() in exts
        )
        self.assertGreater(len(images), 0, f"No image files found in {sample_dir}")

        produce_grader = ProduceGrader()

        print("\n" + "=" * 72)
        print("AGRITECH AI - PRODUCE DETECTION REPORT")
        print(f"Folder : {sample_dir}")
        print(f"Total  : {len(images)} image(s)")
        print("=" * 72)

        for idx, img_path in enumerate(images, start=1):
            rel_name = str(img_path.relative_to(sample_dir))
            res = produce_grader.predict(str(img_path))
            self.assertIn("grade", res)

            print(f"\n[{idx}/{len(images)}] File: {rel_name}")
            print(f"  - Class / Item   : {res.get('produce')}")
            print(f"  - Health / Status  : {res.get('condition')}")
            print(f"  - Quality Grade    : {res.get('grade')}")
            print(f"  - Confidence       : {res.get('confidence')}%")

        print("\n" + "=" * 72 + "\n")


if __name__ == "__main__":
    unittest.main()