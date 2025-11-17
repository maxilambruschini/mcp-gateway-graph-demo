"""
Pydantic models for API request/response schemas.
"""

from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


# Request Models


class DiscoveryRequest(BaseModel):
    """Request model for discovery endpoint."""

    url: Optional[str] = Field(
        None, description="Root URL to crawl for API documentation"
    )
    server_url: Optional[str] = Field(
        None,
        description="Base server URL for discovered endpoints (e.g., https://api.example.com/v1)",
    )

    class Config:
        json_schema_extra = {
            "example": {
                "url": "https://api.example.com/docs",
                "server_url": "https://api.example.com/v1",
            }
        }


class GenerationRequest(BaseModel):
    """Request model for generation endpoint."""

    session_id: str = Field(..., description="Session ID from discovery workflow")
    selected_endpoint_ids: List[str] = Field(
        ...,
        description="List of endpoint IDs to generate tools for",
        min_length=1,
    )
    vendor: Optional[str] = Field(
        None,
        description="Vendor name for tool naming (default: extracted from endpoints)",
    )

    class Config:
        json_schema_extra = {
            "example": {
                "session_id": "123e4567-e89b-12d3-a456-426614174000",
                "selected_endpoint_ids": ["abc123def456", "def456ghi789"],
                "vendor": "example",
            }
        }


# Response Models


class EndpointSummary(BaseModel):
    """Summary of a discovered endpoint."""

    id: str = Field(..., description="Unique endpoint identifier")
    method: str = Field(..., description="HTTP method (GET, POST, etc.)")
    path: str = Field(..., description="API path")
    server: str = Field(..., description="Server URL")
    description: str = Field(..., description="Endpoint description")
    source: str = Field(..., description="Discovery source (openapi, llm, regex)")

    class Config:
        json_schema_extra = {
            "example": {
                "id": "abc123def456",
                "method": "POST",
                "path": "/flights/search",
                "server": "https://api.example.com/v1",
                "description": "Search for available flights",
                "source": "openapi",
            }
        }


class DiscoveryResponse(BaseModel):
    """Response model for discovery endpoint."""

    session_id: str = Field(..., description="Unique session identifier")
    status: str = Field(..., description="Current status (running, completed, error)")
    total_endpoints: int = Field(..., description="Total number of discovered endpoints")
    endpoints: List[EndpointSummary] = Field(
        ..., description="List of discovered endpoints"
    )
    message: str = Field(..., description="Status message")

    class Config:
        json_schema_extra = {
            "example": {
                "session_id": "123e4567-e89b-12d3-a456-426614174000",
                "status": "completed",
                "total_endpoints": 5,
                "endpoints": [
                    {
                        "id": "abc123def456",
                        "method": "POST",
                        "path": "/flights/search",
                        "server": "https://api.example.com/v1",
                        "description": "Search for available flights",
                        "source": "openapi",
                    }
                ],
                "message": "Discovery completed successfully",
            }
        }


class GenerationResponse(BaseModel):
    """Response model for generation endpoint."""

    session_id: str = Field(..., description="Session identifier")
    status: str = Field(..., description="Current status (running, completed, error)")
    total_tools: int = Field(..., description="Number of tools generated")
    tools: List[Dict[str, Any]] = Field(..., description="Generated MCP tools")
    message: str = Field(..., description="Status message")

    class Config:
        json_schema_extra = {
            "example": {
                "session_id": "123e4567-e89b-12d3-a456-426614174000",
                "status": "completed",
                "total_tools": 2,
                "tools": [
                    {
                        "name": "EXAMPLE__FLIGHTS__SEARCH",
                        "display_name": "Search Flights",
                        "description": "Search for available flights",
                        "tags": ["example", "flights", "v1", "post"],
                    }
                ],
                "message": "Generation completed successfully",
            }
        }


class StatusResponse(BaseModel):
    """Response model for status endpoint."""

    session_id: str = Field(..., description="Session identifier")
    session_type: str = Field(..., description="Type of session (discovery or generation)")
    status: str = Field(
        ..., description="Current status (pending, running, completed, error)"
    )
    created_at: str = Field(..., description="Session creation timestamp (ISO format)")
    updated_at: str = Field(..., description="Last update timestamp (ISO format)")
    error: Optional[str] = Field(None, description="Error message if status is 'error'")

    class Config:
        json_schema_extra = {
            "example": {
                "session_id": "123e4567-e89b-12d3-a456-426614174000",
                "session_type": "discovery",
                "status": "completed",
                "created_at": "2025-01-15T10:30:00",
                "updated_at": "2025-01-15T10:32:15",
                "error": None,
            }
        }


class ErrorResponse(BaseModel):
    """Response model for errors."""

    error: str = Field(..., description="Error message")
    detail: Optional[str] = Field(None, description="Detailed error information")

    class Config:
        json_schema_extra = {
            "example": {
                "error": "Session not found",
                "detail": "No session exists with ID: 123e4567-e89b-12d3-a456-426614174000",
            }
        }
