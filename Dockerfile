FROM python:3.13-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    PYTHONOPTIMIZE=1 \
    MALLOC_ARENA_MAX=2 \
    PORT=10000 \
    WORKERS=4 \
    MAX_CONCURRENT_TRANSMISSIONS=32 \
    MAX_CONCURRENT_STREAMS=16 \
    MAX_CONCURRENT_PER_CLIENT=6 \
    STREAM_WORKERS=6 \
    STREAM_PIPELINE=6 \
    MEDIA_SESSIONS_PER_DC=2 \
    CACHE_MAX_ITEMS=256 \
    AUTO_TUNNEL=True \
    TUNNEL_PROTOCOL=auto

WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        ca-certificates \
        curl \
        git \
        ffmpeg \
    && ARCH=$(dpkg --print-architecture) && \
    if [ "$ARCH" = "amd64" ]; then CF_ARCH="amd64"; \
    elif [ "$ARCH" = "arm64" ]; then CF_ARCH="arm64"; \
    else CF_ARCH="amd64"; fi && \
    curl -fsSL "https://github.com/cloudflare/cloudflared/releases/latest/download/cloudflared-linux-${CF_ARCH}" -o /usr/local/bin/cloudflared && \
    chmod +x /usr/local/bin/cloudflared && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*

COPY --from=ghcr.io/astral-sh/uv:latest /uv /uvx /usr/local/bin/

RUN useradd -m -u 1000 appuser

COPY requirements.txt .

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
        build-essential \
        libssl-dev \
    && uv pip install --system --no-cache -r requirements.txt && \
    apt-get purge -y --auto-remove build-essential libssl-dev && \
    apt-get clean && \
    rm -rf /var/lib/apt/lists/* /tmp/* /var/tmp/*

COPY . .

RUN chown -R appuser:appuser /app

USER appuser

EXPOSE 10000

CMD ["bash", "kps.sh"]
