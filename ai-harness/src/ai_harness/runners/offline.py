from __future__ import annotations

from pathlib import Path
from typing import Any

from ai_harness.runners.base import AgentRunner, RunnerResponse


class OfflineRunner(AgentRunner):
    """Zero-cost deterministic runner for local verification and CI regression."""

    name = "offline"

    def invoke(
        self,
        stage_id: str,
        skill: dict[str, Any],
        context: dict[str, Any],
        repo_root: Path,
    ) -> RunnerResponse:
        req = context.get("requirement", {})
        proj = context.get("project", {})
        req_id = req.get("requirement_id", "REQ-000")
        project_name = proj.get("project_name", repo_root.name)

        if stage_id == "01_requirement":
            return RunnerResponse(
                output={
                    "requirement_id": req_id,
                    "title": req.get("title", f"{project_name} change"),
                    "business_goal": req.get("business_goal", "Deliver verified backend change with zero regressions"),
                    "acceptance_criteria": req.get("acceptance_criteria", ["All build, boundary, and review gates pass"]),
                    "domain_invariants": req.get(
                        "domain_invariants",
                        [
                            "BIGDECIMAL_MONEY_ONLY",
                            "IDEMPOTENCY_BEFORE_SIDE_EFFECT",
                            "NO_BLIND_RETRY_ON_UNCERTAIN_TIMEOUT",
                            "MONOTONIC_STATE_MACHINE",
                        ],
                    ),
                },
                tokens_used=0,
                model_name="offline-v2",
            )

        if stage_id == "02_functional":
            src_dir = repo_root / proj.get("source_dir", "src/main/java")
            impacted = [
                str(p.relative_to(repo_root))
                for p in sorted(src_dir.rglob("*.java"))[:8]
            ] if src_dir.exists() else ["src/main/java"]
            return RunnerResponse(
                output={
                    "requirement_id": req_id,
                    "impacted_modules": impacted,
                    "state_transitions": [
                        "INIT -> PROCESSING -> SUCCEEDED -> REFUNDED",
                        "INIT -> PROCESSING -> FAILED",
                        "INIT -> PROCESSING -> UNKNOWN_TIMEOUT -> SUCCEEDED|FAILED",
                    ],
                    "downstream_regression_scope": [proj.get("commands", {}).get("test", "mvn -B test")],
                },
                tokens_used=0,
                model_name="offline-v2",
            )

        if stage_id == "03_design":
            cd_cfg = proj.get("cd", {})
            return RunnerResponse(
                output={
                    "requirement_id": req_id,
                    "api_contracts": [f"GET {cd_cfg.get('health_endpoint', '/actuator/health')} -> 200 UP"],
                    "data_model_constraints": ["BigDecimal for monetary fields", "Immutable audit ledger"],
                    "fault_degradation_plan": [
                        "Timeout -> UNKNOWN_TIMEOUT without blind retry",
                        "Overload -> HTTP 429 fast fail",
                    ],
                    "rollback_plan": f"CD mode={cd_cfg.get('mode', 'dry_run')}; retain stable release for auto-rollback.",
                },
                tokens_used=0,
                model_name="offline-v2",
            )

        if stage_id == "04_coding":
            return RunnerResponse(
                output={
                    "requirement_id": req_id,
                    "target_project": project_name,
                    "changed_files": context.get("stages", {}).get("02_functional", {}).get("impacted_modules", ["pom.xml"]),
                },
                tokens_used=0,
                model_name="offline-v2",
            )

        if stage_id == "05_test_fault":
            return RunnerResponse(
                output={
                    "requirement_id": req_id,
                    "boundary_cases": [
                        "zero_and_negative_amount_rejected",
                        "excess_scale_and_max_limit_rejected",
                        "idempotent_replay_and_payload_conflict",
                    ],
                    "fault_injection_cases": [
                        "channel_timeout_marks_unknown_timeout",
                        "channel_500_marks_failed",
                        "rate_limit_returns_429",
                    ],
                },
                tokens_used=0,
                model_name="offline-v2",
            )

        if stage_id == "06_review":
            findings = context.get("static_review_findings", [])
            blocking = [f for f in findings if f.get("severity") in ("CRITICAL", "HIGH")]
            return RunnerResponse(
                output={
                    "requirement_id": req_id,
                    "verdict": "APPROVE" if not blocking else "REQUEST_CHANGES",
                    "findings": findings,
                    "checked_invariants": [f"packs={proj.get('packs', [])}"],
                },
                tokens_used=0,
                model_name="offline-v2",
            )

        if stage_id == "07_cd":
            cd_cfg = proj.get("cd", {})
            return RunnerResponse(
                output={
                    "requirement_id": req_id,
                    "cd_mode": cd_cfg.get("mode", "dry_run"),
                    "health_endpoint": cd_cfg.get("health_endpoint", "/actuator/health"),
                },
                tokens_used=0,
                model_name="offline-v2",
            )

        raise ValueError(f"Unknown stage_id: {stage_id}")
