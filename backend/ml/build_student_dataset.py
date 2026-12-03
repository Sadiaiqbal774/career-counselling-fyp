"""
Synthetic Rule-Based Student Dataset Generator (v2)

This script generates synthetic student assessment data based on domain-defined career interest
profiles and academic background eligibility rules. It is designed for training career guidance
classification models without requiring a 'Marks' column.

Target Skill Profiles (mean ratings on a 1-5 scale):
Skills:
1. Analytical Thinking
2. Problem-Solving
3. Technical & Digital Skills
4. Research & Investigation
5. Communication & Presentation
6. Decision-Making & Critical Thinking
7. Creativity & Design
8. Leadership & Organization
9. Medical & Healthcare Interest

Background Eligibility Rules:
- Loaded dynamically from backend/background_eligibility.json (`rules` + `career_to_field`)
  covering all 44 allowed (Background, Career) pairs across Pre-Medical, Pre-Engineering,
  ICS, Commerce, and Arts.

Dataset Generation Rules:
- 40 rows for each allowed (Background, Career) pair.
- Each interest score sampled from Normal(mean, 0.7), rounded and clipped to [1, 5].
- 5% label noise: for 5% of rows, replace the label with another career allowed in the same background.
- Random seed: 42.
- Destination: backend/student_dataset_v2.csv
- Columns: the 9 skill ratings, Background, Career
"""

import json
from pathlib import Path
import numpy as np
import pandas as pd

# Random seed for reproducibility
RANDOM_SEED = 42

# Background to allowed Careers mapping
_ELIGIBILITY_PATH = Path(__file__).resolve().parent.parent / "background_eligibility.json"
with _ELIGIBILITY_PATH.open("r", encoding="utf-8") as _f:
    _ELIGIBILITY = json.load(_f)

_CAREER_TO_FIELD = _ELIGIBILITY["career_to_field"]
BACKGROUND_CAREERS = {
    bg: [
        career
        for career, field in _CAREER_TO_FIELD.items()
        if field in set(allowed_fields)
    ]
    for bg, allowed_fields in _ELIGIBILITY["rules"].items()
}

# Reverse mapping: Career to allowed Backgrounds
CAREER_BACKGROUNDS = {}
for bg, careers in BACKGROUND_CAREERS.items():
    for career in careers:
        CAREER_BACKGROUNDS.setdefault(career, []).append(bg)

# Target skill profiles (means on 1-5 scale for the 9 skill categories)
CAREER_PROFILES = {
    "MBBS": {
        "Analytical Thinking": 4.7, "Problem-Solving": 4.7, "Technical & Digital Skills": 2.0,
        "Research & Investigation": 4.8, "Communication & Presentation": 3.6,
        "Decision-Making & Critical Thinking": 4.8, "Creativity & Design": 1.6, "Leadership & Organization": 3.2,
        "Medical & Healthcare Interest": 5.0,
    },
    "Pharmacy": {
        "Analytical Thinking": 4.3, "Problem-Solving": 3.5, "Technical & Digital Skills": 2.0,
        "Research & Investigation": 4.8, "Communication & Presentation": 2.1,
        "Decision-Making & Critical Thinking": 3.6, "Creativity & Design": 1.5, "Leadership & Organization": 1.9,
        "Medical & Healthcare Interest": 4.8,
    },
    "Allied Health Sciences": {
        "Analytical Thinking": 2.9, "Problem-Solving": 3.7, "Technical & Digital Skills": 2.3,
        "Research & Investigation": 2.8, "Communication & Presentation": 4.6,
        "Decision-Making & Critical Thinking": 3.4, "Creativity & Design": 2.5, "Leadership & Organization": 3.2,
        "Medical & Healthcare Interest": 4.9,
    },
    "Biotechnology": {
        "Analytical Thinking": 4.1, "Problem-Solving": 3.7, "Technical & Digital Skills": 2.5,
        "Research & Investigation": 5.0, "Communication & Presentation": 1.9,
        "Decision-Making & Critical Thinking": 2.5, "Creativity & Design": 2.0, "Leadership & Organization": 1.7,
        "Medical & Healthcare Interest": 3.4,
    },
    "Psychology": {
        "Analytical Thinking": 3.2, "Problem-Solving": 2.7, "Technical & Digital Skills": 1.6,
        "Research & Investigation": 4.7, "Communication & Presentation": 4.8,
        "Decision-Making & Critical Thinking": 3.6, "Creativity & Design": 2.8, "Leadership & Organization": 2.0,
        "Medical & Healthcare Interest": 3.4,
    },
    "Law": {
        "Analytical Thinking": 3.4, "Problem-Solving": 3.0, "Technical & Digital Skills": 1.4,
        "Research & Investigation": 4.6, "Communication & Presentation": 5.0,
        "Decision-Making & Critical Thinking": 5.0, "Creativity & Design": 1.8, "Leadership & Organization": 4.7,
        "Medical & Healthcare Interest": 1.1,
    },
    "Engineering": {
        "Analytical Thinking": 4.6, "Problem-Solving": 4.9, "Technical & Digital Skills": 3.6,
        "Research & Investigation": 2.8, "Communication & Presentation": 1.8,
        "Decision-Making & Critical Thinking": 4.2, "Creativity & Design": 4.4, "Leadership & Organization": 3.4,
        "Medical & Healthcare Interest": 1.3,
    },
    "BSCS": {
        "Analytical Thinking": 4.7, "Problem-Solving": 5.0, "Technical & Digital Skills": 5.0,
        "Research & Investigation": 2.6, "Communication & Presentation": 1.6,
        "Decision-Making & Critical Thinking": 2.4, "Creativity & Design": 1.7, "Leadership & Organization": 1.6,
        "Medical & Healthcare Interest": 1.2,
    },
    "Software Engineering": {
        "Analytical Thinking": 3.5, "Problem-Solving": 4.4, "Technical & Digital Skills": 4.9,
        "Research & Investigation": 1.8, "Communication & Presentation": 3.6,
        "Decision-Making & Critical Thinking": 3.0, "Creativity & Design": 4.2, "Leadership & Organization": 3.4,
        "Medical & Healthcare Interest": 1.2,
    },
    "Data Science": {
        "Analytical Thinking": 5.0, "Problem-Solving": 4.5, "Technical & Digital Skills": 4.7,
        "Research & Investigation": 4.8, "Communication & Presentation": 2.0,
        "Decision-Making & Critical Thinking": 4.0, "Creativity & Design": 1.8, "Leadership & Organization": 2.0,
        "Medical & Healthcare Interest": 1.4,
    },
    "BBA": {
        "Analytical Thinking": 3.6, "Problem-Solving": 3.4, "Technical & Digital Skills": 2.6,
        "Research & Investigation": 1.8, "Communication & Presentation": 4.0,
        "Decision-Making & Critical Thinking": 4.7, "Creativity & Design": 2.4, "Leadership & Organization": 5.0,
        "Medical & Healthcare Interest": 1.2,
    },
    "Accounting": {
        "Analytical Thinking": 5.0, "Problem-Solving": 4.2, "Technical & Digital Skills": 3.2,
        "Research & Investigation": 2.1, "Communication & Presentation": 1.8,
        "Decision-Making & Critical Thinking": 4.5, "Creativity & Design": 1.3, "Leadership & Organization": 2.5,
        "Medical & Healthcare Interest": 1.1,
    },
    "Economics": {
        "Analytical Thinking": 4.7, "Problem-Solving": 3.3, "Technical & Digital Skills": 1.8,
        "Research & Investigation": 4.8, "Communication & Presentation": 3.4,
        "Decision-Making & Critical Thinking": 4.4, "Creativity & Design": 1.4, "Leadership & Organization": 2.4,
        "Medical & Healthcare Interest": 1.3,
    },
    "Media Studies": {
        "Analytical Thinking": 1.8, "Problem-Solving": 2.2, "Technical & Digital Skills": 4.0,
        "Research & Investigation": 2.6, "Communication & Presentation": 4.9,
        "Decision-Making & Critical Thinking": 2.3, "Creativity & Design": 5.0, "Leadership & Organization": 2.6,
        "Medical & Healthcare Interest": 1.2,
    },
    "Education": {
        "Analytical Thinking": 2.3, "Problem-Solving": 3.1, "Technical & Digital Skills": 1.8,
        "Research & Investigation": 2.7, "Communication & Presentation": 4.9,
        "Decision-Making & Critical Thinking": 2.8, "Creativity & Design": 4.0, "Leadership & Organization": 3.4,
        "Medical & Healthcare Interest": 1.8,
    },
}

