from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class GateCheck:
    name: str
    passed: bool
    detail: str
    blocking: bool = True

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class StageResult:
    stage_id: str
    stage_name: str
    status: str  # PASSED | FAILED | BLOCKED_FOR_APPROVAL
    duration_ms: int
    tokens_used: int
    runner_name: str
    artifact_path: str
    gates: list[GateCheck] = field(default_factory=list)
    summary: str = ""

    def to_dict(self) -> dict[str, Any]:
        data = asdict(self)
        data["gates"] = [g.to_dict() for g in self.gates]
        return data


@dataclass
class LedgerRecord:
    run_id: str
    project_name: str
    requirement_id: str
    runner: str
    timestamp_utc: str
    overall_status: str
    total_duration_ms: int
    total_tokens: int
    human_interventions: int
    first_pass_yield: float
    deterministic_gates_passed: int
    deterministic_gates_total: int
    new_assets_created: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
