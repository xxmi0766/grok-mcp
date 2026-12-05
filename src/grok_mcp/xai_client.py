"""Small, non-streaming xAI Responses API client with an offline backend."""

from __future__ import annotations

import hashlib
import json
import math
from typing import Any

import httpx

from grok_mcp.config import DEFAULT_MODEL, Settings

API_BASE_URL = "https://api.x.ai/v1"


class XAIError(RuntimeError):
    """An upstream failure safe to report without exposing credentials or bodies."""


class XAIClient:
    def __init__(
        self,
        settings: Settings | None = None,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.settings = settings if settings is not None else Settings.from_env()
        self._transport = transport

    async def create_response(
        self,
        input: str,
        *,
        model: str | None = None,
        instructions: str | None = None,
        previous_response_id: str | None = None,
        max_output_tokens: int | None = None,
        temperature: float | None = None,
    ) -> dict[str, Any]:
        """Generate text; return the response ID, assistant text, and usage."""
        if not isinstance(input, str) or not input.strip():
            raise ValueError("input must be a non-empty string")
        selected_model = self.settings.model if model is None else model
        if not isinstance(selected_model, str) or not selected_model.strip():
            raise ValueError("model must be a non-empty string")
        if instructions is not None and not isinstance(instructions, str):
            raise ValueError("instructions must be a string")
        if previous_response_id is not None and (
            not isinstance(previous_response_id, str) or not previous_response_id.strip()
        ):
            raise ValueError("previous_response_id must be a non-empty string")
        if instructions is not None and previous_response_id is not None:
            raise ValueError("instructions cannot be combined with previous_response_id")
        if max_output_tokens is not None and (
            type(max_output_tokens) is not int or max_output_tokens < 1
        ):
            raise ValueError("max_output_tokens must be a positive integer")
        if temperature is not None and (
            isinstance(temperature, bool)
            or not isinstance(temperature, (float, int))
            or not math.isfinite(temperature)
            or not 0 <= temperature <= 2
        ):
            raise ValueError("temperature must be a finite number between 0 and 2")

        payload: dict[str, Any] = {"model": selected_model, "input": input}
        for name, value in (
            ("instructions", instructions),
            ("previous_response_id", previous_response_id),
            ("max_output_tokens", max_output_tokens),
            ("temperature", temperature),
        ):
            if value is not None:
                payload[name] = value

        if self.settings.use_mock:
            digest = hashlib.sha256(
                json.dumps(payload, sort_keys=True, ensure_ascii=False).encode("utf-8")
            ).hexdigest()[:16]
            return {
                "id": f"resp_mock_{digest}",
                "model": selected_model,
                "text": f"[mock] Grok demo response: {input}",
                "status": "completed",
                "usage": None,
                "mock": True,
            }

        data = await self._request("POST", "/responses", payload)
        if not isinstance(data.get("id"), str) or not data["id"]:
            raise XAIError("xAI returned a response without a valid id")
        if not isinstance(data.get("output"), list):
            raise XAIError("xAI returned a response without an output array")
        if data.get("error") or data.get("status") == "failed":
            raise XAIError("xAI failed to generate a response")

        parts: list[str] = []
        for item in data["output"]:
            if (
                not isinstance(item, dict)
                or item.get("type") != "message"
                or item.get("role") != "assistant"
            ):
                continue
            content = item.get("content", [])
            if not isinstance(content, list):
                raise XAIError("xAI returned invalid assistant content")
            for part in content:
                if isinstance(part, dict) and part.get("type") == "output_text":
                    if not isinstance(part.get("text"), str):
                        raise XAIError("xAI returned invalid assistant text")
                    parts.append(part["text"])

        return {
            "id": data["id"],
            "model": data.get("model", selected_model),
            "text": "".join(parts),
            "status": data.get("status"),
            "incomplete_details": data.get("incomplete_details"),
            "usage": data.get("usage"),
            "mock": False,
        }

    async def list_models(self) -> dict[str, Any]:
        """List models available to the API key, or explicitly fake demo models."""
        if self.settings.use_mock:
            ids = dict.fromkeys((DEFAULT_MODEL, self.settings.model, "grok-demo-mock"))
            return {
                "object": "list",
                "data": [
                    {"id": model, "object": "model", "owned_by": "mock"}
                    for model in ids
                ],
                "mock": True,
            }
        data = await self._request("GET", "/models")
        models = data.get("data")
        if not isinstance(models, list) or any(
            not isinstance(model, dict) or not isinstance(model.get("id"), str)
            for model in models
        ):
            raise XAIError("xAI returned an invalid model list")
        return {"object": "list", "data": models, "mock": False}

    async def _request(
        self, method: str, path: str, payload: dict[str, Any] | None = None
    ) -> dict[str, Any]:
        # A fresh, scoped client closes connections even on cancellation or errors.
        headers = {"Authorization": f"Bearer {(self.settings.api_key or '').strip()}"}
        try:
            async with httpx.AsyncClient(
                headers=headers,
                timeout=httpx.Timeout(120.0, connect=10.0),
                transport=self._transport,
                follow_redirects=False,
            ) as client:
                response = await client.request(
                    method, f"{API_BASE_URL}{path}", json=payload
                )
        except httpx.TimeoutException:
            raise XAIError("xAI request timed out") from None
        except httpx.RequestError:
            raise XAIError("Could not connect to xAI") from None

        if not response.is_success:
            hint = {
                401: "check XAI_API_KEY",
                403: "check API key permissions and model access",
                429: "rate limit or quota reached; retry later",
            }.get(response.status_code, "check xAI service status and request parameters")
            raise XAIError(f"xAI request failed (HTTP {response.status_code}): {hint}")
        try:
            data = response.json()
        except ValueError:
            raise XAIError("xAI returned invalid JSON") from None
        if not isinstance(data, dict):
            raise XAIError("xAI returned an unexpected JSON value")
        return data
