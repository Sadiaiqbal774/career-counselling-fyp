"""Programs from universities_cleaned.csv (COMSATS, FAST, Bahria, IST, UAF, ...).

That file uses short names ("COMSATS Lahore", "FAST Islamabad"). This module maps them
to the full names used in universities_deduped.csv, so the same university is not
listed twice, and gives the rows to the recommender and to merge_cleaned_universities.py.
"""
import csv
import re
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent
CLEANED_CSV = BACKEND_DIR / "universities_cleaned.csv"

# Short name in universities_cleaned.csv -> (full university name, city)
CLEANED_NAME_MAP = {
    "comsats islamabad": ("COMSATS University Islamabad", "Islamabad"),
    "comsats lahore": ("COMSATS University Islamabad (Lahore Campus)", "Lahore"),
    "fast islamabad": ("National University of Computer and Emerging Sciences", "Islamabad"),
    "fast lahore": ("National University of Computer and Emerging Sciences (Lahore Campus)", "Lahore"),
    "gcu faisalabad": ("Government College University Faisalabad", "Faisalabad"),
    "university of education": ("University of Education", "Lahore"),
    "uaf faisalabad": ("University of Agriculture Faisalabad", "Faisalabad"),
    "bahria university": ("Bahria University", "Islamabad"),
    "ist islamabad": ("Institute of Space Technology", "Islamabad"),
}

_DEGREE_WORDS = re.compile(
    r"\b(bachelor of science|bachelor of|bachelors?|b\s*sc|bsc|bs|be|hons?)\b", re.IGNORECASE
)


def program_key(university, program):
    """Comparable key: 'BS (Computer Science)' and 'Bachelor of Science (Computer Science)' match."""
    prog = str(program or "").lower().replace("&", "and")
    prog = re.sub(r"[().,]", " ", prog)
    prog = _DEGREE_WORDS.sub(" ", prog)
    prog = re.sub(r"\bsciences\b", "science", prog)
    prog = re.sub(r"[^a-z0-9]+", " ", prog).strip()
    return (str(university or "").strip().lower(), prog)


def cleaned_program_rows():
    """Rows from universities_cleaned.csv with full university names, duplicates removed."""
    if not CLEANED_CSV.exists():
        return []
    rows, seen = [], set()
    with CLEANED_CSV.open("r", encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            short = str(row.get("University") or "").strip()
            program = str(row.get("Program") or "").strip()
            if not short or not program:
                continue
            university, city = CLEANED_NAME_MAP.get(short.lower(), (short, str(row.get("City") or "").strip()))
            key = program_key(university, program)
            if key in seen:
                continue
            seen.add(key)
            merit = str(row.get("Merit") or "").strip()
            try:
                merit_value = float(merit) if merit else None
            except ValueError:
                merit_value = None
            rows.append({
                "university": university,
                "program": program,
                "city_norm": city,
                "eligibility_pct": merit_value,
                "url": "",
            })
    return rows