SKILL_COLUMNS = [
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
ROWS_PER_PAIR = 40
STD_DEV = 0.7
NOISE_RATE = 0.05


def generate_dataset(seed: int = RANDOM_SEED) -> pd.DataFrame:
    """Generate synthetic student dataset based on career profiles and eligibility rules."""
    rng = np.random.default_rng(seed)
    rows = []

    for bg, careers in BACKGROUND_CAREERS.items():
        for career in careers:
            profile = CAREER_PROFILES[career]
            for _ in range(ROWS_PER_PAIR):
                row_data = {}
                for skill in SKILL_COLUMNS:
                    mean_val = profile[skill]
                    sampled = rng.normal(loc=mean_val, scale=STD_DEV)
                    clamped = int(np.clip(np.round(sampled), 1, 5))
                    row_data[skill] = clamped
                row_data["Background"] = bg
                row_data["Career"] = career
                rows.append(row_data)

    df = pd.DataFrame(rows)

    # Inject 5% label noise: replace career label with another career allowed in the same Background
    n_noise = int(round(NOISE_RATE * len(df)))
    noise_indices = rng.choice(len(df), size=n_noise, replace=False)

    for idx in noise_indices:
        bg = df.loc[idx, "Background"]
        current_career = df.loc[idx, "Career"]
        alt_careers = [c for c in BACKGROUND_CAREERS[bg] if c != current_career]
        df.loc[idx, "Career"] = rng.choice(alt_careers)

    # Ensure column ordering: Math, Biology, Computer, Communication, Leadership, Background, Career
    columns_order = SKILL_COLUMNS + ["Background", "Career"]
    return df[columns_order]


def main():
    script_dir = Path(__file__).resolve().parent
    backend_dir = script_dir.parent
    output_path = backend_dir / "student_dataset_v2.csv"

    print(f"Generating student dataset (seed={RANDOM_SEED}, std={STD_DEV}, noise={NOISE_RATE * 100:.0f}%)...")
    df = generate_dataset(seed=RANDOM_SEED)

    df.to_csv(output_path, index=False)
    print(f"Saved dataset to {output_path} ({len(df)} rows)")

    print("\n" + "=" * 60)
    print("Head of the CSV (first 5 rows):")
    print("=" * 60)
    print(df.head())

    print("\n" + "=" * 60)
    print("Rows per Career:")
    print("=" * 60)
    print(df["Career"].value_counts().sort_index())

    print("\n" + "=" * 60)
    print("Crosstab (Background x Career):")
    print("=" * 60)
    pd.set_option('display.max_columns', 20)
    pd.set_option('display.width', 1200)
    ct = pd.crosstab(df["Background"], df["Career"], margins=True)
    print(ct.to_string())


if __name__ == "__main__":
    main()
