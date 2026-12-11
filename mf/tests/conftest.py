import pytest


def pytest_configure(config):
    config.addinivalue_line("markers", "e2e: end-to-end tests driving the app on the real dash.db (T010 Check 4)")
    config.addinivalue_line("markers", "assertion(*ids): the e2e assertion ids (E-nnn) a test covers")
    config.addinivalue_line("markers", "slow: takes several seconds")


# --- public export: tests that need files which are not in the repository -------------------------------------
# Two lists of tests (a test file, or one node id per line); each is skipped, with a reason, when one of the files it
# needs is missing, and runs when they are all present. No test logic is changed.
#  - needs_data_files.txt: mf/data/dash.db (built from AMFI data by the pipeline) and a few small data files.
#  - needs_repo_docs.txt: project notes that are not part of this repository.
from pathlib import Path  # noqa: E402

_MF = Path(__file__).resolve().parent.parent
_RULES = (
    ("needs_data_files.txt", _MF / "data",
     ("dash.db", "plan_type_unverified.csv", "release_record.json", "universe.csv", "dq_report.csv", "nav_overrides.csv"),
     "build mf/data/dash.db from AMFI data, see README.md"),
    ("needs_repo_docs.txt", _MF.parent,
     (".scratch/sip-returns/ui-checklist.md", "docs/decisions.md", "CLAUDE.md"),
     "these project notes are not part of this repository"),
)


def _present(path: Path) -> bool:
    return path.exists() and path.stat().st_size > 0      # an empty file (created by accident) does not count


def pytest_collection_modifyitems(config, items):
    for list_name, base, needed, hint in _RULES:
        listfile = Path(__file__).with_name(list_name)
        missing = [n for n in needed if not _present(base / n)]
        if not missing or not listfile.exists():
            continue
        listed = {ln.strip() for ln in listfile.read_text().splitlines() if ln.strip() and not ln.startswith("#")}
        why = pytest.mark.skip(reason=f"needs files not in this export ({', '.join(missing[:3])}"
                                      f"{', ...' if len(missing) > 3 else ''}): {hint}")
        for item in items:
            if item.nodeid in listed or item.nodeid.split("::")[0] in listed:
                item.add_marker(why)
