"""Download full NAV history per scheme from mfapi.in (mirrors AMFI data) into data/raw/<code>.json."""
from __future__ import annotations

import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path

import pandas as pd
import requests

URL = "https://api.mfapi.in/mf/{code}"
TIMEOUT = (10, 30)  # connect, read
RETRIES = 4


def fetch_one(code: int, out_dir: Path) -> tuple[int, str]:
    path = out_dir / f"{code}.json"
    if path.exists() and path.stat().st_size > 100:
        return code, "cached"
    last = ""
    for attempt in range(RETRIES):
        try:
            r = requests.get(URL.format(code=code), timeout=TIMEOUT)
            if r.status_code == 200:
                payload = r.json()
                if payload.get("data"):
                    path.write_text(json.dumps(payload))
                    return code, "ok"
                return code, "empty"
            last = f"http {r.status_code}"
        except (requests.RequestException, ValueError) as e:
            last = type(e).__name__
        time.sleep(min(2 ** attempt, 8) + 0.1 * attempt)  # backoff
    return code, f"failed: {last}"


def main(universe: str, out: str, workers: int = 6) -> None:
    out_dir = Path(out)
    out_dir.mkdir(parents=True, exist_ok=True)
    codes = pd.read_csv(universe).scheme_code.tolist()
    stats: dict[str, int] = {}
    failed: list[int] = []
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for fut in as_completed(ex.submit(fetch_one, c, out_dir) for c in codes):
            code, status = fut.result()
            key = status.split(":")[0]
            stats[key] = stats.get(key, 0) + 1
            if key == "failed":
                failed.append(code)
    print(stats)
    if failed:
        print("failed codes:", failed)
        sys.exit(1)


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
