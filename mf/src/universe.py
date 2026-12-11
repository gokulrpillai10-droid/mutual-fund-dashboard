"""Parse AMFI NAVAll.txt into a scheme master (code, name, house, category, plan, option)."""
from __future__ import annotations

import re
import sys
from pathlib import Path

import pandas as pd

CAT_RE = re.compile(r"^(Open Ended|Close Ended|Interval Fund)\s*Schemes?\s*\((.+)\)\s*$")

# Category label in AMFI file -> short label used in the dashboard
KEEP = {
    "Equity Scheme - Large Cap Fund": "Large Cap",
    "Equity Scheme - Mid Cap Fund": "Mid Cap",
    "Equity Scheme - Small Cap Fund": "Small Cap",
    "Equity Scheme - Flexi Cap Fund": "Flexi Cap",
    "Equity Scheme - ELSS": "ELSS",
    "Other Scheme - Index Funds": "Index Fund",
    "Hybrid Scheme - Aggressive Hybrid Fund": "Aggressive Hybrid",
    "Debt Scheme - Corporate Bond Fund": "Corporate Bond",
}


def parse(path: Path) -> pd.DataFrame:
    rows: list[dict] = []
    category: str | None = None
    house: str | None = None
    for raw in path.read_text(encoding="utf-8", errors="replace").splitlines():
        line = raw.strip()
        if not line:
            continue
        m = CAT_RE.match(line)
        if m:
            category, house = m.group(2).strip(), None
            continue
        if ";" not in line:
            house = line  # fund house header
            continue
        parts = line.split(";")
        if parts[0] == "Scheme Code" or len(parts) < 8:
            continue
        code, _, _, name, plan, option, nav, date = parts[:8]
        rows.append(
            dict(scheme_code=int(code), scheme_name=name, fund_house=house,
                 amfi_category=category, plan=plan, option=option,
                 latest_nav=pd.to_numeric(nav, errors="coerce"), latest_date=date)
        )
    return pd.DataFrame(rows)


GROUP_KEY = ["fund_house", "amfi_category", "scheme_name"]


def dedupe_growth(df: pd.DataFrame) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Keep one code per GROUP_KEY: highest latest_nav, ties lowest scheme_code, NaN NAV never wins.

    Returns (kept, dropped); `dropped` has a `kept_code` column naming the surviving code.
    """
    ranked = df.sort_values(["latest_nav", "scheme_code"], ascending=[False, True], na_position="last")
    kept = ranked.drop_duplicates(GROUP_KEY, keep="first")
    winners = kept[GROUP_KEY + ["scheme_code"]].rename(columns={"scheme_code": "kept_code"})
    dropped = df.loc[~df.scheme_code.isin(kept.scheme_code)].merge(winners, on=GROUP_KEY, how="left")
    return df.loc[df.scheme_code.isin(kept.scheme_code)], dropped


def _select(df: pd.DataFrame) -> pd.DataFrame:
    """Restrict parsed NAVAll rows to the dashboard universe and add the short `category` label.

    AMFI labels some IDCW plans "Growth" (e.g. Kotak Aggressive Hybrid 119767, Sundaram Small Cap
    119588), so the same fund would be listed under two codes. Growth NAV accumulates payouts, so
    within a GROUP_KEY group only the row with the highest latest_nav is kept (see `dedupe_growth`).
    """
    df = df[df.amfi_category.isin(KEEP)]
    df = df[df.plan.str.contains("Direct", case=False) & df.option.str.contains("Growth", case=False)]
    df = df[~df.scheme_name.str.contains("IDCW|Dividend", case=False)]
    # Index funds: 270+ schemes across many indices. Keep plain NIFTY 50 trackers only,
    # so the category works as a clean passive benchmark.
    is_idx = df.amfi_category.eq("Other Scheme - Index Funds")
    nifty50 = df.scheme_name.str.contains(r"Nifty\s*50\b", case=False, regex=True) & ~df.scheme_name.str.contains(
        r"Next|Equal|Value|Quality|Momentum|Alpha|Low Vol|Arbitrage|Midcap|Smallcap", case=False, regex=True)
    df = df[~is_idx | nifty50]
    df["category"] = df.amfi_category.map(KEEP)
    df = df.drop_duplicates("scheme_code")
    return df.drop_duplicates("scheme_code")


def filter_universe(df: pd.DataFrame) -> pd.DataFrame:
    """Dashboard universe: `_select` filters, then `dedupe_growth` (mislabelled IDCW plans), sorted."""
    return dedupe_growth(_select(df))[0].sort_values(["category", "scheme_name"])


def main(src: str, dst: str) -> None:
    kept, dropped = dedupe_growth(_select(parse(Path(src))))
    df = kept.sort_values(["category", "scheme_name"])
    df.to_csv(dst, index=False)
    for r in dropped.itertuples():
        print(f"dropped duplicate {r.scheme_code} {r.scheme_name} NAV {r.latest_nav} (kept {r.kept_code})")
    print(df.groupby("category").size().to_string())
    print("total", len(df))


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
