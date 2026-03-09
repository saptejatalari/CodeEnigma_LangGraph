# Code Enigma — LangGraph Multi-Agent Orchestrator

A multi-agent orchestrator that uses **LangGraph**, **Ollama**, **MCP tools**, and **Sequential Thinking** to coordinate specialized AI agents for software development tasks.

## Architecture

```
        START
          |
          v
   [ORCHESTRATOR]  <--- Sequential Thinking MCP
          |
    route_to_agent
   /    |    |    \
  v     v    v     v
[RES] [BLD] [TST] [PLN]
Fetch  FS    PW    Mem
+SXG  +Git         +FS
  \     |    |     /
   [COLLECT_RESULT] ---> next task or END
```

## Prerequisites

- Python 3.10+
- Ollama (with at least one model pulled)
- Node.js 18+ (for MCP server processes)
- Docker (optional, for SearXNG meta-search and containerized MCP servers)

## Quick Start

```bash
# 1. Install
pip install -e .

# 2. Start Ollama (if not running)
ollama serve

# 3. Launch dashboard
python -m ncc.main

# 4. Open http://localhost:3456
```

## Features

- **5 Specialized Agents** — Orchestrator, Researcher, Builder, Tester, Planner
- **LangGraph StateGraph** — Proper graph-based orchestration with conditional routing
- **Ollama Local Models** — 100% local, no API keys needed
- **MCP Tool Integration** — Each agent gets role-specific tools via langchain-mcp-adapters
- **Sequential Thinking** — Structured reasoning for goal decomposition
- **Web Dashboard** — Real-time SSE-streamed activity, agent cards, process logs
- **Per-Agent Model Selection** — Choose different Ollama models per agent
- **Iteration Support** — Review and refine results across multiple passes
- **Dual Tool Mode** — npx (local stdio) or Docker SSE (containerized MCP servers)

## Agent Roles & MCP Tools

| Role         | MCP Servers              | Metaphor         | Purpose                         |
|-------------|--------------------------|-------------------|--------------------------------|
| Orchestrator | Sequential Thinking     | Brain             | Plans, delegates, synthesizes   |
| Researcher   | Fetch + SearXNG         | Fast reading      | Web research, doc lookup        |
| Builder      | Filesystem + Git        | Desk drawer       | Code writing, file management   |
| Tester       | Playwright              | Eyes + hands      | Browser testing, UI verification|
| Planner      | Memory + Filesystem     | Long-term recall  | Planning, context, documentation|

## Dashboard

The web dashboard at `http://localhost:3456` provides:

- **Activity Log** — Real-time event stream showing agent actions
- **Agents Tab** — Configure agents pre-launch, monitor during execution
- **Process Logs** — Per-agent log viewer with auto-refresh
- **Controls** — Goal input, model selector, iterations, tool mode toggle

## Docker Mode

For containerized MCP servers:

```bash
# Start all MCP server containers
docker-compose up -d

# Then launch the dashboard and select "Docker" mode in the UI
python -m ncc.main
```

## SearXNG (Optional)

For the Researcher agent's meta-search capability:

```bash
cd docker/searxng
docker compose up -d
```

This starts SearXNG on port 8888 with Google, Bing, DuckDuckGo, Wikipedia, GitHub, StackOverflow, and arXiv engines.

## How It Works

1. **User enters a goal** in the dashboard
2. **Orchestrator** uses Sequential Thinking to decompose it into agent tasks
3. **Router** dispatches tasks to specialist agents one at a time
4. Each **specialist** uses its MCP tools to complete the task
5. **Collect Result** marks the task done and routes to the next agent
6. After all tasks complete, **Orchestrator** reviews results
7. If iterations remain, new refinement tasks are created
8. Dashboard streams all activity in real-time via SSE

## Dependencies

### Python (pip install -e .)
- langgraph, langchain-core, langchain-ollama, langchain-mcp-adapters
- fastapi, uvicorn, sse-starlette, pydantic, python-dotenv

### Node.js (npx at runtime)
- @modelcontextprotocol/server-sequential-thinking
- @modelcontextprotocol/server-filesystem
- @modelcontextprotocol/server-memory
- @playwright/mcp
- mcp-server-fetch-typescript
- mcp-searxng, mcp-git
