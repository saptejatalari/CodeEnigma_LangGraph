"""FastAPI application assembly."""

from __future__ import annotations

import logging
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles
from fastapi.middleware.cors import CORSMiddleware

from ncc.server.routes import router as api_router
from ncc.server.sse import sse_router
from ncc.config import PROJECT_ROOT, LOGS_DIR, TASKS_DIR, MESSAGES_DIR, MEMORY_DIR, PROJECTS_DIR

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Startup and shutdown lifecycle."""
    # Ensure runtime directories exist
    for d in [LOGS_DIR, TASKS_DIR, MESSAGES_DIR, MEMORY_DIR, PROJECTS_DIR]:
        d.mkdir(parents=True, exist_ok=True)

    logger.info("Code Enigma server starting up")

    # Optionally preload MCP tools at startup for faster first session
    # (commented out to avoid slow startup if MCP servers aren't ready)
    # from ncc.graph.tools import preload_all_tools
    # await preload_all_tools()

    yield

    # Shutdown: cleanup MCP connections
    from ncc.graph.tools import cleanup_all
    await cleanup_all()
    logger.info("Code Enigma server shut down")


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(
        title="Code Enigma",
        description="LangGraph multi-agent orchestrator with Ollama + MCP",
        version="0.1.0",
        lifespan=lifespan,
    )

    # CORS
    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_methods=["*"],
        allow_headers=["*"],
    )

    # API routes
    app.include_router(api_router, prefix="/api")

    # SSE endpoint (no prefix — /events)
    app.include_router(sse_router)

    # Serve dashboard static files
    public_dir = PROJECT_ROOT / "public"
    if public_dir.exists():
        app.mount("/", StaticFiles(directory=str(public_dir), html=True), name="static")
    else:
        logger.warning("Public directory not found: %s", public_dir)

    return app
