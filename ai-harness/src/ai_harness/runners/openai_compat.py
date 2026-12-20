from __future__ import annotations

import json
import os
import urllib.request
from pathlib import Path
from typing import Any

from ai_harness.runners.base import AgentRunner, RunnerResponse


class OpenAICompatRunner(AgentRunner):
    """OpenAI / Codex / Gemini / Claude OpenAI-compatible HTTP runner."""

    name = "openai"

    def __init__(self, api_base: str | None = None, api_key: str | None = None, model: str | None = None):
        self.api_base = (api_base or os.environ.get("HARNESS_API_BASE", "https://api.openai.com/v1")).rstrip("/")
        self.api_key = api_key or os.environ.get("HARNESS_API_KEY", "")
        self.model = model or os.environ.get("HARNESS_MODEL", "gpt-4.1")
        if not self.api_key:
            raise RuntimeError("HARNESS_API_KEY is required for --runner openai")

    def invoke(
        self,
        stage_id: str,
        skill: dict[str, Any],
        context: dict[str, Any],
        repo_root: Path,
    ) -> RunnerResponse:
        system_prompt = (
            f"Execute stage '{stage_id}' for project '{repo_root.name}'.\n"
            f"Role: {skill.get('role')}\n"
            f"Instructions: {skill.get('instructions')}\n"
            f"Return valid JSON containing required keys: {skill.get('required_output_keys')}."
        )
        payload = {
            "model": self.model,
            "temperature": 0.1,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": json.dumps(context, ensure_ascii=False)},
            ],
        }
        req = urllib.request.Request(
            f"{self.api_base}/chat/completions",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json", "Authorization": f"Bearer {self.api_key}"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=90) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        content = body["choices"][0]["message"]["content"]
        tokens = int(body.get("usage", {}).get("total_tokens", 0))
        return RunnerResponse(output=json.loads(content), tokens_used=tokens, model_name=self.model)
