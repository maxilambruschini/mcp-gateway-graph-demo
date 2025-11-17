# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Project Overview

**MCP Gateway: Discovery + Generation LangGraph Workflows**

This project implements two composable LangGraph workflows for the MCP Gateway platform:

1. **DiscoveryGraph** - Discovers API endpoints from uploaded specs or documentation URLs
2. **GenerationGraph** - Generates JSON Draft-07 compliant MCP tool definitions

The system uses LangGraph for workflow orchestration, LangChain for LLM operations, and includes human-in-the-loop interrupt handling for endpoint selection in the Discovery Graph.

## Project Structure

The project is organized as a modular Python application:

```
mcp-gateway-graph-demo/
├── config.py                    # Configuration, LLM setup, constants
├── main.py                      # CLI entry point (using Click)
├── run_server.sh                # Script to launch the FastAPI server
├── api/
│   ├── __init__.py
│   ├── server.py                # FastAPI application with all endpoints
│   ├── models.py                # Pydantic request/response schemas
│   ├── state_manager.py         # In-memory session state management
│   └── streaming.py             # SSE streaming for workflow execution
├── models/
│   ├── __init__.py
│   └── schemas.py              # State schemas, Pydantic models
├── discovery/
│   ├── __init__.py
│   ├── nodes.py                # 6 discovery node functions
│   ├── helpers.py              # OpenAPI parsing, LLM extraction, web crawling
│   ├── runners.py              # Discovery runner functions
│   └── graph.py                # build_discovery_graph()
├── generation/
│   ├── __init__.py
│   ├── nodes.py                # 7 generation node functions
│   ├── helpers.py              # Schema enhancement, vendor extraction, validation
│   └── graph.py                # build_generation_graph()
├── utils/
│   ├── __init__.py
│   └── workflow.py             # build_full_workflow(), checkpointing
├── tests/
│   ├── __init__.py
│   ├── test_data.py            # Mock OpenAPI spec generation
│   └── test_workflow.py        # Full workflow test
└── graph-demo.ipynb            # Original notebook (reference only)
```

## Development Setup

This project uses **uv** for Python package management with Python 3.12+.

### Install Dependencies
```bash
uv sync
```

### Run the CLI
```bash
# Show help
uv run python main.py --help

# Run with OpenAPI spec file
uv run python main.py --files api_spec.json --output tools.json

# Run with multiple files
uv run python main.py --files spec1.json --files spec2.yaml

# Run with URL
uv run python main.py --url https://api.example.com/docs --output tools.json

# Run example workflow
uv run python main.py --example

# Auto-approve mode (non-interactive)
uv run python main.py --files api_spec.json --auto-approve --output tools.json
```

### Run Tests
```bash
uv run python tests/test_workflow.py
```

### Work with the Jupyter Notebook
The original implementation is preserved in `graph-demo.ipynb` for reference. The production code is now in the modular Python files. Use Jupyter or VS Code's notebook interface to explore the notebook.

### Run the FastAPI Server
The project includes a REST API server for executing workflows programmatically:

```bash
# Start the server (auto-reloads on code changes)
./run_server.sh

# Or manually with uvicorn
uv run uvicorn api.server:app --reload --host 0.0.0.0 --port 8000
```

Server will be available at:
- **API Base**: http://localhost:8000
- **Interactive Docs**: http://localhost:8000/docs
- **OpenAPI Spec**: http://localhost:8000/openapi.json

**Note**: The server uses FastAPI's lifespan context manager to initialize graphs with AsyncSqliteSaver at startup. This ensures proper async support and resource management for all API endpoints.

## API Usage

The FastAPI server provides REST endpoints for both workflows with streaming support via Server-Sent Events (SSE).

### Discovery Endpoint

**POST `/api/discovery`**

Discovers API endpoints from uploaded files or a documentation URL.

**Request (File Upload):**
```bash
curl -X POST "http://localhost:8000/api/discovery?stream=false" \
  -F "files=@api_spec.json" \
  -F "server_url=https://api.example.com/v1"
```

**Request (URL-based):**
```bash
curl -X POST "http://localhost:8000/api/discovery?stream=false" \
  -F "url=https://api.example.com/docs" \
  -F "server_url=https://api.example.com/v1"
```

