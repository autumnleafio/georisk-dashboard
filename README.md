# GeoRisk Dashboard

## Oracle Cloud無料枠 + HCP Terraform デプロイ

このリポジトリには、Oracle Cloud Infrastructure (OCI) Always Free に
1台のVMを作成し、事前ビルド済みイメージをpullしてDocker Compose起動するTerraform構成を追加しています。

- Terraformコード: `infra/terraform`
- 本番Compose: `docker-compose.oci.yml`

### 1. 事前準備

- HCP Terraform Organization と Workspace を作成
- OCI API Key を作成（`tenancy_ocid`, `user_ocid`, `fingerprint`, `private_key`）
- デプロイ先 `compartment_ocid` を確認
- OCIへSSHするための公開鍵を用意
- API/Frontend のコンテナイメージをレジストリ（例: GHCR）へpushしておく

### 2. HCP Terraform Workspace設定

1. `infra/terraform/providers.tf` の `organization` を自分のHCP Organization名に変更
2. HCP Terraform Workspace（例: `georisk-dashboard-oci-free`）をVCS連携またはCLI連携で作成
3. Workspace Variables に以下を登録

Terraform Variables:

- `tenancy_ocid`
- `user_ocid`
- `fingerprint`
- `private_key` (Sensitive)
- `region`
- `compartment_ocid`
- `ssh_public_key`
- `api_image`
- `frontend_image`
- 必要なら `repo_url`, `repo_branch`

### 3. Terraform実行

`infra/terraform` を作業ディレクトリにして `plan` / `apply` を実行します。

```bash
cd infra/terraform
terraform init
terraform plan
terraform apply
```

HCP Terraformのリモート実行を使う場合は、上記をWorkspaceから実行してください。

### 4. デプロイ後の確認

Terraform Output:

- `frontend_url` (例: `http://<public-ip>:3000`)
- `api_url` (例: `http://<public-ip>:8000`)

初回は cloud-init でDocker pullと起動が走るため、数分待ってからアクセスしてください。

### 5. OCI構成の概要

- VCN / Public Subnet / Internet Gateway / Route Table
- Security Listで `22`, `3000`, `8000` を許可
- Always Free想定インスタンス (`VM.Standard.E2.1.Micro`)
- cloud-init でリポジトリをcloneし `docker compose pull` → `docker compose up -d`

### 補足

- `docker-compose.oci.yml` は `API_IMAGE` / `FRONTEND_IMAGE` をpullして起動します。
- フロントエンドのブラウザアクセスは `/api` を使ってNext.jsのrewrite経由でAPIへ接続します。
- `.env.production.example` を必要に応じて参考にしてください。
- 無料枠はリージョンや在庫状況でインスタンス作成に制限が出る場合があります。

## コンテナイメージ自動配信（GitHub Actions → GHCR）

`main` へpushすると以下のWorkflowが動き、イメージがGHCRへpushされます。

- Workflow: `.github/workflows/publish-images.yml`
- API image: `ghcr.io/mmmasatooo/georisk-dashboard-api`
- Frontend image: `ghcr.io/mmmasatooo/georisk-dashboard-frontend`
- 付与タグ: `latest`, `sha-<short commit>`

Terraform Workspace では `api_image` / `frontend_image` に
`latest` か `sha-...` を指定してください。

例:

- `ghcr.io/mmmasatooo/georisk-dashboard-api:latest`
- `ghcr.io/mmmasatooo/georisk-dashboard-frontend:latest`

再現性重視なら `sha-...` タグの指定を推奨します。

## 自動デプロイ連携（GitHub Actions → HCP Terraform）

`Publish Images (GHCR)` が成功すると、次のWorkflowが自動で動きます。

- Workflow: `.github/workflows/deploy-hcp-terraform.yml`
- 動作:
	- `sha-<short commit>` タグを決定
	- HCP Terraform Workspace変数 `api_image`, `frontend_image` を更新
	- HCP Terraform Run を作成

これにより、手動でWorkspace変数を書き換えなくても、
CIで作られた同一コミットのイメージをそのまま適用できます。

### GitHub Secrets（必須）

- `TFC_TOKEN`: HCP Terraform API Token
- `TFC_ORGANIZATION`: HCP Terraform Organization名

### 手動デプロイ

`Deploy via HCP Terraform` は `workflow_dispatch` にも対応しており、
`image_tag` に `latest` や `sha-abcdef1` を指定して手動実行できます。
