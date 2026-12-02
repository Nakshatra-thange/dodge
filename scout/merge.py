"""
Merge near-duplicate clusters.

KMeans (and silhouette) tend to over-split big incident types. We merge any two
clusters whose centroids are very similar (cosine >= threshold). The merge log is
returned so a human (the FDE) can see - and later undo - every decision.
"""

import numpy as np
import pandas as pd

from .cluster import _vectorize, _top_terms


def merge_clusters(df: pd.DataFrame, threshold: float = 0.45):
    """Returns (df with 'pattern' column, merge_log)."""
    tfidf, X, Z = _vectorize(df["text_clean"])
    ids = sorted(df["cluster"].unique())

    cents = np.vstack([Z[(df["cluster"] == c).values].mean(axis=0) for c in ids])
    cents /= np.linalg.norm(cents, axis=1, keepdims=True)
    sim = cents @ cents.T

    # union-find over similar pairs
    parent = {c: c for c in ids}

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    log = []
    for i in range(len(ids)):
        for j in range(i + 1, len(ids)):
            if sim[i, j] >= threshold:
                parent[find(ids[j])] = find(ids[i])
                log.append({"cluster_a": ids[i], "cluster_b": ids[j],
                            "similarity": round(float(sim[i, j]), 3)})

    df = df.copy()
    df["pattern"] = df["cluster"].map(find)

    # renumber patterns 0..n-1 by total hours (biggest first)
    order = df.groupby("pattern")["hours_spent"].sum().sort_values(ascending=False).index
    remap = {old: new for new, old in enumerate(order)}
    df["pattern"] = df["pattern"].map(remap)

    # attach readable terms per pattern for later naming
    terms = {p: _top_terms(tfidf, X, np.where(df["pattern"].values == p)[0])
             for p in sorted(df["pattern"].unique())}
    df.attrs["pattern_terms"] = terms
    return df, log