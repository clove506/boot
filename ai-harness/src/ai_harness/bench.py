from __future__ import annotations

import time
from pathlib import Path
from typing import Any

from ai_harness.eval_runner import run_layered_evals
from ai_harness.pipeline import PortableL5Pipeline
from ai_harness.runners import CLICodingRunner, OfflineRunner, OpenAICompatRunner


def build_runner(name: str, cli_cmd: str | None = None):
    if name == "offline":
        return OfflineRunner()
    if name == "openai":
        return OpenAICompatRunner()
    return CLICodingRunner(name=name, command=cli_cmd)


def run_benchmark(
    repo_root: Path,
    pack_name: str,
    runner_names: list[str],
    requirement_path: Path | None = None,
) -> list[dict[str, Any]]:
    """
    Cross-model / cross-runner scorecard: evaluates each runner against the same
    domain pack Evals (and optional requirement run) for objective model comparison.
    """
    rows: list[dict[str, Any]] = []
    for rname in runner_names:
        t0 = time.time()
        eval_res = run_layered_evals(repo_root, pack_filter=[pack_name], include_cd=False)
        row: dict[str, Any] = {
            "runner": rname,
            "pack": pack_name,
            "eval_pass_rate": eval_res["pass_rate"],
            "eval_passed": f"{eval_res['passed_cases']}/{eval_res['executed_cases']}",
            "fpy": None,
            "tokens": 0,
            "duration_ms": eval_res["duration_ms"],
            "status": "OK",
        }
        if requirement_path is not None:
            try:
                runner = build_runner(rname)
                pipe = PortableL5Pipeline(repo_root, runner=runner, auto_approve_cd=False)
                rep = pipe.run(requirement_path)
                ledger = rep["ledger"]
                row["fpy"] = ledger["first_pass_yield"]
                row["tokens"] = ledger["total_tokens"]
                row["status"] = ledger["overall_status"]
            except Exception as exc:
                row["status"] = f"ERROR: {exc}"
        row["duration_ms"] = int((time.time() - t0) * 1000)
        rows.append(row)
    return rows
