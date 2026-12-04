FROM python:3.13-slim

COPY --from=ghcr.io/astral-sh/uv:0.8.13 /uv /uvx /bin/

WORKDIR /code

COPY ./pyproject.toml ./README.md ./uv.lock* ./
COPY ./app ./app
COPY ./ads_backend_mcp ./ads_backend_mcp

RUN uv sync --frozen || uv sync

# Pre-install osm-mcp-server in an isolated venv to avoid runtime downloads
# and keep mcp<2 separate from the main app dependencies.
RUN uv venv /opt/osm-mcp-venv \
    && uv pip install --python /opt/osm-mcp-venv/bin/python "mcp<2" osm-mcp-server

ENV OSM_MCP_COMMAND=/opt/osm-mcp-venv/bin/osm-mcp-server
ENV OSM_MCP_ARGS=""

ARG AGENT_VERSION=0.1.0
ENV AGENT_VERSION=${AGENT_VERSION}

EXPOSE 8080

CMD ["uv", "run", "uvicorn", "app.fast_api_app:app", "--host", "0.0.0.0", "--port", "8080"]
