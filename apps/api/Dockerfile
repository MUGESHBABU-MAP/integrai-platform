FROM python:3.13-slim AS runtime

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never \
    PATH="/app/.venv/bin:$PATH"

COPY --from=ghcr.io/astral-sh/uv:0.9.15 /uv /uvx /bin/

WORKDIR /app

RUN groupadd --system --gid 1001 integrai \
    && useradd --system --uid 1001 --gid integrai --create-home integrai

COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --frozen --no-dev --no-install-project

COPY --chown=integrai:integrai src ./src
RUN uv sync --frozen --no-dev

USER integrai

EXPOSE 8000

CMD ["python", "-m", "integrai_api"]
