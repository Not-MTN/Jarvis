"""Tier 1: doctor engine + CLI contract used by /api/doctor and Start_Jarvis."""

import json
import subprocess
import sys
import os

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))


def test_collect_report_shape():
    from core.diagnostics import collect_report
    report = collect_report(deep=False)
    assert report["ok"] in (True, False)
    assert report["summary"]["total"] == len(report["checks"])
    assert {"requiredFailed", "optionalFailed"} <= set(report["summary"])
    names = {c["name"] for c in report["checks"]}
    assert "Python runtime" in names
    assert any(n.startswith("port:17780") for n in names)
    for check in report["checks"]:
        assert {"name", "ok", "detail", "fix"} <= set(check)


def test_doctor_endpoint_requires_token(client, auth):
    assert client.get("/api/doctor").status_code == 401
    data = client.get("/api/doctor", headers=auth).json()
    assert "checks" in data and "summary" in data


def test_doctor_cli_json_is_parseable():
    proc = subprocess.run([sys.executable, os.path.join(ROOT, "doctor.py"), "--json", "--fast"],
                          capture_output=True, text=True, timeout=120)
    report = json.loads(proc.stdout)
    assert "checks" in report
    assert proc.returncode in (0, 1)


def test_doctor_cli_quiet_returns_exit_code():
    proc = subprocess.run([sys.executable, os.path.join(ROOT, "doctor.py"), "--quiet", "--fast"],
                          capture_output=True, text=True, timeout=120)
    assert proc.returncode in (0, 1)
    assert proc.stdout.strip() == ""
