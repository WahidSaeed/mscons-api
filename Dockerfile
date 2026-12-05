FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    MSCONS_DB_PATH=/data/mscons.db

COPY --from=ghcr.io/astral-sh/uv:latest /uv /usr/local/bin/uv

WORKDIR /app
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY app ./app
COPY rules ./rules
COPY seed ./seed

# rules/ is writable: POST /rule-sets saves new releases there as YAML folders
RUN useradd --create-home appuser && mkdir /data && chown appuser /data && chown -R appuser /app/rules
USER appuser
VOLUME ["/data"]
EXPOSE 8000

CMD ["/app/.venv/bin/uvicorn", "app.main:create_app", "--factory", "--host", "0.0.0.0", "--port", "8000"]
