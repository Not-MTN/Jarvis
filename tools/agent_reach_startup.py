"""Run the optional Agent Reach startup check with a bounded wait."""
from pathlib import Path
import shutil
import subprocess


def check(log_path: Path) -> int:
    executable = shutil.which("agent-reach.exe")
    with log_path.open("wb") as log:
        if not executable:
            log.write(b"Agent Reach executable not found.\n")
            return 1
        try:
            result = subprocess.run([executable, "doctor"], stdout=log, stderr=subprocess.STDOUT,
                                    stdin=subprocess.DEVNULL, timeout=10, check=False)
            return result.returncode
        except (OSError, subprocess.TimeoutExpired) as exc:
            log.write(f"\nAgent Reach check failed: {exc}\n".encode("utf-8", "replace"))
            return 1


if __name__ == "__main__":
    raise SystemExit(check(Path(__file__).resolve().parents[1] / "storage" / "agent_reach_doctor.log"))
