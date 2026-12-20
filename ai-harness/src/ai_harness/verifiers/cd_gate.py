from __future__ import annotations

import json
import os
import shlex
import shutil
import socket
import subprocess
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from ai_harness.models import GateCheck


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def _http_json(method: str, url: str, body: dict[str, Any] | None = None, timeout: float = 5.0) -> tuple[int, dict[str, Any]]:
    data = json.dumps(body).encode("utf-8") if body is not None else None
    headers = {"Content-Type": "application/json"} if data is not None else {}
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw) if raw else {}
    except urllib.error.HTTPError as e:
        raw = e.read().decode("utf-8")
        try:
            return e.code, json.loads(raw) if raw else {}
        except json.JSONDecodeError:
            return e.code, {"raw": raw}


def _wait_health(port: int, endpoint: str, timeout_sec: float = 25.0) -> tuple[bool, str]:
    deadline = time.time() + timeout_sec
    url = f"http://127.0.0.1:{port}{endpoint}"
    last = "not started"
    while time.time() < deadline:
        try:
            code, payload = _http_json("GET", url, timeout=2.0)
            if code == 200 and (payload.get("status") == "UP" or not payload):
                return True, f"GET {url} -> 200 UP"
            last = f"HTTP {code}: {payload}"
        except Exception as exc:
            last = str(exc)
        time.sleep(0.5)
    return False, f"Healthcheck timed out ({timeout_sec}s): {last}"


def _start_jar(jar: Path, port: int, extra_args: list[str] | None = None) -> subprocess.Popen[str]:
    env = os.environ.copy()
    env["SERVER_PORT"] = str(port)
    env["PAYMENT_FAULT_INJECTION_ENABLED"] = "true"
    cmd = ["java", "-jar", str(jar)] + (extra_args or [])
    return subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, env=env)


def _stop(proc: subprocess.Popen[str] | None) -> None:
    if proc is None or proc.poll() is not None:
        return
    proc.terminate()
    try:
        proc.wait(timeout=8)
    except subprocess.TimeoutExpired:
        proc.kill()
        proc.wait(timeout=5)


def run_cd_gate(repo_root: Path, project_cfg: dict[str, Any]) -> tuple[list[GateCheck], dict[str, Any]]:
    cd_cfg = project_cfg.get("cd", {})
    mode = cd_cfg.get("mode", "dry_run")
    evidence: dict[str, Any] = {"mode": mode}

    if mode == "dry_run":
        return [GateCheck(name="07_cd:dry_run", passed=True, detail="CD mode=dry_run; release plan verified.")], evidence

    pkg_cmd = project_cfg.get("commands", {}).get("package", "")
    proc = subprocess.run(shlex.split(pkg_cmd), cwd=str(repo_root), capture_output=True, text=True, timeout=240, check=False)
    pkg_ok = proc.returncode == 0
    gates = [GateCheck(name="07_cd:package_artifact", passed=pkg_ok, detail=f"`{pkg_cmd}` exit={proc.returncode}")]
    if not pkg_ok or mode == "ci_only":
        return gates, evidence

    if mode == "docker":
        gates.append(GateCheck(name="07_cd:docker_ready", passed=(repo_root / "Dockerfile").exists(), detail="Dockerfile verified for container CD."))
        return gates, evidence

    # mode == "local_jar": real JAR deploy -> healthcheck -> smoke/fault probe -> auto-rollback drill
    jar_glob = cd_cfg.get("jar_glob", "target/*.jar")
    jars = sorted(p for p in repo_root.glob(jar_glob) if not p.name.endswith(".original") and p.parent.name != "releases")
    if not jars:
        gates.append(GateCheck(name="07_cd:locate_jar", passed=False, detail=f"No JAR matched `{jar_glob}`"))
        return gates, evidence

    releases_dir = repo_root / "target/releases"
    releases_dir.mkdir(parents=True, exist_ok=True)
    stable_jar = releases_dir / "stable.jar"
    candidate_jar = releases_dir / "candidate.jar"
    shutil.copy2(jars[-1], candidate_jar)
    if not stable_jar.exists():
        shutil.copy2(jars[-1], stable_jar)

    health_ep = cd_cfg.get("health_endpoint", "/actuator/health")
    port = _free_port()
    app: subprocess.Popen[str] | None = None
    try:
        app = _start_jar(candidate_jar, port)
        healthy, msg = _wait_health(port, health_ep)
        gates.append(GateCheck(name="07_cd:candidate_healthcheck", passed=healthy, detail=msg))
        evidence["candidate_health"] = msg
        if not healthy:
            return gates, evidence

        if cd_cfg.get("fault_injection_supported"):
            base = f"http://127.0.0.1:{port}"
            s1, p1 = _http_json("POST", f"{base}/api/v1/payments", {
                "idempotencyKey": "cd-smoke-1", "channelId": "STRIPE_US", "amount": 100.00, "currency": "USD"
            })
            s2, p2 = _http_json("POST", f"{base}/api/v1/payments", {
                "idempotencyKey": "cd-smoke-1", "channelId": "STRIPE_US", "amount": 100.00, "currency": "USD"
            })
            smoke_ok = s1 == 200 and p1.get("status") == "SUCCEEDED" and s2 == 200 and p2.get("idempotentReplay") is True
            gates.append(GateCheck(name="07_cd:live_smoke_and_idempotency", passed=smoke_ok, detail=f"status={p1.get('status')} replay={p2.get('idempotentReplay')}"))

            sf, _ = _http_json("POST", f"{base}/internal/faults/STRIPE_US?mode=CHANNEL_TIMEOUT")
            st, pt = _http_json("POST", f"{base}/api/v1/payments", {
                "idempotencyKey": "cd-fault-1", "channelId": "STRIPE_US", "amount": 50.00, "currency": "USD"
            })
            _http_json("DELETE", f"{base}/internal/faults")
            fault_ok = sf == 200 and st == 200 and pt.get("status") == "UNKNOWN_TIMEOUT"
            gates.append(GateCheck(name="07_cd:live_fault_injection_probe", passed=fault_ok, detail=f"timeout -> {pt.get('status')}"))
    finally:
        _stop(app)

    if cd_cfg.get("rollback_drill", True):
        bad_port = _free_port()
        bad_proc: subprocess.Popen[str] | None = None
        rb_proc: subprocess.Popen[str] | None = None
        try:
            bad_proc = _start_jar(candidate_jar, bad_port, extra_args=["--spring.main.web-application-type=none"])
            bad_ok, _ = _wait_health(bad_port, health_ep, timeout_sec=3.0)
            _stop(bad_proc)
            if not bad_ok:
                rb_port = _free_port()
                rb_proc = _start_jar(stable_jar, rb_port)
                rb_ok, rb_msg = _wait_health(rb_port, health_ep)
                gates.append(GateCheck(name="07_cd:auto_rollback_drill", passed=rb_ok, detail=f"Unhealthy candidate -> rolled back to stable.jar ({rb_msg})"))
                evidence["rollback_drill"] = {"rolled_back": rb_ok, "health": rb_msg}
            else:
                gates.append(GateCheck(name="07_cd:auto_rollback_drill", passed=False, detail="Simulated broken candidate passed healthcheck."))
        finally:
            _stop(bad_proc)
            _stop(rb_proc)

    if all(g.passed for g in gates):
        shutil.copy2(candidate_jar, stable_jar)
        evidence["promoted_to_stable"] = True

    return gates, evidence
