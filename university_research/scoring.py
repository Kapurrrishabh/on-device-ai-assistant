"""The scoring rules, in one place. Used for the workbook, the CSV and the sensitivity test."""

from __future__ import annotations

import json
import random
from pathlib import Path

HERE = Path(__file__).parent
WEIGHTS = {"academic": 20, "ai_centres": 20, "scale": 15, "employability": 20, "digital": 15, "strategic": 10}
NAMES = {"academic": "AI and computing programmes", "ai_centres": "AI centres and labs", "scale": "Student reach",
         "employability": "Industry and placements", "digital": "Digital infrastructure", "strategic": "Strategic suitability"}
# States where CodingPro lists a partner campus today (codingpro.online/campus, read 27 December 2026).
PARTNER_STATES = {"Gujarat", "Rajasthan", "Madhya Pradesh", "Odisha", "Haryana", "Uttar Pradesh"}
STEPS = {"programmes": (1, 3, 6, 10), "students": (5000, 10000, 15000, 25000), "placed": (0.60, 0.75, 0.85, 0.95),
         "salary": (400000, 550000, 700000, 900000)}
# Names in the UGC register, where they differ from the name in daily use.
UGC_NAMES = {"upes": "University of Petroleum and Energy Studies", "muj": "Manipal University", "sru": "S.R. University", "srmap": "SRM University",
             "cutm": "Centurion  University  of Technolgy and Management"}
PG = ("M.", "ME ", "MCA", "MBA", "MSc", "M ", "PG", "Master", "Int")


def steps(value, limits) -> int:
    return sum(value >= x for x in limits)


def _plain(name: str) -> str:
    return "".join(c for c in name.lower() if c.isalnum())


def ugc_status(d: dict, register: list[dict], defaulters: str) -> str:
    """The entry in UGC's register of State Private Universities, by name and state."""
    wanted = _plain(UGC_NAMES.get(d["slug"], d["name"]))
    for entry in register:
        if entry["state"].strip() == d["state"] and _plain(entry["uni_name"]) == wanted:
            assert _plain(d["name"]) not in _plain(defaulters)
            return f"State Private University, {entry['status'].strip()}"
    raise LookupError(f"{d['name']} is not in the UGC register")


def load() -> list[dict]:
    register = json.loads((HERE / "raw" / "ugc_state_private_universities_2026-12-27.json").read_text(encoding="utf-8"))["List"]
    page = (HERE / "raw" / "ugc_defaulter_page_2026-12-27.html").read_text(encoding="utf-8", errors="ignore")
    defaulters = page[page.rfind("List of Defaulter State (Private) Universities"):]
    review = json.loads((HERE / "review.json").read_text(encoding="utf-8"))
    nirf = json.loads((HERE / "raw" / "nirf_2025_engineering.json").read_text(encoding="utf-8"))
    rows = []
    for path in sorted((HERE / "facts").glob("*.json")):
        d = json.loads(path.read_text(encoding="utf-8"))
        r, p = review[d["slug"]], d["placement"]
        if r.get("drop_placement"):
            p = {k: None for k in p}
        programmes = d["programmes"]["ai_ds_named"]
        centres = [d["ai_centres"][i] for i in r["centres"]]
        base = (p.get("graduated_in_time") or 0) - (p.get("higher_studies") or 0)
        rows.append({
            "slug": d["slug"], "facts": d, "ugc": ugc_status(d, register, defaulters), "review": r, "nirf": nirf.get(d["slug"], "not in the top 300"),
            "programmes": len(programmes), "has_pg": any(x.startswith(PG) for x in programmes),
            "centres": len(centres) or None, "centre_names": [c["name"] for c in centres],
            "centre_partner": any(c.get("partner") for c in centres),
            "students": d["scale"]["students_total"],
            "placed": round(p["placed"] / base, 4) if p.get("placed") and base > 0 else None,
            "salary": p.get("median_salary_inr"), "partners": len(d["industry_partners"]),
            "digital": len({x["category"] for x in d["digital"]}) or None,
            "new_state": d["state"] not in PARTNER_STATES, "ai_signal": bool(r["ai_signal"]),
            "free_field": not r["delivery_partner"],
        })
    return rows


