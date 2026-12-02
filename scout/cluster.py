"""
Group tickets into recurring incident patterns.

Day 1 is fully offline: TF-IDF -> SVD -> KMeans, with k chosen by silhouette.
(Day 2 swaps in LLM naming + runbook drafting on top of these clusters.)
"""

import numpy as np
import pandas as pd
from sklearn.cluster import KMeans
from sklearn.decomposition import TruncatedSVD
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics import adjusted_rand_score, silhouette_score
from sklearn.preprocessing import Normalizer


def _vectorize(texts: pd.Series):
    tfidf = TfidfVectorizer(ngram_range=(1, 2), min_df=3, max_df=0.6,
                            sublinear_tf=True, stop_words="english")
    X = tfidf.fit_transform(texts)
    n_comp = max(2, min(100, X.shape[1] - 1, X.shape[0] - 1))
    Z = Normalizer().fit_transform(TruncatedSVD(n_comp, random_state=0).fit_transform(X))
    return tfidf, X, Z


def _pick_k(Z, k_min: int, k_max: int, seed: int) -> int:
    best_k, best_score = k_min, -1.0
    for k in range(k_min, k_max + 1):
        labels = KMeans(k, n_init=5, random_state=seed).fit_predict(Z)
        score = silhouette_score(Z, labels)
        if score > best_score:
            best_k, best_score = k, score
    return best_k


def _top_terms(tfidf, X, idx, n_terms: int = 5) -> str:
    centroid = np.asarray(X[idx].mean(axis=0)).ravel()
    vocab = np.array(tfidf.get_feature_names_out())
    return ", ".join(vocab[centroid.argsort()[::-1][:n_terms]])


def cluster_tickets(df: pd.DataFrame, k: int | None = None,
                    k_range=(6, 16), seed: int = 42):
    tfidf, X, Z = _vectorize(df["text_clean"])
    k = k or _pick_k(Z, k_range[0], k_range[1], seed)
    labels = KMeans(k, n_init=10, random_state=seed).fit_predict(Z)

    df = df.copy()
    df["cluster"] = labels

    rows = []
    for c in sorted(df["cluster"].unique()):
        idx = np.where(labels == c)[0]
        sub = df.iloc[idx]
        rows.append({
            "cluster": c,
            "tickets": len(sub),
            "share_pct": round(100 * len(sub) / len(df), 1),
            "total_hours": round(sub["hours_spent"].sum(), 1),
            "avg_hours": round(sub["hours_spent"].mean(), 2),
            "top_terms": _top_terms(tfidf, X, idx),
            "example": sub["short_description"].iloc[0][:70],
        })
    summary = pd.DataFrame(rows).sort_values("total_hours", ascending=False).reset_index(drop=True)
    return df, summary, k


def evaluate(df: pd.DataFrame) -> dict | None:
    """Only works on synthetic data (has _true_pattern). Proves clustering quality."""
    if "_true_pattern" not in df.columns:
        return None
    ct = pd.crosstab(df["cluster"], df["_true_pattern"])
    purity = ct.max(axis=1).sum() / len(df)
    ari = adjusted_rand_score(df["_true_pattern"], df["cluster"])
    return {"purity": round(float(purity), 3), "adjusted_rand_index": round(float(ari), 3)}