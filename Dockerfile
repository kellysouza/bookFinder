FROM python:3.13-slim
COPY --from=ghcr.io/astral-sh/uv:0.12.10 /uv /uvx /bin/
WORKDIR /app
# Compile .pyc files at build time, so a new instance does not compile them on its first request.
ENV UV_COMPILE_BYTECODE=1
COPY pyproject.toml uv.lock .python-version ./
RUN uv sync --locked --no-dev --no-install-project
COPY . .
RUN uv sync --locked --no-dev
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    PORT=8080 \
    OPENAPI_URL=""
EXPOSE 8080
CMD ["fastapi", "run", "app/main.py", "--host", "0.0.0.0"]
