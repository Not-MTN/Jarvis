import subprocess
from types import SimpleNamespace

from tools import agent_reach_startup as startup


def test_doctor_runs_with_timeout(monkeypatch, tmp_path):
    monkeypatch.setattr(startup.shutil, 'which', lambda _: 'agent-reach.exe')

    def run(args, **kwargs):
        assert args == ['agent-reach.exe', 'doctor']
        assert kwargs['timeout'] == 10
        kwargs['stdout'].write(b'doctor result')
        return SimpleNamespace(returncode=0)

    monkeypatch.setattr(startup.subprocess, 'run', run)
    log = tmp_path / 'doctor.log'
    assert startup.check(log) == 0
    assert log.read_text() == 'doctor result'


def test_doctor_timeout_is_logged(monkeypatch, tmp_path):
    monkeypatch.setattr(startup.shutil, 'which', lambda _: 'agent-reach.exe')

    def run(args, **kwargs):
        raise subprocess.TimeoutExpired(args, kwargs['timeout'])

    monkeypatch.setattr(startup.subprocess, 'run', run)
    log = tmp_path / 'doctor.log'
    assert startup.check(log) == 1
    assert 'check failed' in log.read_text()
