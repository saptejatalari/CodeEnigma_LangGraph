"""REST API endpoints for the Code Enigma dashboard."""

from __future__ import annotations

import asyncio
import json
import logging
import subprocess
from datetime import datetime, timezone

from fastapi import APIRouter

from ncc.config import AGENT_ROLES, LOGS_DIR, TASKS_DIR
from ncc.models import StartRequest
from ncc.server.sse import broadcast
from ncc.graph.builder import build_graph

logger = logging.getLogger(__name__)

router = APIRouter()

# ── Session State ────────────────────────────────────────────────────
_session_state = "idle"  # idle | running | stopping
_graph_task: asyncio.Task | None = None
_activity_log: list[dict] = []
_agent_states: dict[str, dict] = {}


async def _log_activity(message: str, event_type: str = "info"):
    entry = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "message": message,
        "type": event_type,
    }
    _activity_log.append(entry)
    if len(_activity_log) > 500:
        _activity_log.pop(0)
    await broadcast("activity", entry)

    log_file = LOGS_DIR / "server.log"
    with open(log_file, "a", encoding="utf-8") as f:
        f.write(f"[{entry['timestamp']}] [{event_type}] {message}\n")


# ── GET /api/models ──────────────────────────────────────────────────

@router.get("/models")
async def get_models():
    """List available Ollama models."""
    ollama_models = []
    try:
        result = subprocess.run(
            ["ollama", "list"],
            capture_output=True, text=True, timeout=10,
        )
        lines = result.stdout.strip().split("\n")[1:]  # skip header
        for line in lines:
            parts = line.split()
            if parts:
                name = parts[0]
                ollama_models.append({"id": name, "name": name, "provider": "ollama"})
    except Exception as e:
        logger.warning("Could not list Ollama models: %s", e)

    return {"ollama": ollama_models}


# ── GET /api/roles ───────────────────────────────────────────────────

@router.get("/roles")
async def get_roles():
    """List agent roles with their MCP tool assignments."""
    return [
        {
            "id": role_id,
            "label": r["label"],
            "letter": r["letter"],
            "mcpTools": r["mcpTools"],
            "metaphor": r["metaphor"],
        }
        for role_id, r in AGENT_ROLES.items()
    ]


# ── GET /api/status ──────────────────────────────────────────────────

@router.get("/status")
async def get_status():
    """Get current session status."""
    return {
        "state": _session_state,
        "agents": _agent_states,
        "activityCount": len(_activity_log),
    }


# ── POST /api/start ──────────────────────────────────────────────────

@router.post("/start")
async def start_session(req: StartRequest):
    global _session_state, _graph_task, _agent_states

    if _session_state == "running":
        return {"error": "Session already running"}

    _session_state = "running"
    _agent_states = {}
    await broadcast("session", {"state": "running"})
    await _log_activity(f'Session started: "{req.goal}"', "start")
    folder_msg = f", Project: {req.project_folder}" if req.project_folder else ""
    await _log_activity(f"Agents: {len(req.agents)}, Iterations: {req.iterations}{folder_msg}")

    # Write task file
    task_file = TASKS_DIR / "task-001.json"
    task_file.write_text(json.dumps({
        "id": "task-001",
        "title": req.goal,
        "status": "pending",
        "created_at": datetime.now(timezone.utc).isoformat(),
    }, indent=2))

    # Build model config from agent configs
    model_config = {}
    default_model = "glm-4.7-flash"
    for agent_cfg in req.agents:
        model_config[agent_cfg.role] = agent_cfg.model
        if not default_model or agent_cfg.role == "orchestrator":
            default_model = agent_cfg.model

    _graph_task = asyncio.create_task(
        _run_graph(req.goal, req.iterations, model_config, default_model, req.project_folder, req.tool_mode)
    )

    agent_names = [a.role for a in req.agents]
    return {"status": "started", "agents": agent_names}


