FROM python:3.12-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

WORKDIR /app

# ── deps stage ────────────────────────────────────────────────────────────────
FROM base AS deps

COPY requirements.txt .
RUN pip install --upgrade pip && \
    pip install -r requirements.txt

# ── TamoAPI install ───────────────────────────────────────────────────────────
# Clone unofficial tamo.lt scraper and place it inside the app
RUN apt-get update && apt-get install -y --no-install-recommends git && \
    cd /tmp && \
    git clone --depth=1 https://github.com/justinas2314/Tamo-API.git && \
    mv Tamo-API/TamoAPI /app/ && \
    ls -la && \
    rm -rf /tmp/Tamo-API && \
    cd /app 
    # && \
    # apt-get purge -y git && apt-get autoremove -y && rm -rf /var/lib/apt/lists/*

# ── runtime stage ─────────────────────────────────────────────────────────────
FROM base AS runtime

WORKDIR /app

# Copy installed packages from deps stage
COPY --from=deps /usr/local/lib/python3.12/site-packages /usr/local/lib/python3.12/site-packages
COPY --from=deps /app/TamoAPI ./TamoAPI

# Copy source
COPY . .

# Data volume for SQLite DB
VOLUME ["/app/data"]

# Health check — just verifies the process is alive
HEALTHCHECK --interval=60s --timeout=10s --start-period=15s --retries=3 \
    CMD python -c "import os; open('/app/data/.healthcheck','w').close()" || exit 1

CMD ["python", "main.py"]
