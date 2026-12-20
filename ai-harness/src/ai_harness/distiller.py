from __future__ import annotations

import json
import re
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from ai_harness.config import get_personal_packs_dir

SANITIZE_PATTERNS: list[tuple[re.Pattern[str], str]] = [
    # Secrets / API tokens
    (re.compile(r"\b(sk|pk|ghp|gho|AIza)[-_A-Za-z0-9]{10,}\b"), "<REDACTED_SECRET>"),
    # Emails
    (re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "<REDACTED_EMAIL>"),
    # IPv4 addresses
    (re.compile(r"\b(?:\d{1,3}\.){3}\d{1,3}\b"), "<REDACTED_IP>"),
    # Order / transaction / merchant IDs
    (re.compile(r"\b(ORD|TXN|MERCH|PAY|CH)-[A-Za-z0-9_-]{4,}\b"), r"\1-<REDACTED_ID>"),
    # Company Java package prefixes (e.g. com.acme.corp. -> com.example.payment.)
    (re.compile(r"\bcom\.(?!payment\.boot\b|example\b)[a-z0-9_]+\.[a-z0-9_]+\."), "com.example.payment."),
]


def sanitize_text(text: str) -> str:
    cleaned = text
    for pat, repl in SANITIZE_PATTERNS:
        cleaned = pat.sub(repl, cleaned)
    return cleaned


def distill_incident_to_eval(
    incident: dict[str, Any],
    pack_name: str,
    rule_id: str | None = None,
    code_snippet: str | None = None,
    write_to_personal_pack: bool = False,
) -> tuple[dict[str, Any], Path | None]:
    """
    Sanitizes an incident snapshot and generates a reusable personal-pack Eval Case JSON.
    Protects company IP by stripping company packages, order IDs, emails, IPs, and tokens.
    """
    findings = incident.get("findings", [])
    first_finding = findings[0] if findings else {}
    target_rule = rule_id or first_finding.get("rule_id", "FIN-001")
    raw_snippet = code_snippet or first_finding.get(
        "snippet",
        "public class DistilledCase { private double amount; }",
    )
    raw_scenario = first_finding.get(
        "message",
        f"Regression guard distilled from incident {incident.get('run_id', 'manual')}",
    )

    clean_snippet = sanitize_text(raw_snippet)
    clean_scenario = sanitize_text(raw_scenario)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%d%H%M%S")
    case_id = f"EVAL-DISTILLED-{stamp}"

    eval_case = {
        "case_id": case_id,
        "pack": pack_name,
        "kind": "static_review_negative",
        "scenario": clean_scenario,
        "distilled_at_utc": datetime.now(timezone.utc).isoformat(),
        "input": {
            "filename": "SanitizedDistilledCase.java",
            "code": clean_snippet,
        },
        "expected": {
            "must_trigger_rule": target_rule,
        },
    }

    written_path: Path | None = None
    if write_to_personal_pack:
        target_dir = get_personal_packs_dir() / pack_name / "evals"
        target_dir.mkdir(parents=True, exist_ok=True)
        written_path = target_dir / f"{case_id}.json"
        written_path.write_text(json.dumps(eval_case, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    return eval_case, written_path
