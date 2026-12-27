FROM ghcr.io/astral-sh/uv:python3.12-bookworm-slim

WORKDIR /srv

# Install dependencies first, so code changes don't reinstall them
COPY pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev

COPY app ./app

RUN useradd --create-home mcp
USER mcp

ENV PATH="/srv/.venv/bin:$PATH" PYTHONUNBUFFERED=1
CMD ["python", "app/server.py"]
