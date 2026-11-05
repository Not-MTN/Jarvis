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

# Self-healing mappings (v19.5)
FIXERS = {
    "module:fastapi": {"action": "pip_install", "pkg": "fastapi"},
    "module:uvicorn": {"action": "pip_install", "pkg": "uvicorn[standard]"},
    "module:requests": {"action": "pip_install", "pkg": "requests"},
    "module:psutil": {"action": "pip_install", "pkg": "psutil"},
    "module:telethon": {"action": "pip_install", "pkg": "telethon"},
    "module:cryptography": {"action": "pip_install", "pkg": "cryptography"},
    "path:storage": {"action": "mkdir", "path": os.path.join(DIAG_ROOT, "storage")},
    "path:creations": {"action": "mkdir", "path": os.path.join(DIAG_ROOT, "creations")},
    "disk space": {"action": "notify", "msg": "Free disk space manually"},
}

def _fix_one(check: dict, auto_yes: bool = False):
    name = check.get("name","")
    # Map failing diagnostics to safe repairs
    # 1) Missing pip package
    if name.startswith("module:") or name.startswith("optional:"):
        pkg = name.split(":",1)[-1]
        # Use pip_name mapping from diagnostics
        try:
            from core.diagnostics import pip_name
            pkg = pip_name(pkg)
        except Exception:
            pass
        if not auto_yes:
            return {"status": "skipped", "reason": "needs --yes"}
        try:
            import subprocess, sys
            r = subprocess.run([sys.executable, "-m", "pip", "install", pkg], capture_output=True, text=True, timeout=60)
            ok = r.returncode==0
            return {"status": "fixed" if ok else "failed", "detail": r.stdout[-200:] if ok else r.stderr[-500:]}
        except Exception as e:
            return {"status": "failed", "reason": str(e)}
    # 2) Missing storage/api_token.txt
    if "api_token" in name.lower() or "token" in name.lower():
        if not auto_yes:
            return {"status": "skipped", "reason": "needs --yes"}
        try:
            tok_file = os.path.join(DIAG_ROOT, "storage", "api_token.txt")
            if not os.path.exists(tok_file):
                import secrets
                tok = secrets.token_hex(24)
                os.makedirs(os.path.dirname(tok_file), exist_ok=True)
                with open(tok_file, "w", encoding="utf-8") as fh:
                    fh.write(tok)
                return {"status": "fixed", "detail": "api_token created"}
            return {"status": "skipped", "reason": "already exists"}
        except Exception as e:
            return {"status": "failed", "reason": str(e)}
    # 3) Corrupt JSON state file
    if "storage" in name.lower() or any(x in name.lower() for x in ["json", "config", "state"]):
        if "corrupt" in check.get("detail","").lower() or "invalid" in check.get("detail","").lower():
            if not auto_yes:
                return {"status": "skipped", "reason": "needs --yes"}
            # Try to reset to default
            path = check.get("detail","")
            # Extract path if in detail
            import re
            m = re.search(r"([A-Za-z]:\\[^\s]+|/[^\s]+\.json)", check.get("detail",""))
            if m:
                try:
                    os.remove(m.group(1))
                    return {"status": "fixed", "detail": f"removed corrupt {m.group(1)}"}
                except Exception as e:
                    return {"status": "failed", "reason": str(e)}
            return {"status": "skipped", "reason": "no path found"}
    # 4) Generic path missing
    if name.startswith("path:"):
        if not auto_yes:
            return {"status": "skipped", "reason": "needs --yes"}
        try:
            # Find path from detail
            import re
            m=re.search(r"([A-Za-z]:\\[^\n]+|/[^\n]+)", check.get("detail",""))
            if m:
                os.makedirs(m.group(1).strip(), exist_ok=True)
                return {"status": "fixed"}
        except Exception as e:
            return {"status": "failed", "reason": str(e)}
    return {"status": "skipped", "reason": "no fixer for this check"}

def run_fixes(report: dict, auto_yes: bool = False):
    results=[]
    for check in report.get("checks",[]):
        if not check.get("ok"):
            before=dict(check)
            fix_res=_fix_one(check, auto_yes=auto_yes)
            # Re-run check afterwards
            try:
                from core.diagnostics import collect_report
                after_report=collect_report(deep=False)
                after=None
                for c in after_report.get("checks",[]):
                    if c.get("name")==check.get("name"):
                        after=c
                        break
                results.append({"name":check.get("name"),"before":before,"after":after,"fix":fix_res})
            except Exception as e:
                results.append({"name":check.get("name"),"before":before,"after":None,"fix":fix_res,"error":str(e)})
    return results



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
    parser.add_argument("--yes", action="store_true", help="auto-approve fixes")
    parser.add_argument("--quiet", action="store_true", help="no output, exit code only")
    parser.add_argument("--fast", action="store_true", help="skip the slower network/deep probes")
    parser.add_argument("--preflight", action="store_true", help="do not require the core to be running before launch")
    args = parser.parse_args(argv)

    auto_yes = bool(args.yes)

    if args.fix:
        created = _ensure_dirs()
        if created and not args.quiet and not args.json:
            print("  created: " + ", ".join(created))
        # Run self-healing for failing checks if --yes
        initial = collect_report(deep=not args.fast, preflight=args.preflight)
        fixes = run_fixes(initial, auto_yes=auto_yes)
        if not args.quiet and not args.json:
            for f in fixes:
                print(f"  fix {f['name']}: {f['fix'].get('status')} {f['fix'].get('reason','')}{f['fix'].get('detail','')}")
        # Audit
        try:
            from core.logging_utils import append_jsonl
            import time
            for f in fixes:
                append_jsonl(os.path.join(DIAG_ROOT, "storage", "audit.log"), {"at": int(time.time()*1000), "action": "doctor.fix", "target": f['name'], "result": f['fix'].get('status'), "detail": f['fix']})
        except Exception:
            pass
        report = collect_report(deep=not args.fast, preflight=args.preflight)
        # Add fix results to report for API
        report["fixes"] = fixes
    else:
        report = collect_report(deep=not args.fast, preflight=args.preflight)

    if args.json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
    elif not args.quiet:
        render(report)

    return 0 if report.get("ok") else 1


if __name__ == "__main__":
    sys.exit(main())