**Response:**
```json
{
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
      "source": "openapi"
    }
  ],
  "message": "Discovery completed. Found 5 endpoints."
}
```

**With Streaming (SSE):**
```bash
curl -N "http://localhost:8000/api/discovery?stream=true" \
  -F "files=@api_spec.json" \
  -F "server_url=https://api.example.com/v1"
```

Streaming events:
```
data: {"event": "status", "status": "running", "message": "Starting discovery workflow..."}

data: {"event": "progress", "node": "classify_input", "message": "Classifying input type..."}

data: {"event": "progress", "node": "parse_files", "message": "Parsing API specification files..."}

data: {"event": "status", "status": "completed", "message": "Discovery completed. Found 5 endpoints."}

data: {"event": "endpoints", "total": 5, "endpoints": [...]}
```

### Generation Endpoint

**POST `/api/generation`**

Generates MCP tool schemas for selected endpoints from a discovery session.

**Request:**
```bash
curl -X POST "http://localhost:8000/api/generation?stream=false" \
  -H "Content-Type: application/json" \
  -d '{
    "session_id": "123e4567-e89b-12d3-a456-426614174000",
    "selected_endpoint_ids": ["abc123def456", "def456ghi789"],
    "vendor": "example"
  }'
```

**Response:**
```json
{
  "session_id": "123e4567-e89b-12d3-a456-426614174000",
  "status": "completed",
  "total_tools": 2,
  "tools": [
    {
      "name": "EXAMPLE__FLIGHTS__SEARCH",
      "display_name": "Search Flights",
      "description": "Search for available flights",
      "tags": ["example", "flights", "v1", "post"],
      "visibility": "public",
      "active": true,
      "protocol": "rest",
      "protocol_data": {
        "method": "POST",
        "path": "/flights/search",
        "server_url": "https://api.example.com/v1"
      },
      "parameters": { ... },
      "metadata": {
        "source": "openapi",
        "confidence": 0.85
      }
    }
  ],
  "message": "Generation completed. Created 2 tools."
}
```

**With Streaming (SSE):**
```bash
curl -N -X POST "http://localhost:8000/api/generation?stream=true" \
  -H "Content-Type: application/json" \
  -d '{"session_id": "...", "selected_endpoint_ids": [...]}'
```

### Status Endpoint

**GET `/api/status/{session_id}`**

Get the current status of a workflow session.

**Request:**
```bash
curl "http://localhost:8000/api/status/123e4567-e89b-12d3-a456-426614174000"
```

**Response:**
```json
{
  "session_id": "123e4567-e89b-12d3-a456-426614174000",
  "session_type": "discovery",
  "status": "completed",
  "created_at": "2025-01-15T10:30:00",
  "updated_at": "2025-01-15T10:32:15",
  "error": null
}
```

### Results Endpoint

**GET `/api/results/{session_id}`**

Retrieve completed results from a workflow session.

**Request:**
```bash
curl "http://localhost:8000/api/results/123e4567-e89b-12d3-a456-426614174000"
```

**Response (Discovery):**
```json
{
  "session_id": "123e4567-e89b-12d3-a456-426614174000",
  "type": "discovery",
  "total_endpoints": 5,
  "endpoints": [...],
  "catalog": {...}
}
```

**Response (Generation):**
```json
{
  "session_id": "123e4567-e89b-12d3-a456-426614174000",
  "type": "generation",
  "total_tools": 2,
  "tools": [...],
  "errors": []
}
```

### Python Client Example

```python
import requests
import json

# Discovery workflow
files = {'files': open('api_spec.json', 'rb')}
data = {'server_url': 'https://api.example.com/v1'}
response = requests.post('http://localhost:8000/api/discovery', files=files, data=data)
discovery_result = response.json()

session_id = discovery_result['session_id']
endpoints = discovery_result['endpoints']

# Select endpoints
selected_ids = [ep['id'] for ep in endpoints[:3]]

# Generation workflow
generation_request = {
    'session_id': session_id,
    'selected_endpoint_ids': selected_ids,
    'vendor': 'example'
}
response = requests.post('http://localhost:8000/api/generation', json=generation_request)
generation_result = response.json()

# Save tools
with open('mcp_tools.json', 'w') as f:
    json.dump(generation_result['tools'], f, indent=2)
```

