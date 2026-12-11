"""Deterministic local 3-fold Confident Learning engine (shared by NodeSandbox and Executor)."""

from __future__ import annotations

from typing import Any, Dict, List, Set, Tuple

import numpy as np
import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.metrics import f1_score
from sklearn.model_selection import StratifiedKFold
from sklearn.preprocessing import OrdinalEncoder


def run_local_confident_learning(
    df: pd.DataFrame,
    exempt_classes: Set[str],
    exclude_cols: Set[str],
    n_splits: int = 3,
    random_state: int = 42,
) -> Tuple[List[int], Dict[str, Any]]:
    """Run local out-of-fold Confident Learning and return (flagged_positions, summary_stats)."""
    feat_cols = [c for c in df.columns if c not in exclude_cols]
    X = df[feat_cols].copy()
    cat_cols = [c for c in ("proto", "service", "state") if c in feat_cols]
    num_cols = [c for c in feat_cols if c not in cat_cols]

    if cat_cols:
        for c in cat_cols:
            X[c] = X[c].astype(str).fillna("__MISSING__")
        enc = OrdinalEncoder(handle_unknown="use_encoded_value", unknown_value=-1)
        X[cat_cols] = enc.fit_transform(X[cat_cols])

    for c in num_cols:
        X[c] = pd.to_numeric(X[c], errors="coerce").replace([np.inf, -np.inf], np.nan)

    X_arr = X.to_numpy(dtype=np.float32)
    y_str = df["attack_cat"].astype(str).to_numpy()
    classes, y_int = np.unique(y_str, return_inverse=True)
    n_classes = len(classes)
    n_rows = len(df)

    counts = np.bincount(y_int, minlength=n_classes)
    if n_rows < 30 or n_classes < 2 or int(counts.min()) < 2:
        return [], {
            "n_evaluated": n_rows,
            "suspected_noise_count": 0,
            "suspected_noise_rate": 0.0,
            "high_conf_conflict_count": 0,
            "high_conf_conflict_rate": 0.0,
            "mean_self_confidence": 0.0,
            "cv_macro_f1": 0.0,
            "per_class_suspected_rate": {},
        }

    eff_splits = min(n_splits, int(counts.min()))
    skf = StratifiedKFold(n_splits=eff_splits, shuffle=True, random_state=random_state)
    oof_probs = np.zeros((n_rows, n_classes), dtype=np.float64)

    for tr_idx, va_idx in skf.split(X_arr, y_int):
        clf = HistGradientBoostingClassifier(
            max_iter=80,
            max_depth=8,
            learning_rate=0.1,
            random_state=random_state,
        )
        clf.fit(X_arr[tr_idx], y_int[tr_idx])
        probs = clf.predict_proba(X_arr[va_idx])
        for local_j, cls_code in enumerate(clf.classes_):
            oof_probs[va_idx, int(cls_code)] = probs[:, local_j]

    thresholds = np.array(
        [float(oof_probs[y_int == j, j].mean()) if (y_int == j).any() else 0.5 for j in range(n_classes)],
        dtype=np.float64,
    )
    obs_prob = oof_probs[np.arange(n_rows), y_int]
    pred_cls = np.argmax(oof_probs, axis=1)
    pred_prob = oof_probs[np.arange(n_rows), pred_cls]

    is_cl_error = (pred_cls != y_int) & (pred_prob >= thresholds[pred_cls]) & (obs_prob < 0.5 * thresholds[y_int])
    is_high_conf = (pred_cls != y_int) & (pred_prob >= thresholds[pred_cls]) & (obs_prob < 0.25 * thresholds[y_int])

    if exempt_classes:
        not_exempt = np.array([cls not in exempt_classes for cls in y_str], dtype=bool)
        is_cl_error &= not_exempt
        is_high_conf &= not_exempt

    flagged_indices = np.where(is_cl_error)[0].tolist()
    per_cls_rate = {
        str(cname): round(float(is_cl_error[y_int == j].mean()), 4)
        for j, cname in enumerate(classes)
        if (y_int == j).sum() >= 20
    }

    return flagged_indices, {
        "n_evaluated": int(n_rows),
        "suspected_noise_count": int(len(flagged_indices)),
        "suspected_noise_rate": round(float(len(flagged_indices) / max(1, n_rows)), 4),
        "high_conf_conflict_count": int(is_high_conf.sum()),
        "high_conf_conflict_rate": round(float(is_high_conf.mean()), 4),
        "mean_self_confidence": round(float(obs_prob.mean()), 4),
        "cv_macro_f1": round(float(f1_score(y_int, pred_cls, average="macro", zero_division=0)), 4),
        "per_class_suspected_rate": per_cls_rate,
    }
