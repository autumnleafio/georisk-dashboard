FROM python:3.14-slim

WORKDIR /workspace/pipeline

RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates \
  && rm -rf /var/lib/apt/lists/*

COPY . .

CMD ["python", "-m", "src.sync_daily"]
