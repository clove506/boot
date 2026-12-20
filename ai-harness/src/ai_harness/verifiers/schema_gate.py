from __future__ import annotations

from typing import Any

from ai_harness.models import GateCheck


def verify_stage_schema(stage_id: str, output: dict[str, Any], skill: dict[str, Any]) -> list[GateCheck]:
    required = skill.get("required_output_keys", [])
    missing = [k for k in required if k not in output]
    if missing:
        return [
            GateCheck(
                name=f"{stage_id}:schema_contract",
                passed=False,
                detail=f"Missing required output keys: {missing}",
            )
        ]

    empty = [
        k for k in required
        if output[k] is None
        or (isinstance(output[k], str) and not output[k].strip())
        or (isinstance(output[k], list) and len(output[k]) == 0 and k != "findings")
    ]
    if empty:
        return [
            GateCheck(
                name=f"{stage_id}:schema_contract",
                passed=False,
                detail=f"Required keys are empty: {empty}",
            )
        ]

    return [
        GateCheck(
            name=f"{stage_id}:schema_contract",
            passed=True,
            detail=f"Verified {len(required)} schema keys.",
        )
    ]
