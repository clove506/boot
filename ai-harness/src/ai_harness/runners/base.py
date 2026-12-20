from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass
class RunnerResponse:
    output: dict[str, Any]
    tokens_used: int
    model_name: str


class AgentRunner(ABC):
    """Uniform pluggable execution interface for Codex, Claude, Gemini, OpenAI, or Offline."""

    name: str = "base"

    @abstractmethod
    def invoke(
        self,
        stage_id: str,
        skill: dict[str, Any],
        context: dict[str, Any],
        repo_root: Path,
    ) -> RunnerResponse:
        raise NotImplementedError
