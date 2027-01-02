FROM python:3.11-slim
COPY --from=ghcr.io/astral-sh/uv:0.9.18 /uv /usr/local/bin/uv
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 tesseract-ocr-fra tesseract-ocr-eng tesseract-ocr && rm -rf /var/lib/apt/lists/*
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY requirements.txt ./
RUN --mount=type=cache,target=/root/.cache/uv UV_HTTP_TIMEOUT=180 UV_CONCURRENT_DOWNLOADS=3 uv venv && UV_HTTP_TIMEOUT=180 UV_CONCURRENT_DOWNLOADS=3 uv pip install --torch-backend cpu -r requirements.txt
COPY finetuning/__init__.py finetuning/schema.py ./finetuning/
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
COPY app.py ./
COPY maintidoc/*.py ./maintidoc/
COPY ranking/demo/*.pdf ./ranking/demo/
COPY ranking/model.json ranking/pairs.jsonl ./ranking/
COPY data/interventions.json ./data/
