"""Exercise registered MCP tools directly without starting a network server."""

import json

import httpx
import pytest
from mcp.server.mcpserver.exceptions import ToolError

from grok_mcp.config import Settings
from grok_mcp.server import create_server
from grok_mcp.xai_client import XAIClient


@pytest.fixture
def server():
    def unexpected_request(request):
        pytest.fail("Mock MCP tools must not make HTTP requests")

    client = XAIClient(
        Settings(mock=True), transport=httpx.MockTransport(unexpected_request)
    )
    return create_server(client)


async def test_call_create_response(server):
    result = await server.call_tool("create_response", {"input": "hello through MCP"})
    assert result.is_error is False
    data = result.structured_content
    assert data["mock"] is True
    assert data["text"].startswith("[mock]")
    assert "hello through MCP" in data["text"]
    assert data["id"].startswith("resp_mock_")
    assert json.loads(result.content[0].text) == data


async def test_call_list_models(server):
    result = await server.call_tool("list_models", {})
    assert result.is_error is False
    data = result.structured_content
    assert data["mock"] is True
    assert "grok-4.7" in {model["id"] for model in data["data"]}
    assert json.loads(result.content[0].text) == data


async def test_call_rejects_incompatible_context(server):
    with pytest.raises(ToolError, match="instructions cannot be combined"):
        await server.call_tool(
            "create_response",
            {
                "input": "hello",
                "instructions": "Be concise",
                "previous_response_id": "resp_previous",
            },
        )