### Python SSE Client Example

```python
import requests
import json

# Streaming discovery with SSE
files = {'files': open('api_spec.json', 'rb')}
data = {'server_url': 'https://api.example.com/v1', 'stream': 'true'}

response = requests.post(
    'http://localhost:8000/api/discovery',
    files=files,
    data=data,
    stream=True
)

for line in response.iter_lines():
    if line:
        line = line.decode('utf-8')
        if line.startswith('data: '):
            event_data = json.loads(line[6:])
            print(f"Event: {event_data.get('event')} - {event_data.get('message')}")
```

## Environment Configuration

Required environment variables (configured in `.env`):
- `AZURE_OPENAI_API_KEY` - Required for LLM operations
- `AZURE_OPENAI_API_VERSION` - API version (e.g., "2024-02-15")
- `AZURE_OPENAI_ENDPOINT` - Azure endpoint URL
- `LANGSMITH_API_KEY` - Optional, for LangSmith tracing
- `LANGSMITH_TRACING` - Set to "true" to enable tracing
- `LANGSMITH_PROJECT` - Project name for LangSmith (default: "mcp-gateway")

## Architecture

### Two-Graph Workflow

**DiscoveryGraph Flow:**
```
classify_input → parse_files → discover_from_web → endpoint_extractor
→ normalize_and_dedup → summarize_for_ui → END
```

**GenerationGraph Flow:**
```
plan_work → schema_synthesis → compose_tool → validate
→ aggregate_tools → finalize → END
```

### Key Architectural Patterns

1. **State Management**: Uses TypedDict for state schemas (`DiscoveryState`, `GenerationState`)
2. **Checkpointing**: AsyncSqliteSaver provides async state persistence and resume capability
3. **Interrupts**: Human-in-the-loop decision point in Discovery Graph for endpoint selection
4. **Dual Input Sources**: Handles both file-based (OpenAPI specs) and URL-based (web crawling) discovery
5. **LLM + Regex Hybrid**: Combines regex pattern matching with LLM extraction for robustness
6. **Async Context Managers**: Graphs are initialized with proper resource management via async context managers

### State Structure

**DiscoveryState:**
- `input`: Input configuration (files or root_url)
- `discovery`: Discovered endpoints, catalog, and normalized endpoints

**GenerationState:**
- `selection`: Selected endpoints from Discovery
- `generation`: Work items, generated tools, and errors

### Tool Naming Convention

Generated MCP tools follow the pattern: `VENDOR__RESOURCE__VERB`

Examples:
- `EXAMPLE__FLIGHTS__SEARCH`
- `EXAMPLE__BOOKINGS__GET`
- `EXAMPLE__BOOKINGS__DELETE`

## Important Implementation Details

### Pydantic Version Compatibility

**IMPORTANT**: This codebase was created with `langchain_core.pydantic_v1` imports, which are now deprecated in LangChain v0.3+.

When working with Pydantic models:
- Use `from pydantic import BaseModel, Field` (Pydantic v2)
- OR use `from pydantic.v1 import BaseModel, Field` for v1 compatibility

Do not use `from langchain_core.pydantic_v1 import ...` as this module has been removed.

### Endpoint Extraction Strategy

The system uses a three-pronged approach:
1. **OpenAPI Parsing**: Direct extraction from structured specs
2. **Regex Patterns**: Pattern matching for common API formats
3. **LLM Extraction**: Structured extraction from unstructured docs using `JsonOutputParser`

### Web Discovery Features

