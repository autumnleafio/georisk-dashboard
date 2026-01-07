FROM python:3.11-slim

WORKDIR /workspace/pipeline

# For timezone support + curl
RUN apt-get update && apt-get install -y --no-install-recommends \
    curl ca-certificates tzdata \
  && rm -rf /var/lib/apt/lists/*

# Install supercronic (multi-arch)
ARG TARGETARCH
RUN if [ "${TARGETARCH}" = "arm64" ]; then \
      SUPERCRONIC_BIN="supercronic-linux-arm64"; \
    else \
      SUPERCRONIC_BIN="supercronic-linux-amd64"; \
    fi \
 && curl -fsSL -o /usr/local/bin/supercronic "https://github.com/aptible/supercronic/releases/latest/download/${SUPERCRONIC_BIN}" \
 && chmod +x /usr/local/bin/supercronic

# Python deps (minimal ETL uses stdlib only, but keep the hook)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source (optional; compose will mount too)
COPY . .

CMD ["/usr/local/bin/supercronic", "/workspace/pipeline/cron/etl.cron"]
