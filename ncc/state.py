"""LangGraph state schema for the multi-agent orchestrator."""

from typing import Annotated, TypedDict
from langchain_core.messages import AnyMessage
from langgraph.graph.message import add_messages


class TaskAssignment(TypedDict):
    """A single task assigned to a specialist agent."""
    agent: str      # "researcher" | "builder" | "tester" | "planner"
    task: str       # Description of what to do
    status: str     # "pending" | "in_progress" | "completed" | "failed"
    result: str     # Output from the agent


class AgentState(TypedDict):
    """
    Shared state flowing through the LangGraph.

    The `messages` field uses the `add_messages` reducer so each node
    can append without overwriting previous messages.
    """
    messages: Annotated[list[AnyMessage], add_messages]
    goal: str                                   # The user's original goal
    plan: str                                   # Orchestrator's decomposition plan
    task_assignments: list[TaskAssignment]       # Current round of tasks
    iteration: int                              # Current iteration (0-based)
    max_iterations: int                         # Total iterations requested
    agent_outputs: dict[str, str]               # agent_name -> latest output
    current_agent: str                          # Which specialist is executing
    status: str                                 # "planning" | "executing" | "reviewing" | "complete"
