FROM python:3.15-slim

ENV PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    SELF_UPDATE_ENABLED=0 \
    LOG_DIR=/tmp/thunder/logs \
    SESSION_DIR=/tmp/thunder/sessions \
    UV_SYSTEM_PYTHON=1 \
    UV_NO_CACHE=1


WORKDIR /app

RUN apt-get update && \
    apt-get install -y --no-install-recommends \
    git \
    build-essential \
    libssl-dev \
    ffmpeg \
    && apt-get clean && \
    rm -rf /var/lib/apt/lists/*

# Install uv
RUN pip install --no-cache-dir uv

# Install dependencies using uv
COPY requirements.txt .
RUN uv pip install --system -r requirements.txt

COPY --chown=10001:10001 . .
RUN chown 10001:10001 /app && chmod -R u+rwX,go+rX /app

USER 10001:10001

EXPOSE 8080

ENTRYPOINT ["bash", "kps.sh"]
