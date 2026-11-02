"""
J.A.R.V.I.S. OS - Boot Doctor
=============================
One command to answer "why is Jarvis not working?".

    python doctor.py            human readable report
    python doctor.py --json     machine readable (same shape as /api/doctor)
    python doctor.py --fix      create missing folders, then re-check
    python doctor.py --quiet    exit code only (used by launchers/CI)

Exit codes: 0 = all required checks pass, 1 = a required check failed.
"""

import sys
import os
import json
import argparse

ROOT_DIR = os.path.abspath(os.path.dirname(__file__))
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from core.diagnostics import collect_report, ROOT_DIR as DIAG_ROOT  # noqa: E402


def _ensure_dirs():
    created = []
    for label, path in [
        ("storage", os.path.join(DIAG_ROOT, "storage")),
        ("tts cache", os.path.join(DIAG_ROOT, "storage", "tts_cache")),
        ("creations", os.path.join(DIAG_ROOT, "creations")),
        ("logs", os.path.join(DIAG_ROOT, "storage", "logs")),
    ]:
        if not os.path.isdir(path):
            try:
                os.makedirs(path, exist_ok=True)
                created.append(label)
            except Exception as e:
                print(f"  ! could not create {label} ({path}): {e}")
    return created


def render(report):
    ok_all = report.get("ok")
    summary = report.get("summary", {})
    print("")
    print("  J.A.R.V.I.S. // BOOT DOCTOR")
    print("  " + "-" * 58)
    print(f"  root      : {report.get('root')}")
    print(f"  generated : {report.get('generatedAt')}")
    print(f"  verdict   : {'ALL SYSTEMS NOMINAL' if ok_all else 'ATTENTION REQUIRED'} "
          f"({summary.get('total', 0)} checks, {summary.get('requiredFailed', 0)} required failed, "
          f"{summary.get('optionalFailed', 0)} optional failed)")
    print("  " + "-" * 58)
    for check in report.get("checks", []):
        flag = "[ OK ]" if check.get("ok") else "[FAIL]"
        print(f"  {flag} {check.get('name', '?')}")
        detail = check.get("detail") or ""
        if detail:
            print(f"         {detail}")
        if not check.get("ok") and check.get("fix"):
            print(f"         fix: {check.get('fix')}")
    failed = report.get("failed") or []
    if failed:
        print("  " + "-" * 58)
        print("  NEXT STEPS")
        for item in failed:
            if isinstance(item, dict):
                hint = item.get("fix") or "Inspect the entry above."
                print(f"   * {item.get('name')}: {hint}")
            else:
                print(f"   * {item}: Inspect the entry above.")
    print("")


def main(argv=None):
    parser = argparse.ArgumentParser(description="Jarvis self diagnostics")
    parser.add_argument("--json", action="store_true", help="print raw JSON report")
    parser.add_argument("--fix", action="store_true", help="create missing folders before checking")
    parser.add_argument("--quiet", action="store_true", help="no output, exit code only")
    parser.add_argument("--fast", action="store_true", help="skip the slower network/deep probes")
    args = parser.parse_args(argv)

    if args.fix:
        created = _ensure_dirs()
        if created and not args.quiet and not args.json:
            print("  created: " + ", ".join(created))

    report = collect_report(deep=not args.fast)

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    elif not args.quiet:
        render(report)

    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
