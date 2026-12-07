# Dodge Scout - Automation Opportunity Scanner

**Give it a prospect's SAP support-ticket export. In minutes it shows which incident types are worth automating, how many hours that saves, and drafts the first runbook for each.**

Built as a feature an FDE can use in a first customer meeting - not a replica of Dodge's platform. Scout never touches SAP and never resolves anything. It reads tickets and recommends.

> All demo data in this repo is **synthetic**. The pipeline is data-agnostic: drop in a real ServiceNow / Jira export and it runs.

## Why this exists

An FDE's job before a deal closes is to show the customer, concretely, what changes. Normally that takes weeks of discovery. Most of the answer is already sitting in the customer's ticket history: recurring incidents, how they were fixed, and how long each took. Scout turns that history into a ranked automation backlog, an ROI number and draft runbooks - in one sitting.

## Architecture

![architecture](diagram.png)
## What it does

```
ticket CSV -> ingest -> cluster -> merge -> score -> runbooks -> HTML app + CIO report
```

1. **Ingest** - maps common ServiceNow / Jira column names to one schema and strips instance-specific noise (IDs, partner names, custom Z-objects) while keeping SAP signal (t-codes, IDoc statuses).
2. **Cluster** - TF-IDF + SVD + KMeans groups tickets into recurring incident patterns (fully offline, no API needed).
3. **Merge** - folds near-duplicate clusters back together. Every merge is logged, and a human can merge or undo in the UI.
4. **Score** - ranks each pattern by automation ROI using only signals in the export:
   - *fix consistency*: share of tickets resolved by one of the pattern's top-2 standard fixes
   - *code-fix share*: how often the fix needed a developer, custom code or a transport
   - *risk*: does the fix touch pricing, finance, authorizations or production changes
   - *SAP signal*: do tickets reference concrete SAP transactions (vague tickets stay manual)
5. **Classify** each pattern: `self_heal`, `human_in_loop`, `needs_dev`, or `manual`.
6. **Draft runbooks** - symptoms, diagnosis (the t-codes people actually used), standard fix, approval gate, rollback, success metric, evidence ticket IDs. Offline by default; optional Claude mode.
7. **App + report** - a single offline HTML file: live assumption sliders, approve / reject / merge / rename patterns, editable runbooks, three-wave rollout plan, and a downloadable one-page CIO report.

```
automatable_hours = annual_effort x consistency x (1 - code_fix_share) x risk_haircut x realisation
dev_assist_hours  = annual_effort x code_fix_share x dev_acceleration
```

The dev-assist line is the bridge to a "Change" workflow: patterns that need code (e.g. enhancement requests) are not ignored; they are sized as work where AI-drafted specs and ABAP could cut effort.

## Quick start

Python 3.10+.

```bash
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt

python -m scout.generate --n 1500 --seed 42 --out data/tickets.csv   # synthetic tickets
python run_day2.py --input data/tickets.csv --top 12                 # analyse + runbooks
python build_ui.py                                                   # bake the HTML app
open dist/scout.html                                                 # Windows: start dist\scout.html
```

Optional - Claude-written runbooks (sanitised text only):

```bash
pip install anthropic
export ANTHROPIC_API_KEY=...
python run_day2.py --input data/tickets.csv --top 12 --llm
```

## Demo results (synthetic data, 1,500 tickets)

| | |
|---|---|
| Yearly support effort | 3,044 h |
| Raw clusters -> merged patterns | 16 -> 12 |
| Automatable by Scout's rules | 1,117 h/yr (37%) |
| Dev work that AI could accelerate | 326 h/yr |
| Savings at $40/h (adjustable in the app) | $57,706/yr |

Top patterns: IDoc stuck in status 51, output not triggered, IDoc status 56 (partner profile), MRP not planning (needs dev), authorization errors.

## How good is it? (honest validation)

Because the data is synthetic, the generator knows the true incident type and the true best automation mode. Scout never sees these; they are used only to check it:

- Cluster purity: **1.00** (no cluster mixes incident types). Adjusted Rand index 0.73 before merging, because KMeans splits big types in two; the merge step fixes this.
- Recommended mode matches the generator's label on **75%** of patterns. The misses are judgment calls (e.g. output-not-triggered, posting-period fixes), not crashes.

This proves the pipeline behaves sensibly. It does **not** prove accuracy on real customer data - that needs a real export.

## Project layout

```
scout/patterns.py   11 SAP incident patterns used to generate synthetic tickets
scout/generate.py   synthetic ticket generator (CSV)
scout/ingest.py     loader + column aliases + text cleaning
scout/cluster.py    TF-IDF / SVD / KMeans clustering
scout/merge.py      near-duplicate cluster merge (logged)
scout/roi.py        consistency, risk, dev-share scoring + mode classification
scout/runbook.py    offline + optional Claude runbook drafting
run_day1.py         ingest + cluster only
run_day2.py         full pipeline -> data/opportunities.json, runbooks.md
build_ui.py         bundles results into dist/scout.html
ui/template.html    the app (plain HTML/CSS/JS, no dependencies)
```

## Limitations

- Synthetic data only so far; heuristics (risk keywords, dev-fix patterns, thresholds) need tuning per customer.
- Effort is annualised from the date span in the export; hourly cost is a slider, not a measured value.
- Consistency compares resolution notes. Sparse notes (e.g. "fixed") look inconsistent; real data may need a data-quality flag.
- The `--llm` mode falls back to the offline draft on any error and has had less testing than the offline path.
- Runbooks are drafts. A consultant must validate every step before anything is automated.

## What I would do with real Dodge data

1. Replace keyword risk rules with risk labels learned from approved vs rejected changes.
2. Replace KMeans with embeddings + the customer's own category fields.
3. Link patterns to config / code objects (e.g. the Z-program behind a recurring failure) to propose root-cause fixes.
4. Track post-deployment adoption per pattern to close the loop with the forecast.

## Privacy

The default mode runs fully offline. In `--llm` mode only sanitised snippets (IDs, partner names and usernames removed) are sent to the model.