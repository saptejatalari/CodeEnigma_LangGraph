"""Conditional edge routing functions for the LangGraph."""

from __future__ import annotations
from typing import Literal
from langgraph.graph import END
from ncc.state import AgentState

SPECIALIST_ROLES = ("researcher", "builder", "tester", "planner")


def route_to_agent(state: AgentState) -> str:
    """
    After the orchestrator plans/reviews, dispatch to the first pending
    specialist agent — or END if the session is complete.
    """
    if state.get("status") == "complete":
        return END

    for task in state.get("task_assignments", []):
        if task["status"] == "pending":
            agent = task["agent"]
            if agent in SPECIALIST_ROLES:
                return agent

    # No pending tasks — end the session.
    return END


def should_continue(state: AgentState) -> str:
    """
    After collecting a specialist's result, decide what to do next:
    - If more pending tasks exist in this round → route to the next agent
    - If all tasks done and iterations remain → route to orchestrator (review)
    - If all iterations done → END
    """
    for task in state.get("task_assignments", []):
        if task["status"] == "pending":
            agent = task["agent"]
            if agent in SPECIALIST_ROLES:
                return agent

    # All tasks in this round are complete
    iteration = state.get("iteration", 0)
    max_iterations = state.get("max_iterations", 0)

    if iteration < max_iterations:
        return "orchestrator"

    return END
