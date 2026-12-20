from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any


def detect_java_project(repo_root: Path, packs: list[str] | None = None) -> dict[str, Any]:
    """
    Zero-hardcoding project detector for heterogeneous Java / Spring Boot repos.
    Detects Maven vs Gradle, Java version, Spring Boot Actuator, Docker, and CD mode.
    """
    build_tool = "unknown"
    build_cmd = ""
    test_cmd = ""
    package_cmd = ""
    java_version = "21"
    has_actuator = False
    has_fault_endpoint = False

    pom = repo_root / "pom.xml"
    gradle = repo_root / "build.gradle"
    gradle_kts = repo_root / "build.gradle.kts"

    if pom.exists():
        build_tool = "maven"
        pom_text = pom.read_text(encoding="utf-8", errors="ignore")
        m = re.search(r"<java\.version>([^<]+)</java\.version>", pom_text)
        if m:
            java_version = m.group(1).strip()
        has_actuator = "spring-boot-starter-actuator" in pom_text
        build_cmd = "mvn -B test-compile"
        test_cmd = "mvn -B test"
        package_cmd = "mvn -B -DskipTests package"
    elif gradle.exists() or gradle_kts.exists():
        build_tool = "gradle"
        gfile = gradle if gradle.exists() else gradle_kts
        gtext = gfile.read_text(encoding="utf-8", errors="ignore")
        has_actuator = "spring-boot-starter-actuator" in gtext
        wrapper = "./gradlew" if (repo_root / "gradlew").exists() else "gradle"
        build_cmd = f"{wrapper} testClasses"
        test_cmd = f"{wrapper} test"
        package_cmd = f"{wrapper} bootJar"

    src_main = repo_root / "src/main/java"
    if src_main.exists():
        for jf in src_main.rglob("*.java"):
            txt = jf.read_text(encoding="utf-8", errors="ignore")
            if "/internal/faults" in txt:
                has_fault_endpoint = True
                break

    has_docker = (repo_root / "Dockerfile").exists()
    if build_tool == "maven" and has_actuator:
        cd_mode = "local_jar"
    elif has_docker:
        cd_mode = "docker"
    elif build_tool in ("maven", "gradle"):
        cd_mode = "ci_only"
    else:
        cd_mode = "dry_run"

    return {
        "schema_version": "1.0",
        "project_name": repo_root.name,
        "language": "java",
        "build_tool": build_tool,
        "java_version": java_version,
        "source_dir": "src/main/java",
        "test_dir": "src/test/java",
        "commands": {
            "build": build_cmd,
            "test": test_cmd,
            "package": package_cmd,
        },
        "packs": packs or ["java-spring", "payment-safety"],
        "git": {
            "branch_isolation": False,
            "branch_prefix": "ai-harness/",
        },
        "cd": {
            "mode": cd_mode,
            "health_endpoint": "/actuator/health" if has_actuator else "/health",
            "jar_glob": "target/*.jar",
            "fault_injection_supported": has_fault_endpoint,
            "rollback_drill": cd_mode == "local_jar",
        },
    }


def write_project_config(repo_root: Path, config: dict[str, Any]) -> Path:
    from ai_harness.verifiers.governance_gate import build_module_map

    cfg_dir = repo_root / ".ai-harness"
    (cfg_dir / "rules").mkdir(parents=True, exist_ok=True)
    (cfg_dir / "evals").mkdir(parents=True, exist_ok=True)
    (cfg_dir / "incidents").mkdir(parents=True, exist_ok=True)
    (cfg_dir / "requirements").mkdir(parents=True, exist_ok=True)

    cfg_path = cfg_dir / "project.json"
    cfg_path.write_text(json.dumps(config, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    map_path = cfg_dir / "module_map.json"
    module_map = build_module_map(repo_root, config)
    map_path.write_text(json.dumps(module_map, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return cfg_path
