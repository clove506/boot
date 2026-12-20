from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

from ai_harness.models import GateCheck

VALID_EFFORT_LEVELS = {"low", "medium", "high"}

DEFAULT_CRITICAL_PATTERNS = [
    "paymentorderservice",
    "paymentstatus",
    "ledger",
    "ratelimiter",
    "settlement",
    "refund",
    "reconcil",
    "migration",
    "security",
    "auth",
]
DEFAULT_MEDIUM_PATTERNS = ["controller", "gateway", "service", "config", "application.yml"]


def verify_smart_zone_budget(stage_id: str, skill: dict[str, Any], context: dict[str, Any]) -> list[GateCheck]:
    """
    Hard constraint preventing context overload ("Dumb Zone") and blind extra-high effort burn.
    """
    effort = skill.get("effort_level", "medium")
    max_tokens = int(skill.get("max_context_tokens", 150000))
    estimated_tokens = len(json.dumps(context, ensure_ascii=False)) // 4

    effort_ok = effort in VALID_EFFORT_LEVELS
    budget_ok = estimated_tokens <= max_tokens
    return [
        GateCheck(
            name=f"{stage_id}:smart_zone_budget",
            passed=effort_ok and budget_ok,
            detail=(
                f"effort={effort}, est_context_tokens={estimated_tokens}/{max_tokens}"
                if effort_ok and budget_ok
                else f"Smart Zone violation: effort={effort} (valid={sorted(VALID_EFFORT_LEVELS)}), "
                     f"est_tokens={estimated_tokens} > max={max_tokens}"
            ),
        )
    ]


def verify_glossary_compliance(
    stage_id: str,
    output: dict[str, Any],
    glossary: dict[str, dict[str, Any]],
) -> list[GateCheck]:
    """
    Hard constraint enforcing Ubiquitous Language: fails if stage output uses
    forbidden/ambiguous aliases defined in the active layered glossary.json.
    """
    if not glossary:
        return []
    blob = json.dumps(output, ensure_ascii=False).lower()
    violations: list[str] = []
    for key, entry in glossary.items():
        canonical = entry.get("canonical", key)
        for alias in entry.get("avoid_aliases", []):
            if re.search(rf"\b{re.escape(alias.lower())}\b", blob):
                violations.append(f"'{alias}' (use '{canonical}')")

    return [
        GateCheck(
            name=f"{stage_id}:glossary_compliance",
            passed=len(violations) == 0,
            detail=(
                f"Checked against {len(glossary)} canonical domain terms; 0 ambiguous aliases."
                if not violations
                else f"Ambiguous glossary aliases detected: {violations}"
            ),
        )
    ]


def classify_merge_danger(
    changed_files: list[str],
    project_cfg: dict[str, Any],
) -> tuple[str, list[str]]:
    """
    Classifies change blast radius into LOW | MEDIUM | CRITICAL ("Merge Danger").
    CRITICAL changes force human approval before Stage 07 CD release.
    """
    patterns_cfg = project_cfg.get("merge_danger", {})
    crit_pats = [p.lower() for p in patterns_cfg.get("critical_patterns", DEFAULT_CRITICAL_PATTERNS)]
    med_pats = [p.lower() for p in patterns_cfg.get("medium_patterns", DEFAULT_MEDIUM_PATTERNS)]

    crit_hits: list[str] = []
    med_hits: list[str] = []
    for f in changed_files:
        fl = f.lower()
        if any(p in fl for p in crit_pats):
            crit_hits.append(f)
        elif any(p in fl for p in med_pats):
            med_hits.append(f)

    if crit_hits:
        return "CRITICAL", crit_hits
    if med_hits:
        return "MEDIUM", med_hits
    return "LOW", changed_files


def build_module_map(repo_root: Path, project_cfg: dict[str, Any]) -> dict[str, Any]:
    src_dir = repo_root / project_cfg.get("source_dir", "src/main/java")
    modules: list[dict[str, str]] = []
    if src_dir.exists():
        for jf in sorted(src_dir.rglob("*.java")):
            text = jf.read_text(encoding="utf-8", errors="ignore")
            pkg_match = re.search(r"^\s*package\s+([^;]+);", text, re.MULTILINE)
            type_match = re.search(r"\b(class|interface|enum|record)\s+([A-Za-z0-9_]+)", text)
            modules.append({
                "path": str(jf.relative_to(repo_root)),
                "package": pkg_match.group(1).strip() if pkg_match else "",
                "symbol": type_match.group(2) if type_match else jf.stem,
                "kind": type_match.group(1) if type_match else "file",
            })
    return {
        "schema_version": "1.0",
        "project_name": project_cfg.get("project_name", repo_root.name),
        "module_count": len(modules),
        "modules": modules,
    }


def run_doc_and_module_audit(
    repo_root: Path,
    project_cfg: dict[str, Any],
    fix: bool = False,
) -> tuple[list[GateCheck], dict[str, Any]]:
    """
    Deterministic anti-drift audit:
      1. Compares .ai-harness/module_map.json against actual source files.
      2. Checks markdown docs in repo_root for broken local file:// or relative file links.
    """
    expected_map = build_module_map(repo_root, project_cfg)
    map_path = repo_root / ".ai-harness/module_map.json"
    expected_paths = {m["path"] for m in expected_map["modules"]}

    stale_in_map: list[str] = []
    missing_from_map: list[str] = []
    if map_path.exists():
        current_map = json.loads(map_path.read_text(encoding="utf-8"))
        current_paths = {m["path"] for m in current_map.get("modules", [])}
        stale_in_map = sorted(current_paths - expected_paths)
        missing_from_map = sorted(expected_paths - current_paths)
    else:
        missing_from_map = sorted(expected_paths)

    if fix and (stale_in_map or missing_from_map or not map_path.exists()):
        map_path.parent.mkdir(parents=True, exist_ok=True)
        map_path.write_text(json.dumps(expected_map, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        stale_in_map = []
        missing_from_map = []

    broken_links: list[str] = []
    link_pattern = re.compile(r"\[[^\]]+\]\((?!https?://|mailto:|#)([^)]+)\)")
    for md_file in sorted(repo_root.glob("*.md")):
        text = md_file.read_text(encoding="utf-8", errors="ignore")
        for m in link_pattern.finditer(text):
            target = m.group(1).split("#")[0].strip()
            if target.startswith("file://"):
                tpath = Path(target[len("file://"):])
            else:
                tpath = (md_file.parent / target).resolve()
            if not tpath.exists():
                broken_links.append(f"{md_file.name} -> {target}")

    map_ok = not stale_in_map and not missing_from_map
    links_ok = len(broken_links) == 0
    gates = [
        GateCheck(
            name="audit:module_map_freshness",
            passed=map_ok,
            detail=(
                f"module_map.json is in sync ({len(expected_paths)} source files)."
                if map_ok
                else f"module_map drift: stale={stale_in_map}, missing={missing_from_map} (run `ai-harness doc-audit --fix`)"
            ),
        ),
        GateCheck(
            name="audit:markdown_links_valid",
            passed=links_ok,
            detail=(
                "0 broken local markdown links."
                if links_ok
                else f"Broken local doc links: {broken_links}"
            ),
        ),
    ]
    report = {
        "module_count": len(expected_paths),
        "stale_in_map": stale_in_map,
        "missing_from_map": missing_from_map,
        "broken_links": broken_links,
        "fixed": fix,
    }
    return gates, report
