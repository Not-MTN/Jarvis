"""Wait briefly for the core and save a post-launch readiness snapshot."""
from pathlib import Path
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from core.diagnostics import check_server
from doctor import main as doctor_main


def main():
    deadline = time.monotonic() + 20
    while not check_server(timeout=1)[0]["ok"] and time.monotonic() < deadline:
        time.sleep(0.5)
    # Keep doctor output usable even when invoked from the hidden VBS launcher.
    from contextlib import redirect_stdout
    storage = ROOT / "storage"
    storage.mkdir(exist_ok=True)
    report = storage / "doctor_last.json"
    with report.open("w", encoding="utf-8") as stream, redirect_stdout(stream):
        result = doctor_main(["--json"])
    print(f"Jarvis startup report: {report}")
    return result


if __name__ == "__main__":
    raise SystemExit(main())
