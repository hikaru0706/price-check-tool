"""各マーケットプレイスごとに ASIN 価格を取得し、一覧表にする。

使い方:
    pip install -r requirements.txt
    cp .env.example .env   # 値を埋める

    # 対象マーケットプレイスは .env の SP_API_MARKETPLACE_IDS で指定
    python main.py B07XXXXX B08YYYYY
    python main.py --csv out.csv B07XXXXX B08YYYYY
"""

from __future__ import annotations

import argparse
import csv
import os
import sys
import time

from dotenv import load_dotenv

from marketplaces import Marketplace, resolve
from spapi_client import LwaCredentials, SpApiClient

BATCH_SIZE = 20  # getCompetitivePricing の1リクエスト上限
RATE_LIMIT_SLEEP = 2.0  # 0.5 req/sec を守るための待機


def load_creds() -> LwaCredentials:
    load_dotenv()
    try:
        client_id = os.environ["LWA_CLIENT_ID"]
        client_secret = os.environ["LWA_CLIENT_SECRET"]
    except KeyError as e:
        sys.exit(f"環境変数 {e} が未設定です。.env を確認してください。")

    # LWA_REFRESH_TOKEN_<KEY> を全部収集。KEY はリージョン(NA/EU/FE)でも
    # 国コード(AU/SG など)でもよい。国コード指定がリージョンより優先される。
    prefix = "LWA_REFRESH_TOKEN_"
    refresh_tokens = {
        k[len(prefix):].upper(): v
        for k, v in os.environ.items()
        if k.startswith(prefix) and v
    }
    if not refresh_tokens:
        sys.exit(
            "refresh token が未設定です。LWA_REFRESH_TOKEN_NA / _EU / _FE / _AU など"
            "を .env に設定してください。"
        )
    return LwaCredentials(
        client_id=client_id,
        client_secret=client_secret,
        refresh_tokens=refresh_tokens,
    )


def resolve_token(creds: LwaCredentials, mp: Marketplace) -> str | None:
    """マーケットプレイス向けの refresh token を解決(国コード優先、無ければリージョン)。"""
    return creds.refresh_tokens.get(mp.name) or creds.refresh_tokens.get(mp.region)


def load_marketplaces() -> list[Marketplace]:
    raw = os.environ.get("SP_API_MARKETPLACE_IDS", "")
    ids = [x.strip() for x in raw.split(",") if x.strip()]
    if not ids:
        sys.exit("SP_API_MARKETPLACE_IDS が未設定です。.env を確認してください。")
    return [resolve(i) for i in ids]


def chunked(items: list[str], size: int):
    for i in range(0, len(items), size):
        yield items[i : i + size]


def extract_new_price(item: dict) -> str | None:
    """1 ASIN 分のレスポンスから New の LandedPrice を取り出す。

    CompetitivePriceId="1" が New(参考価格)。無ければ先頭を使う。
    """
    prices = (
        item.get("Product", {})
        .get("CompetitivePricing", {})
        .get("CompetitivePrices", [])
    )
    if not prices:
        return None
    chosen = next(
        (p for p in prices if p.get("CompetitivePriceId") == "1"), prices[0]
    )
    amount = chosen.get("Price", {}).get("LandedPrice", {}).get("Amount")
    return str(amount) if amount is not None else None


def fetch_marketplace_prices(
    client: SpApiClient, mp: Marketplace, asins: list[str]
) -> dict[str, str | None]:
    """1マーケットプレイス分の {ASIN: 価格文字列} を返す。"""
    result: dict[str, str | None] = {a: None for a in asins}
    # このマーケットプレイス向けの refresh token が無ければスキップ
    refresh_token = resolve_token(client.creds, mp)
    if not refresh_token:
        print(
            f"  [スキップ] {mp.name}: refresh token 未設定"
            f"(LWA_REFRESH_TOKEN_{mp.name} または _{mp.region})",
            file=sys.stderr,
        )
        return result
    for batch in chunked(asins, BATCH_SIZE):
        try:
            resp = client.get_competitive_pricing(
                batch, mp.id, mp.endpoint, refresh_token
            )
        except Exception as e:  # 1マーケットプレイスの失敗で全体を止めない
            print(f"  [警告] {mp.name} の取得に失敗: {e}", file=sys.stderr)
            continue
        for item in resp.get("payload", []):
            asin = item.get("ASIN")
            if item.get("status") == "Success":
                result[asin] = extract_new_price(item)
        time.sleep(RATE_LIMIT_SLEEP)
    return result


