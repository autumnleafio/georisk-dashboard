FROM python:3.11-slim

WORKDIR /workspace/pipeline

# For timezone support
RUN apt-get update && apt-get install -y --no-install-recommends \
    ca-certificates tzdata \
  && rm -rf /var/lib/apt/lists/*

# Python deps (minimal ETL uses stdlib only, but keep the hook)
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy source (optional; compose will mount too)
COPY . .

CMD ["sleep", "infinity"]
