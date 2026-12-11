"""e2e fixtures: skip when dash.db is missing; record assertion ids (marker `assertion`) into the junit xml."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))   # mf/ (the app's own imports)

DB = Path(__file__).resolve().parents[2] / "data" / "dash.db"


def pytest_collection_modifyitems(config, items):
    for item in items:
        if "/tests/e2e/" in str(item.fspath).replace("\\", "/"):
            item.add_marker(pytest.mark.e2e)


@pytest.fixture(autouse=True)
def _assertion_ids(request, record_property):
    ids = []
    for m in request.node.iter_markers("assertion"):
        ids += list(m.args)
    record_property("assertion_ids", ",".join(ids))
    if not DB.exists():
        pytest.skip("mf/data/dash.db is missing: run the pipeline (src/build_dash_db.py); e2e needs the real data")
