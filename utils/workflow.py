"""Workflow utilities for combining Discovery and Generation graphs.

This module provides:
- build_full_workflow(): Async context manager that combines both graphs with checkpointing
"""

from contextlib import asynccontextmanager

from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

from discovery import build_discovery_graph
from generation import build_generation_graph


@asynccontextmanager
async def build_full_workflow():
    """Build complete workflow with both Discovery and Generation graphs.

    This async context manager:
    - Creates an in-memory SQLite connection for checkpointing
    - Builds both graphs with AsyncSqliteSaver for state persistence
    - Ensures proper cleanup of database connections

    Yields:
        Tuple of (discovery_graph, generation_graph) compiled workflows

    Example:
        async with build_full_workflow() as (discovery_graph, generation_graph):
            # Use the graphs here
            pass
    """
    # Initialize async checkpointer with proper context management
    async with AsyncSqliteSaver.from_conn_string(":memory:") as checkpointer:
        # Build both graphs
        discovery_graph = build_discovery_graph().compile(checkpointer=checkpointer)
        generation_graph = build_generation_graph().compile(checkpointer=checkpointer)

        yield discovery_graph, generation_graph
