"""Regression tests for career_model.pkl predictions across all eligible background-career pairs."""

import json
import sys
from pathlib import Path

import joblib
import numpy as np
import pandas as pd

SKILL_ORDER = [
    "Analytical Thinking",
    "Problem-Solving",
    "Technical & Digital Skills",
    "Research & Investigation",
    "Communication & Presentation",
    "Decision-Making & Critical Thinking",
    "Creativity & Design",
    "Leadership & Organization",
    "Medical & Healthcare Interest",
]

TEST_CASES = [
    ("Commerce", [3, 3, 2, 4, 5, 4, 3, 3, 2], "Psychology"),
    ("Pre-Engineering", [4, 4, 3, 5, 2, 3, 2, 2, 3], "Biotechnology"),
    ("Arts", [5, 4, 3, 3, 2, 4, 1, 3, 1], "Accounting"),
    ("Commerce", [3, 3, 2, 3, 5, 3, 4, 4, 1], "Education"),
    ("Pre-Medical", [2, 3, 4, 3, 5, 3, 5, 3, 2], "Media Studies"),
    ("ICS", [5, 3, 2, 4, 4, 4, 2, 3, 1], "Economics"),
    ("Pre-Engineering", [4, 5, 5, 3, 2, 3, 3, 2, 1], "BSCS"),
    ("Pre-Engineering", [5, 5, 4, 3, 2, 4, 3, 4, 1], "Engineering"),
    ("Commerce", [4, 3, 2, 5, 5, 5, 3, 4, 1], "Law"),
    ("Pre-Medical", [4, 4, 2, 5, 4, 5, 2, 4, 5], "MBBS"),
    # In-between / boundary cases for confusing career pairs (Fix 2)
    ("ICS", [4, 5, 5, 3, 2, 3, 2, 2, 1], "BSCS"),
    ("ICS", [4, 4, 3, 3, 3, 4, 4, 4, 1], "Engineering"),
    ("Pre-Medical", [3, 3, 2, 5, 5, 5, 2, 5, 2], "Law"),
    ("Pre-Medical", [5, 5, 2, 5, 3, 5, 2, 3, 4], "MBBS"),
    # Additional missing rule pairs verified (Fix 1)
    ("ICS", [5, 4, 3, 2, 2, 4, 1, 2, 1], "Accounting"),
    ("Pre-Engineering", [5, 4, 2, 5, 4, 4, 2, 3, 1], "Economics"),
    ("Pre-Medical", [3, 3, 2, 3, 5, 3, 3, 4, 2], "Education"),
    ("Arts", [5, 4, 2, 5, 4, 4, 2, 3, 1], "Economics"),
    # BBA vs Education and Engineering vs Economics boundary cases
    ("Commerce", [4, 3, 3, 2, 4, 5, 2, 5, 1], "BBA"),
    ("Arts", [2, 3, 2, 3, 5, 3, 4, 3, 2], "Education"),
    ("Pre-Engineering", [5, 5, 4, 3, 2, 4, 4, 3, 1], "Engineering"),
    ("Pre-Engineering", [5, 3, 2, 5, 3, 4, 1, 2, 1], "Economics"),
]


def predict_masked_top3(model, eligibility, background, scores):
    """Run model prediction, apply /predict eligibility mask, re-normalise, and return ranked top-3."""
    features = dict(zip(SKILL_ORDER, scores))
    features["Background"] = background
    input_df = pd.DataFrame([features])[model.feature_names_in_]

    proba = model.predict_proba(input_df)[0]
    classes = list(model.classes_)

    career_to_field = eligibility.get("career_to_field", {})
    allowed_fields = set(eligibility.get("rules", {}).get(background, []))

    masked_proba = np.copy(proba)
    for i, career in enumerate(classes):
        if career_to_field.get(career, "") not in allowed_fields:
            masked_proba[i] = 0.0

    sum_proba = np.sum(masked_proba)
    if sum_proba > 0:
        masked_proba = masked_proba / sum_proba
    else:
        masked_proba = np.ones(len(classes)) / len(classes)

    ranked_indices = np.argsort(masked_proba)[::-1]
    return [(classes[idx], float(masked_proba[idx])) for idx in ranked_indices[:3]]


def main():
    """Evaluate all 10 cases and print PASS/FAIL with top-3 predictions."""
    backend_dir = Path(__file__).resolve().parent
    model = joblib.load(backend_dir / "career_model.pkl")
    with (backend_dir / "background_eligibility.json").open("r", encoding="utf-8") as f:
        eligibility = json.load(f)

    passed = 0
    for idx, (background, scores, expected) in enumerate(TEST_CASES, start=1):
        top3 = predict_masked_top3(model, eligibility, background, scores)
        predicted = top3[0][0]
        ok = predicted == expected
        if ok:
            passed += 1
        status = "PASS" if ok else "FAIL"
        top3_str = ", ".join(f"{name} ({prob:.3f})" for name, prob in top3)
        print(f"[{status}] Case {idx:2d}: {background} -> expected={expected}, predicted={predicted} | top-3: {top3_str}")

    total = len(TEST_CASES)
    print(f"\nSummary: {passed}/{total} passed")
    return 0 if passed == total else 1


if __name__ == "__main__":
    sys.exit(main())
