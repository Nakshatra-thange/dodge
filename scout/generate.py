"""
Generate SYNTHETIC SAP AMS tickets (CSV) that mimic a real ITSM export.

Usage:
    python -m scout.generate --n 1500 --seed 42 --out data/tickets.csv
"""

import argparse
import random
from datetime import datetime, timedelta
from pathlib import Path

import pandas as pd

from .patterns import (PATTERNS, Filler, NOISE_DESC, NOISE_FIX, NOISE_SHORT)

REF_DATE = datetime(2026, 11, 30)
PRIORITIES = ["P1", "P2", "P3", "P4"]
PRIORITY_WEIGHTS = [0.05, 0.20, 0.50, 0.25]


def _roughen(text: str, rng: random.Random) -> str:
    """Make text look like real human-written tickets (case, prefixes, typos)."""
    r = rng.random()
    if r < 0.08:
        text = text.lower()
    elif r < 0.14:
        text = "URGENT: " + text
    elif r < 0.18:
        text = text + " pls check asap"
    if rng.random() < 0.05:
        text = text.replace("authorization", "authorisation").replace("the", "teh", 1)
    return text


def _hours(mean: float, sd: float, rng: random.Random) -> float:
    h = max(0.25, rng.gauss(mean, sd))
    return round(h * 4) / 4  # nearest 0.25h, like real timesheets


def generate(n: int = 1500, seed: int = 42, noise_share: float = 0.04) -> pd.DataFrame:
    rng = random.Random(seed)
    weights = [p["weight"] for p in PATTERNS]
    rows = []

    for i in range(n):
        created = REF_DATE - timedelta(days=rng.randint(0, 365), minutes=rng.randint(0, 1439))
        priority = rng.choices(PRIORITIES, PRIORITY_WEIGHTS)[0]

        if rng.random() < noise_share:
            rows.append({
                "ticket_id": f"INC{100000 + i}",
                "created_at": created.isoformat(timespec="minutes"),
                "priority": priority,
                "category": "Other",
                "sap_module": "N/A",
                "resolver_group": "AMS-L1-Service-Desk",
                "short_description": rng.choice(NOISE_SHORT),
                "description": rng.choice(NOISE_DESC),
                "resolution_notes": rng.choice(NOISE_FIX),
                "hours_spent": _hours(0.5, 0.3, rng),
                "_true_pattern": "noise",
                "_true_class": "manual",
                "_true_risk": "low",
            })
            continue

        p = rng.choices(PATTERNS, weights)[0]
        f = Filler(rng)  # same placeholder -> same value inside one ticket
        use_main = rng.random() < p["consistency"]
        fix_pool = p["fix_main"] if use_main else (p["fix_alt"] or p["fix_main"])

        rows.append({
            "ticket_id": f"INC{100000 + i}",
            "created_at": created.isoformat(timespec="minutes"),
            "priority": priority,
            "category": p["category"],
            "sap_module": p["module"],
            "resolver_group": p["group"],
            "short_description": _roughen(rng.choice(p["short"]).format_map(f), rng),
            "description": _roughen(rng.choice(p["desc"]).format_map(f), rng),
            "resolution_notes": rng.choice(fix_pool).format_map(f),
            "hours_spent": _hours(p["hours_mean"], p["hours_sd"], rng),
            "_true_pattern": p["id"],
            "_true_class": p["automation_class"],
            "_true_risk": p["risk"],
        })

    return pd.DataFrame(rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--n", type=int, default=1500)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--out", default="data/tickets.csv")
    args = ap.parse_args()

    df = generate(args.n, args.seed)
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(out, index=False)
    print(f"Wrote {len(df)} SYNTHETIC tickets to {out}")
    print(f"Total hours in dataset: {df['hours_spent'].sum():,.1f}")


if __name__ == "__main__":
    main()