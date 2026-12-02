
import argparse
from pathlib import Path

import pandas as pd

from scout.cluster import cluster_tickets, evaluate
from scout.ingest import load_tickets


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="data/tickets.csv")
    ap.add_argument("--k", type=int, default=None, help="force number of clusters (default: auto)")
    ap.add_argument("--outdir", default="data")
    args = ap.parse_args()

    df = load_tickets(args.input)
    print(f"Loaded {len(df)} tickets, {df['hours_spent'].sum():,.0f} total hours\n")

    df, summary, k = cluster_tickets(df, k=args.k)
    print(f"Found {k} clusters\n")

    pd.set_option("display.width", 200, "display.max_colwidth", 60)
    print(summary.to_string(index=False))

    metrics = evaluate(df)
    if metrics:
        print(f"\nSanity check vs hidden ground truth (synthetic data): {metrics}")

    out = Path(args.outdir)
    out.mkdir(exist_ok=True)
    df.drop(columns=["text", "text_clean"]).to_csv(out / "tickets_clustered.csv", index=False)
    summary.to_csv(out / "cluster_summary.csv", index=False)
    print(f"\nSaved {out / 'tickets_clustered.csv'} and {out / 'cluster_summary.csv'}")


if __name__ == "__main__":
    main()