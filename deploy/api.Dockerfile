FROM python:3.12-slim
COPY --from=ghcr.io/astral-sh/uv:latest /uv /bin/uv
WORKDIR /app
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-install-project
COPY src src
COPY models models
RUN uv sync --frozen
# accounts, call records and the credit ledger live on the /data volume
ENV SETU_DB=/data/setu.db SETU_LEDGER=/data/ledger.jsonl SETU_BUDGET_LEDGER=1
EXPOSE 8000
CMD ["uv", "run", "--no-sync", "uvicorn", "setu.app:app", "--host", "0.0.0.0", "--port", "8000", "--proxy-headers", "--forwarded-allow-ips", "*"]
