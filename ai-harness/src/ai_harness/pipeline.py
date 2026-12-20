from __future__ import annotations

import json
import subprocess
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ai_harness.config import (
    load_layered_glossary,
    load_layered_rules,
    load_layered_skills,
    load_project_config,
)
from ai_harness.models import GateCheck, LedgerRecord, StageResult
from ai_harness.runners.base import AgentRunner
from ai_harness.verifiers.build_test_gate import run_build_gate, run_test_and_boundary_gate
from ai_harness.verifiers.cd_gate import run_cd_gate
from ai_harness.verifiers.governance_gate import (
    build_module_map,
    classify_merge_danger,
    verify_glossary_compliance,
    verify_smart_zone_budget,
)
from ai_harness.verifiers.schema_gate import verify_stage_schema
from ai_harness.verifiers.static_review_gate import run_static_review_gate

STAGE_ORDER = [
    "01_requirement",
    "02_functional",
    "03_design",
    "04_coding",
    "05_test_fault",
    "06_review",
    "07_cd",
]


class PortableL5Pipeline:
    """
    Zero-hardcoding 7-stage L5 AI Coding Pipeline (v0.3).
    Enforces hard deterministic constraints:
      - Smart Zone context token & effort budget per stage
      - Ubiquitous Language glossary compliance (Stages 01-03)
      - Compact module_map injection (prevents duplicate logic)
      - Layered static safety + anti-entropy scan (Stage 06)
      - Merge Danger classification (LOW/MEDIUM/CRITICAL) escalating approval
      - Optional git branch or worktree isolation
    """

    def __init__(
        self,
        repo_root: Path,
        runner: AgentRunner,
        auto_approve_cd: bool = False,
        branch_isolate: bool = False,
        worktree_isolate: bool = False,
    ):
        self.repo_root = repo_root.resolve()
        self.project_cfg = load_project_config(self.repo_root)
        self.packs: list[str] = self.project_cfg.get("packs", ["java-spring"])
        self.skills = load_layered_skills(self.repo_root, self.packs)
        self.rules = load_layered_rules(self.repo_root, self.packs)
        self.glossary = load_layered_glossary(self.repo_root, self.packs)
        self.runner = runner
        self.auto_approve_cd = auto_approve_cd
        self.branch_isolate = branch_isolate or bool(self.project_cfg.get("git", {}).get("branch_isolation", False))
        self.worktree_isolate = worktree_isolate
        self.runs_dir = self.repo_root / ".ai-harness/runs"
        self.incidents_dir = self.repo_root / ".ai-harness/incidents"
        self.runs_dir.mkdir(parents=True, exist_ok=True)
        self.incidents_dir.mkdir(parents=True, exist_ok=True)

    def _setup_isolation(self, req_id: str) -> tuple[str | None, Path]:
        prefix = self.project_cfg.get("git", {}).get("branch_prefix", "ai-harness/")
        if self.worktree_isolate:
            branch = f"{prefix}{req_id.lower()}-{uuid.uuid4().hex[:4]}"
            wt_dir = self.repo_root / ".ai-harness/worktrees" / branch.replace("/", "-")
            wt_dir.parent.mkdir(parents=True, exist_ok=True)
            proc = subprocess.run(
                ["git", "worktree", "add", "-b", branch, str(wt_dir)],
                cwd=str(self.repo_root),
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode == 0:
                return branch, wt_dir
        if self.branch_isolate:
            branch = f"{prefix}{req_id.lower()}-{uuid.uuid4().hex[:4]}"
            proc = subprocess.run(
                ["git", "checkout", "-b", branch],
                cwd=str(self.repo_root),
                capture_output=True,
                text=True,
                check=False,
            )
            if proc.returncode == 0:
                return branch, self.repo_root
        return None, self.repo_root

    def _record_incident(self, run_id: str, stage_id: str, gates: list[GateCheck], context: dict[str, Any]) -> Path:
        inc_path = self.incidents_dir / f"INC-{run_id}-{stage_id}.json"
        payload = {
            "run_id": run_id,
            "project_name": self.project_cfg.get("project_name"),
            "stage_id": stage_id,
            "failed_gates": [g.to_dict() for g in gates if not g.passed],
            "findings": context.get("static_review_findings", []),
            "timestamp_utc": datetime.now(timezone.utc).isoformat(),
        }
        inc_path.write_text(json.dumps(payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return inc_path

    def _load_module_map_summary(self) -> list[str]:
        map_path = self.repo_root / ".ai-harness/module_map.json"
        data = json.loads(map_path.read_text(encoding="utf-8")) if map_path.exists() else build_module_map(self.repo_root, self.project_cfg)
        return [f"{m['package']}.{m['symbol']} ({m['kind']})" for m in data.get("modules", [])]

    def run(self, requirement_path: Path) -> dict[str, Any]:
        req = json.loads(requirement_path.read_text(encoding="utf-8"))
        req_id = req.get("requirement_id", "REQ-000")
        run_id = f"RUN-{datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S')}-{uuid.uuid4().hex[:6]}"
        run_dir = self.runs_dir / run_id
        run_dir.mkdir(parents=True, exist_ok=True)

        created_branch, exec_root = self._setup_isolation(req_id)
        t0 = time.time()
        context: dict[str, Any] = {
            "requirement": req,
            "project": self.project_cfg,
            "glossary_canonical_terms": {k: v.get("canonical") for k, v in self.glossary.items()},
            "module_map": self._load_module_map_summary(),
            "stages": {},
        }
        results: list[StageResult] = []
        new_assets: list[str] = []
        human_interventions = 0
        overall_status = "PASSED"
        merge_danger = "LOW"

        for stage_id in STAGE_ORDER:
            skill = self.skills[stage_id]
            st0 = time.time()
            gates: list[GateCheck] = []

            # Hard constraint 1: Smart Zone context token & effort budget
            gates.extend(verify_smart_zone_budget(stage_id, skill, context))

            if stage_id == "06_review":
                rev_gates, findings = run_static_review_gate(exec_root, self.project_cfg, self.rules)
                context["static_review_findings"] = findings
                gates.extend(rev_gates)

                changed = context.get("stages", {}).get("04_coding", {}).get("changed_files", [])
                merge_danger, danger_hits = classify_merge_danger(changed, self.project_cfg)
                gates.append(
                    GateCheck(
                        name="06_review:merge_danger_classified",
                        passed=True,
                        detail=f"merge_danger={merge_danger}, hits={danger_hits[:4]}",
                    )
                )

            requires_approval = bool(skill.get("requires_human_approval")) or (
                stage_id == "07_cd" and merge_danger == "CRITICAL"
            )
            if requires_approval and not self.auto_approve_cd:
                human_interventions += 1
                gates.append(
                    GateCheck(
                        name=f"{stage_id}:human_approval",
                        passed=False,
                        detail=(
                            f"merge_danger={merge_danger}; CD requires explicit human approval "
                            "(pass --auto-approve-cd for unattended drill)."
                        ),
                    )
                )
                art = run_dir / f"{stage_id}.json"
                art.write_text(json.dumps({"status": "BLOCKED_FOR_APPROVAL", "merge_danger": merge_danger}, indent=2), encoding="utf-8")
                results.append(
                    StageResult(
                        stage_id=stage_id,
                        stage_name=skill["name"],
                        status="BLOCKED_FOR_APPROVAL",
                        duration_ms=int((time.time() - st0) * 1000),
                        tokens_used=0,
                        runner_name=self.runner.name,
                        artifact_path=str(art.relative_to(self.repo_root)),
                        gates=gates,
                        summary=f"Waiting for human approval (merge_danger={merge_danger}).",
                    )
                )
                overall_status = "BLOCKED_FOR_APPROVAL"
                break

            resp = self.runner.invoke(stage_id, skill, context, exec_root)
            output = resp.output
            gates.extend(verify_stage_schema(stage_id, output, skill))

            # Hard constraint 2: Ubiquitous Language glossary check (Stages 01-03)
            if stage_id in ("01_requirement", "02_functional", "03_design"):
                gates.extend(verify_glossary_compliance(stage_id, output, self.glossary))

            if stage_id == "04_coding":
                gates.extend(run_build_gate(exec_root, self.project_cfg))
            elif stage_id == "05_test_fault":
                gates.extend(run_test_and_boundary_gate(exec_root, self.project_cfg))
            elif stage_id == "06_review":
                output["merge_danger"] = merge_danger
                verdict_ok = output.get("verdict") == "APPROVE"
                gates.append(
                    GateCheck(
                        name="06_review:reviewer_verdict",
                        passed=verdict_ok,
                        detail=f"verdict={output.get('verdict')}, merge_danger={merge_danger}, findings={len(output.get('findings', []))}",
                    )
                )
            elif stage_id == "07_cd":
                cd_gates, cd_evidence = run_cd_gate(exec_root, self.project_cfg)
                gates.extend(cd_gates)
                output["cd_evidence"] = cd_evidence

            stage_ok = all(g.passed for g in gates if g.blocking)
            art = run_dir / f"{stage_id}.json"
            art.write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
            context["stages"][stage_id] = output

            results.append(
                StageResult(
                    stage_id=stage_id,
                    stage_name=skill["name"],
                    status="PASSED" if stage_ok else "FAILED",
                    duration_ms=int((time.time() - st0) * 1000),
                    tokens_used=resp.tokens_used,
                    runner_name=f"{self.runner.name}:{resp.model_name}",
                    artifact_path=str(art.relative_to(self.repo_root)),
                    gates=gates,
                    summary="; ".join(f"{g.name}={'OK' if g.passed else 'FAIL'}" for g in gates),
                )
            )

            if not stage_ok:
                overall_status = "FAILED"
                inc = self._record_incident(run_id, stage_id, gates, context)
                new_assets.append(str(inc.relative_to(self.repo_root)))
                break

        all_gates = [g for r in results for g in r.gates]
        passed_gates = sum(1 for g in all_gates if g.passed)
        passed_stages = sum(1 for r in results if r.status == "PASSED")
        summary_path = run_dir / "summary.json"
        new_assets.append(str(summary_path.relative_to(self.repo_root)))

        ledger = LedgerRecord(
            run_id=run_id,
            project_name=self.project_cfg.get("project_name", self.repo_root.name),
            requirement_id=req_id,
            runner=self.runner.name,
            timestamp_utc=datetime.now(timezone.utc).isoformat(),
            overall_status=overall_status,
            total_duration_ms=int((time.time() - t0) * 1000),
            total_tokens=sum(r.tokens_used for r in results),
            human_interventions=human_interventions,
            first_pass_yield=round(passed_stages / len(STAGE_ORDER), 4),
            deterministic_gates_passed=passed_gates,
            deterministic_gates_total=len(all_gates),
            new_assets_created=new_assets,
        )

        report = {
            "branch": created_branch,
            "exec_root": str(exec_root),
            "merge_danger": merge_danger,
            "packs": self.packs,
            "ledger": ledger.to_dict(),
            "stages": [r.to_dict() for r in results],
        }
        summary_path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        ledger_file = self.runs_dir / "cost_ledger.jsonl"
        with ledger_file.open("a", encoding="utf-8") as fh:
            fh.write(json.dumps(ledger.to_dict(), ensure_ascii=False) + "\n")

        return report
