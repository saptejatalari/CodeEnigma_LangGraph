"""Specialist agent node factory — creates LangGraph nodes for each role."""

from __future__ import annotations

import logging
from langchain_core.messages import SystemMessage, HumanMessage
from langchain_ollama import ChatOllama
from langgraph.prebuilt import ToolNode
from ncc.state import AgentState
from ncc.config import AGENTS_DIR

logger = logging.getLogger(__name__)


def _load_prompt(role: str) -> str:
    """Load the system prompt for a given agent role."""
    prompt_path = AGENTS_DIR / f"{role}.md"
    if prompt_path.exists():
        return prompt_path.read_text(encoding="utf-8")
    return f"You are the {role} agent. Complete the assigned task thoroughly."


def make_agent_node(role: str, tools: list, model_name: str = "glm-4.7-flash"):
    """
    Factory: creates a LangGraph node function for a specialist agent.

    The node:
    1. Reads its pending task from state["task_assignments"]
    2. Invokes ChatOllama with role-specific MCP tools
    3. If the LLM calls tools, executes them and re-invokes
    4. Returns the result in agent_outputs
    """
    system_prompt = _load_prompt(role)
    llm = ChatOllama(model=model_name, temperature=0.1, num_predict=4096)
    llm_with_tools = llm.bind_tools(tools) if tools else llm

    async def agent_node(state: AgentState) -> dict:
        # Find this agent's pending task
        task_text = ""
        for task in state.get("task_assignments", []):
            if task["agent"] == role and task["status"] == "pending":
                task_text = task["task"]
                break

        if not task_text:
            logger.warning("Agent %s invoked but no pending task found", role)
            return {
                "current_agent": role,
                "agent_outputs": {
                    **state.get("agent_outputs", {}),
                    role: f"[{role}] No task assigned.",
                },
            }

        goal = state.get("goal", "")
        plan = state.get("plan", "")

        messages = [
            SystemMessage(content=system_prompt),
            HumanMessage(content=(
                f"Overall goal: {goal}\n\n"
                f"Orchestrator's plan: {plan}\n\n"
                f"Your task: {task_text}\n\n"
                f"Complete this task using the tools available to you. "
                f"Provide a clear, detailed result."
            )),
        ]

        # Invoke LLM (may call tools)
        response = await llm_with_tools.ainvoke(messages, config={"tags": [f"agent:{role}"]})

        # If the model made tool calls, execute them via ToolNode and re-invoke
        max_tool_rounds = 5
        tool_node = ToolNode(tools) if tools else None

        for _ in range(max_tool_rounds):
            if not response.tool_calls or not tool_node:
                break

            # Execute tool calls
            tool_state = {"messages": messages + [response]}
            tool_result = await tool_node.ainvoke(tool_state)
            tool_messages = tool_result.get("messages", [])

            # Re-invoke LLM with tool results
            messages = messages + [response] + tool_messages
            response = await llm_with_tools.ainvoke(messages, config={"tags": [f"agent:{role}"]})

        result_text = response.content or f"[{role}] Task completed (no text output)."

        return {
            "messages": [response],
            "current_agent": role,
            "agent_outputs": {
                **state.get("agent_outputs", {}),
                role: result_text,
            },
        }

    agent_node.__name__ = role
    return agent_node


def make_collect_node():
    """
    Creates the collect_result node that marks the current task as completed.
    """

    async def collect_result(state: AgentState) -> dict:
        current = state.get("current_agent", "")
        tasks = list(state.get("task_assignments", []))

        for task in tasks:
            if task["agent"] == current and task["status"] in ("pending", "in_progress"):
                task["status"] = "completed"
                task["result"] = state.get("agent_outputs", {}).get(current, "")
                break

        return {"task_assignments": tasks}

    collect_result.__name__ = "collect_result"
    return collect_result
