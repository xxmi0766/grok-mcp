"""Environment configuration shared by the CLI and API client."""

from __future__ import annotations

import os
from dataclasses import dataclass, field

DEFAULT_MODEL = "grok-4.7"


@dataclass(frozen=True)
class Settings:
    api_key: str | None = field(default=None, repr=False)
    model: str = DEFAULT_MODEL
    mock: bool = False

    @property
    def use_mock(self) -> bool:
        """An absent or empty key always selects the offline backend."""
        return self.mock or not (self.api_key and self.api_key.strip())

    @classmethod
    def from_env(cls, *, mock: bool = False) -> Settings:
        return cls(
            api_key=os.environ.get("XAI_API_KEY", "").strip() or None,
            model=os.environ.get("XAI_MODEL", "").strip() or DEFAULT_MODEL,
            mock=mock
            or os.environ.get("GROK_MCP_MOCK") == "1"
            or os.environ.get("XAI_MOCK") == "1",
        )
