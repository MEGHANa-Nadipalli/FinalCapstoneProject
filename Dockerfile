FROM python:3.11-slim

WORKDIR /app
ENV PYTHONDONTWRITEBYTECODE=1
ENV PYTHONUNBUFFERED=1
ENV PYTHONPATH=/app
ENV UV_NO_CACHE=1
ENV UV_CACHE_DIR=/tmp/uv-cache

RUN pip install --no-cache-dir uv

COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev

COPY src/ ./src/
COPY data/sla_docs/ ./data/sla_docs/
COPY data/processed/ ./data/processed/
COPY artifacts/ml/ ./artifacts/ml/

EXPOSE 8000
CMD ["uv", "run", "--no-sync", "uvicorn", "src.api.main:app", "--host", "0.0.0.0", "--port", "8000"]