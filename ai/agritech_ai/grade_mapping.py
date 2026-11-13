"""
Rule-based mapping from a PlantVillage prediction to a marketplace grade.

IMPORTANT LIMITATION
PlantVillage labels describe the health of a single LEAF. They are not
commercial produce grades. This file turns "which leaf disease, how sure" into
A / B / DISCARD using simple, visible rules. It cannot certify the quality of
harvested produce, and the severity column below is a PROPOSAL by the
development team that should be reviewed by someone with agronomy knowledge.

Rules (checked in this order):
  1. confidence < LOW_CONFIDENCE                    -> DISCARD (model is unsure)
  2. severe disease                                 -> DISCARD
  3. mild / moderate disease                        -> B
  4. healthy and confidence >= GRADE_A_CONFIDENCE   -> A
  5. healthy but confidence below that              -> B   (conservative)
"""

GRADE_A_CONFIDENCE = 0.80
LOW_CONFIDENCE = 0.50

HEALTHY, MODERATE, SEVERE = "healthy", "moderate", "severe"

# All 38 classes of the PlantVillage dataset -> severity.
CLASS_SEVERITY = {
    "Apple___Apple_scab": MODERATE,
    "Apple___Black_rot": SEVERE,
    "Apple___Cedar_apple_rust": MODERATE,
    "Apple___healthy": HEALTHY,
    "Blueberry___healthy": HEALTHY,
    "Cherry_(including_sour)___Powdery_mildew": MODERATE,
    "Cherry_(including_sour)___healthy": HEALTHY,
    "Corn_(maize)___Cercospora_leaf_spot Gray_leaf_spot": MODERATE,
    "Corn_(maize)___Common_rust_": MODERATE,
    "Corn_(maize)___Northern_Leaf_Blight": SEVERE,
    "Corn_(maize)___healthy": HEALTHY,
    "Grape___Black_rot": SEVERE,
    "Grape___Esca_(Black_Measles)": SEVERE,
    "Grape___Leaf_blight_(Isariopsis_Leaf_Spot)": MODERATE,
    "Grape___healthy": HEALTHY,
    "Orange___Haunglongbing_(Citrus_greening)": SEVERE,
    "Peach___Bacterial_spot": MODERATE,
    "Peach___healthy": HEALTHY,
    "Pepper,_bell___Bacterial_spot": MODERATE,
    "Pepper,_bell___healthy": HEALTHY,
    "Potato___Early_blight": MODERATE,
    "Potato___Late_blight": SEVERE,
    "Potato___healthy": HEALTHY,
    "Raspberry___healthy": HEALTHY,
    "Soybean___healthy": HEALTHY,
    "Squash___Powdery_mildew": MODERATE,
    "Strawberry___Leaf_scorch": MODERATE,
    "Strawberry___healthy": HEALTHY,
    "Tomato___Bacterial_spot": MODERATE,
    "Tomato___Early_blight": MODERATE,
    "Tomato___Late_blight": SEVERE,
    "Tomato___Leaf_Mold": MODERATE,
    "Tomato___Septoria_leaf_spot": MODERATE,
    "Tomato___Spider_mites Two-spotted_spider_mite": MODERATE,
    "Tomato___Target_Spot": MODERATE,
    "Tomato___Tomato_Yellow_Leaf_Curl_Virus": SEVERE,
    "Tomato___Tomato_mosaic_virus": SEVERE,
    "Tomato___healthy": HEALTHY,
}


def severity_of(class_name: str) -> str:
    """Severity for a class. A class we have never seen is treated as severe
    unless its name says "healthy": when in doubt, be conservative."""
    if class_name in CLASS_SEVERITY:
        return CLASS_SEVERITY[class_name]
    return HEALTHY if class_name.lower().endswith("healthy") else SEVERE


def grade_for(class_name: str, confidence: float) -> str:
    if confidence < LOW_CONFIDENCE:
        return "DISCARD"
    severity = severity_of(class_name)
    if severity == SEVERE:
        return "DISCARD"
    if severity == MODERATE:
        return "B"
    return "A" if confidence >= GRADE_A_CONFIDENCE else "B"


def crop_of(class_name: str) -> str:
    """'Tomato___Late_blight' -> 'Tomato'"""
    return class_name.split("___")[0].replace("_", " ").strip()