def score(x: dict) -> dict:
    """0 to 5 for each criterion. None means: no evidence found, which is not the same as zero."""
    parts = [1 + steps(x["placed"], STEPS["placed"]) if x["placed"] is not None else None,
             1 + steps(x["salary"], STEPS["salary"]) if x["salary"] else None,
             min(5, x["partners"]) if x["partners"] else None]
    known = [v for v in parts if v is not None]
    gap = x["placed"] is not None and x["placed"] < 0.85
    return {
        "academic": min(5, steps(x["programmes"], STEPS["programmes"]) + bool(x["programmes"] and x["has_pg"])),
        "ai_centres": min(5, 1 + min(3, x["centres"]) + x["centre_partner"]) if x["centres"] else None,
        "scale": 1 + steps(x["students"], STEPS["students"]) if x["students"] else None,
        "employability": round(sum(known) / len(known), 2) if len(known) >= 2 else None,
        "digital": min(5, 1 + x["digital"]) if x["digital"] else None,
        "strategic": 2 * x["new_state"] + x["ai_signal"] + x["free_field"] + gap,
    }


def total(s: dict, weights=WEIGHTS) -> float:
    known = {k: w for k, w in weights.items() if s[k] is not None}
    return 100 * sum(w * s[k] / 5 for k, w in known.items()) / sum(known.values())


def limits(s: dict) -> tuple[float, float]:
    """The total if everything unknown were 0, and if it were 5."""
    return tuple(total({k: v if v is not None else fill for k, v in s.items()}) for fill in (0, 5))


POINTS = ("NAAC grade", "AI/DS programmes", "named AI centre", "student total", "engineering students", "graduates in time",
          "placed", "median salary", "industry partner", "digital system", "AI signal 2025-26", "NIRF 2025 engineering")


def completeness(x: dict) -> float:
    d, p = x["facts"], x["facts"]["placement"] if not x["review"].get("drop_placement") else {}
    have = [d["naac"]["grade"], d["programmes"]["ai_ds_named"], x["centres"], x["students"], d["scale"]["engineering_ug4_students"],
            p.get("graduated_in_time"), p.get("placed"), p.get("median_salary_inr"), d["industry_partners"], x["digital"],
            x["ai_signal"], not str(x["nirf"]).startswith("not")]
    return sum(bool(v) for v in have) / len(have)


def quality(x: dict) -> float:
    """Share of the sources that are official: the university itself, its NIRF submission, or government."""
    kinds = [e["source_type"] for e in x["facts"]["evidence"]]
    return sum(k in ("official_university", "nirf_submission", "government") for k in kinds) / len(kinds)


def ranked() -> list[dict]:
    rows = load()
    for x in rows:
        x["scores"] = score(x)
        x["total"] = round(total(x["scores"]), 1)
        x["low"], x["high"] = (round(v, 1) for v in limits(x["scores"]))
        x["completeness"], x["quality"] = completeness(x), quality(x)
        x["eligible"] = all(v is not None for v in x["scores"].values()) and x["completeness"] >= 0.75
    return sorted(rows, key=lambda x: (not x["eligible"], -x["total"], x["facts"]["name"]))    # complete evidence first


def sensitivity(rows: list[dict], rounds: int = 10_000, seed: int = 7) -> dict[str, float]:
    """How often does each university stay in the top five if every weight moves by up to 40%?"""
    dice, count = random.Random(seed), {x["slug"]: 0 for x in rows}
    pool = [x for x in rows if x["eligible"]]
    for _ in range(rounds):
        w = {k: v * dice.uniform(0.6, 1.4) for k, v in WEIGHTS.items()}
        for x in sorted(pool, key=lambda x: -total(x["scores"], w))[:5]:
            count[x["slug"]] += 1
    return {k: v / rounds for k, v in count.items()}


if __name__ == "__main__":
    rows = ranked()
    often = sensitivity(rows)
    for i, x in enumerate(rows, 1):
        s = x["scores"]
        print(f"{i:>2} {x['facts']['name'][:34]:<34} {x['facts']['state'][:14]:<14} {x['total']:5.1f} [{x['low']:.0f}-{x['high']:.0f}] "
              f"{[s[k] for k in WEIGHTS]} compl {x['completeness']:.0%} off {x['quality']:.0%} {'ok' if x['eligible'] else '--'} top5 {often[x['slug']]:.0%}")
