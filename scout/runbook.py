

import json
import os
import re
from collections import Counter

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

from .roi import TCODES

APPROVAL = {
    "self_heal": "No approval needed for the fix itself. Agent acts, logs every action, and a human reviews the daily digest.",
    "human_in_loop": "Agent prepares the fix and a named approver (line manager / functional owner) must approve before it is applied.",
    "needs_dev": "Agent gathers evidence and drafts a WRICEF / change request. A developer implements; transport follows normal change control.",
    "manual": "Keep manual. Agent only assembles context (similar tickets, logs) for the human resolver.",
}


def _generalise(text: str) -> str:
    """Strip instance-specific values so a fix reads like a procedure, not a one-off."""
    t = re.sub(r"\b[A-Z]+_[A-Z]{2}\b", "<partner>", str(text))
    t = re.sub(r"\b\w*\d{4,}\w*\b", "<id>", t)
    t = re.sub(r"\b[a-z]{4,}\d{1,2}\b", "<user>", t)
    t = re.sub(r"^(URGENT:\s*)", "", t, flags=re.I)
    t = re.sub(r"\s*pls check asap\s*$", "", t, flags=re.I)
    return t.strip()


def _closest(texts: pd.Series, n: int) -> list[int]:
    """Row positions of the n texts closest to the group's centroid (deduped)."""
    if len(texts) == 1:
        return [0]
    vec = TfidfVectorizer(sublinear_tf=True).fit_transform(texts.map(_generalise))
    cent = np.asarray(vec.mean(axis=0)).ravel()
    sims = np.asarray(vec @ cent).ravel()
    seen, picked = set(), []
    for pos in sims.argsort()[::-1]:
        key = _generalise(texts.iloc[pos]).lower()
        if key not in seen:
            seen.add(key)
            picked.append(int(pos))
        if len(picked) == n:
            break
    return picked


def name_pattern(sub: pd.DataFrame) -> str:
    """Human-readable pattern name = the most representative ticket title."""
    return _generalise(sub["short_description"].iloc[_closest(sub["short_description"], 1)[0]])


def _tcodes(sub: pd.DataFrame) -> list[str]:
    blob = " ".join(sub["text"]).upper()
    counts = Counter({t: len(re.findall(rf"\b{t}\b", blob)) for t in TCODES})
    return [t for t, c in counts.most_common(4) if c >= max(3, 0.1 * len(sub))]


def _offline(sub: pd.DataFrame, row: pd.Series) -> dict:
    sym_pos = _closest(sub["short_description"], 3)
    fix_pos = _closest(sub["resolution_notes"], 2)
    name = name_pattern(sub)
    codes = _tcodes(sub)
    mode = row["recommended_mode"]
    cur = row["avg_hours"]
    if mode in ("self_heal", "human_in_loop"):
        target = "< 0.25 h" if mode == "self_heal" else "< 0.5 h"
        metric = f"Mean handling time {cur} h -> {target}; reopen rate < 2%; weekly auto-resolution share tracked."
    elif mode == "needs_dev":
        metric = (f"Mean handling time {cur} h; track reduction from AI-drafted diagnosis and WRICEF specs, "
                  "and recurrence of this incident trending to zero once the fix ships.")
    else:
        metric = f"Mean handling time {cur} h; agent only assembles context - track time-to-context saved per ticket."
    return {
        "name": name,
        "symptoms": [_generalise(sub["short_description"].iloc[p]) for p in sym_pos],
        "diagnosis_steps": [f"Check in {c}" for c in codes] or ["Collect logs and similar past tickets"],
        "fix_steps": [_generalise(sub["resolution_notes"].iloc[p]) for p in fix_pos],
        "approval_gate": APPROVAL[mode],
        "rollback": "Record before-values for every changed object; revert from the audit log if the user reports regression.",
        "success_metric": metric,
    }


def _llm(sub: pd.DataFrame, row: pd.Series, offline: dict) -> dict:
    import anthropic  # imported lazily so offline mode needs no extra install

    client = anthropic.Anthropic()
    model = os.environ.get("SCOUT_MODEL", "claude-sonnet-5-5")
    sample = sub.sample(min(8, len(sub)), random_state=0)
    evidence = "\n".join(
        f"- Issue: {_generalise(r.short_description)} | Fix: {_generalise(r.resolution_notes)}"
        for r in sample.itertuples())
    prompt = f"""You are an SAP AMS solution architect. Using ONLY the evidence below, write a runbook
for this recurring incident pattern.

Stats: {row['tickets']} tickets/yr, {row['avg_hours']} h avg, fix consistency {row['consistency']},
risk {row['risk']}, recommended automation mode: {row['recommended_mode']}.

Evidence (sanitised tickets):
{evidence}

Return ONLY a JSON object with keys: name (short), symptoms (list), diagnosis_steps (list),
fix_steps (list), approval_gate (string), rollback (string), success_metric (string).
Do not invent SAP transactions that are not supported by the evidence."""
    msg = client.messages.create(model=model, max_tokens=1200,
                                 messages=[{"role": "user", "content": prompt}])
    text = msg.content[0].text
    data = json.loads(re.search(r"\{.*\}", text, re.S).group(0))
    for k in offline:  # keep shape stable even if the model omits a key
        data.setdefault(k, offline[k])
    return data


def draft_runbooks(df: pd.DataFrame, scored: pd.DataFrame, top_n: int = 5, use_llm: bool = False) -> dict:
    books = {}
    for _, row in scored.head(top_n).iterrows():
        sub = df[df["pattern"] == row["pattern"]]
        book = _offline(sub, row)
        if use_llm:
            try:
                book = _llm(sub, row, book)
                book["source"] = "llm"
            except Exception as e:  # noqa: BLE001 - never let the demo crash
                print(f"  (LLM failed for pattern {row['pattern']}: {e}; using offline draft)")
                book["source"] = "offline"
        else:
            book["source"] = "offline"
        book["evidence_tickets"] = sub["ticket_id"].head(5).tolist()
        books[int(row["pattern"])] = book
    return books


def to_markdown(books: dict, scored: pd.DataFrame) -> str:
    s = scored.set_index("pattern")
    out = ["# Draft runbooks (generated by Dodge Scout)\n",
           "_Drafts for human review - every step must be validated by a consultant before automation._\n"]
    for p, b in books.items():
        r = s.loc[p]
        out.append(f"\n## #{int(r['rank'])} {b['name']}")
        out.append(f"**Mode:** `{r['recommended_mode']}` | **Risk:** {r['risk']} | "
                   f"**Addressable:** {r['addressable_hours']:.0f} h/yr (${r['annual_savings_usd']:,}) | "
                   f"**Draft source:** {b['source']}\n")
        for title, key in [("Symptoms", "symptoms"), ("Diagnosis", "diagnosis_steps"), ("Fix", "fix_steps")]:
            out.append(f"**{title}**")
            out += [f"- {x}" for x in b[key]]
            out.append("")
        out.append(f"**Approval gate:** {b['approval_gate']}\n")
        out.append(f"**Rollback:** {b['rollback']}\n")
        out.append(f"**Success metric:** {b['success_metric']}\n")
        out.append(f"**Evidence tickets:** {', '.join(b['evidence_tickets'])}\n")
    return "\n".join(out)