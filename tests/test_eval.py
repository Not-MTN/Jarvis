"""Evaluation harness."""

def test_harness_detects_wrong_sequence(tmp_path, monkeypatch):
    from tools.eval_suite import run_one
    res = run_one("check the system status", ["system_info"], ["shell"], mode="rules")
    assert res["passed"] is True
    res2 = run_one("check the system status", ["shell"], [], mode="rules")
    assert res2["passed"] is False

def test_eval_last_stored(tmp_path, monkeypatch):
    import subprocess, sys, json
    proc = subprocess.run([sys.executable, "tools/eval_suite.py", "--mode", "rules", "--json"], capture_output=True, text=True, cwd="/home/user/Jarvis", timeout=30)
    assert proc.returncode in (0,1)
    out = proc.stdout
    data = json.loads(out)
    assert data["total"] >= 5
    assert data["passRate"] >= 50

def test_daemon_nightly_eval_job():
    from core import daemons
    assert "eval" in daemons.JOBS
    assert "description" in daemons.JOBS["eval"]
