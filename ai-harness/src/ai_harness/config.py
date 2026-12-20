from __future__ import annotations

import json
import os
from pathlib import Path
from typing import Any


def get_builtin_packs_dir() -> Path:
    # Works both from editable repo layout (ai-harness/src/ai_harness -> ai-harness/packs)
    # and when AI_HARNESS_PACKS_DIR is overridden.
    env_dir = os.environ.get("AI_HARNESS_PACKS_DIR")
    if env_dir:
        return Path(env_dir).expanduser().resolve()
    return Path(__file__).resolve().parents[2] / "packs"


def get_personal_packs_dir() -> Path:
    env_dir = os.environ.get("AI_HARNESS_HOME")
    base = Path(env_dir).expanduser().resolve() if env_dir else (Path.home() / ".ai-harness")
    return base / "packs"


def load_project_config(repo_root: Path) -> dict[str, Any]:
    cfg_path = repo_root / ".ai-harness/project.json"
    if not cfg_path.exists():
        raise FileNotFoundError(
            f"No .ai-harness/project.json found in {repo_root}. Run `ai-harness init` first."
        )
    return json.loads(cfg_path.read_text(encoding="utf-8"))


def load_layered_skills(repo_root: Path, pack_names: list[str]) -> dict[str, Any]:
    """
    3-layer skill merge:
      Layer 1: Built-in universal skills (packs/_builtin/skills.json)
      Layer 2: Personal domain packs (~/.ai-harness/packs/<pack>/skills.json)
      Layer 3: Repo-local overrides (<repo>/.ai-harness/skills.json)
    """
    merged: dict[str, Any] = {}
    builtin_dir = get_builtin_packs_dir()
    personal_dir = get_personal_packs_dir()

    candidates = [builtin_dir / "_builtin/skills.json"]
    for p in pack_names:
        candidates.append(builtin_dir / p / "skills.json")
        candidates.append(personal_dir / p / "skills.json")
    candidates.append(repo_root / ".ai-harness/skills.json")

    for path in candidates:
        if path.exists():
            data = json.loads(path.read_text(encoding="utf-8"))
            for stage_id, spec in data.items():
                if stage_id in merged:
                    merged[stage_id].update(spec)
                else:
                    merged[stage_id] = dict(spec)
    return merged


def load_layered_rules(repo_root: Path, pack_names: list[str]) -> list[dict[str, Any]]:
    """
    3-layer static review rules merge (later layers override same rule_id):
      Layer 1: Built-in packs
      Layer 2: Personal packs (~/.ai-harness/packs/<pack>/rules.json)
      Layer 3: Repo-local (<repo>/.ai-harness/rules/*.json)
    """
    by_id: dict[str, dict[str, Any]] = {}
    builtin_dir = get_builtin_packs_dir()
    personal_dir = get_personal_packs_dir()

    rule_files: list[Path] = []
    for p in pack_names:
        rule_files.append(builtin_dir / p / "rules.json")
        rule_files.append(personal_dir / p / "rules.json")

    local_rules_dir = repo_root / ".ai-harness/rules"
    if local_rules_dir.exists():
        rule_files.extend(sorted(local_rules_dir.glob("*.json")))

    for rf in rule_files:
        if not rf.exists():
            continue
        items = json.loads(rf.read_text(encoding="utf-8"))
        if isinstance(items, dict):
            items = [items]
        for rule in items:
            by_id[rule["rule_id"]] = rule

    return list(by_id.values())


def load_layered_evals(repo_root: Path, pack_names: list[str]) -> list[dict[str, Any]]:
    """
    3-layer Eval benchmark merge:
      Layer 1: Built-in packs
      Layer 2: Personal packs (~/.ai-harness/packs/<pack>/evals/*.json)
      Layer 3: Repo-local (<repo>/.ai-harness/evals/*.json)
    """
    by_id: dict[str, dict[str, Any]] = {}
    builtin_dir = get_builtin_packs_dir()
    personal_dir = get_personal_packs_dir()

    eval_dirs: list[Path] = []
    for p in pack_names:
        eval_dirs.append(builtin_dir / p / "evals")
        eval_dirs.append(personal_dir / p / "evals")
    eval_dirs.append(repo_root / ".ai-harness/evals")

    for ed in eval_dirs:
        if not ed.exists():
            continue
        for ef in sorted(ed.glob("*.json")):
            case = json.loads(ef.read_text(encoding="utf-8"))
            case["_source"] = str(ef)
            by_id[case["case_id"]] = case

    return [by_id[k] for k in sorted(by_id.keys())]


def load_layered_glossary(repo_root: Path, pack_names: list[str]) -> dict[str, dict[str, Any]]:
    """
    3-layer ubiquitous language glossary merge:
      Layer 1: Built-in packs (packs/<pack>/glossary.json)
      Layer 2: Personal packs (~/.ai-harness/packs/<pack>/glossary.json)
      Layer 3: Repo-local (<repo>/.ai-harness/glossary.json)
    """
    terms: dict[str, dict[str, Any]] = {}
    builtin_dir = get_builtin_packs_dir()
    personal_dir = get_personal_packs_dir()

    candidates: list[Path] = []
    for p in pack_names:
        candidates.append(builtin_dir / p / "glossary.json")
        candidates.append(personal_dir / p / "glossary.json")
    candidates.append(repo_root / ".ai-harness/glossary.json")

    for path in candidates:
        if not path.exists():
            continue
        data = json.loads(path.read_text(encoding="utf-8"))
        for key, entry in data.get("terms", {}).items():
            terms[key] = dict(entry)
    return terms
