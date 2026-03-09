"""Code Enigma entry point — starts the FastAPI server with uvicorn."""

import logging
import uvicorn
from ncc.config import PORT


def main():
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(name)s] %(levelname)s: %(message)s",
    )

    print(f"\n  Code Enigma — LangGraph Multi-Agent Orchestrator")
    print(f"  http://localhost:{PORT}\n")

    uvicorn.run(
        "ncc.server.app:create_app",
        factory=True,
        host="0.0.0.0",
        port=PORT,
        reload=False,
        log_level="info",
    )


if __name__ == "__main__":
    main()
