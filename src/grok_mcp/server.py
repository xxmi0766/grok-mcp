"""MCP tools and command-line entry point."""

from __future__ import annotations

import argparse
import logging
import os
from typing import Annotated, Any

from dotenv import load_dotenv
from mcp.server import MCPServer
from mcp.server.mcpserver.exceptions import ToolError
from pydantic import Field

from grok_mcp import __version__
from grok_mcp.config import Settings
from grok_mcp.xai_client import XAIClient, XAIError


def create_server(client: XAIClient | None = None) -> MCPServer:
    """Build an isolated server; inject a client for offline testing."""
    backend = client if client is not None else XAIClient()
    mcp = MCPServer(
        "grok-mcp",
        version=__version__,
        instructions=(
            "Use create_response to ask Grok and list_models to discover models. "
            "Results with mock=true are deterministic offline demonstrations."
        ),
    )

    @mcp.tool()
    async def create_response(
        input: Annotated[str, Field(min_length=1, description="Text prompt for Grok")],
        model: str | None = None,
        instructions: str | None = None,
        previous_response_id: str | None = None,
        max_output_tokens: Annotated[int, Field(gt=0)] | None = None,
        temperature: Annotated[float, Field(ge=0, le=2)] | None = None,
    ) -> dict[str, Any]:
        """Ask Grok via the Responses API; return id, text, status, usage, and mock.

        Omit model to use XAI_MODEL (default grok-4.7). instructions sets the
        system prompt and cannot accompany previous_response_id. To continue a
        conversation, pass the previous response's id. Live calls incur API costs.
        """
        try:
            return await backend.create_response(
                input,
                model=model,
                instructions=instructions,
                previous_response_id=previous_response_id,
                max_output_tokens=max_output_tokens,
                temperature=temperature,
            )
        except (ValueError, XAIError) as exc:
            raise ToolError(str(exc)) from None

    @mcp.tool()
    async def list_models() -> dict[str, Any]:
        """List xAI models available to this key, or fake models in mock mode."""
        try:
            return await backend.list_models()
        except XAIError as exc:
            raise ToolError(str(exc)) from None

    return mcp


def _port(value: str) -> int:
    try:
        number = int(value)
    except ValueError:
        raise argparse.ArgumentTypeError("port must be an integer") from None
    if not 1 <= number <= 65535:
        raise argparse.ArgumentTypeError("port must be between 1 and 65535")
    return number


def main(argv: list[str] | None = None) -> None:
    """Run stdio by default, or an explicitly selected Streamable HTTP server."""
    load_dotenv(".env", override=False)
    parser = argparse.ArgumentParser(description="Expose xAI Grok as two MCP tools")
    parser.add_argument(
        "--transport",
        choices=("stdio", "streamable-http"),
        default=os.environ.get("GROK_MCP_TRANSPORT", "stdio"),
    )
    parser.add_argument("--host", default=os.environ.get("GROK_MCP_HOST", "127.0.0.1"))
    parser.add_argument(
        "--port", type=_port, default=os.environ.get("GROK_MCP_PORT", "8000")
    )
    parser.add_argument("--mock", action="store_true", help="force the offline backend")
    parser.add_argument("--version", action="version", version=f"grok-mcp {__version__}")
    args = parser.parse_args(argv)
    if args.transport not in ("stdio", "streamable-http"):
        parser.error("GROK_MCP_TRANSPORT must be stdio or streamable-http")

    settings = Settings.from_env(mock=args.mock)
    logging.basicConfig(level=logging.INFO)  # stderr only; stdout belongs to MCP.
    logging.getLogger(__name__).info(
        "Starting grok-mcp with %s backend", "mock" if settings.use_mock else "live xAI"
    )
    mcp = create_server(XAIClient(settings))
    if args.transport == "stdio":
        mcp.run()
    else:
        mcp.run(transport="streamable-http", host=args.host, port=args.port)
