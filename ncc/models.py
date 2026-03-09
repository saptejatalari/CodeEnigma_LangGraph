"""Pydantic models for the FastAPI request/response schemas."""

from pydantic import BaseModel


class AgentConfig(BaseModel):
    """Configuration for a single agent."""
    role: str
    model: str


class StartRequest(BaseModel):
    """POST /api/start request body."""
    goal: str
    agents: list[AgentConfig]
    iterations: int = 0
    project_folder: str = ""  # Project folder for filesystem MCP
    tool_mode: str = "npx"  # "npx" or "docker"


class ModelInfo(BaseModel):
    """A single model entry."""
    id: str
    name: str
    provider: str
