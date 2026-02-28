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
