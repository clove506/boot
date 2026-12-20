from __future__ import annotations

import shlex
import subprocess
from pathlib import Path
from typing import Any

from ai_harness.models import GateCheck


def run_shell_command(cmd: str, cwd: Path, timeout: int = 240) -> tuple[bool, str]:
    if not cmd.strip():
        return True, "No command configured (skipped)."
    proc = subprocess.run(
        shlex.split(cmd),
        cwd=str(cwd),
        capture_output=True,
        text=True,
        timeout=timeout,
        check=False,
    )
    output = (proc.stdout or "") + "\n" + (proc.stderr or "")
    lines = [
        line for line in output.splitlines()
        if any(k in line for k in ("Tests run:", "BUILD SUCCESS", "BUILD FAILURE", "FAILED", "PASSED"))
    ]
    summary = " | ".join(lines[-4:]) if lines else output.strip()[-300:]
    return proc.returncode == 0, summary or f"exit_code={proc.returncode}"


def run_build_gate(repo_root: Path, project_cfg: dict[str, Any]) -> list[GateCheck]:
    build_cmd = project_cfg.get("commands", {}).get("build", "")
    ok, summary = run_shell_command(build_cmd, repo_root)
    return [GateCheck(name="04_coding:project_build", passed=ok, detail=f"`{build_cmd}` -> {summary}")]


def run_test_and_boundary_gate(repo_root: Path, project_cfg: dict[str, Any]) -> list[GateCheck]:
    test_cmd = project_cfg.get("commands", {}).get("test", "")
    test_dir = repo_root / project_cfg.get("test_dir", "src/test/java")
    test_files = list(test_dir.rglob("*Test.java")) if test_dir.exists() else []
    has_boundary_or_fault = any(
        "boundary" in p.name.lower() or "fault" in p.name.lower() for p in test_files
    )

    ok, summary = run_shell_command(test_cmd, repo_root)
    return [
        GateCheck(
            name="05_test_fault:test_suite_execution",
            passed=ok,
            detail=f"`{test_cmd}` -> {summary}",
        ),
        GateCheck(
            name="05_test_fault:boundary_or_fault_coverage_present",
            passed=has_boundary_or_fault,
            detail=(
                f"Detected boundary/fault test files among {len(test_files)} test classes."
                if has_boundary_or_fault
                else "No *Boundary*/*Fault* test class found; add boundary & fault injection tests."
            ),
            blocking=False,
        ),
    ]
