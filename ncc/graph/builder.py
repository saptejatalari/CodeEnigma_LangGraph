"""Builds and compiles the multi-agent LangGraph StateGraph."""

from __future__ import annotations

import logging
from langgraph.graph import StateGraph, START, END
from ncc.state import AgentState
from ncc.graph.orchestrator import make_orchestrator_node
from ncc.graph.agents import make_agent_node, make_collect_node
from ncc.graph.router import route_to_agent, should_continue
from ncc.graph import tools as mcp_tools

logger = logging.getLogger(__name__)

SPECIALIST_ROLES = ("researcher", "builder", "tester", "planner")


async def build_graph(
    model_config: dict[str, str] | None = None,
    default_model: str = "glm-4.7-flash",
    project_folder: str = "",
    tool_mode: str = "npx",
):
    """
    Build and compile the multi-agent LangGraph.

    Args:
        model_config: Optional mapping of role -> Ollama model name.
                      e.g. {"orchestrator": "qwen3.5", "builder": "qwen3-coder"}
        default_model: Fallback model if not specified in model_config.
        project_folder: Optional project folder path for filesystem MCP tools.
        tool_mode: "npx" for local stdio or "docker" for Docker SSE containers.

    Returns:
        A compiled LangGraph ready for .ainvoke() or .astream_events().
    """
    if model_config is None:
        model_config = {}

    def get_model(role: str) -> str:
        return model_config.get(role, default_model)

    # Generate MCP configs (with optional project folder override and tool mode)
    from ncc.config import get_mcp_configs
    custom_configs = get_mcp_configs(project_folder, tool_mode)

    # Clear cached tools so MCP processes restart with new paths/mode
    if tool_mode == "npx" and project_folder:
        # Only cleanup in npx mode when the folder changes
        await mcp_tools.cleanup_all()

    # Load MCP tools per role
    orch_tools = await mcp_tools.get_agent_tools("orchestrator", custom_configs)
    researcher_tools = await mcp_tools.get_agent_tools("researcher", custom_configs)
    builder_tools = await mcp_tools.get_agent_tools("builder", custom_configs)
    tester_tools = await mcp_tools.get_agent_tools("tester", custom_configs)
    planner_tools = await mcp_tools.get_agent_tools("planner", custom_configs)

    logger.info("Building graph with models: %s (default: %s), project folder: %s, tool_mode: %s",
                model_config, default_model, project_folder or "(default)", tool_mode)

    # Create node functions
    orchestrator_node = make_orchestrator_node(orch_tools, get_model("orchestrator"))
    researcher_node = make_agent_node("researcher", researcher_tools, get_model("researcher"))
    builder_node = make_agent_node("builder", builder_tools, get_model("builder"))
    tester_node = make_agent_node("tester", tester_tools, get_model("tester"))
    planner_node = make_agent_node("planner", planner_tools, get_model("planner"))
    collect_node = make_collect_node()

    # Assemble the graph
    graph = StateGraph(AgentState)

    graph.add_node("orchestrator", orchestrator_node)
    graph.add_node("researcher", researcher_node)
    graph.add_node("builder", builder_node)
    graph.add_node("tester", tester_node)
    graph.add_node("planner", planner_node)
    graph.add_node("collect_result", collect_node)

    # START → orchestrator
    graph.add_edge(START, "orchestrator")

    # orchestrator → route to specialist or END
    graph.add_conditional_edges(
        "orchestrator",
        route_to_agent,
        {
            "researcher": "researcher",
            "builder": "builder",
            "tester": "tester",
            "planner": "planner",
            END: END,
        },
    )

    # Each specialist → collect_result
    for role in SPECIALIST_ROLES:
        graph.add_edge(role, "collect_result")

    # collect_result → next pending agent, orchestrator (review), or END
    graph.add_conditional_edges(
        "collect_result",
        should_continue,
        {
            "researcher": "researcher",
            "builder": "builder",
            "tester": "tester",
            "planner": "planner",
            "orchestrator": "orchestrator",
            END: END,
        },
    )

    compiled = graph.compile()
    logger.info("Graph compiled successfully with %d nodes", len(graph.nodes))
    return compiled
