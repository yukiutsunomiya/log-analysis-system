# ログ分析システム

## 概要

Djangoを使用して開発したログ分析システムです。

ログファイルをアップロードし、ログレベルやカテゴリーによる分類、検索、集計、グラフ表示などを行うことができます。

Dockerを利用して開発環境を構築しています。

## 主な機能

### ログ管理
- ログファイルのアップロード
- 重複ファイルのアップロード防止（SHA-256による判定）
- ログ一覧・詳細表示
- ログの編集・削除
- アップロード履歴の確認

### ログ分析
- ログレベルの分類（INFO / WARNING / ERROR）
- ログカテゴリーの自動分類
  - データベース
  - 認証
  - ネットワーク
  - ファイル
  - その他
- ログ検索・絞り込み
- 日時・ログレベル・カテゴリーによる集計
- グラフによる可視化
- ERRORログの分析

### データ出力
- CSV形式でのログエクスポート

### その他
- ページネーション
- ファイル形式・サイズ・文字コードのチェック
- 自動テストによる動作確認

## 使用技術

| 分類 | 技術 |
|---|---|
| 言語 | Python 3.12 |
| フレームワーク | Django 5.2 |
| データベース | MySQL 8.4 |
| コンテナ | Docker / Docker Compose |
| フロントエンド | HTML / CSS / JavaScript |
| CSSフレームワーク | Bootstrap |
| グラフ表示 | Chart.js |

## 起動方法

### 1. リポジトリのクローン

```bash
git clone https://github.com/yukiutsunomiya/log-analysis-system.git
cd log-analysis-system
```

### 2. Dockerコンテナの起動

```bash
docker compose up -d --build
```

### 3. マイグレーション

```bash
docker compose exec web python manage.py migrate
```

### 4. ブラウザでアクセス

```text
http://localhost:8000/
```

※ 実際のURLやポート番号はdocker-compose.ymlの設定に合わせてください。

## テスト実行方法

```bash
docker compose exec web python manage.py test logs
```

## 開発環境

- OS：WSL2 / Linux
- コンテナ環境：Docker
- バージョン管理：Git / GitHub