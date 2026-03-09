"""Agent role definitions, MCP server configs, and constants."""

from pathlib import Path

PORT = 3456
PROJECT_ROOT = Path(__file__).resolve().parent.parent
SHARED_DIR = PROJECT_ROOT / "shared"
LOGS_DIR = SHARED_DIR / "logs"
TASKS_DIR = SHARED_DIR / "tasks"
MESSAGES_DIR = SHARED_DIR / "messages"
MEMORY_DIR = SHARED_DIR / "memory"
PROJECTS_DIR = SHARED_DIR / "projects"
AGENTS_DIR = Path(__file__).resolve().parent / "agents"

# Ensure runtime directories exist
for d in [LOGS_DIR, TASKS_DIR, MESSAGES_DIR, MEMORY_DIR, PROJECTS_DIR]:
    d.mkdir(parents=True, exist_ok=True)


# ── Agent Role Definitions ───────────────────────────────────────────

AGENT_ROLES = {
    "orchestrator": {
        "label": "Orchestrator",
        "letter": "O",
        "mcpTools": ["sequential-thinking"],
        "metaphor": "Brain — plans, delegates, synthesizes",
    },
    "researcher": {
        "label": "Researcher",
        "letter": "R",
        "mcpTools": ["fetch", "searxng"],
        "metaphor": "Fast reading — web research, doc lookup",
    },
    "builder": {
        "label": "Builder",
        "letter": "B",
        "mcpTools": ["filesystem", "git"],
        "metaphor": "Desk drawer — code writing, file management, VCS",
    },
    "tester": {
        "label": "Tester",
        "letter": "T",
        "mcpTools": ["playwright"],
        "metaphor": "Eyes + hands — browser testing, UI verification",
    },
    "planner": {
        "label": "Planner",
        "letter": "P",
        "mcpTools": ["memory", "filesystem"],
        "metaphor": "Long-term recall — planning, context, documentation",
    },
}


# ── MCP Server Configurations (per agent role) ──────────────────────

def _normalize_path(p: Path | str) -> str:
    """Normalize path for MCP server args — use forward slashes for cross-platform compat."""
    return str(Path(p).resolve()).replace("\\", "/")


MCP_CONFIGS: dict[str, dict] = {
    "orchestrator": {
        "sequential-thinking": {
            "command": "npx",
            "args": ["-y", "@modelcontextprotocol/server-sequential-thinking"],
            "transport": "stdio",
        },
    },
    "researcher": {
        "fetch": {
            "command": "npx",
            "args": ["-y", "mcp-server-fetch-typescript"],
            "transport": "stdio",
        },
        "searxng": {
            "command": "npx",
            "args": ["-y", "mcp-searxng"],
            "transport": "stdio",
            "env": {"SEARXNG_URL": "http://localhost:8888"},
        },
    },
    "builder": {
        "filesystem": {
            "command": "npx",
            "args": [
                "-y",
                "@modelcontextprotocol/server-filesystem",
                _normalize_path(PROJECT_ROOT),
            ],
            "transport": "stdio",
        },
        "git": {
            "command": "npx",
            "args": ["-y", "mcp-git"],
            "transport": "stdio",
        },
    },
    "tester": {
        "playwright": {
            "command": "npx",
            "args": ["-y", "@playwright/mcp"],
            "transport": "stdio",
        },
    },
    "planner": {
        "memory": {
            "command": "npx",
            "args": ["-y", "@modelcontextprotocol/server-memory"],
            "transport": "stdio",
            "env": {"MEMORY_FILE_PATH": _normalize_path(MEMORY_DIR / "planner-memory.json")},
        },
        "filesystem": {
            "command": "npx",
            "args": [
                "-y",
                "@modelcontextprotocol/server-filesystem",
                _normalize_path(SHARED_DIR),
            ],
            "transport": "stdio",
        },
    },
}


# ── Docker SSE MCP Configs (connect to docker-compose containers) ────

DOCKER_MCP_CONFIGS: dict[str, dict] = {
    "orchestrator": {
        "sequential-thinking": {
            "url": "http://localhost:8010/sse",
            "transport": "sse",
        },
    },
    "researcher": {
        "fetch": {
            "url": "http://localhost:8011/sse",
            "transport": "sse",
        },
    },
    "builder": {
        "filesystem": {
            "url": "http://localhost:8012/sse",
            "transport": "sse",
        },
        "git": {
            "url": "http://localhost:8013/sse",
            "transport": "sse",
        },
    },
    "tester": {
        "playwright": {
            "url": "http://localhost:8014/sse",
            "transport": "sse",
        },
    },
    "planner": {
        "memory": {
            "url": "http://localhost:8015/sse",
            "transport": "sse",
        },
        "filesystem": {
            "url": "http://localhost:8012/sse",
            "transport": "sse",
        },
    },
}


# ── Default Ollama Model Priority ────────────────────────────────────

OLLAMA_MODEL_PRIORITY = [
    "qwen3-coder",
    "qwen3.5",
    "glm-4.7-flash",
    "devstral",
    "llama4",
    "mistral",
]


def get_mcp_configs(project_folder: str = "", tool_mode: str = "npx") -> dict[str, dict]:
    """Return MCP configs, optionally overriding filesystem paths with project_folder.

    Args:
        project_folder: Optional project folder path for filesystem MCP tools.
        tool_mode: "npx" for local stdio or "docker" for Docker SSE containers.
    """
    import copy

    if tool_mode == "docker":
        configs = copy.deepcopy(DOCKER_MCP_CONFIGS)
        # For Docker, the project folder is mounted as a volume via docker-compose.
        # No args to change — the container already mounts PROJECT_FOLDER=/workspace.
        return configs

    # npx mode
    configs = copy.deepcopy(MCP_CONFIGS)
    if project_folder:
        normalized = _normalize_path(project_folder)
        # Builder: point filesystem at the project folder
        if "builder" in configs and "filesystem" in configs["builder"]:
            configs["builder"]["filesystem"]["args"] = [
                "-y", "@modelcontextprotocol/server-filesystem", normalized
            ]
        # Planner: also point filesystem at the project folder
        if "planner" in configs and "filesystem" in configs["planner"]:
            configs["planner"]["filesystem"]["args"] = [
                "-y", "@modelcontextprotocol/server-filesystem", normalized
            ]
    return configs

