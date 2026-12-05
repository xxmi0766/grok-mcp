# grok-mcp

An MCP **server** that lets Cursor, Claude Desktop, and other MCP hosts call the
xAI Grok Responses API. Maintained by **xxmi0766**:
[xxmi0766/grok-mcp](https://github.com/xxmi0766/grok-mcp). Python 3.11+; MIT license.

## Where this fits

The direction is: **your MCP host → this server → xAI Grok API**.

| Project / capability | Purpose |
| --- | --- |
| Grok's MCP client (`grok mcp add`) | Lets Grok connect to other MCP servers. |
| [xAI Docs MCP](https://docs.x.ai/api/mcp) | Provides documentation lookup. |
| [tetsuo-ai/grok-api-mcp](https://github.com/tetsuo-ai/grok-api-mcp) | Community documentation-oriented MCP server. |
| This package | Exposes Grok model inference and model discovery as MCP tools for other hosts. |

This is an independent project. Its primary generation endpoint is
`POST https://api.x.ai/v1/responses`, using `input` in the request body.

## Install

From a checkout of [this repository](https://github.com/xxmi0766/grok-mcp), choose
one of these installation methods:

```bash
uv sync --all-extras
```

Or, with an activated Python virtual environment:

```bash
pip install -e ".[dev]"
```

The commands below assume the environment's executables are on `PATH`. After
`uv sync`, activate it with `source .venv/bin/activate`, or use the full executable
path (for example, `.venv/bin/grok-mcp`).

## Configuration and offline mode

| Variable | Default / behavior |
| --- | --- |
| `XAI_API_KEY` | Unset or blank selects the offline mock backend. A nonblank key enables live calls unless mock mode is forced. |
| `XAI_MODEL` | `grok-4.7`; can also be overridden per `create_response` call. |
| `GROK_MCP_MOCK` | Set to `1` to force offline mode, even with an API key. |
| `XAI_MOCK` | Alternative switch: `1` also forces offline mode. |
| `GROK_MCP_TRANSPORT` | `stdio`; also accepts `streamable-http`. |
| `GROK_MCP_HOST` | `127.0.0.1` for HTTP. |
| `GROK_MCP_PORT` | `8000` for HTTP. |

The CLI loads `.env` from its working directory without overriding existing
environment variables. Copy `.env.example` to `.env` for local configuration.

For an offline demo:

```bash
export XAI_MODEL=grok-4.7
export GROK_MCP_MOCK=1
```

Mock responses start with `[mock]`, have deterministic `resp_mock_...` IDs, and
include `mock: true`. The mock model list includes `grok-4.7`; it does not establish
live model availability. Mock IDs cannot be used to continue a live conversation.

For live use, set `XAI_API_KEY` to your own key and remove any mock switches,
including `--mock`. Live calls incur xAI API charges. Use `list_models` in live
mode to discover the models available to your key.

## Run

Stdio is the default transport:

```bash
grok-mcp
```

Or run the same entry point as a module:

```bash
python -m grok_mcp
```

Force an offline server with `grok-mcp --mock`. Stdio is intended to be launched
by an MCP host; logs go to stderr and stdout carries MCP messages.

For Streamable HTTP:

```bash
grok-mcp --transport streamable-http --port 8000
```

The server binds to `127.0.0.1` by default. `--host` and `--port` override the
corresponding environment variables.

## Tools

### `create_response`

Required argument: `input`, a non-empty text prompt. Optional arguments:

| Argument | Meaning |
| --- | --- |
| `model` | Override `XAI_MODEL`. |
| `instructions` | System instructions for the response. |
| `previous_response_id` | Continue from a prior response ID. |
| `max_output_tokens` | Positive integer output limit. |
| `temperature` | Finite number between 0 and 2. |

`instructions` and `previous_response_id` cannot be supplied together.
The result includes `id`, `model`, `text`, `status`, `usage`, and `mock`.
Live results also include `incomplete_details`. Generation is non-streaming.

Example tool arguments:

```json
{
  "input": "Explain MCP in one sentence.",
  "max_output_tokens": 128
}
```

### `list_models`

Takes no arguments. Calls `GET /v1/models` in live mode. Returns `object`, a
`data` list of model records, and a `mock` flag.

## Cursor

Add this to your project's `.cursor/mcp.json` (or merge it into an existing
`mcpServers` object). Replace `/absolute/path/to/grok-mcp` with the checkout where
you installed this package:

```json
{
  "mcpServers": {
    "grok": {
      "command": "/absolute/path/to/grok-mcp/.venv/bin/python",
      "args": ["-m", "grok_mcp"],
      "env": {
        "XAI_MODEL": "grok-4.7",
        "GROK_MCP_MOCK": "1"
      }
    }
  }
}
```

## Claude Desktop

Merge this entry into `claude_desktop_config.json`, replacing the checkout path:

```json
{
  "mcpServers": {
    "grok": {
      "command": "/absolute/path/to/grok-mcp/.venv/bin/python",
      "args": ["-m", "grok_mcp"],
      "env": {
        "XAI_MODEL": "grok-4.7",
        "GROK_MCP_MOCK": "1"
      }
    }
  }
}
```

Both examples start in offline mode. For live use, remove `GROK_MCP_MOCK`, add
`"XAI_API_KEY": "<your-xai-api-key>"` to `env`, and ensure `XAI_MOCK` is not set to
`1` in the host's environment. Keep actual keys out of version control. On Windows,
use the environment's `Scripts\\python.exe` path with JSON-escaped backslashes.
Restart or reload the host after updating its configuration.

## Tests and verification

With development dependencies installed:

```bash
.venv/bin/pytest -q
```

Tests run offline. They cover automatic and forced mock mode, deterministic mock
responses, model listing, both MCP tools through `call_tool`, incompatible context
arguments, and the live Responses request/response path using `httpx.MockTransport`.
No real API key is required. See [VERIFICATION.md](VERIFICATION.md) for commands
and outcomes from the verification run.

## License

[MIT](LICENSE), copyright 2026 xxmi0766.
