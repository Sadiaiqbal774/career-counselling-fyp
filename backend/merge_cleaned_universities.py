"""Add the programs of universities_cleaned.csv to universities_deduped.csv and programs.csv.

Safe to run more than once: a program already present for that university is skipped.
Usage:  python merge_cleaned_universities.py
"""
import csv

from cleaned_universities import BACKEND_DIR, cleaned_program_rows, program_key

UNIVERSITIES_CSV = BACKEND_DIR / "universities_deduped.csv"
PROGRAMS_CSV = BACKEND_DIR / "programs.csv"


def read_csv(path):
    with path.open("r", encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        return list(reader.fieldnames or []), list(reader)


def write_csv(path, fields, rows):
    with path.open("w", encoding="utf-8", newline="") as file:
        writer = csv.DictWriter(file, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows({field: row.get(field, "") for field in fields} for row in rows)


def main():
    uni_fields, universities = read_csv(UNIVERSITIES_CSV)
    prog_fields, programs = read_csv(PROGRAMS_CSV)

    by_name = {str(u["name"]).strip().lower(): u for u in universities}
    next_id = max(int(u["id"]) for u in universities if str(u.get("id", "")).isdigit()) + 1
    id_to_name = {str(u["id"]): str(u["name"]).strip() for u in universities}
    existing = {program_key(id_to_name.get(str(p["university_id"]), ""), p["degree_name"]) for p in programs}

    added_unis, added_programs = [], 0
    for row in cleaned_program_rows():
        uni = by_name.get(row["university"].lower())
        if uni is None:
            uni = {"id": str(next_id), "name": row["university"], "city": row["city_norm"],
                   "province": "", "sector": "", "website_url": ""}
            next_id += 1
            universities.append(uni)
            by_name[row["university"].lower()] = uni
            id_to_name[uni["id"]] = uni["name"]
            added_unis.append(uni["name"])
        key = program_key(uni["name"], row["program"])
        if key in existing:
            continue
        existing.add(key)
        programs.append({
            "university_id": uni["id"],
            "degree_name": row["program"],
            "merit_formula": "",
            "eligibility_pct": "" if row["eligibility_pct"] is None else f"{row['eligibility_pct']:g}",
            "url": "",
        })
        added_programs += 1

    write_csv(UNIVERSITIES_CSV, uni_fields, universities)
    write_csv(PROGRAMS_CSV, prog_fields, programs)
    print(f"Added universities: {added_unis or 'none'}")
    print(f"Added programs: {added_programs}")


if __name__ == "__main__":
    main()
