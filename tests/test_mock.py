"""Offline coverage for settings, the mock backend, and Responses requests."""

import json

import httpx
import pytest

from grok_mcp.config import Settings
from grok_mcp.xai_client import XAIClient


@pytest.fixture(autouse=True)
def offline_environment(monkeypatch):
    for name in ("XAI_API_KEY", "XAI_MODEL", "GROK_MCP_MOCK", "XAI_MOCK"):
        monkeypatch.delenv(name, raising=False)

    async def forbid_network(*args, **kwargs):
        pytest.fail("Tests must not use the real HTTP transport")

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", forbid_network)


def test_no_key_selects_mock():
    settings = Settings.from_env()
    assert settings.api_key is None
    assert settings.use_mock is True
    assert settings.model == "grok-4.7"


def test_environment_forces_mock_even_with_key(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-a-real-secret")
    monkeypatch.setenv("GROK_MCP_MOCK", "1")
    assert Settings.from_env().use_mock is True


def test_key_selects_live_and_model_override(monkeypatch):
    monkeypatch.setenv("XAI_API_KEY", "test-key-not-a-real-secret")
    monkeypatch.setenv("XAI_MODEL", "test-model")
    settings = Settings.from_env()
    assert settings.use_mock is False
    assert settings.model == "test-model"


async def test_mock_create_response():
    client = XAIClient(Settings.from_env())
    result = await client.create_response("hello from test")
    assert result["text"].startswith("[mock]")
    assert "hello from test" in result["text"]
    assert result["id"].startswith("resp_mock_")
    assert result["mock"] is True
    assert result["model"] == "grok-4.7"
    assert result == await client.create_response("hello from test")


async def test_mock_list_models():
    result = await XAIClient(Settings(mock=True)).list_models()
    assert result["mock"] is True
    assert "grok-4.7" in {model["id"] for model in result["data"]}


@pytest.mark.parametrize("mock", [True, False])
async def test_instructions_and_previous_response_id_are_incompatible(mock):
    def unexpected_request(request):
        pytest.fail("Invalid arguments must be rejected before any HTTP request")

    client = XAIClient(
        Settings(api_key="test-key-not-a-real-secret", mock=mock),
        transport=httpx.MockTransport(unexpected_request),
    )
    with pytest.raises(ValueError, match="instructions cannot be combined"):
        await client.create_response(
            "hello", instructions="Be concise", previous_response_id="resp_previous"
        )


@pytest.mark.parametrize(
    "context",
    [{"instructions": "Be concise"}, {"previous_response_id": "resp_previous"}],
)
async def test_live_responses_payload_and_text_parsing(context):
    requests = []

    def respond(request):
        requests.append(request)
        assert request.method == "POST"
        assert request.url == httpx.URL("https://api.x.ai/v1/responses")
        assert request.headers["Authorization"] == "Bearer test-key-not-a-real-secret"
        payload = json.loads(request.content)
        assert "messages" not in payload
        assert payload == {
            "model": "grok-4.7",
            "input": "hello from live-path test",
            "max_output_tokens": 32,
            "temperature": 0.2,
            **context,
        }
        return httpx.Response(
            200,
            json={
                "id": "resp_unit_test",
                "model": "grok-4.7",
                "status": "completed",
                "output": [
                    {"type": "reasoning", "summary": []},
                    {
                        "type": "message",
                        "role": "assistant",
                        "content": [
                            {"type": "output_text", "text": "Hello "},
                            {"type": "output_text", "text": "from fixture"},
                        ],
                    },
                ],
                "usage": {"input_tokens": 5, "output_tokens": 3, "total_tokens": 8},
            },
        )

    client = XAIClient(
        Settings(api_key="test-key-not-a-real-secret"),
        transport=httpx.MockTransport(respond),
    )
    result = await client.create_response(
        "hello from live-path test", max_output_tokens=32, temperature=0.2, **context
    )
    assert len(requests) == 1
    assert result["mock"] is False
    assert result["id"] == "resp_unit_test"
    assert result["text"] == "Hello from fixture"
    assert result["status"] == "completed"
    assert result["usage"]["total_tokens"] == 8
