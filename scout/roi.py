

import re

import numpy as np
import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

from .ingest import clean_text

DEV_RE = re.compile(
    r"developer|\babap\b|badi|code optimi|custom (code|program|report)|"
    r"functional spec|wricef|escalated|\bspec\b|transport .*released|"
    r"root cause (is|identified)", re.I)

HIGH_RISK = ["posting period", "company code", "pricing", "price", "vk11", "vk12",
             "ob52", "stms", "transport", "lot size", "mrp"]
MEDIUM_RISK = ["authorization", "authorisation", "pfcg", "role", "memory", "job"]

RISK_MULT = {"low": 1.0, "medium": 0.75, "high": 0.4}

TCODES = ["BD87", "WE02", "WE05", "WE19", "WE20", "SM37", "ST22", "SU53", "SU01", "PFCG",
          "MD04", "MM01", "MM02", "NACE", "VK11", "VK12", "VL02N", "STMS", "OB52"]


def _risk(texts: pd.Series) -> str:
    low = texts.str.lower()
    high = low.map(lambda t: any(k in t for k in HIGH_RISK)).mean()
    med = low.map(lambda t: any(k in t for k in MEDIUM_RISK)).mean()
    if high >= 0.5:
        return "high"
    if med >= 0.5 or high >= 0.25:
        return "medium"
    return "low"


def _consistency(res_clean: pd.Series, vec, top_k: int = 2, sim_thr: float = 0.6) -> float:
    """Share of tickets resolved by one of the pattern's top-k 'standard fixes'.

    A standard fix = a resolution note that >= sim_thr of other notes closely resemble.
    High = people fix it the same way every time (automatable). Low = every case is bespoke.
    """
    if len(res_clean) < 2:
        return 0.0
    if len(res_clean) > 2000:
        res_clean = res_clean.sample(2000, random_state=0)
    M = vec.transform(res_clean)
    near = (M @ M.T).toarray() >= sim_thr
    covered = np.zeros(near.shape[0], dtype=bool)
    for _ in range(top_k):
        counts = (near & ~covered[None, :]).sum(axis=1)
        i = int(counts.argmax())
        if counts[i] == 0:
            break
        covered |= near[i]
    return float(covered.mean())


def _sap_signal(texts: pd.Series) -> float:
    """Share of tickets that mention a known SAP transaction code (vague tickets score ~0)."""
    pat = re.compile(r"\b(" + "|".join(TCODES) + r")\b", re.I)
    return float(texts.map(lambda t: bool(pat.search(t))).mean())


def _classify(consistency: float, dev_share: float, risk: str, signal: float) -> str:
    if dev_share >= 0.2:
        return "needs_dev"
    if signal < 0.15:
        return "manual"          # vague tickets: nothing concrete to automate
    if consistency >= 0.6 and risk == "low":
        return "self_heal"
    if consistency >= 0.4:
        return "human_in_loop"
    return "manual"


def score_patterns(df: pd.DataFrame, hourly_rate: float = 40.0) -> pd.DataFrame:
    span_days = max(1, (df["created_at"].max() - df["created_at"].min()).days)
    annual_factor = 365.0 / span_days if span_days > 0 else 1.0

    res_clean = df["resolution_notes"].map(clean_text)
    vec = TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True, min_df=2).fit(res_clean)

    rows = []
    for p, sub in df.groupby("pattern"):
        total = sub["hours_spent"].sum()
        annual = total * annual_factor
        cons = _consistency(res_clean[sub.index], vec)
        signal = _sap_signal(sub["text"])
        dev = float(sub["resolution_notes"].map(lambda t: bool(DEV_RE.search(t))).mean())
        risk = _risk(sub["short_description"] + " " + sub["description"] + " " + sub["resolution_notes"])
        addressable = annual * cons * (1 - dev) * RISK_MULT[risk] * (1 if signal >= 0.15 else 0)
        rows.append({
            "pattern": p,
            "tickets": len(sub),
            "annual_hours": round(annual, 1),
            "avg_hours": round(sub["hours_spent"].mean(), 2),
            "consistency": round(cons, 2),
            "dev_share": round(dev, 2),
            "risk": risk,
            "addressable_hours": round(addressable, 1),
            "annual_savings_usd": round(addressable * hourly_rate),
            "sap_signal": round(signal, 2),
            "recommended_mode": _classify(cons, dev, risk, signal),
            "terms": df.attrs.get("pattern_terms", {}).get(p, ""),
        })

    out = pd.DataFrame(rows).sort_values("addressable_hours", ascending=False).reset_index(drop=True)
    out["rank"] = out.index + 1
    return out


def evaluate_modes(df: pd.DataFrame, scored: pd.DataFrame):
    """Synthetic-data only: compare recommended_mode to the hidden _true_class."""
    if "_true_class" not in df.columns:
        return None
    truth = df.groupby("pattern")["_true_class"].agg(lambda s: s.value_counts().index[0])
    s = scored.set_index("pattern")
    s["true_class"] = truth
    acc = float((s["recommended_mode"] == s["true_class"]).mean())
    return round(acc, 2), s[["recommended_mode", "true_class"]]