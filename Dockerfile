# syntax=docker/dockerfile:1.6

FROM python:3.11-slim AS base

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1 \
    PIP_NO_CACHE_DIR=1

WORKDIR /app

RUN apt-get update \
    && apt-get install --no-install-recommends -y build-essential libpq-dev \
    && rm -rf /var/lib/apt/lists/*

COPY pyproject.toml README.md LICENSE /app/
COPY openai_video_mcp /app/openai_video_mcp

RUN python -m pip install --upgrade pip \
    && python -m pip install . \
    && python -m pip cache purge

ENV OPENAI_API_KEY=""

EXPOSE 8000

ENTRYPOINT ["openai-video-mcp"]
CMD ["stdio"]
