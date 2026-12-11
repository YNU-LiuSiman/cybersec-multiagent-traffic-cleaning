"""Data-plane privacy boundary: whitelisted summary keys and strict row-level isolation guard."""

from __future__ import annotations

from typing import Any, Dict, Set

import numpy as np
import pandas as pd

SUMMARY_WHITELIST_KEYS: Set[str] = {
    "tool", "node_id", "n_rows", "n_cols", "columns", "dtypes",
    "missing_rate_nonzero", "unmapped_columns", "missing_canonical",
    "unmapped_profiles", "label_filter", "n_rows_filtered", "quantiles",
    "laws", "class_counts", "class_fractions", "binary_attack_rate",
    "label_entropy_nats", "mi_scores", "mi_normalized", "top_mi_features",
    "exempt_classes", "excluded_cols", "n_evaluated", "suspected_noise_count",
    "suspected_noise_rate", "high_conf_conflict_count", "high_conf_conflict_rate",
    "mean_self_confidence", "cv_macro_f1", "per_class_suspected_rate", "bad_header_rows_removed",
    "inf_cells_replaced", "rows_with_nan", "rows_with_negative_physical",
    "total_corrupted_rows", "corrupted_row_rate", "offending_columns",
    "status", "note",
}

_FORBIDDEN_KEY_TOKENS = ("row_indices", "sample_ids", "raw_rows", "records")
_ALLOWED_SCALARS = (str, int, float, bool, np.integer, np.floating)


class IsolationViolationError(RuntimeError):
    """Raised when a node diagnostic output attempts to cross the boundary with raw rows or non-whitelisted keys."""


def assert_summary_safe(payload: Dict[str, Any], max_list_len: int = 80) -> None:
    """Verify recursively that a diagnostic summary contains only whitelisted aggregate statistics."""
    if not isinstance(payload, dict):
        raise IsolationViolationError(f"Summary payload must be dict, got {type(payload)}")

    unknown_top = set(payload.keys()) - SUMMARY_WHITELIST_KEYS
    if unknown_top:
        raise IsolationViolationError(f"Non-whitelisted top-level summary keys: {sorted(unknown_top)}")

    def _walk(obj: Any, path: str) -> None:
        if isinstance(obj, (pd.DataFrame, pd.Series, np.ndarray)):
            raise IsolationViolationError(f"Raw tabular/array object forbidden at {path}")
        if isinstance(obj, dict):
            for k, v in obj.items():
                if any(tok in str(k).lower() for tok in _FORBIDDEN_KEY_TOKENS):
                    raise IsolationViolationError(f"Forbidden key '{k}' at {path}")
                _walk(v, f"{path}.{k}")
        elif isinstance(obj, (list, tuple)):
            if len(obj) > max_list_len:
                raise IsolationViolationError(
                    f"List length {len(obj)} exceeds summary limit {max_list_len} at {path}"
                )
            for idx, item in enumerate(obj):
                _walk(item, f"{path}[{idx}]")
        elif obj is not None and not isinstance(obj, _ALLOWED_SCALARS):
            raise IsolationViolationError(f"Unsupported type {type(obj)} at {path}")

    _walk(payload, "root")
