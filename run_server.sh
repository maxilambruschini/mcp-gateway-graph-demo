#!/bin/bash

# Run the MCP Gateway FastAPI server

echo "Starting MCP Gateway API server..."
echo "Server will be available at: http://localhost:8000"
echo "API documentation at: http://localhost:8000/docs"
echo ""

uv run uvicorn api.server:app --reload --host 0.0.0.0 --port 8002
