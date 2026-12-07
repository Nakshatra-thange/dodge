

import argparse
import json
from pathlib import Path

import pandas as pd

TOKEN = "/*__DATA__*/null"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", default="data")
    ap.add_argument("--template", default="ui/template.html")
    ap.add_argument("--out", default="dist/scout.html")
    args = ap.parse_args()

    data = Path(args.data)
    payload = json.loads((data / "opportunities.json").read_text())

    samples, synthetic = {}, False
    tp = data / "tickets_patterns.csv"
    if tp.exists():
        t = pd.read_csv(tp)
        synthetic = "_true_pattern" in t.columns
        for p, sub in t.groupby("pattern"):
            pick = sub.sample(min(4, len(sub)), random_state=0)
            samples[str(int(p))] = [
                {"id": str(r.ticket_id), "issue": str(r.short_description), "fix": str(r.resolution_notes)}
                for r in pick.itertuples()
            ]
    payload["samples"] = samples
    payload["meta"] = {"synthetic": synthetic}

    html = Path(args.template).read_text()
    if TOKEN not in html:
        raise SystemExit(f"Template token {TOKEN!r} not found in {args.template}")
    blob = json.dumps(payload, default=str).replace("</", "<\\/")
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(html.replace(TOKEN, blob))
    print(f"Wrote {out} ({out.stat().st_size / 1024:.0f} KB) - open it in your browser.")


if __name__ == "__main__":
    main()