- Attempts sitemap.xml discovery first for efficient crawling
- Falls back to breadth-first crawl with respectful throttling (0.5s delay)
- Respects domain boundaries (doesn't crawl external links)
- Limits crawl to 20 pages by default

### Schema Generation

Schemas are generated using LLM with explicit requirements for:
- JSON Schema Draft-07 compliance
- Nested organization (headers, path, query, body)
- Type constraints and formats
- Enum values for restricted fields
- Required field specifications

### Validation

All generated tools are validated using `jsonschema.Draft7Validator.check_schema()` before finalization.

## Module Organization

### config.py
- Loads environment variables using `python-dotenv`
- Initializes Azure OpenAI LLM (AzureChatOpenAI)
- Defines global constants for crawling, retry settings, and LLM parameters
- Configuration: `DEFAULT_MODEL = "gpt-4.1"`

### models/
- **schemas.py**: TypedDict state schemas (`DiscoveryState`, `GenerationState`) and Pydantic models (`EndpointInfo`, `EndpointList`)

### discovery/
- **nodes.py**: 6 node functions (classify_input, parse_files, discover_from_web, endpoint_extractor, normalize_and_dedup, summarize_for_ui)
- **helpers.py**: Helper functions for OpenAPI parsing, LLM extraction, web crawling (sitemap + simple crawl), confidence calculation
- **runners.py**: Runner functions (run_discovery_from_files, run_discovery_from_url)
- **graph.py**: `build_discovery_graph()` function that creates the workflow

### generation/
- **nodes.py**: 6 node functions (plan_work, schema_synthesis, compose_tool, validate, aggregate_tools, finalize)
- **helpers.py**: Schema enhancement, display name generation, vendor/resource/verb extraction, validation utilities
- **graph.py**: `build_generation_graph()` function that creates the workflow

### utils/
- **workflow.py**: `build_full_workflow()` async context manager combines both graphs with AsyncSqliteSaver checkpointing

### tests/
- **test_data.py**: Mock OpenAPI spec generation and cleanup utilities
- **test_workflow.py**: Complete end-to-end test suite

### main.py
- CLI interface using **Click** (not argparse)
- Commands: `--files`, `--url`, `--output`, `--auto-approve`
- Orchestrates discovery and generation workflows
- Handles user endpoint selection between Discovery and Generation

## Testing Pattern

The test suite (`tests/test_workflow.py`) includes:

1. Creating mock API specifications
2. Running Discovery Graph to completion
3. Extracting discovered endpoints from final state
4. Simulating user selection in orchestration layer
5. Running Generation Graph to completion
6. Validating final output

Run tests:
```bash
uv run python tests/test_workflow.py
```

Or run the example workflow via CLI:
```bash
uv run python main.py --example
```

## Common Operations

### Using the CLI
The primary way to interact with the system is through the CLI:

```bash
# Basic usage
uv run python main.py --files api_spec.json

# With custom output
uv run python main.py --files api_spec.json --output my_tools.json

# Auto-approve (skip confirmations)
uv run python main.py --files api_spec.json --auto-approve
```

### Programmatic Usage
You can also import and use the modules directly:

```python
from utils import build_full_workflow
from discovery import build_discovery_graph
from generation import build_generation_graph

# Build both graphs with async context manager
async with build_full_workflow() as (discovery_graph, generation_graph):
    # Use the graphs here
    pass

# Or build individually
from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

async with AsyncSqliteSaver.from_conn_string(":memory:") as checkpointer:
    discovery_graph = build_discovery_graph().compile(checkpointer=checkpointer)
```

### Running Discovery Only
```python
import asyncio
from utils import build_full_workflow

async def run_discovery():
    async with build_full_workflow() as (discovery_graph, _):
        config = {"configurable": {"thread_id": "unique-id"}}
        input_data = {"input": {"files": ["/path/to/spec.json"]}, "discovery": {}}

        async for event in discovery_graph.astream(input_data, config):
            print(event)

        # Get discovered endpoints from final state
        final_state = await discovery_graph.aget_state(config)
        endpoints = final_state.values.get("discovery", {}).get("endpoints_normalized", [])

asyncio.run(run_discovery())
```

### Running Generation Graph
```python
import asyncio
from generation.runners import run_generation

async def run_gen():
    async with build_full_workflow() as (_, generation_graph):
        # Generation Graph runs to completion without interrupts
        final_state = await run_generation(
            generation_graph,
            selected_ids=["endpoint-id-1", "endpoint-id-2"],
            endpoints=endpoints,
            vendor="myapp",
            server_url="https://api.example.com/v1"
        )

        # Get generated tools
        tools = final_state.values.get("generation", {}).get("tools", [])

asyncio.run(run_gen())
```

### Composing Both Graphs
Discovery Graph runs to completion and outputs all discovered endpoints. User selection happens in the orchestration layer (main.py), and then selected endpoints are passed to the Generation Graph which runs to completion. The CLI (`main.py`) demonstrates this pattern with proper async context management.

## Dependencies

Key packages (see `pyproject.toml` for full list):
- **Workflow & LLM**:
  - `langgraph>=1.0.1` - Workflow orchestration
  - `langchain>=1.0.2` - LLM operations
  - `langchain-openai>=1.0.1` - Azure OpenAI integration
  - `langgraph-checkpoint-sqlite>=3.0.0` - State persistence
- **CLI & Utilities**:
  - `click>=8.1.0` - Modern CLI framework
  - `python-dotenv` (via `dotenv>=0.9.9`) - Environment variable management
- **Data Processing**:
  - `beautifulsoup4>=4.14.2` - HTML/XML parsing for web discovery
  - `jsonschema>=4.25.1` - Schema validation
  - `pyyaml>=6.0.3` - YAML parsing
  - `requests>=2.32.5` - HTTP requests
- **Development Tools**:
  - `black>=25.9.0` - Code formatting
  - `isort>=7.0.0` - Import sorting
  - `flake8>=7.3.0` - Linting

## Output Format

Generated MCP tools include:
- `name`: Following VENDOR__RESOURCE__VERB convention (uppercase)
- `display_name`: Human-readable display name (generated from description or name)
- `description`: Human-readable description
- `parameters`: JSON Schema Draft-07 compliant parameter schema (with custom `visible` arrays)
- `tags`: Array of [vendor, resource, version, method]
- `visibility`: "public" (default)
- `active`: true (default)
- `protocol`: "rest"
- `protocol_data`: Object with `method`, `path`, and `server_url`
- `metadata`: Object with `source` (openapi/llm/regex) and `confidence` score

Example tool structure:
```json
{
  "name": "EXAMPLE__FLIGHTS__SEARCH",
  "display_name": "Search for available flights",
  "description": "Search for flights based on origin, destination, and dates",
  "tags": ["example", "flights", "v1", "post"],
  "visibility": "public",
  "active": true,
  "protocol": "rest",
  "protocol_data": {
    "method": "POST",
    "path": "/flights/search",
    "server_url": "https://api.example.com/v1"
  },
  "parameters": {
    "header": { "type": "object", "properties": {}, "required": [], "visible": [] },
    "path": { "type": "object", "properties": {}, "required": [], "visible": [] },
    "query": { "type": "object", "properties": {...}, "required": [...], "visible": [...] },
    "body": { "type": "object", "properties": {...}, "required": [...], "visible": [...] }
  },
  "metadata": {
    "source": "openapi",
    "confidence": 0.85
  }
}
```

## CLI Usage

The main CLI provides several commands via Click:

```bash
# Get help
python main.py --help

# Options:
#   -f, --files PATH     Path(s) to API specification file(s) (multiple allowed)
#   -u, --url TEXT       Root URL to crawl for API documentation
#   -o, --output PATH    Output file path (default: mcp_tools.json)
#   --auto-approve       Automatically approve all endpoints and tools
#   --example            Run example workflow with mock data
```

## Important Notes

1. **Azure OpenAI**: This project uses Azure OpenAI, not standard OpenAI. Configure the required Azure environment variables.
2. **Click CLI**: The CLI uses Click (not argparse) for a modern, decorator-based interface.
3. **Modular Structure**: All code is organized into packages. Import from `config`, `models`, `discovery`, `generation`, `utils`, or `tests` as needed.
4. **Type Hints**: All functions include comprehensive type hints using Python's `typing` module.
5. **Custom Schema Fields**: The `visible` field is a custom extension used for UI rendering. It's removed during validation.
6. **Checkpointing**: Uses in-memory SQLite by default. Can be changed to file-based in `utils/workflow.py`.
7. **Interrupt Handling**: Discovery Graph has an interrupt point for endpoint selection. The CLI automatically handles resumption.
