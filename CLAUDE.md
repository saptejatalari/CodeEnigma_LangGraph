# NCC — Nested Claude Code (LangGraph Edition)

## Overview
Multi-agent orchestrator using **LangGraph + Ollama + MCP + Sequential Thinking**.
Five specialized agents work together: Orchestrator, Researcher, Builder, Tester, Planner.

## Architecture
```
        START
          |
          v
   [ORCHESTRATOR] <--------+
   (Sequential Thinking)   |
          |                 |
    route_to_agent          |
   /    |    |    \         |
  v     v    v     v        |
 [RES] [BLD] [TST] [PLN]   |
  \     |    |     /        |
   v    v    v    v         |
   [COLLECT_RESULT] --------+
          |
         END
```

## Tech Stack
- **LangGraph** — StateGraph-based agent orchestration
- **ChatOllama** — Local Ollama models (langchain-ollama)
- **MCP Tools** — Via langchain-mcp-adapters (MultiServerMCPClient)
- **Sequential Thinking** — @modelcontextprotocol/server-sequential-thinking
- **FastAPI** — Dashboard backend + SSE streaming
- **Vanilla JS** — Dashboard frontend on port 3456

## Agent MCP Tools
| Agent       | MCP Servers                    |
|------------|--------------------------------|
| Orchestrator | Sequential Thinking           |
| Researcher   | Fetch + SearXNG               |
| Builder      | Filesystem + Git              |
| Tester       | Playwright                    |
| Planner      | Memory + Filesystem           |

## Quick Start
```bash
pip install -e .
python -m ncc.main
# Open http://localhost:3456
```

## File Structure
```
ncc/
  config.py       — Role defs, MCP configs, constants
  state.py        — AgentState TypedDict (LangGraph state)
  models.py       — Pydantic API models
  graph/
    builder.py    — build_graph() assembles the StateGraph
    orchestrator.py — Orchestrator node (goal decomposition)
    agents.py     — Specialist node factory
    router.py     — Conditional edge routing
    tools.py      — MCP client init per role
  server/
    app.py        — FastAPI assembly + lifespan
    routes.py     — REST API endpoints
    sse.py        — SSE broadcasting
  agents/*.md     — System prompts per role
  terminal/
    launcher.py   — Windows Terminal pane mode
```

## Rules
1. Orchestrator decomposes goals into agent tasks
2. Specialists execute one task at a time with their MCP tools
3. Results flow back through collect_result to orchestrator
4. Iterations allow review and refinement cycles
