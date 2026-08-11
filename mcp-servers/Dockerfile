# Shared image for all four AI Copilot MCP servers.
#
# Build once:
#   docker build -t ai-copilot-mcp -f mcp-servers/Dockerfile .
#   (build context must be the repo root so the ai-service/data fixtures are
#    available to the source/log/commit tools)
#
# Run any server by passing its path as the command argument. MCP speaks over
# stdio, so run with -i (interactive stdin) attached:
#   docker run -i --rm ai-copilot-mcp mcp-servers/github/server.py
#   docker run -i --rm ai-copilot-mcp mcp-servers/jira/server.py
#   docker run -i --rm ai-copilot-mcp mcp-servers/logs/server.py
#   docker run -i --rm ai-copilot-mcp mcp-servers/database/server.py
FROM python:3.12-slim

WORKDIR /app

# Install dependencies first for better layer caching.
COPY mcp-servers/requirements.txt /app/mcp-servers/requirements.txt
RUN pip install --no-cache-dir -r /app/mcp-servers/requirements.txt

# Copy the servers and the fixtures they read.
COPY mcp-servers/ /app/mcp-servers/
COPY ai-service/data/ /app/ai-service/data/

# Unbuffered stdio so MCP messages are not held back.
ENV PYTHONUNBUFFERED=1

# ENTRYPOINT is the interpreter; CMD (the server path) is overridable per-run.
ENTRYPOINT ["python"]
CMD ["mcp-servers/github/server.py"]
