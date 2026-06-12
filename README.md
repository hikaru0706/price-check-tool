# pricing-tool

Amazon SP-API(getCompetitivePricing)で、**各マーケットプレイスごとの ASIN 価格**を
一覧表として取得するたたき台。コンソール表示と CSV 出力に対応。

## 出力イメージ
```
ASIN   | JP(JPY) | US(USD) | DE(EUR)
-------+---------+---------+--------
B07AAA | 2980    | 19.99   | 21.50
B08BBB | -       | 24.50   | -
```
（`-` はそのマーケットプレイスに出品/価格情報なし）

## 構成
- `spapi_client.py` … LWA 認証 + SP-API 呼び出し(リージョン横断対応)
- `marketplaces.py` … マーケットプレイスID → リージョン/通貨/エンドポイントの対応表
- `main.py` … CLI。ASIN を渡すと全マーケットプレイス分を表にする
- `.env.example` … 認証情報・対象マーケットプレイスのテンプレ

## 事前準備(Amazon 側)
1. Seller Central でアプリを登録し、**Product Pricing** ロールを付与
2. LWA の `client_id` / `client_secret` を取得
3. セラーアカウントでアプリを認可し `refresh_token` を取得

> 2023年以降、SP-API は AWS IAM / SigV4 署名が不要になり、LWA アクセストークンだけで呼べる。
> LWA トークンはリージョン非依存なので、1つの認証情報で NA/EU/FE を横断できる
> （ただしセラーが各リージョンのマーケットプレイスを認可済みであること）。

## セットアップ
```bash
python3 -m venv .venv
./.venv/bin/pip install -r requirements.txt
cp .env.example .env   # 値を埋める(対象マーケットプレイスもここで指定)
```

## 実行
```bash
# .env の SP_API_MARKETPLACE_IDS で対象マーケットプレイスを指定
./.venv/bin/python main.py B07XXXXX B08YYYYY

# CSV 出力
./.venv/bin/python main.py --csv prices.csv B07XXXXX B08YYYYY
```

## ブラウザで見る(Web 画面)
```bash
./.venv/bin/python app.py
# -> http://127.0.0.1:5000 をブラウザで開く
```
ASIN を入力欄に貼り付けて「価格を取得」を押すと、マーケットプレイス別の表が表示される。
（`app.py` は開発サーバ。社内公開や本番は gunicorn 等に置き換える）

## デプロイ(Render / Railway)
本番は gunicorn で起動する(`Procfile` / `render.yaml` 同梱)。

### 手順(Render の例)
1. このディレクトリを **GitHub リポジトリ**に push(`.env` は `.gitignore` 済みなので上がらない)
2. Render で **New → Blueprint** を選び、リポジトリを指定(`render.yaml` を自動読込)
3. ダッシュボードの **Environment** で環境変数を設定(ローカル `.env` の中身 + Basic認証):
   - `APP_USERNAME` / `APP_PASSWORD`(Web画面のBasic認証)
   - `LWA_CLIENT_ID` / `LWA_CLIENT_SECRET`
   - `LWA_REFRESH_TOKEN_NA` / `_EU` / `_JP` / `_AU` / `_SG`
   - `SP_API_MARKETPLACE_IDS`
4. デプロイ完了後、発行URLにアクセス → Basic認証のID/PWを入力

> Railway も同様。Procfile を自動認識するので、環境変数を設定すればそのまま動く。

### 注意
- **秘密情報はリポジトリに置かない**。必ずダッシュボードの環境変数で設定する。
- `/compare` は多数のAPI呼び出しで数十秒かかる。gunicorn の `--timeout 180` 済みだが、
  将来は価格をキャッシュして高速化するとよい。
- 無料プランはアイドルでスリープする。初回アクセスは起動待ちが発生する。

## 制約・次の一手
- `getCompetitivePricing` は **1リクエスト最大20 ASIN**、レート上限 **0.5 req/sec**
  （マーケットプレイスごとに20件ずつバッチ + 2秒スリープ済み）
- 表のセルは **New(CompetitivePriceId="1")の LandedPrice**。中古や他の条件も
  欲しい場合は `extract_new_price` を拡張
- 為替換算して比較したい場合は通貨レートを掛ける処理を追加
- BuyBox 価格/最安出品者一覧は `getItemOffers` を追加で実装
