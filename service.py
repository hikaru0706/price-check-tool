"""CLI / Web 共通の価格取得サービス層.

main.py の取得処理をまとめ、ASIN リストを渡すと
「マーケットプレイス一覧」と「ASIN×マーケットプレイスの価格データ」を返す。
"""

from __future__ import annotations

from main import (
    build_table,
    fetch_marketplace_prices,
    fetch_titles,
    load_creds,
    load_marketplaces,
)
from spapi_client import SpApiClient


def price_table(
    asins: list[str],
) -> tuple[list[str], list[list[str]]]:
    """表示用のヘッダ行とデータ行を返す(商品名・全マーケットプレイス価格)。"""
    client = SpApiClient(load_creds())
    marketplaces = load_marketplaces()
    data: dict[str, dict[str, str | None]] = {}
    for mp in marketplaces:
        data[mp.id] = fetch_marketplace_prices(client, mp, asins)
    titles = fetch_titles(client, marketplaces, asins)
    return build_table(asins, marketplaces, data, titles)
