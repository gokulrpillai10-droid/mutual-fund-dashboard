"""The app's copies of the pipeline thresholds (rules.py) must equal src/metrics.py. The file is parsed as text."""
import ast
from pathlib import Path

import sys
MF = Path(__file__).parent.parent
sys.path.insert(0, str(MF))


def _pipeline_constants() -> dict:
    out = {}
    for node in ast.parse((MF / "src" / "metrics.py").read_text()).body:
        if isinstance(node, ast.Assign):
            names = node.targets[0].elts if isinstance(node.targets[0], ast.Tuple) else node.targets
            values = node.value.elts if isinstance(node.value, ast.Tuple) else [node.value]
            for n, v in zip(names, values):
                if isinstance(n, ast.Name) and isinstance(v, ast.Constant):
                    out[n.id] = v.value
    return out


def test_app_rules_equal_the_pipeline_constants():
    import rules
    src = _pipeline_constants()
    assert {"SPIKE", "BREAK", "TRADING_DAYS"} <= set(src)
    assert (rules.SPIKE, rules.BREAK, rules.TRADING_DAYS) == (src["SPIKE"], src["BREAK"], src["TRADING_DAYS"])


def test_the_app_does_not_load_pipeline_code():
    for f in [*MF.glob("*.py"), *(MF / "views").glob("*.py")]:
        assert "importlib" not in f.read_text() or f.name == "test_rules.py", f
