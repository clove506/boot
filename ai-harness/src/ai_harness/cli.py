from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from ai_harness.bench import build_runner, run_benchmark
from ai_harness.config import get_personal_packs_dir, load_project_config
from ai_harness.detector import detect_java_project, write_project_config
from ai_harness.distiller import distill_incident_to_eval
from ai_harness.eval_runner import run_layered_evals
from ai_harness.pipeline import PortableL5Pipeline
from ai_harness.verifiers.governance_gate import run_doc_and_module_audit


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="ai-harness",
        description="Portable L5 AI Coding Harness CLI (zero-intrusion, 3-layer packs, model-agnostic)",
    )
    parser.add_argument("--repo", default=".", help="Target repository directory (default: current directory)")
    sub = parser.add_subparsers(dest="command", required=True)

    # 1. init
    p_init = sub.add_parser("init", help="Auto-detect Java/Spring project and create .ai-harness/project.json")
    p_init.add_argument("--packs", default="java-spring,payment-safety", help="Comma-separated domain packs")

    # 2. run
    p_run = sub.add_parser("run", help="Run the 7-stage L5 AI Coding pipeline on target repo")
    p_run.add_argument("--req", required=True, help="Path to requirement JSON")
    p_run.add_argument("--runner", default="offline", help="Runner: offline | openai | codex | claude | gemini | custom")
    p_run.add_argument("--cli-cmd", default=None, help="Custom CLI command for CLI runner")
    p_run.add_argument("--auto-approve-cd", action="store_true", help="Approve Stage 07 CD automatically")
    p_run.add_argument("--branch-isolate", action="store_true", help="Create isolated git branch before Stage 04")
    p_run.add_argument("--worktree-isolate", action="store_true", help="Create isolated git worktree for parallel multi-agent execution")

    # 3. eval
    p_eval = sub.add_parser("eval", help="Run 3-layer Eval benchmark suite")
    p_eval.add_argument("--packs", default=None, help="Override packs (comma-separated)")
    p_eval.add_argument("--include-cd", action="store_true", help="Include live CD auto-rollback drill")

    # 4. distill
    p_dist = sub.add_parser("distill", help="Sanitize an incident and promote it into your personal pack")
    p_dist.add_argument("--pack", default="payment-safety", help="Target personal pack name")
    p_dist.add_argument("--incident", default=None, help="Path to incident JSON (default: latest in .ai-harness/incidents)")
    p_dist.add_argument("--demo-incident", action="store_true", help="Run with a realistic synthetic company incident to verify sanitization")
    p_dist.add_argument("--yes", action="store_true", help="Write sanitized Eval Case into ~/.ai-harness/packs/<pack>/evals/")

    # 5. bench
    p_bench = sub.add_parser("bench", help="Compare multiple runners/models on the same domain pack")
    p_bench.add_argument("--pack", default="payment-safety", help="Domain pack to benchmark")
    p_bench.add_argument("--runners", default="offline", help="Comma-separated runner names (e.g. offline,codex,claude)")
    p_bench.add_argument("--req", default=None, help="Optional requirement JSON to also measure FPY & tokens")

    # 6. doc-audit
    p_audit = sub.add_parser("doc-audit", help="Audit module_map.json freshness and markdown doc links for drift")
    p_audit.add_argument("--fix", action="store_true", help="Regenerate .ai-harness/module_map.json to match source tree")

    # 7. metrics
    sub.add_parser("metrics", help="Show cumulative cost & human intervention ledger")

    args = parser.parse_args(argv)
    repo_root = Path(args.repo).resolve()

    if args.command == "init":
        packs = [p.strip() for p in args.packs.split(",") if p.strip()]
        cfg = detect_java_project(repo_root, packs=packs)
        cfg_path = write_project_config(repo_root, cfg)
        print(f"Initialized {cfg_path}")
        print(json.dumps(cfg, ensure_ascii=False, indent=2))
        return 0

    if args.command == "run":
        runner = build_runner(args.runner, args.cli_cmd)
        pipeline = PortableL5Pipeline(
            repo_root,
            runner=runner,
            auto_approve_cd=args.auto_approve_cd,
            branch_isolate=args.branch_isolate,
            worktree_isolate=args.worktree_isolate,
        )
        req_path = Path(args.req)
        if not req_path.is_absolute():
            req_path = (repo_root / req_path).resolve() if (repo_root / req_path).exists() else req_path.resolve()
        report = pipeline.run(req_path)
        ledger = report["ledger"]
        print(f"=== AI-HARNESS {ledger['overall_status']} [{ledger['project_name']}] ({ledger['run_id']}) ===")
        print(f"Packs: {report['packs']} | Runner: {ledger['runner']} | Merge Danger: {report.get('merge_danger', 'UNKNOWN')}")
        for st in report["stages"]:
            print(f"  [{st['status']}] {st['stage_id']} ({st['stage_name']}) - {st['duration_ms']}ms | {st['summary']}")
        print(
            f"Gates: {ledger['deterministic_gates_passed']}/{ledger['deterministic_gates_total']} | "
            f"FPY: {ledger['first_pass_yield']} | Tokens: {ledger['total_tokens']} | "
            f"Human Interventions: {ledger['human_interventions']}"
        )
        return 0 if ledger["overall_status"] == "PASSED" else 1

    if args.command == "eval":
        packs = [p.strip() for p in args.packs.split(",") if p.strip()] if args.packs else None
        res = run_layered_evals(repo_root, pack_filter=packs, include_cd=args.include_cd)
        print(
            f"=== LAYERED EVAL ({res['packs']}): "
            f"{res['passed_cases']}/{res['executed_cases']} PASSED ({res['pass_rate']*100:.1f}%) "
            f"[rules={res['rules_loaded']}] ==="
        )
        for r in res["results"]:
            tag = "SKIP" if r["skipped"] else ("PASS" if r["passed"] else "FAIL")
            print(f"  [{tag}] {r['case_id']} ({r['pack']}) - {r['scenario']} | {r['detail']}")
        return 0 if res["passed_cases"] == res["executed_cases"] else 1

    if args.command == "distill":
        if args.demo_incident:
            incident = {
                "run_id": "DEMO-INC-001",
                "findings": [
                    {
                        "rule_id": "FIN-001",
                        "message": "Detected double amount in com.acme.paycore.SettlementOrder for ORD-99887766 (owner alice@acme.com, ip 10.22.4.19, key sk-live-1234567890abcdef)",
                        "snippet": "package com.acme.paycore.ledger; public class Order { private double amount; /* ORD-99887766 */ }",
                    }
                ],
            }
        else:
            if args.incident:
                inc_path = Path(args.incident)
            else:
                inc_dir = repo_root / ".ai-harness/incidents"
                files = sorted(inc_dir.glob("INC-*.json")) if inc_dir.exists() else []
                if not files:
                    print("No incidents found in .ai-harness/incidents/. Use --demo-incident to test sanitization.")
                    return 1
                inc_path = files[-1]
            incident = json.loads(inc_path.read_text(encoding="utf-8"))

        draft, written = distill_incident_to_eval(
            incident=incident,
            pack_name=args.pack,
            write_to_personal_pack=args.yes,
        )
        print("=== SANITIZED EVAL DRAFT ===")
        print(json.dumps(draft, ensure_ascii=False, indent=2))
        if written:
            print(f"Promoted to personal pack: {written}")
        else:
            print(f"Dry-run only. Re-run with --yes to save under {get_personal_packs_dir() / args.pack / 'evals'}")
        return 0

    if args.command == "bench":
        runners = [r.strip() for r in args.runners.split(",") if r.strip()]
        req_p = Path(args.req).resolve() if args.req else None
        rows = run_benchmark(repo_root, pack_name=args.pack, runner_names=runners, requirement_path=req_p)
        print(f"=== CROSS-RUNNER BENCHMARK (pack={args.pack}) ===")
        for r in rows:
            print(
                f"  runner={r['runner']:<10} | eval={r['eval_passed']} ({r['eval_pass_rate']*100:.1f}%) | "
                f"fpy={r['fpy']} | tokens={r['tokens']} | {r['duration_ms']}ms | {r['status']}"
            )
        return 0

    if args.command == "doc-audit":
        cfg = load_project_config(repo_root)
        gates, audit_report = run_doc_and_module_audit(repo_root, cfg, fix=args.fix)
        all_ok = all(g.passed for g in gates)
        print(f"=== DOC & MODULE AUDIT: {'PASSED' if all_ok else 'FAILED'} ===")
        for g in gates:
            print(f"  [{'PASS' if g.passed else 'FAIL'}] {g.name} | {g.detail}")
        return 0 if all_ok else 1

    if args.command == "metrics":
        ledger_file = repo_root / ".ai-harness/runs/cost_ledger.jsonl"
        if not ledger_file.exists():
            print("No runs recorded in .ai-harness/runs/cost_ledger.jsonl yet.")
            return 0
        records = [json.loads(line) for line in ledger_file.read_text(encoding="utf-8").splitlines() if line.strip()]
        avg_fpy = sum(r["first_pass_yield"] for r in records) / len(records)
        avg_int = sum(r["human_interventions"] for r in records) / len(records)
        print(f"Total runs: {len(records)} | Avg FPY: {avg_fpy*100:.1f}% | Avg Human Interventions: {avg_int:.2f}")
        for r in records[-5:]:
            print(
                f"  {r['run_id']} | {r['project_name']} | {r['requirement_id']} | {r['overall_status']} | "
                f"gates={r['deterministic_gates_passed']}/{r['deterministic_gates_total']} | "
                f"{r['total_duration_ms']}ms | tokens={r['total_tokens']}"
            )
        return 0

    return 1


if __name__ == "__main__":
    sys.exit(main())
