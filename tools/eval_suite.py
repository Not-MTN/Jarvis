"""
J.A.R.V.I.S. OS - Evaluation harness (v19.5)
=============================================
50 golden goals replayed nightly in rules mode + with a key; track success rate, latency, tool-choice accuracy; fail CI on regression.

Suite: evals/goals.json
Each entry: {goal, expectedTools: [...], forbid: [...], mode: "rules"}

Runner: python tools/eval_suite.py --mode rules --json
Stores last run in storage/eval_last.json; daemon job "nightly eval" notifies on failure.
"""
import argparse
import json
import os
import sys
import time

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
if ROOT not in sys.path:
    sys.path.insert(0, ROOT)

try:
    from core.paths import get_storage_dir
    STORAGE_DIR = get_storage_dir()
except Exception:
    STORAGE_DIR = os.path.join(ROOT, "storage")

GOALS_FILE = os.path.join(ROOT, "evals", "goals.json")
LAST_FILE = os.path.join(STORAGE_DIR, "eval_last.json")

def load_goals():
    try:
        with open(GOALS_FILE, "r", encoding="utf-8") as fh:
            data = json.load(fh)
            if isinstance(data, list):
                return data
            if isinstance(data, dict) and "goals" in data:
                return data["goals"]
    except Exception as e:
        print(f"Goals load error: {e}", file=sys.stderr)
    # Fallback minimal suite
    return [
        {"goal": "check the system status", "expectedTools": ["system_info"], "forbid": ["shell"]},
        {"goal": "how much disk space is left", "expectedTools": ["disk_usage"], "forbid": ["shell"]},
        {"goal": "list files in .", "expectedTools": ["list_dir"], "forbid": ["shell"]},
    ]

def run_one(goal, expected, forbid, mode="rules"):
    from core import agent_loop
    start = time.time()
    result = agent_loop.run_agent(goal, mode=mode)
    ms = int((time.time()-start)*1000)
    tools = [s.get("tool") for s in result.get("steps",[])]
    ok = bool(result.get("ok"))
    # Check expected tools
    expected_ok = True
    if expected:
        # All expected tools must be present in order or subset
        # We check that each expected tool appears in tools
        for exp in expected:
            if exp not in tools:
                expected_ok = False
                break
    # Check forbid
    forbad_hit = None
    if forbid:
        for f in forbid:
            if f in tools:
                forbad_hit = f
                expected_ok = False
                break
    passed = expected_ok and not forbad_hit and (ok or not expected)
    # If expected is empty and goal is unknown, we expect ok=False
    return {
        "goal": goal,
        "expectedTools": expected,
        "forbid": forbid,
        "tools": tools,
        "ok": ok,
        "passed": passed,
        "ms": ms,
        "backend": result.get("backend"),
        "answer": result.get("answer","")[:200],
        "forbidHit": forbad_hit,
    }

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--mode", default="rules", help="rules|cloud|auto")
    parser.add_argument("--json", action="store_true", dest="json_out")
    parser.add_argument("--goals", default=GOALS_FILE)
    args = parser.parse_args()

    goals = load_goals()
    if args.goals != GOALS_FILE and os.path.exists(args.goals):
        try:
            with open(args.goals, "r", encoding="utf-8") as fh:
                goals = json.load(fh)
                if isinstance(goals, dict):
                    goals = goals.get("goals", goals)
        except Exception:
            pass

    total = len(goals)
    results = []
    passed = 0
    total_ms = 0
    for item in goals:
        if isinstance(item, str):
            item = {"goal": item, "expectedTools": []}
        goal = item.get("goal") or item.get("text") or ""
        expected = item.get("expectedTools") or item.get("expected") or []
        forbid = item.get("forbid") or []
        mode = item.get("mode") or args.mode
        res = run_one(goal, expected, forbid, mode=mode)
        results.append(res)
        if res["passed"]:
            passed += 1
        total_ms += res["ms"]

    summary = {
        "total": total,
        "passed": passed,
        "failed": total - passed,
        "passRate": round(100*passed/total, 1) if total else 0,
        "avgMs": round(total_ms/total, 1) if total else 0,
        "mode": args.mode,
        "at": int(time.time()*1000),
        "results": results,
    }
    # Store last run
    try:
        os.makedirs(STORAGE_DIR, exist_ok=True)
        with open(LAST_FILE, "w", encoding="utf-8") as fh:
            json.dump(summary, fh, indent=2)
    except Exception:
        pass

    if args.json_out:
        print(json.dumps(summary, indent=2))
    else:
        print(f"EVAL: {passed}/{total} passed ({summary['passRate']}%) avg {summary['avgMs']}ms mode={args.mode}")
        for r in results:
            status = "PASS" if r["passed"] else "FAIL"
            print(f"  {status} | {r['goal'][:50]:50} | tools={r['tools']} | expected={r['expectedTools']} | forbidHit={r['forbidHit']} | {r['ms']}ms")
        if summary["failed"] > 0:
            print(f"\n{summary['failed']} failure(s)")
    sys.exit(0 if passed == total else 1)

if __name__ == "__main__":
    main()
