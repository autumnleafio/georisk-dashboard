# GeoRisk Dashboard

ローカルで Docker Compose で起動する手順です。

## 前提

- Docker Desktop が起動していること

## 起動

```bash
docker compose up -d --build
```

## 動作確認

- Frontend: http://localhost:3000
- API health: http://localhost:8000/health

```bash
curl -sS http://localhost:8000/health
```

## ログ確認

```bash
docker compose logs --tail=200 api
docker compose logs --tail=200 frontend
```

## 停止

```bash
docker compose down
```

## セキュリティレビュー運用

本リポジトリでは、以下の方針で運用する。

1. 自動（必須）: GitHub Actions の `Semgrep` / `Trivy` / 既存 CI を通す
2. 手動（任意）: Codex に PR 差分のセキュリティレビューを依頼する

### 手動 Codex レビュー手順

1. PR を作成し、CI が通るまで修正する
2. Codex に以下テンプレートでレビュー依頼する
3. 指摘を反映し、再度 CI を通す
4. 指摘が `High`/`Critical` で残っていないことを確認してマージする

依頼テンプレート:

```text
このPRをセキュリティ観点でレビューしてください。
対象: 認証/認可、入力検証、XSS、SQLi、SSRF、シークレット漏えい、依存関係変更。
出力形式: 重大度順に、ファイル/行番号、根拠、修正案、必要テストを簡潔に。
差分のみを優先して確認してください。
PR: <PR URL>
```

### 運用ルール

1. Codex レビューは「手動」で実施する（API キー連携の自動実行は行わない）
2. CI の必須チェックは既存どおり `Semgrep` / `Trivy` / 各言語の lint/test/build
3. リスクが高い変更（認証、外部公開 API、依存更新）では Codex レビューを必ず実施する
