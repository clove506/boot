from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from ai_harness.config import load_layered_evals, load_layered_rules, load_project_config
from ai_harness.verifiers.build_test_gate import run_shell_command
from ai_harness.verifiers.cd_gate import run_cd_gate
from ai_harness.verifiers.static_review_gate import evaluate_rules_on_text


def run_layered_evals(
    repo_root: Path,
    pack_filter: list[str] | None = None,
    include_cd: bool = False,
) -> dict[str, Any]:
    try:
        project_cfg = load_project_config(repo_root)
        packs = pack_filter or project_cfg.get("packs", ["java-spring", "payment-safety"])
    except FileNotFoundError:
        project_cfg = {"packs": pack_filter or ["java-spring", "payment-safety"], "cd": {"mode": "dry_run"}}
        packs = project_cfg["packs"]

    rules = load_layered_rules(repo_root, packs)
    cases = load_layered_evals(repo_root, packs)

    t0 = time.time()
    results: list[dict[str, Any]] = []
    for case in cases:
        case_id = case["case_id"]
        kind = case["kind"]

        if kind == "static_review_negative":
            findings = evaluate_rules_on_text(case["input"]["filename"], case["input"]["code"], rules)
            triggered = sorted({f["rule_id"] for f in findings})
            expected = case["expected"]["must_trigger_rule"]
            passed = expected in triggered
            detail = f"expected={expected}, triggered={triggered}"
        elif kind == "shell_command_test":
            cmd = case["input"]["command"]
            passed, detail = run_shell_command(cmd, repo_root)
        elif kind == "cd_auto_rollback":
            if not include_cd:
                results.append({
                    "case_id": case_id,
                    "pack": case.get("pack", "local"),
                    "scenario": case["scenario"],
                    "passed": True,
                    "skipped": True,
                    "detail": "Skipped in fast mode (pass --include-cd to run live rollback drill).",
                })
                continue
            gates, _ = run_cd_gate(repo_root, project_cfg)
            rb = next((g for g in gates if g.name == "07_cd:auto_rollback_drill"), None)
            passed = bool(rb and rb.passed)
            detail = rb.detail if rb else "rollback gate not executed"
        else:
            passed = False
            detail = f"Unsupported eval kind: {kind}"

        results.append({
            "case_id": case_id,
            "pack": case.get("pack", "local"),
            "scenario": case["scenario"],
            "passed": passed,
            "skipped": False,
            "detail": detail,
        })

    executed = [r for r in results if not r["skipped"]]
    passed_count = sum(1 for r in executed if r["passed"])
    return {
        "packs": packs,
        "rules_loaded": len(rules),
        "total_cases": len(results),
        "executed_cases": len(executed),
        "passed_cases": passed_count,
        "pass_rate": round(passed_count / len(executed), 4) if executed else 1.0,
        "duration_ms": int((time.time() - t0) * 1000),
        "results": results,
    }
