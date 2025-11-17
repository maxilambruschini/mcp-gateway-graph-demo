"""
API module for MCP Gateway workflow execution.

Provides FastAPI endpoints for:
- Discovery workflow (file upload or URL-based API discovery)
- Generation workflow (MCP tool schema generation)
- Session management and status tracking
"""

from api.server import app


__all__ = ["app"]
