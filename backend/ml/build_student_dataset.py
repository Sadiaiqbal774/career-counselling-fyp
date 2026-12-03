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
- Pre-Medical:     MBBS, Pharmacy, Allied Health Sciences, Biotechnology, Psychology, Law, BSCS, Software Engineering, Data Science, BBA, Accounting, Economics
- Pre-Engineering: Engineering, BSCS, Software Engineering, Data Science, BBA
- ICS:             BSCS, Software Engineering, Data Science, Engineering, BBA
- Commerce:        Accounting, BBA, Economics, Law, Media Studies
- Arts:            Law, Media Studies, Psychology, Education, BBA

Dataset Generation Rules:
- 40 rows for each allowed (Background, career) pair.
- Each interest score sampled from Normal(mean, 0.7), rounded and clipped to [1, 5].
- 5% label noise: for 5% of rows, replace the label with another career allowed in the same background.
- Random seed: 42.
- Destination: backend/student_dataset_v2.csv
- Columns: Math, Biology, Computer, Communication, Leadership, Background, Career
"""

from pathlib import Path
import numpy as np
import pandas as pd

# Random seed for reproducibility
RANDOM_SEED = 42

# Background to allowed Careers mapping
BACKGROUND_CAREERS = {
    "Pre-Medical": ["MBBS", "Pharmacy", "Allied Health Sciences", "Biotechnology", "Psychology", "Law", "BSCS", "Software Engineering", "Data Science", "BBA", "Accounting", "Economics"],
    "Pre-Engineering": ["Engineering", "BSCS", "Software Engineering", "Data Science", "BBA"],
    "ICS": ["BSCS", "Software Engineering", "Data Science", "Engineering", "BBA"],
    "Commerce": ["Accounting", "BBA", "Economics", "Law", "Media Studies"],
    "Arts": ["Law", "Media Studies", "Psychology", "Education", "BBA"],
}

# Reverse mapping: Career to allowed Backgrounds
CAREER_BACKGROUNDS = {}
for bg, careers in BACKGROUND_CAREERS.items():
    for career in careers:
        CAREER_BACKGROUNDS.setdefault(career, []).append(bg)

# Target skill profiles (means on 1-5 scale for the 8 skill categories)
CAREER_PROFILES = {
    "MBBS": {
        "Analytical Thinking": 4.6, "Problem-Solving": 4.6, "Technical & Digital Skills": 2.2,
        "Research & Investigation": 4.9, "Communication & Presentation": 4.4,
        "Decision-Making & Critical Thinking": 5.0, "Creativity & Design": 2.0, "Leadership & Organization": 4.4,
        "Medical & Healthcare Interest": 5.0,
    },
    "Pharmacy": {
        "Analytical Thinking": 4.3, "Problem-Solving": 3.6, "Technical & Digital Skills": 2.0,
        "Research & Investigation": 4.8, "Communication & Presentation": 2.4,
        "Decision-Making & Critical Thinking": 3.6, "Creativity & Design": 1.6, "Leadership & Organization": 2.0,
        "Medical & Healthcare Interest": 4.8,
    },
    "Allied Health Sciences": {
        "Analytical Thinking": 3.1, "Problem-Solving": 3.8, "Technical & Digital Skills": 2.4,
        "Research & Investigation": 3.0, "Communication & Presentation": 4.5,
        "Decision-Making & Critical Thinking": 3.5, "Creativity & Design": 2.6, "Leadership & Organization": 3.2,
        "Medical & Healthcare Interest": 4.9,
    },
    "Biotechnology": {
        "Analytical Thinking": 4.2, "Problem-Solving": 3.8, "Technical & Digital Skills": 3.8,
        "Research & Investigation": 5.0, "Communication & Presentation": 2.0,
        "Decision-Making & Critical Thinking": 2.6, "Creativity & Design": 2.2, "Leadership & Organization": 1.8,
        "Medical & Healthcare Interest": 2.7,
    },
    "Psychology": {
        "Analytical Thinking": 3.2, "Problem-Solving": 2.8, "Technical & Digital Skills": 1.8,
        "Research & Investigation": 4.4, "Communication & Presentation": 4.8,
        "Decision-Making & Critical Thinking": 3.6, "Creativity & Design": 3.2, "Leadership & Organization": 2.6,
        "Medical & Healthcare Interest": 3.2,
    },
    "Law": {
        "Analytical Thinking": 4.0, "Problem-Solving": 3.6, "Technical & Digital Skills": 1.6,
        "Research & Investigation": 4.6, "Communication & Presentation": 4.9,
        "Decision-Making & Critical Thinking": 5.0, "Creativity & Design": 2.0, "Leadership & Organization": 4.4,
        "Medical & Healthcare Interest": 1.4,
    },
    "Engineering": {
        "Analytical Thinking": 4.6, "Problem-Solving": 4.9, "Technical & Digital Skills": 3.6,
        "Research & Investigation": 3.2, "Communication & Presentation": 2.4,
        "Decision-Making & Critical Thinking": 4.1, "Creativity & Design": 3.8, "Leadership & Organization": 4.1,
        "Medical & Healthcare Interest": 1.4,
    },
    "BSCS": {
        "Analytical Thinking": 4.5, "Problem-Solving": 4.9, "Technical & Digital Skills": 5.0,
        "Research & Investigation": 2.5, "Communication & Presentation": 1.8,
        "Decision-Making & Critical Thinking": 2.8, "Creativity & Design": 2.3, "Leadership & Organization": 1.8,
        "Medical & Healthcare Interest": 1.3,
    },
    "Software Engineering": {
        "Analytical Thinking": 3.6, "Problem-Solving": 4.5, "Technical & Digital Skills": 4.9,
        "Research & Investigation": 2.0, "Communication & Presentation": 3.0,
        "Decision-Making & Critical Thinking": 3.0, "Creativity & Design": 3.8, "Leadership & Organization": 3.0,
        "Medical & Healthcare Interest": 1.3,
    },
    "Data Science": {
        "Analytical Thinking": 5.0, "Problem-Solving": 4.4, "Technical & Digital Skills": 4.1,
        "Research & Investigation": 4.8, "Communication & Presentation": 2.0,
        "Decision-Making & Critical Thinking": 4.2, "Creativity & Design": 2.0, "Leadership & Organization": 2.2,
        "Medical & Healthcare Interest": 1.6,
    },
    "BBA": {
        "Analytical Thinking": 3.4, "Problem-Solving": 3.4, "Technical & Digital Skills": 2.2,
        "Research & Investigation": 2.2, "Communication & Presentation": 4.2,
        "Decision-Making & Critical Thinking": 4.6, "Creativity & Design": 3.0, "Leadership & Organization": 5.0,
        "Medical & Healthcare Interest": 1.3,
    },
    "Accounting": {
        "Analytical Thinking": 4.9, "Problem-Solving": 4.0, "Technical & Digital Skills": 3.2,
        "Research & Investigation": 3.0, "Communication & Presentation": 2.0,
        "Decision-Making & Critical Thinking": 4.2, "Creativity & Design": 1.4, "Leadership & Organization": 2.8,
        "Medical & Healthcare Interest": 1.2,
    },
    "Economics": {
        "Analytical Thinking": 4.8, "Problem-Solving": 3.8, "Technical & Digital Skills": 2.4,
        "Research & Investigation": 4.4, "Communication & Presentation": 3.6,
        "Decision-Making & Critical Thinking": 4.4, "Creativity & Design": 1.8, "Leadership & Organization": 2.6,
        "Medical & Healthcare Interest": 1.4,
    },
    "Media Studies": {
        "Analytical Thinking": 2.0, "Problem-Solving": 2.4, "Technical & Digital Skills": 3.6,
        "Research & Investigation": 2.8, "Communication & Presentation": 4.9,
        "Decision-Making & Critical Thinking": 2.8, "Creativity & Design": 5.0, "Leadership & Organization": 3.2,
        "Medical & Healthcare Interest": 1.3,
    },
    "Education": {
        "Analytical Thinking": 2.8, "Problem-Solving": 3.2, "Technical & Digital Skills": 2.0,
        "Research & Investigation": 3.6, "Communication & Presentation": 4.8,
        "Decision-Making & Critical Thinking": 3.6, "Creativity & Design": 4.0, "Leadership & Organization": 4.4,
        "Medical & Healthcare Interest": 2.0,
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
