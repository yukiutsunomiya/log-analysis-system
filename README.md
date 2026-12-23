# ログ分析システム

## 概要
Djangoで開発したログ分析システムです。
ログファイルをアップロードし、ログの検索・分類・集計・分析を行えます。

## 主な機能
- ログファイルのアップロード
- 重複ファイルのアップロード防止
- ログレベル（INFO / WARNING / ERROR）の分類
- ログカテゴリー（データベース / 認証 / ネットワーク / ファイル / その他）の分類
- ログ検索・絞り込み
- ページネーション
- ログの集計・グラフ表示
- CSVエクスポート
- アップロード履歴の確認
- ログ詳細の確認・編集・削除

## 使用技術
- Python
- Django
- MySQL
- Docker
- Docker Compose
- HTML
- CSS
- Bootstrap
- JavaScript
- Chart.js

## 起動方法

```bash
docker compose up -d --build