def extract_title(resp: dict) -> str | None:
    """getCatalogItem のレスポンスから商品名を取り出す。"""
    summaries = resp.get("summaries", [])
    if summaries:
        return summaries[0].get("itemName")
    return None


def fetch_titles(
    client: SpApiClient, marketplaces: list[Marketplace], asins: list[str]
) -> dict[str, str | None]:
    """ASIN ごとの商品名を取得。JP 優先で、取れたマーケットプレイスを採用。"""
    ordered = sorted(marketplaces, key=lambda m: 0 if m.name == "JP" else 1)
    titles: dict[str, str | None] = {a: None for a in asins}
    for asin in asins:
        for mp in ordered:
            token = resolve_token(client.creds, mp)
            if not token:
                continue
            try:
                resp = client.get_catalog_item(asin, mp.id, mp.endpoint, token)
            except Exception:  # noqa: BLE001  権限不足/未取扱いは次へ
                continue
            time.sleep(0.5)  # Catalog Items のレート上限に配慮
            name = extract_title(resp)
            if name:
                titles[asin] = name
                break
    return titles


def build_table(
    asins: list[str],
    marketplaces: list[Marketplace],
    data: dict[str, dict],
    titles: dict[str, str | None] | None = None,
) -> tuple[list[str], list[list[str]]]:
    """ヘッダ行とデータ行を組み立てる。価格セルは「価格 通貨」。"""
    titles = titles or {}
    header = ["ASIN", "商品名"] + [f"{mp.name}({mp.currency})" for mp in marketplaces]
    rows = []
    for asin in asins:
        row = [asin, titles.get(asin) or "-"]
        for mp in marketplaces:
            price = data[mp.id].get(asin)
            row.append(price if price is not None else "-")
        rows.append(row)
    return header, rows


def print_table(header: list[str], rows: list[list[str]]) -> None:
    widths = [
        max(len(header[i]), *(len(r[i]) for r in rows)) if rows else len(header[i])
        for i in range(len(header))
    ]
    line = " | ".join(h.ljust(widths[i]) for i, h in enumerate(header))
    print(line)
    print("-+-".join("-" * w for w in widths))
    for r in rows:
        print(" | ".join(c.ljust(widths[i]) for i, c in enumerate(r)))


def write_csv(path: str, header: list[str], rows: list[list[str]]) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as f:
        writer = csv.writer(f)
        writer.writerow(header)
        writer.writerows(rows)
    print(f"\nCSV を書き出しました: {path}")


def main() -> None:
    parser = argparse.ArgumentParser(description="マーケットプレイス別 ASIN 価格一覧")
    parser.add_argument("asins", nargs="+", help="取得する ASIN(複数可)")
    parser.add_argument("--csv", metavar="PATH", help="CSV 出力先パス")
    args = parser.parse_args()

    client = SpApiClient(load_creds())
    marketplaces = load_marketplaces()

    data: dict[str, dict] = {}
    for mp in marketplaces:
        print(f"取得中: {mp.name} ({mp.region}) ...", file=sys.stderr)
        data[mp.id] = fetch_marketplace_prices(client, mp, args.asins)

    print("商品名を取得中 ...", file=sys.stderr)
    titles = fetch_titles(client, marketplaces, args.asins)

    header, rows = build_table(args.asins, marketplaces, data, titles)
    print_table(header, rows)
    if args.csv:
        write_csv(args.csv, header, rows)


if __name__ == "__main__":
    main()
