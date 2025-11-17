"""
FastAPI server for MCP Gateway workflow execution.

Provides REST API endpoints for:
- Discovery workflow (file upload or URL-based API discovery)
- Generation workflow (MCP tool schema generation)
- Session management and status tracking
"""

import os
import tempfile
from contextlib import asynccontextmanager
from typing import List, Optional

from fastapi import FastAPI, File, Form, HTTPException, UploadFile, status
from fastapi.middleware.cors import CORSMiddleware
from sse_starlette.sse import EventSourceResponse

from api.models import (
    DiscoveryResponse,
    EndpointSummary,
    ErrorResponse,
    GenerationRequest,
    GenerationResponse,
    StatusResponse,
)
from api.state_manager import session_state
from api.streaming import discovery_stream, generation_stream
from utils import build_full_workflow


# Global variables for graphs (initialized in lifespan)
discovery_graph = None
generation_graph = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Manage application lifecycle with async graph initialization.

    This lifespan context manager:
    - Initializes graphs with AsyncSqliteSaver at startup
    - Ensures proper cleanup of database connections at shutdown
    """
    global discovery_graph, generation_graph

    # Startup: Initialize graphs with async checkpointer
    async with build_full_workflow() as (disc_graph, gen_graph):
        discovery_graph = disc_graph
        generation_graph = gen_graph

        yield  # Application runs here

    # Shutdown: Cleanup happens automatically via context manager


# Initialize FastAPI app with lifespan
app = FastAPI(
    title="MCP Gateway API",
    description="API for discovering and generating MCP tool schemas from API specifications",
    version="0.1.0",
    lifespan=lifespan,
)

# Add CORS middleware
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # In production, replace with specific origins
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/")
async def root():
    """Root endpoint with API information."""
    return {
        "name": "MCP Gateway API",
        "version": "0.1.0",
        "endpoints": {
            "discovery": "/api/discovery",
            "generation": "/api/generation",
            "status": "/api/status/{session_id}",
            "results": "/api/results/{session_id}",
        },
    }


@app.get("/health")
async def health():
    """Health check endpoint."""
    return {"status": "healthy"}


@app.post(
    "/api/discovery",
    response_model=DiscoveryResponse,
    responses={
        status.HTTP_400_BAD_REQUEST: {"model": ErrorResponse},
        status.HTTP_500_INTERNAL_SERVER_ERROR: {"model": ErrorResponse},
    },
)
async def discovery_endpoint(
    files: Optional[List[UploadFile]] = File(None),
    url: Optional[str] = Form(None),
    server_url: Optional[str] = Form(None),
    stream: bool = Form(False),
):
    """
    Execute the discovery workflow.

    Accepts either:
    - File upload(s): OpenAPI specs (JSON/YAML)
    - URL: Root URL to crawl for API documentation

    Returns a session_id and list of discovered endpoints.
    If stream=true, returns Server-Sent Events with progress updates.

    Args:
        files: Optional list of API specification files
        url: Optional root URL to crawl
        server_url: Optional base server URL for discovered endpoints
        stream: Whether to stream progress via SSE (default: False)

    Returns:
        DiscoveryResponse with session_id and discovered endpoints
    """
    # Validate input
    if not files and not url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Either 'files' or 'url' must be provided",
        )

    if files and url:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Provide either 'files' or 'url', not both",
        )

    # Create session
    session_id = await session_state.create_session(session_type="discovery")

    # Handle file uploads
    file_paths = None
    if files:
        file_paths = []
        for file in files:
            # Save uploaded files to temporary directory
            with tempfile.NamedTemporaryFile(
                mode="wb", delete=False, suffix=os.path.splitext(file.filename)[1]
            ) as tmp_file:
                content = await file.read()
                tmp_file.write(content)
                file_paths.append(tmp_file.name)

    # If streaming requested, return SSE response
    if stream:
        return EventSourceResponse(
            discovery_stream(
                session_id=session_id,
                discovery_graph=discovery_graph,
                files=file_paths,
                url=url,
                server_url=server_url,
            )
        )

    # Otherwise run asynchronously and return result
    try:
        await session_state.update_session(session_id, status="running")

        # Import here to avoid circular dependency
        from discovery.runners import run_discovery_from_files, run_discovery_from_url

        if file_paths:
            final_state = await run_discovery_from_files(
                discovery_graph, file_paths, server_url=server_url
            )
        else:
            final_state = await run_discovery_from_url(discovery_graph, url, server_url=server_url)

        # Extract results
        discovery_data = final_state.values.get("discovery", {})
        endpoints_normalized = discovery_data.get("endpoints_normalized", [])

        # Update session
        await session_state.update_session(
            session_id,
            status="completed",
            discovery_data={
                "endpoints_normalized": endpoints_normalized,
                "catalog": discovery_data.get("catalog", {}),
            },
        )

        # Build response
        endpoints_summary = [
            EndpointSummary(
                id=ep["id"],
                method=ep["method"],
                path=ep["path"],
                server=ep["server"],
                description=ep.get("description", ""),
                source=ep.get("source", "unknown"),
            )
            for ep in endpoints_normalized
        ]

        return DiscoveryResponse(
            session_id=session_id,
            status="completed",
            total_endpoints=len(endpoints_summary),
            endpoints=endpoints_summary,
            message=f"Discovery completed. Found {len(endpoints_summary)} endpoints.",
        )

    except Exception as e:
        await session_state.update_session(session_id, status="error", error=str(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))

    finally:
        # Clean up temporary files
        if file_paths:
            for path in file_paths:
                try:
                    os.unlink(path)
                except Exception:
                    pass


@app.post(
    "/api/generation",
    response_model=GenerationResponse,
    responses={
        status.HTTP_400_BAD_REQUEST: {"model": ErrorResponse},
        status.HTTP_404_NOT_FOUND: {"model": ErrorResponse},
        status.HTTP_500_INTERNAL_SERVER_ERROR: {"model": ErrorResponse},
    },
)
async def generation_endpoint(
    request: GenerationRequest,
    stream: bool = False,
):
    """
    Execute the generation workflow.

    Takes a session_id from a completed discovery workflow and a list of
    selected endpoint IDs. Generates MCP tool schemas for the selected endpoints.

    If stream=true, returns Server-Sent Events with progress updates.

    Args:
        request: GenerationRequest with session_id and selected_endpoint_ids
        stream: Whether to stream progress via SSE (default: False)

    Returns:
        GenerationResponse with generated tools
    """
    # Validate session exists
    session = await session_state.get_session(request.session_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session not found: {request.session_id}",
        )

    # Validate discovery data exists
    discovery_data = await session_state.get_discovery_data(request.session_id)
    if not discovery_data:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="No discovery data found for this session. Run discovery first.",
        )

    # If streaming requested, return SSE response
    if stream:
        return EventSourceResponse(
            generation_stream(
                session_id=request.session_id,
                generation_graph=generation_graph,
                selected_endpoint_ids=request.selected_endpoint_ids,
                vendor=request.vendor,
            )
        )

    # Otherwise run asynchronously and return result
    try:
        await session_state.update_session(request.session_id, status="running")

        # Import here to avoid circular dependency
        from generation.runners import run_generation

        endpoints = discovery_data.get("endpoints_normalized", [])
        server_url = endpoints[0].get("server", "https://api.example.com/v1") if endpoints else None

        final_state = await run_generation(
            generation_graph,
            selected_ids=request.selected_endpoint_ids,
            endpoints=endpoints,
            vendor=request.vendor,
            server_url=server_url,
        )

        # Extract results
        generation_data = final_state.values.get("generation", {})
        tools = generation_data.get("tools", [])

        # Update session
        await session_state.update_session(
            request.session_id,
            status="completed",
            generation_data={"tools": tools, "errors": generation_data.get("errors", [])},
        )

        return GenerationResponse(
            session_id=request.session_id,
            status="completed",
            total_tools=len(tools),
            tools=tools,
            message=f"Generation completed. Created {len(tools)} tools.",
        )

    except Exception as e:
        await session_state.update_session(request.session_id, status="error", error=str(e))
        raise HTTPException(status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail=str(e))


@app.get(
    "/api/status/{session_id}",
    response_model=StatusResponse,
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
)
async def get_status(session_id: str):
    """
    Get the current status of a workflow session.

    Args:
        session_id: The session identifier

    Returns:
        StatusResponse with current session status
    """
    session = await session_state.get_session(session_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session not found: {session_id}",
        )

    return StatusResponse(
        session_id=session["session_id"],
        session_type=session["type"],
        status=session["status"],
        created_at=session["created_at"],
        updated_at=session["updated_at"],
        error=session.get("error"),
    )


@app.get(
    "/api/results/{session_id}",
    responses={status.HTTP_404_NOT_FOUND: {"model": ErrorResponse}},
)
async def get_results(session_id: str):
    """
    Get the completed results from a workflow session.

    Returns either discovery endpoints or generated tools depending on session type.

    Args:
        session_id: The session identifier

    Returns:
        Discovery endpoints or generated tools
    """
    session = await session_state.get_session(session_id)
    if not session:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Session not found: {session_id}",
        )

    if session["status"] != "completed":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Session is not completed. Current status: {session['status']}",
        )

    # Return appropriate results based on session type
    if session["type"] == "discovery":
        discovery_data = session.get("discovery_data", {})
        endpoints = discovery_data.get("endpoints_normalized", [])
        return {
            "session_id": session_id,
            "type": "discovery",
            "total_endpoints": len(endpoints),
            "endpoints": endpoints,
            "catalog": discovery_data.get("catalog", {}),
        }
    else:  # generation
        generation_data = session.get("generation_data", {})
        tools = generation_data.get("tools", [])
        return {
            "session_id": session_id,
            "type": "generation",
            "total_tools": len(tools),
            "tools": tools,
            "errors": generation_data.get("errors", []),
        }


if __name__ == "__main__":
    import uvicorn

    uvicorn.run(app, host="0.0.0.0", port=8000)
