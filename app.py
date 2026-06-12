"""ブラウザでセット品の価格競争力を見る Web アプリ。

起動:
    ./.venv/bin/python app.py
    -> http://127.0.0.1:5000 をブラウザで開く

トップページで、各マーケットプレイスごとの「セット品 vs バラ売り合計 /
ライバルセット」の比較表(色付き)が表示される。
"""

from __future__ import annotations

import hmac
import os
import time
from datetime import datetime

from flask import Flask, Response, render_template, request

from compare import (
    COMPONENTS,
    RIVAL_ASIN,
    SET_ASIN,
    CompareRow,
    compute_comparison,
)

app = Flask(__name__)

# --- 比較結果のキャッシュ ------------------------------------------------------
# 毎回9マーケットプレイスのAPIを叩くと数十秒かかるため、一定時間キャッシュする。
# (gunicorn は --workers 1 想定。プロセス内メモリに保持)
CACHE_TTL = 300  # 秒(5分)
_cache_data: tuple[list[str], list[CompareRow]] | None = None
_cache_ts: float = 0.0


def get_comparison(
    force: bool,
) -> tuple[tuple[list[str], list[CompareRow]], float, bool]:
    """比較結果を返す。(result, 取得時刻, キャッシュ由来か)。"""
    global _cache_data, _cache_ts
    now = time.time()
    if not force and _cache_data is not None and now - _cache_ts < CACHE_TTL:
        return _cache_data, _cache_ts, True
    result = compute_comparison()  # 失敗時は例外(キャッシュは更新しない)
    _cache_data = result
    _cache_ts = now
    return result, now, False


# --- Basic 認証 ---------------------------------------------------------------
# APP_USERNAME / APP_PASSWORD が設定されている時だけ認証を要求する。
# (未設定のローカル開発では素通し。デプロイ先では必ず両方を環境変数に設定すること)
def _auth_ok(username: str | None, password: str | None) -> bool:
    user = os.environ.get("APP_USERNAME")
    pw = os.environ.get("APP_PASSWORD")
    if not user or not pw:
        return True
    return hmac.compare_digest(username or "", user) and hmac.compare_digest(
        password or "", pw
    )


@app.before_request
def require_basic_auth():
    auth = request.authorization
    if not _auth_ok(
        auth.username if auth else None, auth.password if auth else None
    ):
        return Response(
            "認証が必要です。",
            401,
            {"WWW-Authenticate": 'Basic realm="pricing-tool"'},
        )


def _fmt_ts(ts: float) -> str:
    return datetime.fromtimestamp(ts).strftime("%Y-%m-%d %H:%M:%S")


@app.route("/")
def index():
    """セット品 価格競争力チェック(トップページ)。"""
    force = request.args.get("refresh") == "1"
    comp_labels: list[str] = []
    rows = []
    error: str | None = None
    updated: str | None = None
    from_cache = False

    try:
        (comp_labels, rows), ts, from_cache = get_comparison(force)
        updated = _fmt_ts(ts)
    except SystemExit as e:  # 認証情報の設定不足など
        error = str(e)
    except Exception as e:  # noqa: BLE001  API エラー等
        error = f"取得に失敗しました: {e}"
        # 取得失敗でも、古いキャッシュがあれば表示する
        if _cache_data is not None:
            comp_labels, rows = _cache_data
            updated = _fmt_ts(_cache_ts)
            from_cache = True

    return render_template(
        "compare.html",
        comp_labels=comp_labels,
        rows=rows,
        components=COMPONENTS,
        set_asin=SET_ASIN,
        rival_asin=RIVAL_ASIN,
        error=error,
        updated=updated,
        from_cache=from_cache,
        cache_minutes=CACHE_TTL // 60,
    )


if __name__ == "__main__":
    # たたき台なので開発サーバで起動。本番は gunicorn 等に置き換える。
    app.run(host="127.0.0.1", port=5000, debug=True)
