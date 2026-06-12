"""マーケットプレイスID → リージョン/通貨 の対応表.

マーケットプレイスごとに所属リージョンが異なり、リージョンで SP-API の
エンドポイントが変わる。価格取得時はこの表からエンドポイントを引く。
参考: https://developer-docs.amazon.com/sp-api/docs/marketplace-ids
"""

from __future__ import annotations

from dataclasses import dataclass

REGION_ENDPOINTS = {
    "NA": "https://sellingpartnerapi-na.amazon.com",
    "EU": "https://sellingpartnerapi-eu.amazon.com",
    "FE": "https://sellingpartnerapi-fe.amazon.com",
}


@dataclass(frozen=True)
class Marketplace:
    id: str
    name: str
    region: str
    currency: str

    @property
    def endpoint(self) -> str:
        return REGION_ENDPOINTS[self.region]


# よく使うものを抜粋。必要に応じて追記する。
MARKETPLACES: dict[str, Marketplace] = {
    m.id: m
    for m in [
        # 極東
        Marketplace("A1VC38T7YXB528", "JP", "FE", "JPY"),
        Marketplace("A39IBJ37TRP1C6", "AU", "FE", "AUD"),
        Marketplace("A19VAU5U5O7RUS", "SG", "FE", "SGD"),
        # 北米
        Marketplace("ATVPDKIKX0DER", "US", "NA", "USD"),
        Marketplace("A2EUQ1WTGCTBG2", "CA", "NA", "CAD"),
        Marketplace("A1AM78C64UM0Y8", "MX", "NA", "MXN"),
        # 欧州
        Marketplace("A1F83G8C2ARO7P", "UK", "EU", "GBP"),
        Marketplace("A1PA6795UKMFR9", "DE", "EU", "EUR"),
        Marketplace("A13V1IB3VIYZZH", "FR", "EU", "EUR"),
        Marketplace("APJ6JRA9NG5V4", "IT", "EU", "EUR"),
        Marketplace("A1RKKUPIHCS9HS", "ES", "EU", "EUR"),
    ]
}


def resolve(marketplace_id: str) -> Marketplace:
    try:
        return MARKETPLACES[marketplace_id]
    except KeyError:
        raise ValueError(
            f"未知のマーケットプレイスID: {marketplace_id}. "
            f"marketplaces.py の MARKETPLACES に追記してください。"
        )
