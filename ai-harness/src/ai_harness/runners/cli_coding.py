from __future__ import annotations

import json
import shlex
import subprocess
from pathlib import Path
from typing import Any

from ai_harness.runners.base import AgentRunner, RunnerResponse

PRESET_COMMANDS = {
    "codex": "codex exec -",
    "claude": "claude -p -",
    "gemini": "gemini -p -",
}


class CLICodingRunner(AgentRunner):
    """
    Hybrid dual-track Coding CLI runner.
    Delegates stage execution (including real file edits in Stage 04/05) to
    pluggable local Coding CLIs (`codex`, `claude`, `gemini`, or custom command)
    executed with `cwd=repo_root`, then deterministic gates verify the workspace.
    """

    def __init__(self, name: str, command: str | None = None):
        self.name = name
        self.command = command or PRESET_COMMANDS.get(name, "")
        if not self.command:
            raise ValueError(f"Unknown CLI runner '{name}'. Provide --cli-cmd.")

    def invoke(
        self,
        stage_id: str,
        skill: dict[str, Any],
        context: dict[str, Any],
        repo_root: Path,
    ) -> RunnerResponse:
        prompt = (
            f"You are executing stage '{stage_id}' inside repository '{repo_root}'.\n"
            f"Role: {skill.get('role')}\n"
            f"Instructions: {skill.get('instructions')}\n"
            f"Required JSON keys in final output: {skill.get('required_output_keys')}\n"
            f"Context:\n{json.dumps(context, ensure_ascii=False, indent=2)}\n"
            "If this is a coding/testing stage, edit repository files directly as needed, "
            "then print a single valid JSON object containing the required keys."
        )
        proc = subprocess.run(
            shlex.split(self.command),
            cwd=str(repo_root),
            input=prompt,
            text=True,
            capture_output=True,
            timeout=300,
            check=False,
        )
        if proc.returncode != 0:
            raise RuntimeError(f"CLI runner '{self.name}' failed ({proc.returncode}): {proc.stderr.strip()[:400]}")

        raw = proc.stdout.strip()
        start = raw.find("{")
        end = raw.rfind("}")
        if start == -1 or end == -1:
            raise ValueError(f"CLI runner '{self.name}' output did not contain JSON: {raw[:200]}")
        parsed = json.loads(raw[start : end + 1])
        return RunnerResponse(output=parsed, tokens_used=0, model_name=self.command)
