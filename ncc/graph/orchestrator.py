"""Orchestrator node — decomposes goals, assigns tasks, reviews results."""

from __future__ import annotations

import json
import logging
from langchain_core.messages import SystemMessage, HumanMessage, AIMessage
from langchain_ollama import ChatOllama
from ncc.state import AgentState, TaskAssignment
from ncc.config import AGENTS_DIR

logger = logging.getLogger(__name__)

SYSTEM_PROMPT = (AGENTS_DIR / "orchestrator.md").read_text(encoding="utf-8")

# JSON schema the orchestrator must produce for task decomposition
TASK_SCHEMA_HINT = """
You MUST respond with a JSON object in this exact format (no markdown, no extra text):
{
  "plan": "Brief description of the overall plan",
  "tasks": [
    {"agent": "researcher", "task": "Description of what the researcher should do"},
    {"agent": "builder", "task": "Description of what the builder should do"},
    {"agent": "tester", "task": "Description of what the tester should do"},
    {"agent": "planner", "task": "Description of what the planner should do"}
  ],
  "status": "executing"
}

Valid agent names: researcher, builder, tester, planner
Only include agents that have relevant work. Skip agents with nothing to do.
"""

REVIEW_SCHEMA_HINT = """
You are reviewing the results from the previous round of agent work.
Respond with a JSON object:
{
  "plan": "Updated plan based on review",
  "tasks": [
    {"agent": "builder", "task": "Fix the bug found in ..."},
    {"agent": "tester", "task": "Re-test after fixes"}
  ],
  "status": "executing"
}

If all work is satisfactory and no more iterations are needed, respond with:
{
  "plan": "All tasks complete. Summary: ...",
  "tasks": [],
  "status": "complete"
}
"""


def _build_orchestrator_llm(model_name: str, tools: list):
    """Create the orchestrator's ChatOllama, optionally with MCP tools."""
    llm = ChatOllama(model=model_name, temperature=0.1, num_predict=4096)
    if tools:
        return llm.bind_tools(tools)
    return llm


def _parse_orchestrator_response(content: str) -> dict:
    """Extract JSON from the orchestrator's response, tolerating markdown fences."""
    text = content.strip()
    # Strip markdown code fences if present
    if text.startswith("```"):
        lines = text.split("\n")
        lines = [l for l in lines if not l.strip().startswith("```")]
        text = "\n".join(lines).strip()

    try:
        return json.loads(text)
    except json.JSONDecodeError:
        # Try to find JSON object in the response
        start = text.find("{")
        end = text.rfind("}") + 1
        if start >= 0 and end > start:
            try:
                return json.loads(text[start:end])
            except json.JSONDecodeError:
                pass

    logger.warning("Failed to parse orchestrator response as JSON: %s", text[:200])
    return {"plan": text, "tasks": [], "status": "complete"}


def make_orchestrator_node(tools: list, model_name: str = "glm-4.7-flash"):
    """
    Factory: creates the orchestrator node function.

    First call: decomposes the goal into task assignments.
    Subsequent calls: reviews agent outputs, plans next iteration or completes.
    """
    llm = _build_orchestrator_llm(model_name, tools)

    async def orchestrator_node(state: AgentState) -> dict:
        goal = state.get("goal", "")
        iteration = state.get("iteration", 0)
        agent_outputs = state.get("agent_outputs", {})
        prev_plan = state.get("plan", "")

        # Determine if this is initial planning or a review round
        is_review = bool(agent_outputs) and prev_plan

        if is_review:
            # Review mode: synthesize agent outputs, plan next steps
            outputs_summary = "\n\n".join(
                f"**{name}**: {output[:1000]}"
                for name, output in agent_outputs.items()
            )
            user_msg = (
                f"Goal: {goal}\n\n"
                f"Previous plan: {prev_plan}\n\n"
                f"Iteration {iteration} results:\n{outputs_summary}\n\n"
                f"Review these results. If more work is needed, create new tasks. "
                f"If everything looks good, set status to 'complete'.\n\n"
                f"{REVIEW_SCHEMA_HINT}"
            )
        else:
            # Initial planning: decompose the goal
            user_msg = (
                f"Goal: {goal}\n\n"
                f"Break this goal into tasks for your specialist agents. "
                f"Think step by step about what each agent should do.\n\n"
                f"{TASK_SCHEMA_HINT}"
            )

        messages = [
            SystemMessage(content=SYSTEM_PROMPT),
            HumanMessage(content=user_msg),
        ]

        response = await llm.ainvoke(messages, config={"tags": ["agent:orchestrator"]})
        parsed = _parse_orchestrator_response(response.content)

        # Build task assignments from parsed response
        tasks: list[TaskAssignment] = []
        for t in parsed.get("tasks", []):
            tasks.append(TaskAssignment(
                agent=t["agent"],
                task=t["task"],
                status="pending",
                result="",
            ))

        new_status = parsed.get("status", "executing")
        new_iteration = iteration + 1 if is_review else iteration

        return {
            "messages": [response],
            "plan": parsed.get("plan", prev_plan),
            "task_assignments": tasks,
            "iteration": new_iteration,
            "status": new_status,
            "current_agent": "orchestrator",
            "agent_outputs": {} if is_review else agent_outputs,
        }

    orchestrator_node.__name__ = "orchestrator"
    return orchestrator_node
