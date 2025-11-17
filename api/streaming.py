"""
Server-Sent Events (SSE) streaming for workflow execution.
"""

import json
from typing import Any, AsyncGenerator, List, Optional

from api.state_manager import session_state


# Node name to user-friendly message mapping
DISCOVERY_NODE_MESSAGES = {
    "classify_input": "Classifying input type...",
    "parse_files": "Parsing API specification files...",
    "discover_from_web": "Crawling website for API documentation...",
    "endpoint_extractor": "Extracting API endpoints...",
    "normalize_and_dedup": "Normalizing and deduplicating endpoints...",
    "summarize_for_ui": "Generating endpoint summary...",
}

GENERATION_NODE_MESSAGES = {
    "plan_work": "Planning generation tasks...",
    "schema_synthesis": "Generating JSON schemas for endpoints...",
    "compose_tool": "Composing MCP tool definitions...",
    "validate": "Validating generated tools...",
    "aggregate_tools": "Aggregating tool definitions...",
    "finalize": "Finalizing output...",
}


async def discovery_stream(
    session_id: str,
    discovery_graph: Any,
    files: Optional[List[str]] = None,
    url: Optional[str] = None,
    server_url: Optional[str] = None,
) -> AsyncGenerator[str, None]:
    """
    Run discovery workflow and stream progress via SSE.

    Args:
        session_id: Unique session identifier
        discovery_graph: Compiled discovery graph
        files: List of file paths for file-based discovery
        url: Root URL for web-based discovery
        server_url: Base server URL for discovered endpoints

    Yields:
        SSE formatted event strings
    """
    try:
        # Update session status to running
        await session_state.update_session(session_id, status="running")
        yield f"data: {json.dumps({'event': 'status', 'status': 'running', 'message': 'Starting discovery workflow...'})}\n\n"

        # Prepare discovery input
        if files:
            discovery_input = {
                "input": {"files": files, "server_url": server_url},
                "discovery": {},
            }
        else:
            discovery_input = {
                "input": {"root_url": url, "server_url": server_url},
                "discovery": {},
            }

        config = {"configurable": {"thread_id": session_id}}

        # Stream real-time events from the graph
        async for event in discovery_graph.astream(discovery_input, config):
            # Extract node name from event
            node_name = list(event.keys())[0] if event else "unknown"
            message = DISCOVERY_NODE_MESSAGES.get(
                node_name, f"Processing {node_name}..."
            )

            # Emit progress event
            yield f"data: {json.dumps({'event': 'progress', 'node': node_name, 'message': message})}\n\n"

        # Get final state
        final_state = await discovery_graph.aget_state(config)
        discovery_data = final_state.values.get("discovery", {})
        endpoints_normalized = discovery_data.get("endpoints_normalized", [])
        catalog = discovery_data.get("catalog", {})

        # Update session with results
        await session_state.update_session(
            session_id,
            status="completed",
            discovery_data={
                "endpoints_normalized": endpoints_normalized,
                "catalog": catalog,
            },
        )

        # Send completion event with endpoint summary
        total_endpoints = len(endpoints_normalized)
        yield f"data: {json.dumps({'event': 'status', 'status': 'completed', 'message': f'Discovery completed. Found {total_endpoints} endpoints.'})}\n\n"

        # Send endpoints data
        endpoints_summary = [
            {
                "id": ep["id"],
                "method": ep["method"],
                "path": ep["path"],
                "server": ep["server"],
                "description": ep.get("description", ""),
                "source": ep.get("source", "unknown"),
            }
            for ep in endpoints_normalized
        ]
        yield f"data: {json.dumps({'event': 'endpoints', 'total': total_endpoints, 'endpoints': endpoints_summary})}\n\n"

    except Exception as e:
        await session_state.update_session(session_id, status="error", error=str(e))
        yield f"data: {json.dumps({'event': 'error', 'message': str(e)})}\n\n"


async def generation_stream(
    session_id: str,
    generation_graph: Any,
    selected_endpoint_ids: List[str],
    vendor: Optional[str] = None,
) -> AsyncGenerator[str, None]:
    """
    Run generation workflow and stream progress via SSE.

    Args:
        session_id: Unique session identifier
        generation_graph: Compiled generation graph
        selected_endpoint_ids: List of endpoint IDs to generate tools for
        vendor: Optional vendor name for tool naming

    Yields:
        SSE formatted event strings
    """
    try:
        # Get discovery data from session
        discovery_data = await session_state.get_discovery_data(session_id)
        if not discovery_data:
            yield f"data: {json.dumps({'event': 'error', 'message': 'No discovery data found for session'})}\n\n"
            return

        endpoints = discovery_data.get("endpoints_normalized", [])
        if not endpoints:
            yield f"data: {json.dumps({'event': 'error', 'message': 'No endpoints found in discovery data'})}\n\n"
            return

        # Update session status to running
        await session_state.update_session(session_id, status="running")
        yield f"data: {json.dumps({'event': 'status', 'status': 'running', 'message': 'Starting generation workflow...'})}\n\n"

        # Determine server_url from endpoints
        server_url = endpoints[0].get("server", "https://api.example.com/v1")

        # Prepare generation input
        generation_input = {
            "selection": {
                "endpoint_ids": selected_endpoint_ids,
                "endpoints": endpoints,
                "vendor": vendor,
                "server_url": server_url,
            },
            "generation": {},
        }

        config = {"configurable": {"thread_id": f"{session_id}-gen"}}

        # Stream real-time events from the graph
        async for event in generation_graph.astream(generation_input, config):
            # Extract node name from event
            node_name = list(event.keys())[0] if event else "unknown"
            message = GENERATION_NODE_MESSAGES.get(
                node_name, f"Processing {node_name}..."
            )

            # Emit progress event
            yield f"data: {json.dumps({'event': 'progress', 'node': node_name, 'message': message})}\n\n"

        # Get final state
        final_state = await generation_graph.aget_state(config)
        generation_data = final_state.values.get("generation", {})
        tools = generation_data.get("tools", [])
        errors = generation_data.get("errors", [])

        # Update session with results
        await session_state.update_session(
            session_id,
            status="completed",
            generation_data={"tools": tools, "errors": errors},
        )

        # Send completion event
        total_tools = len(tools)
        yield f"data: {json.dumps({'event': 'status', 'status': 'completed', 'message': f'Generation completed. Created {total_tools} tools.'})}\n\n"

        # Send tools data
        yield f"data: {json.dumps({'event': 'tools', 'total': total_tools, 'tools': tools})}\n\n"

        # Send error information if any
        if errors:
            yield f"data: {json.dumps({'event': 'errors', 'errors': errors})}\n\n"

    except Exception as e:
        await session_state.update_session(session_id, status="error", error=str(e))
        yield f"data: {json.dumps({'event': 'error', 'message': str(e)})}\n\n"
