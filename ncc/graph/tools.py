"""MCP client initialization — loads MCP tools per agent role."""

from __future__ import annotations

import asyncio
import logging
from langchain_mcp_adapters.client import MultiServerMCPClient
from ncc.config import MCP_CONFIGS

logger = logging.getLogger(__name__)

# Cache: role -> list of LangChain tools (populated once per server lifetime)
_tool_cache: dict[str, list] = {}
# Active MCP clients (kept alive so connections stay open)
_active_clients: dict[str, MultiServerMCPClient] = {}


async def get_agent_tools(role: str, config_override: dict | None = None) -> list:
    """
    Initialize MCP clients for a given role and return their tools.

    Each MCP server is loaded individually so that one failing server
    does not prevent the other servers for the same role from loading.

    Tools are cached so connections are only established once.
    Call `cleanup_all()` to shut them down.

    Args:
        role: The agent role name.
        config_override: Optional full MCP configs dict (all roles).
                         If provided, uses this instead of the default MCP_CONFIGS.
    """
    if role in _tool_cache:
        return _tool_cache[role]

    configs = config_override or MCP_CONFIGS
    role_config = configs.get(role, {})
    if not role_config:
        logger.warning("No MCP config found for role '%s'", role)
        _tool_cache[role] = []
        return []

    all_tools = []

    # Load each MCP server individually for resilience
    for server_name, server_config in role_config.items():
        cache_key = f"{role}:{server_name}"
        transport = server_config.get("transport", "stdio")

        if transport == "sse":
            url = server_config.get("url", "?")
            logger.info("Connecting to MCP server '%s' for %s via SSE (%s)...",
                        server_name, role, url)
        else:
            cmd = server_config.get("command", "?")
            args = " ".join(server_config.get("args", []))
            logger.info("Spawning MCP server '%s' for %s via stdio (%s %s)...",
                        server_name, role, cmd, args)

        # Implement retry loop for robust connection (especially for Docker restarts)
        max_retries = 3
        for attempt in range(max_retries):
            try:
                # Reuse existing client if available
                if cache_key in _active_clients:
                    client = _active_clients[cache_key]
                    logger.info("Reusing existing MCP client '%s' for %s", server_name, role)
                else:
                    client = MultiServerMCPClient({server_name: server_config})
                    # CRITICAL: Enter the async context manager to start MCP connections.
                    # Without this, stdio subprocesses never spawn and SSE never connects,
                    # so get_tools() would return an empty list silently.
                    await client.__aenter__()
                    _active_clients[cache_key] = client

                tools = client.get_tools()
                all_tools.extend(tools)

                tool_names = [t.name for t in tools]
                logger.info("Loaded %d MCP tools for %s/%s: %s",
                            len(tools), role, server_name, tool_names)
                break  # Success

            except BaseException as e:
                # Clear broken client so it gets recreated on next attempt
                broken = _active_clients.pop(cache_key, None)
                if broken is not None:
                    try:
                        await broken.__aexit__(None, None, None)
                    except Exception:
                        pass

                if attempt < max_retries - 1:
                    delay = 2 ** attempt
                    logger.warning("Attempt %d/%d failed for %s/%s: %s. Retrying in %ds...",
                                   attempt + 1, max_retries, role, server_name, e, delay)
                    await asyncio.sleep(delay)
                else:
                    error_msg = str(e)
                    if hasattr(e, "exceptions"):
                        subs = [f"{type(sub).__name__}: {sub}" for sub in getattr(e, "exceptions", [])]
                        error_msg = "TaskGroup errors: " + " | ".join(subs)

                    logger.error("Failed to load MCP server '%s' for %s after %d attempts: %s",
                                 server_name, role, max_retries, error_msg, exc_info=True)
        # end retry loop

    _tool_cache[role] = all_tools
    if all_tools:
        logger.info("Total %d MCP tools loaded for %s: %s",
                     len(all_tools), role, [t.name for t in all_tools])
    else:
        logger.warning("No MCP tools loaded for %s — agent will operate without tools", role)
    return all_tools


async def preload_all_tools() -> dict[str, list]:
    """Load MCP tools for all roles at startup. Returns role -> tools mapping."""
    from ncc.config import AGENT_ROLES
    result = {}
    for role in AGENT_ROLES:
        result[role] = await get_agent_tools(role)
    return result


async def cleanup_all():
    """Shut down all MCP client connections gracefully."""
    for key, client in list(_active_clients.items()):
        try:
            await client.__aexit__(None, None, None)
            logger.info("Closed MCP client: %s", key)
        except BaseException as e:
            logger.warning("Error closing MCP client for %s: %s", key, e)
    _active_clients.clear()
    _tool_cache.clear()
    logger.info("All MCP clients cleaned up")