async def _run_graph(goal: str, iterations: int, model_config: dict, default_model: str, project_folder: str = "", tool_mode: str = "npx"):
    """Run the LangGraph in the background, streaming events via SSE."""
    global _session_state, _agent_states

    try:
        mode_label = "Docker SSE" if tool_mode == "docker" else "npx stdio"
        await _log_activity(f"Building agent graph and loading MCP tools ({mode_label})...", "info")
        graph = await build_graph(model_config, default_model, project_folder, tool_mode)

        # ── Report MCP tool loading results ──────────────────
        from ncc.graph.tools import _tool_cache
        for role_name, role_info in AGENT_ROLES.items():
            tools = _tool_cache.get(role_name, [])
            tool_names = [t.name for t in tools] if tools else []
            if tools:
                await _log_activity(
                    f"{role_info['label']}: {len(tools)} tools loaded ({', '.join(tool_names)})",
                    "tool"
                )
            else:
                await _log_activity(
                    f"{role_info['label']}: NO TOOLS LOADED — agent will operate without MCP tools",
                    "error"
                )

        initial_state = {
            "messages": [],
            "goal": goal,
            "plan": "",
            "task_assignments": [],
            "iteration": 0,
            "max_iterations": iterations,
            "agent_outputs": {},
            "current_agent": "",
            "status": "planning",
        }

        await _log_activity("LangGraph execution started", "spawn")

        # Stream graph events to SSE
        async for event in graph.astream_events(
            initial_state, version="v2", config={"recursion_limit": 250}
        ):
            kind = event.get("event", "")
            name = event.get("name", "")

            if kind == "on_chain_start" and name in AGENT_ROLES:
                _agent_states[name] = {
                    "name": name,
                    "status": "running",
                    "role": name,
                    "model": model_config.get(name, default_model),
                    "mcpTools": AGENT_ROLES[name]["mcpTools"],
                    "startedAt": datetime.now(timezone.utc).isoformat(),
                }
                await broadcast("agent-status", {
                    "agent": name,
                    "status": "running",
                    "model": model_config.get(name, default_model),
                    "role": name,
                    "mcpTools": AGENT_ROLES[name]["mcpTools"],
                })
                await _log_activity(f"{AGENT_ROLES[name]['label']} agent started", "spawn")

                # Broadcast iteration info when orchestrator starts
                if name == "orchestrator":
                    await broadcast("iteration", {"current": 0, "max": iterations})

            elif kind == "on_chain_end" and name in AGENT_ROLES:
                output = event.get("data", {}).get("output", {})
                agent_output = output.get("agent_outputs", {}).get(name, "")

                if agent_output:
                    await broadcast("agent-output", {
                        "agent": name,
                        "stream": "stdout",
                        "text": agent_output[:5000],
                    })

                    # Write to log file
                    log_file = LOGS_DIR / f"{name}.log"
                    with open(log_file, "a", encoding="utf-8") as f:
                        f.write(f"[{datetime.now(timezone.utc).isoformat()}] {agent_output}\n")

                if name in _agent_states:
                    _agent_states[name]["status"] = "completed"
                await broadcast("agent-status", {"agent": name, "status": "completed"})
                await _log_activity(f"{AGENT_ROLES[name]['label']} agent completed")

                # Broadcast updated iteration info from orchestrator output
                if name == "orchestrator":
                    iter_num = output.get("iteration", 0)
                    status = output.get("status", "")
                    plan = output.get("plan", "")
                    tasks = output.get("task_assignments", [])
                    await broadcast("iteration", {
                        "current": iter_num,
                        "max": iterations,
                        "status": status,
                    })
                    if plan:
                        await broadcast("plan", {"plan": plan, "tasks": [
                            {"agent": t.get("agent", "?"), "task": t.get("task", ""), "status": t.get("status", "pending")}
                            for t in tasks
                        ]})
                    if iter_num > 0:
                        await _log_activity(f"Iteration {iter_num}/{iterations} — {status}", "info")

            # ── Tool call events ──────────────────────────────
            elif kind == "on_tool_start":
                tags = event.get("tags", [])
                agent_name = _extract_agent_from_tags(tags)
                tool_name = name or "unknown"
                tool_input = event.get("data", {}).get("input", {})
                if agent_name:
                    await broadcast("tool-call", {
                        "agent": agent_name,
                        "tool": tool_name,
                        "status": "started",
                        "input": str(tool_input)[:500],
                    })

            elif kind == "on_tool_end":
                tags = event.get("tags", [])
                agent_name = _extract_agent_from_tags(tags)
                tool_name = name or "unknown"
                tool_output = event.get("data", {}).get("output", "")
                if agent_name:
                    await broadcast("tool-call", {
                        "agent": agent_name,
                        "tool": tool_name,
                        "status": "completed",
                        "output": str(tool_output)[:500],
                    })
                    await _log_activity(f"{agent_name} used tool: {tool_name}", "tool")

            # ── LLM Token Streaming (real-time thinking) ─────────
            elif kind == "on_chat_model_start":
                agent_name = _extract_agent_from_tags(event.get("tags", []))
                if agent_name:
                    await broadcast("llm-thinking", {
                        "agent": agent_name,
                        "status": "started",
                    })

            elif kind == "on_chat_model_stream":
                agent_name = _extract_agent_from_tags(event.get("tags", []))
                if agent_name:
                    chunk = event.get("data", {}).get("chunk", None)
                    token_text = ""
                    if chunk is not None:
                        if hasattr(chunk, "content"):
                            token_text = chunk.content or ""
                        elif isinstance(chunk, dict):
                            token_text = chunk.get("content", "")
                    if token_text:
                        await broadcast("llm-token", {
                            "agent": agent_name,
                            "token": token_text,
                        })

            elif kind == "on_chat_model_end":
                agent_name = _extract_agent_from_tags(event.get("tags", []))
                if agent_name:
                    await broadcast("llm-thinking", {
                        "agent": agent_name,
                        "status": "done",
                    })

        await _log_activity("LangGraph execution complete", "complete")

    except asyncio.CancelledError:
        await _log_activity("Session cancelled", "stop")
    except Exception as e:
        logger.exception("Graph execution error")
        await _log_activity(f"Error: {e}", "error")
    finally:
        _session_state = "idle"
        await broadcast("session", {"state": "idle"})


