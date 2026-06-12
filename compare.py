"""自社セット品の価格競争力チェック。

各マーケットプレイスで、自社セット品の価格が
  (1) 定番商品のバラ売り合計(上巻+下巻)より安いか
  (2) ライバルのセット品より安いか
を判定する。両方を満たせば「最安」。

CLI:
    ./.venv/bin/python compare.py
Web からは compute_comparison() を呼んで利用する。
"""

from __future__ import annotations

import sys
from dataclasses import dataclass

from main import fetch_marketplace_prices, load_creds, load_marketplaces, print_table
from spapi_client import SpApiClient

# 定番商品(バラ売り)。表示名はラベル用。
COMPONENTS: list[tuple[str, str]] = [
    ("4861522471", "上巻"),
    ("4861527724", "下巻"),
]
# 自社セット品
SET_ASIN = "B0G38TGGNJ"
# ライバルのセット品
RIVAL_ASIN = "B094NTK2RB"


@dataclass
class CompareRow:
    name: str
    currency: str
    components: list[str]  # バラ売り各価格(表示用)
    total: str  # バラ売り合計
    set_price: str  # 自社セット
    rival_price: str  # ライバルセット
    diff_total: str  # 合計 − 自社セット(正=自社が安い)
    diff_rival: str  # ライバル − 自社セット(正=自社が安い)
    judge: str
    status: str  # "best" / "partial" / "expensive" / "na"


def to_float(s: str | None) -> float | None:
    if s is None:
        return None
    try:
        return float(s)
    except ValueError:
        return None


def fmt(v: float | None) -> str:
    if v is None:
        return "-"
    return str(int(v)) if v == int(v) else f"{v:.2f}"


def _signed(v: float | None) -> str:
    if v is None:
        return "-"
    return f"+{fmt(v)}" if v > 0 else fmt(v)


def compute_comparison() -> tuple[list[str], list[CompareRow]]:
    """各マーケットプレイスの比較結果を返す。"""
    client = SpApiClient(load_creds())
    marketplaces = load_marketplaces()
    all_asins = [a for a, _ in COMPONENTS] + [SET_ASIN, RIVAL_ASIN]

    rows: list[CompareRow] = []
    for mp in marketplaces:
        print(f"取得中: {mp.name} ({mp.region}) ...", file=sys.stderr)
        prices = fetch_marketplace_prices(client, mp, all_asins)

        comp_vals = [to_float(prices.get(a)) for a, _ in COMPONENTS]
        set_val = to_float(prices.get(SET_ASIN))
        rival_val = to_float(prices.get(RIVAL_ASIN))
        total = (
            sum(v for v in comp_vals if v is not None)
            if all(v is not None for v in comp_vals)
            else None
        )

        # 2条件を評価(比較相手が無ければ None=判定不能)
        pass_total = (set_val < total) if (set_val is not None and total is not None) else None
        pass_rival = (set_val < rival_val) if (set_val is not None and rival_val is not None) else None

        diff_total = (total - set_val) if (total is not None and set_val is not None) else None
        diff_rival = (rival_val - set_val) if (rival_val is not None and set_val is not None) else None

        results = [p for p in (pass_total, pass_rival) if p is not None]
        if set_val is None or not results:
            status, judge = "na", "比較不可"
        elif all(results):
            status, judge = "best", "✓ 最安(両条件クリア)"
        elif not any(results):
            status, judge = "expensive", "✗ どちらより高い"
        else:
            status = "partial"
            if pass_total and not pass_rival:
                judge = "△ 合計より安いがライバルより高い"
            elif pass_rival and not pass_total:
                judge = "△ ライバルより安いが合計より高い"
            else:  # 片方が判定不能
                judge = "△ 一部のみクリア"

        rows.append(
            CompareRow(
                name=mp.name,
                currency=mp.currency,
                components=[fmt(v) for v in comp_vals],
                total=fmt(total),
                set_price=fmt(set_val),
                rival_price=fmt(rival_val),
                diff_total=_signed(diff_total),
                diff_rival=_signed(diff_rival),
                judge=judge,
                status=status,
            )
        )

    comp_labels = [label for _, label in COMPONENTS]
    return comp_labels, rows


def main() -> None:
    comp_labels, rows = compute_comparison()
    header = (
        ["マーケット", "通貨"]
        + comp_labels
        + ["合計", "自社セット", "ライバル", "対合計差", "対ライバル差", "判定"]
    )
    table_rows = [
        [
            r.name, r.currency, *r.components, r.total, r.set_price,
            r.rival_price, r.diff_total, r.diff_rival, r.judge,
        ]
        for r in rows
    ]
    print_table(header, table_rows)


if __name__ == "__main__":
    main()
