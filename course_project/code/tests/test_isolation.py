"""Security boundary tests for summary-only data-plane / control-plane isolation."""

from __future__ import annotations

import numpy as np
import pandas as pd
import pytest

from course_project.code.src.control_plane.coord_tools import CoordinatorToolkit
from course_project.code.src.data_plane.isolation import IsolationViolationError, assert_summary_safe
from course_project.code.src.data_plane.node_sandbox import NodeSandbox


def _make_sample_df() -> pd.DataFrame:
    return pd.DataFrame(
        {
            "dur": [0.5, 1.2, 0.8, 1.5, 0.9, 1.1],
            "spkts": [4, 6, 5, 8, 4, 6],
            "dpkts": [4, 6, 4, 6, 4, 4],
            "sbytes": [400, 600, 500, 800, 400, 600],
            "dbytes": [200, 300, 200, 300, 200, 200],
            "rate": [100.0, 120.0, 110.0, 130.0, 105.0, 115.0],
            "sload": [6400.0, 4000.0, 5000.0, 4266.0, 3555.0, 4363.0],
            "dload": [3200.0, 2000.0, 2000.0, 1600.0, 1777.0, 1454.0],
            "smean": [100, 100, 100, 100, 100, 100],
            "dmean": [50, 50, 50, 50, 50, 50],
            "attack_cat": ["Normal", "Normal", "Normal", "Generic", "Generic", "Generic"],
            "label": [0, 0, 0, 1, 1, 1],
        }
    )


def test_sandbox_disallows_non_whitelisted_tools():
    sb = NodeSandbox("node_1", _make_sample_df())
    with pytest.raises(ValueError, match="Unknown or disallowed"):
        sb.call_tool("dump_raw_rows")


def test_sandbox_all_allowed_tools_pass_isolation_guard():
    sb = NodeSandbox("node_1", _make_sample_df())
    for tool in ("schema_profile", "quantile_profile", "conservation_check", "label_histogram", "feature_label_mi", "row_health"):
        out = sb.call_tool(tool)
        assert_summary_safe(out)


def test_assert_summary_safe_blocks_raw_objects_and_forbidden_keys():
    df = _make_sample_df()
    with pytest.raises(IsolationViolationError):
        assert_summary_safe({"tool": "schema_profile", "node_id": "node_1", "raw_leak": df})
    with pytest.raises(IsolationViolationError):
        assert_summary_safe({"tool": "schema_profile", "node_id": "node_1", "extra_top_key": 1})
    with pytest.raises(IsolationViolationError):
        assert_summary_safe({"tool": "schema_profile", "node_id": "node_1", "quantiles": {"row_indices": [0, 1, 2]}})
    with pytest.raises(IsolationViolationError):
        assert_summary_safe({"tool": "schema_profile", "node_id": "node_1", "columns": [f"c{i}" for i in range(100)]})


def test_coordinator_toolkit_rejects_unknown_node_and_enforces_guard():
    sb = NodeSandbox("node_1", _make_sample_df())
    toolkit = CoordinatorToolkit({"node_1": sb})
    resp = toolkit.query_node("node_99", "schema_profile")
    assert "error" in resp
    ok = toolkit.query_node("node_1", "conservation_check")
    assert ok["tool"] == "conservation_check"
    assert not isinstance(ok, pd.DataFrame) and not isinstance(ok, np.ndarray)