def _extract_agent_from_tags(tags: list) -> str:
    """Extract agent name from LangGraph event tags like 'agent:orchestrator'."""
    for tag in tags:
        if isinstance(tag, str) and tag.startswith("agent:"):
            return tag.split(":", 1)[1]
    return ""


# ── POST /api/stop ───────────────────────────────────────────────────

@router.post("/stop")
async def stop_session():
    global _session_state, _graph_task

    _session_state = "stopping"
    await broadcast("session", {"state": "stopping"})
    await _log_activity("Stopping session...", "stop")

    if _graph_task and not _graph_task.done():
        _graph_task.cancel()
        try:
            await _graph_task
        except asyncio.CancelledError:
            pass

    _graph_task = None
    _session_state = "idle"
    await broadcast("session", {"state": "idle"})
    await _log_activity("Session stopped", "info")
    return {"status": "stopped"}


# ── GET /api/logs/{agent} ────────────────────────────────────────────

@router.get("/logs/{agent_name}")
async def get_agent_logs(agent_name: str):
    log_file = LOGS_DIR / f"{agent_name}.log"
    if log_file.exists():
        lines = log_file.read_text(encoding="utf-8", errors="replace").split("\n")[-200:]
        return [{"text": l, "stream": "stdout", "time": 0} for l in lines]
    return {"error": "Agent not found"}


# ── GET /api/process-logs ────────────────────────────────────────────

@router.get("/process-logs")
async def get_process_logs():
    all_logs = {}
    for f in LOGS_DIR.glob("*.log"):
        name = f.stem
        lines = f.read_text(encoding="utf-8", errors="replace").split("\n")[-100:]
        all_logs[name] = lines
    return all_logs
