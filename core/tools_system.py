"""
J.A.R.V.I.S. OS - System monitoring
====================================
Monitor CPU, RAM, disk, network, processes, and battery.

Jarvis can:
  * Show system stats ("how's my PC doing?")
  * List running processes
  * Kill a process ("kill Chrome")
  * Check battery status

Uses psutil if available, falls back to stdlib / platform commands.
"""

import os
import sys
import platform
import subprocess

from core.tool_registry import tool


def _psutil():
    try:
        import psutil
        return psutil
    except Exception:
        return None


@tool(name="system_stats", category="system", permission="safe",
      description="Get system stats: CPU, RAM, disk, battery.",
      parameters={"type": "object", "properties": {}})
def system_stats():
    ps = _psutil()
    if not ps:
        return {"ok": False, "error": "psutil_missing",
                "message": "psutil not installed. pip install psutil."}
    cpu = ps.cpu_percent(interval=1)
    mem = ps.virtual_memory()
    disk = ps.disk_usage("/")
    net = ps.net_io_counters()
    result = {
        "cpu_percent": cpu,
        "ram": {
            "total": mem.total,
            "available": mem.available,
            "used": mem.used,
            "percent": mem.percent,
        },
        "disk": {
            "total": disk.total,
            "used": disk.used,
            "free": disk.free,
            "percent": disk.percent,
        },
        "network": {
            "bytes_sent": net.bytes_sent,
            "bytes_recv": net.bytes_recv,
        },
        "platform": platform.platform(),
        "python": sys.version,
    }
    try:
        bat = ps.sensors_battery()
        if bat:
            result["battery"] = {
                "percent": bat.percent,
                "plugged_in": bat.power_plugged,
                "secs_left": bat.secsleft,
            }
    except Exception:
        pass
    return {"ok": True, "stats": result, "message": "System stats, sir."}


@tool(name="system_processes", category="system", permission="safe",
      description="List running processes (top 20 by CPU).",
      parameters={"type": "object", "properties": {
          "limit": {"type": "integer", "description": "Max processes (default 20)"}},
          "required": []})
def system_processes(limit=20):
    ps = _psutil()
    if not ps:
        return {"ok": False, "error": "psutil_missing",
                "message": "psutil not installed. pip install psutil."}
    procs = []
    for p in ps.process_iter(["pid", "name", "cpu_percent", "memory_percent", "status"]):
        try:
            info = p.info
            procs.append(info)
        except Exception:
            continue
    procs.sort(key=lambda x: (x.get("cpu_percent") or 0), reverse=True)
    procs = procs[: int(limit or 20)]
    return {"ok": True, "processes": procs, "count": len(procs),
            "message": "Process list, sir."}


@tool(name="system_kill", category="system", permission="confirm",
      confirm_hint="kill a system process",
      description="Kill a running process by PID or name.",
      parameters={"type": "object", "properties": {
          "pid": {"type": "integer", "description": "Process ID"},
          "name": {"type": "string", "description": "Process name (e.g. chrome.exe)"}},
          "required": []})
def system_kill(pid=None, name=None):
    ps = _psutil()
    if not ps:
        return {"ok": False, "error": "psutil_missing",
                "message": "psutil not installed. pip install psutil."}
    killed = []
    targets = []
    if pid:
        try:
            targets.append(ps.Process(int(pid)))
        except Exception:
            pass
    if name:
        for p in ps.process_iter(["name"]):
            try:
                if p.info["name"] and name.lower() in p.info["name"].lower():
                    targets.append(p)
            except Exception:
                continue
    for p in targets:
        try:
            p.terminate()
            killed.append({"pid": p.pid, "name": p.name()})
        except Exception:
            try:
                p.kill()
                killed.append({"pid": p.pid, "name": p.name()})
            except Exception:
                pass
    return {"ok": bool(killed), "killed": killed,
            "message": "Killed %d process(es), sir." % len(killed)}


@tool(name="system_battery", category="system", permission="safe",
      description="Get battery status.",
      parameters={"type": "object", "properties": {}})
def system_battery():
    ps = _psutil()
    if not ps:
        return {"ok": False, "error": "psutil_missing",
                "message": "psutil not installed. pip install psutil."}
    try:
        bat = ps.sensors_battery()
        if not bat:
            return {"ok": False, "error": "no_battery",
                    "message": "No battery detected (desktop PC)."}
        return {"ok": True, "battery": {
            "percent": bat.percent,
            "plugged_in": bat.power_plugged,
            "secs_left": bat.secsleft,
        }, "message": "Battery at %d%%, sir." % bat.percent}
    except Exception as e:
        return {"ok": False, "error": str(e), "message": "Could not read battery."}
