# -*- coding: utf-8 -*-
"""
Detection metrics for SM-FTEO.

Implements AUC (exact rank statistic, Mann-Whitney with tie-averaged ranks),
EER, P_D@FAR, d', balanced accuracy, cluster bootstrap (utterance / speaker
level, 1000 resamples; no frame-level independent resampling) and Holm
correction. The core metrics do not require scikit-learn; sklearn is used
only inside SVM baselines in baselines.py.
"""

from __future__ import annotations

import numpy as np

from .smfteo_core import BOOTSTRAP_N, REAL_RNG_SEED


# ---------------------------------------------------------------------------
# Basic ranking metrics
# ---------------------------------------------------------------------------

def _to_arrays(scores, labels):
    s = np.asarray(scores, dtype=float)
    y = np.asarray(labels)
    if s.shape != y.shape:
        raise ValueError("scores and labels must have the same shape")
    return s, y


def auc_rank(scores, labels) -> float:
    """AUC via the exact rank statistic (probability H1 score > H0 score).

    Ties receive average ranks; AUC = U1 / (n0 n1).
    """
    s, y = _to_arrays(scores, labels)
    n1 = int(np.sum(y == 1))
    n0 = int(np.sum(y == 0))
    if n1 == 0 or n0 == 0:
        return float("nan")
    order = np.argsort(s, kind="mergesort")
    ranks = np.empty_like(s, dtype=float)
    sorted_s = s[order]
    # average ranks for ties
    i = 0
    n = s.size
    while i < n:
        j = i
        while j + 1 < n and sorted_s[j + 1] == sorted_s[i]:
            j += 1
        ranks[order[i:j + 1]] = (i + j) / 2.0 + 1.0
        i = j + 1
    sum_pos = float(np.sum(ranks[y == 1]))
    u1 = sum_pos - n1 * (n1 + 1) / 2.0
    return float(u1 / (n0 * n1))


def _roc(scores, labels):
    s, y = _to_arrays(scores, labels)
    n1 = max(int(np.sum(y == 1)), 1)
    n0 = max(int(np.sum(y == 0)), 1)
    order = np.argsort(-s, kind="mergesort")
    ys = y[order]
    tp = np.cumsum(ys == 1)
    fp = np.cumsum(ys == 0)
    tpr = tp / n1
    far = fp / n0
    # prepend origin
    tpr = np.concatenate([[0.0], tpr])
    far = np.concatenate([[0.0], far])
    return far, tpr


def eer(scores, labels) -> float:
    """Equal error rate: operating point where FAR = FRR (1 - TPR)."""
    far, tpr = _roc(scores, labels)
    frr = 1.0 - tpr
    idx = np.argmin(np.abs(far - frr))
    return float((far[idx] + frr[idx]) / 2.0)


def pd_at_far(scores, labels, far_target: float) -> float:
    """Detection probability P_D at fixed target FAR (β)."""
    far, tpr = _roc(scores, labels)
    mask = far <= far_target
    if not np.any(mask):
        return 0.0
    return float(np.max(tpr[mask]))


def dprime(scores, labels) -> float:
    """Sensitivity index d' = (μ1 - μ0) / sqrt((σ1² + σ0²)/2)."""
    s, y = _to_arrays(scores, labels)
    s1, s0 = s[y == 1], s[y == 0]
    if s1.size == 0 or s0.size == 0:
        return float("nan")
    mu1, mu0 = float(np.mean(s1)), float(np.mean(s0))
    v1, v0 = float(np.var(s1, ddof=1)), float(np.var(s0, ddof=1))
    pooled = np.sqrt((v1 + v0) / 2.0)
    if pooled <= 0:
        return float("nan")
    return float((mu1 - mu0) / pooled)


def balanced_accuracy(labels, preds) -> float:
    """Balanced accuracy for the whisper (E5) task."""
    y = np.asarray(labels)
    p = np.asarray(preds)
    classes = np.unique(y)
    if classes.size == 0:
        return float("nan")
    recalls = []
    for c in classes:
        mask = y == c
        if mask.sum() == 0:
            continue
        recalls.append(float(np.mean(p[mask] == c)))
    return float(np.mean(recalls))


# ---------------------------------------------------------------------------
# Cluster bootstrap and multiple comparisons
# ---------------------------------------------------------------------------

def cluster_bootstrap(labels, scores, clusters, n_boot: int = BOOTSTRAP_N,
                      seed: int = REAL_RNG_SEED, stat_fn=None,
                      ci: float = 0.95) -> dict:
    """Bootstrap resampling at cluster level (utterance / speaker).

    Clusters are resampled with replacement; all members of a drawn cluster
    move together. Frame-level independent resampling is forbidden (leakage).

    Returns dict: stat array, point estimate, ci_low, ci_high, n_clusters.
    """
    if stat_fn is None:
        stat_fn = auc_rank
    y = np.asarray(labels)
    s = np.asarray(scores, dtype=float)
    c = np.asarray(clusters)
    unique = np.unique(c)
    rng = np.random.default_rng(seed)
    index_of = {cl: np.where(c == cl)[0] for cl in unique}

    def _eval(mask_idx):
        if len(np.unique(y[mask_idx])) < 2:
            return float("nan")
        return stat_fn(s[mask_idx], y[mask_idx])

    point = _eval(np.arange(y.size))
    boots = []
    for _ in range(n_boot):
        drawn = rng.choice(unique, size=unique.size, replace=True)
        members = np.concatenate([index_of[cl] for cl in drawn])
        boots.append(_eval(members))
    boots = np.asarray(boots, dtype=float)
    lo = (1.0 - ci) / 2.0
    return {
        "point": point,
        "boot": boots,
        "ci_low": float(np.nanpercentile(boots, lo * 100.0)),
        "ci_high": float(np.nanpercentile(boots, (1.0 - lo) * 100.0)),
        "n_clusters": int(unique.size),
        "n_boot": int(n_boot),
    }


def holm(pvalues) -> list:
    """Holm step-down adjusted p-values (same order as input)."""
    p = np.asarray(pvalues, dtype=float)
    m = p.size
    order = np.argsort(p)
    adj = np.empty(m, dtype=float)
    running = 0.0
    for rank, idx in enumerate(order):
        val = (m - rank) * p[idx]
        running = max(running, val)
        adj[idx] = min(running, 1.0)
    return adj.tolist()
