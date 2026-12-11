"""Contract and deterministic execution tests for Remediation Plan validator & executor."""

from __future__ import annotations

import pandas as pd
import pytest

from course_project.code.src.data_plane.executor import (
    PlanValidationError,
    execute_remediation_plan,
    validate_plan,
)


def _sample_nodes():
    n1 = pd.DataFrame(
        {
            "dur": [1.0, -0.5, 2.0, 1.5],
            "spkts": [2, 2, 4, 3],
            "dpkts": [2, 2, 4, 3],
            "sbytes": [2000.0, 2000.0, 4000.0, 3000.0],
            "dbytes": [1000.0, 1000.0, 2000.0, 1500.0],
            "smean": [1.0, 1.0, 1.0, 1.0],
            "dmean": [0.5, 0.5, 0.5, 0.5],
            "rate": [10.0, 10.0, 10.0, 10.0],
            "sload": [16.0, 16.0, 16.0, 16.0],
            "dload": [8.0, 8.0, 8.0, 8.0],
            "alias_jit": [0.1, 0.2, 0.3, 0.4],
            "shortcut": [0, 0, 1, 1],
            "attack_cat": ["Normal", "Normal", "Generic", "Generic"],
            "label": [0, 0, 1, 1],
        }
    )
    n2 = pd.DataFrame(
        {
            "dur": [1.0, 2.0],
            "spkts": [2, 4],
            "dpkts": [2, 4],
            "sbytes": [200.0, 400.0],
            "dbytes": [100.0, 200.0],
            "smean": [100.0, 100.0],
            "dmean": [50.0, 50.0],
            "rate": [10.0, 10.0],
            "sload": [1600.0, 1600.0],
            "dload": [800.0, 800.0],
            "sjit": [0.1, 0.2],
            "shortcut": [0, 1],
            "attack_cat": ["Normal", "Worms"],
            "label": [0, 1],
        }
    )
    return {"node_1": n1, "node_2": n2}


def test_validate_plan_rejects_disallowed_actions_and_missing_evidence():
    with pytest.raises(PlanValidationError):
        validate_plan({"actions": [{"action": "exec_shell", "node": "node_1", "evidence": "x"}]}, ["node_1"])
    with pytest.raises(PlanValidationError):
        validate_plan({"actions": [{"action": "no_op", "node": "node_1", "evidence": "   "}]}, ["node_1"])
    with pytest.raises(PlanValidationError):
        validate_plan({"actions": [{"action": "drop_column", "col": "label", "evidence": "x"}]}, ["node_1"])
    with pytest.raises(PlanValidationError):
        validate_plan({"actions": [{"action": "rescale", "node": "node_1", "cols": ["sbytes"], "factor": -1, "evidence": "x"}]}, ["node_1"])


def test_execute_remediation_plan_orders_steps_and_cleans_deterministically():
    nodes = _sample_nodes()
    # Deliberately out of canonical execution order (drop_column & rescale before rename & drop_rows).
    plan = {
        "actions": [
            {"action": "drop_column", "col": "shortcut", "evidence": "shortcut column"},
            {"action": "rescale", "node": "node_1", "cols": ["sbytes", "dbytes"], "factor": 0.001, "evidence": "x1000 shift"},
            {"action": "drop_rows", "node": "node_1", "rule": "nan_or_negative_physical", "evidence": "negative dur"},
            {"action": "rename_columns", "node": "node_1", "mapping": {"alias_jit": "sjit"}, "evidence": "alias match"},
            {"action": "no_op", "node": "node_2", "evidence": "clean"},
        ]
    }
    merged, audit = execute_remediation_plan(nodes, plan)

    assert "shortcut" not in merged.columns
    assert "alias_jit" not in merged.columns
    assert "sjit" in merged.columns
    assert audit["per_node_final_rows"] == {"node_1": 3, "node_2": 2}
    assert merged["sbytes"].min() == pytest.approx(2.0)
    assert [s["action"] for s in audit["steps"]] == ["rename_columns", "drop_rows", "rescale", "drop_column", "no_op"]
