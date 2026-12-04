# Agri-Tech AI grading module

MobileNetV2 transfer learning on the PlantVillage leaf-disease dataset, plus a rule layer that turns a predicted disease class into a marketplace grade (A, B or Discard).

> **Status: no model has been trained yet.** The code below has been run end to end only on a tiny synthetic dataset to prove it works (`tests/test_ai.py`). There is therefore **no accuracy number** for this project yet. The proposal's 90% is a target. Report only what `evaluate.py` prints for your own trained model.

> **What the grade means.** PlantVillage labels leaf diseases under laboratory conditions. The model detects leaf condition; it does not certify the quality of harvested produce. Accuracy on PlantVillage also says little about photos from real farms, which is why the field-photo evaluation below is a separate step.

## Files

| File | Purpose |
|---|---|
| `agritech_ai/inspect_dataset.py` | Counts images and classes, finds corrupted and duplicate files, writes the stratified split |
| `agritech_ai/data.py` | Image loading, 224×224 resize, normalisation, augmentation, split without leakage |
| `agritech_ai/model.py` | MobileNetV2 with a new classification head; freeze / unfreeze helpers |
| `agritech_ai/train.py` | Two-stage training (head first, then fine-tuning), checkpoints, loss and accuracy curves |
| `agritech_ai/evaluate.py` | Accuracy, precision, recall, F1, confusion matrix, misclassified images; field-photo evaluation |
| `agritech_ai/grade_mapping.py` | The documented class-to-grade rules |
| `agritech_ai/inference.py` | `CropGrader`: the object the Django backend calls |
| `tests/test_ai.py` | 17 tests, including the QA cases (corrupted image, wrong format, huge image, missing model file, low confidence, every grade) |

## Grade rules (`grade_mapping.py`)

| Model output | Grade |
|---|---|
| Healthy class, confidence ≥ 0.80 | A |
| Healthy class, confidence 0.50–0.80 | B |
| Mild or moderate disease class, confidence ≥ 0.50 | B |
| Severe disease class | Discard |
| Any class with confidence < 0.50, or an unknown class | Discard |

Which diseases count as mild, moderate or severe is listed class by class in `CLASS_SEVERITY`. That list is the team's judgement and should be reviewed with someone who knows crop diseases, and stated as an assumption in the report.

## Train on Google Colab (free GPU)

1. Runtime → Change runtime type → T4 GPU.
2. Upload this `ai` folder to Colab (or clone your GitHub repository) and `cd` into it.
3. Download PlantVillage from Kaggle and unzip it so that there is one folder per class, for example `data/plantvillage/Tomato___healthy/…`.
4. Run:

```bash
# 1. Check what was really downloaded and create the 80/20 stratified split.
python -m agritech_ai.inspect_dataset --data data/plantvillage --reports reports
#    The proposal mentions 4,000+ images: add  --max-per-class 110  for about 4,180 images.

# 2. Train (5 epochs head only, then 5 epochs fine-tuning).
python -m agritech_ai.train --split reports/split.json --out models/mobilenetv2_plantvillage.pt

# 3. Measure on the held-out test set.
python -m agritech_ai.evaluate --model models/mobilenetv2_plantvillage.pt --split reports/split.json --part test

# 4. Try single images.
python -m agritech_ai.inference --model models/mobilenetv2_plantvillage.pt some_leaf.jpg
```

`reports/` then contains the dataset report, the split, training curves, metrics and the confusion matrix. Put those real files in the final report.

Locally: `pip install -r requirements.txt`, then the same commands (slow without a GPU).

## Field-photo evaluation (proposal: 100–200 local photos)

Collect photos with permission, in real light, with different backgrounds. Never train on them. Sort them into folders named by the true grade (`A/`, `B/`, `DISCARD/`) or by the true PlantVillage class, then:

```bash
python -m agritech_ai.evaluate --model models/mobilenetv2_plantvillage.pt --field data/field_photos --labels grade
```
Report this number separately from the PlantVillage test accuracy and discuss the gap.

## Connect the model to the backend

1. Copy the trained file to `ai/models/mobilenetv2_plantvillage.pt` (it is ignored by Git; share it through Drive).
2. Install PyTorch in the backend's environment: `pip install -r backend/requirements-ai.txt`.
3. Start the backend with `AI_GRADER_BACKEND=torch` (PowerShell: `$env:AI_GRADER_BACKEND = "torch"`).

From then on every uploaded photo is graded during the upload request, and the result is stored with the model version. If the file is missing or the model fails, the photo and batch are still saved and the batch shows "grading failed"; `POST /batches/{id}/grade/` retries.

Interface between Django and this module (also in `docs/API_CONTRACT.md` §10):

```python
from agritech_ai.inference import CropGrader
grader = CropGrader("models/mobilenetv2_plantvillage.pt")
grader.predict_bytes(image_bytes)
# {"predicted_class": "Tomato___Early_blight", "grade": "B", "confidence": 0.87,
#  "model_version": "mobilenetv2-pv38-20261120-ab12cd34"}
```

## Run the tests

```bash
python -m unittest discover -s tests
```
