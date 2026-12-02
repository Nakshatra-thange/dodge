
import argparse
import json
from pathlib import Path

import pandas as pd

from scout.cluster import cluster_tickets
from scout.ingest import load_tickets
from scout.merge import merge_clusters
from scout.roi import evaluate_modes, score_patterns
from scout.runbook import draft_runbooks, name_pattern, to_markdown


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", default="data/tickets.csv")
    ap.add_argument("--threshold", type=float, default=0.45, help="cluster merge similarity")
    ap.add_argument("--rate", type=float, default=40.0, help="blended USD cost per consultant hour")
    ap.add_argument("--top", type=int, default=5, help="how many runbooks to draft")
    ap.add_argument("--llm", action="store_true", help="draft runbooks with Claude (needs ANTHROPIC_API_KEY)")
    ap.add_argument("--outdir", default="data")
    args = ap.parse_args()

    df = load_tickets(args.input)
    df, _, k = cluster_tickets(df)
    df, log = merge_clusters(df, args.threshold)
    n_pat = df["pattern"].nunique()
    print(f"{len(df)} tickets -> {k} raw clusters -> {len(log)} merges -> {n_pat} patterns\n")

    scored = score_patterns(df, hourly_rate=args.rate)
    books = draft_runbooks(df, scored, top_n=args.top, use_llm=args.llm)

    names = {p: name_pattern(df[df["pattern"] == p]) for p in scored["pattern"]}
    view = scored.copy()
    view["name"] = view["pattern"].map(names)
    cols = ["rank", "name", "tickets", "annual_hours", "consistency", "dev_share",
            "risk", "recommended_mode", "addressable_hours", "annual_savings_usd"]
    pd.set_option("display.width", 250, "display.max_colwidth", 52)
    print(view[cols].to_string(index=False))

    total = scored["annual_hours"].sum()
    addr = scored["addressable_hours"].sum()
    print(f"\nTotal effort: {total:,.0f} h/yr | Addressable by automation: {addr:,.0f} h/yr "
          f"({100 * addr / total:.0f}%) = ${scored['annual_savings_usd'].sum():,.0f}/yr at ${args.rate:.0f}/h")

    ev = evaluate_modes(df, scored)
    if ev:
        acc, _ = ev
        print(f"Sanity check vs hidden ground truth (synthetic): mode accuracy = {acc:.0%}")

    out = Path(args.outdir)
    out.mkdir(exist_ok=True)
    view.to_csv(out / "opportunities.csv", index=False)
    (out / "opportunities.json").write_text(json.dumps(
        {"patterns": view.to_dict(orient="records"), "runbooks": books, "merge_log": log},
        indent=2, default=str))
    (out / "runbooks.md").write_text(to_markdown(books, scored))
    df.drop(columns=["text", "text_clean"]).to_csv(out / "tickets_patterns.csv", index=False)
    print(f"\nSaved opportunities.csv, opportunities.json, runbooks.md, tickets_patterns.csv in {out}/")


if __name__ == "__main__":
    main()