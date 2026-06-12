"""Amazon SP-API の最小クライアント(たたき台).

2023年以降 SP-API は AWS SigV4 署名が不要になり、LWA アクセストークンを
ヘッダ `x-amz-access-token` に載せるだけで呼べる。本モジュールはその前提。

refresh token は自己認可した単位(リージョン or マーケットプレイス)で発行される。
EU認可のトークンで NA は叩けず、同じFEでも別アカウントなら AU と SG でトークンが
異なる。そのため呼び出し側が使う refresh token を渡し、本クラスはそれを使って
アクセストークンを発行・キャッシュする。
"""

from __future__ import annotations

import time
from dataclasses import dataclass

import requests

LWA_TOKEN_URL = "https://api.amazon.com/auth/o2/token"


@dataclass
class LwaCredentials:
    client_id: str
    client_secret: str
    # キー(国コード "AU"/"SG" やリージョン "NA"/"EU"/"FE")-> refresh token
    refresh_tokens: dict[str, str]


class SpApiClient:
    def __init__(self, creds: LwaCredentials):
        self.creds = creds
        self._session = requests.Session()
        # refresh token -> (access_token, 失効時刻)
        self._tokens: dict[str, tuple[str, float]] = {}

    # --- 認証 ---------------------------------------------------------------
    def _get_access_token(self, refresh_token: str) -> str:
        """refresh token から access token を取得(期限内はキャッシュ)。"""
        cached = self._tokens.get(refresh_token)
        if cached and time.time() < cached[1] - 60:
            return cached[0]

        resp = self._session.post(
            LWA_TOKEN_URL,
            data={
                "grant_type": "refresh_token",
                "refresh_token": refresh_token,
                "client_id": self.creds.client_id,
                "client_secret": self.creds.client_secret,
            },
            timeout=30,
        )
        resp.raise_for_status()
        payload = resp.json()
        token: str = payload["access_token"]
        self._tokens[refresh_token] = (
            token,
            time.time() + payload.get("expires_in", 3600),
        )
        return token

    # --- 低レベル呼び出し ----------------------------------------------------
    def _request(
        self,
        method: str,
        refresh_token: str,
        endpoint: str,
        path: str,
        params: dict | None = None,
    ) -> dict:
        url = f"{endpoint}{path}"
        headers = {
            "x-amz-access-token": self._get_access_token(refresh_token),
            "accept": "application/json",
        }
        resp = self._session.request(
            method, url, headers=headers, params=params, timeout=30
        )
        # レート制限(429)時は Retry-After を尊重して一度だけ待って再試行
        if resp.status_code == 429:
            wait = float(resp.headers.get("Retry-After", "2"))
            time.sleep(wait)
            resp = self._session.request(
                method, url, headers=headers, params=params, timeout=30
            )
        resp.raise_for_status()
        return resp.json()

    # --- Product Pricing API ------------------------------------------------
    def get_competitive_pricing(
        self, asins: list[str], marketplace_id: str, endpoint: str, refresh_token: str
    ) -> dict:
        """getCompetitivePricing: ASIN ごとの相場/競合価格を取得。

        1リクエストにつき最大20 ASIN。レート上限は 0.5 req/sec。
        参考: https://developer-docs.amazon.com/sp-api/docs/product-pricing-api-v0-reference
        """
        if not 1 <= len(asins) <= 20:
            raise ValueError("asins は1〜20件で指定してください")

        return self._request(
            "GET",
            refresh_token,
            endpoint,
            "/products/pricing/v0/competitivePrice",
            params={
                "MarketplaceId": marketplace_id,
                "Asins": ",".join(asins),
                "ItemType": "Asin",
            },
        )

    # --- Catalog Items API --------------------------------------------------
    def get_catalog_item(
        self, asin: str, marketplace_id: str, endpoint: str, refresh_token: str
    ) -> dict:
        """getCatalogItem: ASIN の商品情報(商品名など)を取得。

        参考: https://developer-docs.amazon.com/sp-api/docs/catalog-items-api-v2022-04-01-reference
        """
        return self._request(
            "GET",
            refresh_token,
            endpoint,
            f"/catalog/2022-04-01/items/{asin}",
            params={
                "marketplaceIds": marketplace_id,
                "includedData": "summaries",
            },
        )
