from __future__ import annotations

import re
from pathlib import Path
from typing import Any

from ai_harness.models import GateCheck


def evaluate_rules_on_text(filename: str, content: str, rules: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """
    Declarative static rule evaluator supporting 3-layer rule packs:
      - regex_forbid: fails if regex matches (optionally scoped by scope_contains)
      - order_before: fails if requires_present occurs without must_precede appearing earlier
      - must_coexist: fails if trigger_contains occurs without any token in require_any
    """
    findings: list[dict[str, Any]] = []

    for rule in rules:
        scope = rule.get("scope_contains")
        if scope and scope not in content:
            continue

        kind = rule.get("kind")
        if kind == "regex_forbid":
            flags = re.IGNORECASE if rule.get("flags") == "IGNORECASE" else 0
            match = re.search(rule["pattern"], content, flags)
            if match:
                findings.append({
                    "rule_id": rule["rule_id"],
                    "pack": rule.get("pack", "custom"),
                    "severity": rule.get("severity", "HIGH"),
                    "file": filename,
                    "snippet": match.group(0)[:120],
                    "message": rule["message"],
                })
        elif kind == "order_before":
            req_token = rule["requires_present"]
            prec_token = rule["must_precede"]
            if req_token in content:
                req_idx = content.find(req_token)
                prec_idx = content.find(prec_token)
                if prec_idx == -1 or prec_idx > req_idx:
                    findings.append({
                        "rule_id": rule["rule_id"],
                        "pack": rule.get("pack", "custom"),
                        "severity": rule.get("severity", "CRITICAL"),
                        "file": filename,
                        "snippet": req_token,
                        "message": rule["message"],
                    })
        elif kind == "must_coexist":
            trigger = rule["trigger_contains"]
            require_any = rule.get("require_any", [])
            if trigger in content and not any(tok in content for tok in require_any):
                findings.append({
                    "rule_id": rule["rule_id"],
                    "pack": rule.get("pack", "custom"),
                    "severity": rule.get("severity", "HIGH"),
                    "file": filename,
                    "snippet": trigger,
                    "message": rule["message"],
                })

    return findings


def run_static_review_gate(
    repo_root: Path,
    project_cfg: dict[str, Any],
    rules: list[dict[str, Any]],
) -> tuple[list[GateCheck], list[dict[str, Any]]]:
    src_root = repo_root / project_cfg.get("source_dir", "src/main/java")
    findings: list[dict[str, Any]] = []
    scanned = 0

    if src_root.exists():
        for jf in sorted(src_root.rglob("*.java")):
            scanned += 1
            rel = str(jf.relative_to(repo_root))
            findings.extend(evaluate_rules_on_text(rel, jf.read_text(encoding="utf-8", errors="ignore"), rules))

    blocking = [f for f in findings if f.get("severity") in ("CRITICAL", "HIGH")]
    gate = GateCheck(
        name="06_review:layered_static_safety_scan",
        passed=len(blocking) == 0,
        detail=(
            f"Scanned {scanned} Java files against {len(rules)} layered rules; 0 blocking violations."
            if not blocking
            else f"Blocked by {len(blocking)} violations: {[f['rule_id'] for f in blocking]}"
        ),
    )
    return [gate], findings
