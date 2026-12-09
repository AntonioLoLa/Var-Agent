# syntax=docker/dockerfile:1
# One image, one stage per process; docker-compose.yml picks the stage via `build.target`.

FROM python:3.12-slim AS base

RUN apt-get update \
    && apt-get install -y --no-install-recommends curl \
    && rm -rf /var/lib/apt/lists/*

WORKDIR /app

COPY requirements.lock ./
RUN pip install --no-cache-dir -r requirements.lock

# Bake the embedding model in so containers never download it at runtime.
# HF_HOME outside /root: containers run as the host user.
ARG EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2
ENV HF_HOME=/opt/huggingface
RUN python -c "from sentence_transformers import SentenceTransformer; SentenceTransformer('${EMBEDDING_MODEL}')"

COPY pyproject.toml README.md ./
COPY src/ src/
RUN pip install --no-cache-dir --no-deps -e .

ENV PYTHONUNBUFFERED=1 \
    HF_HUB_OFFLINE=1 \
    VAR_AGENT_EMBEDDING_MODEL=${EMBEDDING_MODEL}

# --------------------------------------------------------------------------------------
FROM base AS api

COPY frontend/ frontend/
EXPOSE 8000
CMD ["var-agent", "serve", "--host", "0.0.0.0", "--port", "8000"]

# --------------------------------------------------------------------------------------
FROM base AS eval

CMD ["var-agent", "eval"]
