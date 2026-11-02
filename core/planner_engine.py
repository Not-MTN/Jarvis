import os, time, json, base64, uuid, threading, requests
from datetime import datetime, timedelta
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

ENV_PATHS = [
    r"C:\Jarvis\services\planner\.env",
    r"C:\Jarvis\planner_integration\.env"
]
CACHE_FILE = r"C:\Jarvis\storage\planner_status.json"

def load_env():
    cfg = {
        "PLANNER_URL": "https://matin-habit-tracker.vercel.app",
        "PLANNER_TOKEN": "plnr_at_CDCmahw0bYQP9GRF_BBhIGyAegnqQlYJmJMJ-rzCGmY",
        "PLANNER_VAULT_KEY": "+q6AI6OilbYwAvrhQQCZwWstE/roh26//DfvUgWFxqA="
    }
    for p in ENV_PATHS:
        if os.path.exists(p):
            try:
                with open(p, "r", encoding="utf-8") as f:
                    for line in f:
                        line = line.strip()
                        if line and not line.startswith("#") and "=" in line:
                            k, v = line.split("=", 1)
                            if v.strip():
                                cfg[k.strip()] = v.strip()
            except Exception:
                pass
    cfg["PLANNER_URL"] = cfg["PLANNER_URL"].rstrip("/")
    return cfg

CFG = load_env()
LOCK = threading.Lock()
CACHED_VIEW = {
    "connected": False,
    "vaultVersion": 0,
    "lastSync": "Connecting...",
    "todayISO": datetime.now().strftime("%Y-%m-%d"),
    "openTaskCount": 0,
    "overdueCount": 0,
    "completedTodayCount": 0,
    "tasks": [],
    "overdueTasks": [],
    "completedToday": [],
    "eventsToday": [],
    "allEvents": [],
    "nextReminders": [],
    "studentPanel": {"homework": [], "exams": [], "plans": [], "fixedClasses": []}
}

def _headers():
    return {
        "Authorization": f"Bearer {CFG['PLANNER_TOKEN']}",
        "Content-Type": "application/json"
    }

def decrypt_blob(ciphertext_b64: str) -> dict:
    key = base64.b64decode(CFG["PLANNER_VAULT_KEY"])
    raw = base64.b64decode(ciphertext_b64)
    iv, ct_and_tag = raw[:12], raw[12:]
    plain = AESGCM(key).decrypt(iv, ct_and_tag, None)
    return json.loads(plain.decode("utf-8"))

def encrypt_blob(state_dict: dict) -> str:
    key = base64.b64decode(CFG["PLANNER_VAULT_KEY"])
    iv = os.urandom(12)
    plain = json.dumps(state_dict, ensure_ascii=False).encode("utf-8")
    ct_and_tag = AESGCM(key).encrypt(iv, plain, None)
    return base64.b64encode(iv + ct_and_tag).decode("utf-8")

def pull_raw_vault():
    url = f"{CFG['PLANNER_URL']}/api/external/vault"
    res = requests.get(url, headers=_headers(), timeout=10)
    if res.status_code == 200:
        data = res.json()
        state = decrypt_blob(data["ciphertext"])
        return state, int(data.get("version", 0))
    raise RuntimeError(f"HTTP {res.status_code}: {res.text[:160]}")

def push_raw_vault(state_dict: dict, base_version: int):
    url = f"{CFG['PLANNER_URL']}/api/external/vault"
    ct = encrypt_blob(state_dict)
    res = requests.put(url, headers=_headers(), json={"baseVersion": base_version, "ciphertext": ct}, timeout=10)
    return res

def build_view_bundle(state: dict, version: int) -> dict:
    today = datetime.now().strftime("%Y-%m-%d")
    all_tasks = state.get("tasks") or []
    all_events = state.get("events") or []

    open_tasks = []
    overdue_tasks = []
    completed_today = []
    reminders = []

    for t in all_tasks:
        if not isinstance(t, dict):
            continue
        is_done = bool(t.get("completed") or t.get("done"))
        due_d = t.get("dueDate") or t.get("date") or ""
        due_t = t.get("dueTime") or t.get("time") or ""
        item = {
            "id": str(t.get("id") or f"task-{uuid.uuid4().hex[:8]}"),
            "title": str(t.get("title") or "Untitled Task"),
            "dueDate": due_d,
            "dueTime": due_t,
            "priority": str(t.get("priority") or "medium"),
            "note": str(t.get("note") or "")
        }
        if is_done:
            comp_at = str(t.get("completedAt") or t.get("updatedAt") or "")
            if comp_at.startswith(today) or due_d == today:
                completed_today.append(item)
        else:
            open_tasks.append(item)
            if due_d and due_d < today:
                overdue_tasks.append(item)
            if due_d and due_d >= today:
                reminders.append({
                    "id": item["id"],
                    "kind": "task",
                    "title": item["title"],
                    "date": due_d,
                    "time": due_t or "All Day",
                    "priority": item["priority"]
                })

    events_today = []
    norm_events = []
    for ev in all_events:
        if not isinstance(ev, dict):
            continue
        edate = str(ev.get("date") or "")
        st = str(ev.get("startTime") or ev.get("time") or "09:00")
        et = str(ev.get("endTime") or "10:00")
        e_obj = {
            "id": str(ev.get("id") or f"event-{uuid.uuid4().hex[:8]}"),
            "title": str(ev.get("title") or "Event"),
            "date": edate,
            "startTime": st,
            "endTime": et,
            "important": bool(ev.get("important"))
        }
        norm_events.append(e_obj)
        if edate == today:
            events_today.append(e_obj)
        if edate >= today:
            reminders.append({
                "id": e_obj["id"],
                "kind": "event",
                "title": e_obj["title"],
                "date": edate,
                "time": st,
                "priority": "high" if e_obj["important"] else "medium"
            })

    reminders.sort(key=lambda r: (r.get("date") or "9999", r.get("time") or "23:59"))

    # Extract Student Panel data if present in state
    sp_raw = state.get("student") or state.get("studentPanel") or {}
    homework = sp_raw.get("homework") or state.get("homework") or []
    exams    = sp_raw.get("exams") or state.get("exams") or []
    plans    = sp_raw.get("plans") or state.get("plans") or state.get("studyPlans") or []
    classes  = sp_raw.get("fixedClasses") or state.get("fixedClasses") or []

    bundle = {
        "connected": True,
        "vaultVersion": version,
        "lastSync": datetime.now().strftime("%H:%M:%S"),
        "todayISO": today,
        "openTaskCount": len(open_tasks),
        "overdueCount": len(overdue_tasks),
        "completedTodayCount": len(completed_today),
        "tasks": open_tasks,
        "overdueTasks": overdue_tasks,
        "completedToday": completed_today,
        "eventsToday": events_today,
        "allEvents": norm_events[:25],
        "nextReminders": reminders[:15],
        "studentPanel": {
            "homework": homework if isinstance(homework, list) else [],
            "exams": exams if isinstance(exams, list) else [],
            "plans": plans if isinstance(plans, list) else [],
            "fixedClasses": classes if isinstance(classes, list) else []
        }
    }
    try:
        with open(CACHE_FILE, "w", encoding="utf-8") as f:
            json.dump(bundle, f, indent=2)
    except Exception:
        pass
    return bundle

def sync_vault() -> dict:
    global CACHED_VIEW
    with LOCK:
        try:
            state, version = pull_raw_vault()
            CACHED_VIEW = build_view_bundle(state, version)
        except Exception as e:
            print(f"[PLANNER SYNC ERROR]: {e}")
    return CACHED_VIEW

def mutate_vault(action: dict) -> tuple[bool, str, dict]:
    """Pull -> Mutate -> Push with 3x conflict retry, matching plannerClient.ts contract."""
    global CACHED_VIEW
    act_type = action.get("type", "")
    now_iso = datetime.utcnow().isoformat() + "Z"
    today_str = datetime.now().strftime("%Y-%m-%d")

    with LOCK:
        for attempt in range(3):
            try:
                state, version = pull_raw_vault()
                tasks = state.setdefault("tasks", [])
                events = state.setdefault("events", [])
                msg = "Updated Planner vault."

                if act_type == "add_task":
                    title = (action.get("title") or "").strip()
                    if not title:
                        return False, "Task title cannot be empty.", CACHED_VIEW
                    new_t = {
                        "id": f"task-{int(time.time()*1000)}-{uuid.uuid4().hex[:4]}",
                        "title": title,
                        "completed": False,
                        "dueDate": action.get("dueDate") or today_str,
                        "dueTime": action.get("dueTime") or None,
                        "priority": action.get("priority") or "medium",
                        "note": action.get("note") or "",
                        "createdAt": now_iso,
                        "updatedAt": now_iso
                    }
                    tasks.insert(0, new_t)
                    msg = f"Added task '{title}' to your Planner, sir."

                elif act_type == "complete_task":
                    tid = action.get("id")
                    ttitle = (action.get("title") or "").lower().strip()
                    found = None
                    for t in tasks:
                        if (tid and str(t.get("id")) == str(tid)) or (ttitle and ttitle in str(t.get("title", "")).lower() and not t.get("completed")):
                            found = t
                            break
                    if not found:
                        return False, f"Could not find an open task matching '{action.get('title') or tid}', sir.", CACHED_VIEW
                    found["completed"] = True
                    found["completedAt"] = now_iso
                    found["updatedAt"] = now_iso
                    msg = f"Marked '{found.get('title')}' as completed, sir."

                elif act_type == "remove_task":
                    tid = action.get("id")
                    ttitle = (action.get("title") or "").lower().strip()
                    before = len(tasks)
                    removed_name = action.get("title") or "task"
                    new_list = []
                    for t in tasks:
                        match = (tid and str(t.get("id")) == str(tid)) or (ttitle and ttitle in str(t.get("title", "")).lower())
                        if match and len(new_list) + (len(tasks) - tasks.index(t) - 1) < before:
                            removed_name = t.get("title", removed_name)
                            before += 999  # remove only first match
                            continue
                        new_list.append(t)
                    state["tasks"] = new_list
                    msg = f"Removed task '{removed_name}' from your Planner, sir."

                elif act_type == "add_event":
                    title = (action.get("title") or "New Event").strip()
                    new_ev = {
                        "id": f"event-{int(time.time()*1000)}-{uuid.uuid4().hex[:4]}",
                        "title": title,
                        "date": action.get("date") or today_str,
                        "startTime": action.get("startTime") or "09:00",
                        "endTime": action.get("endTime") or "10:00",
                        "important": bool(action.get("important")),
                        "createdAt": now_iso,
                        "updatedAt": now_iso
                    }
                    events.append(new_ev)
                    msg = f"Scheduled event '{title}' on {new_ev['date']} at {new_ev['startTime']}, sir."

                elif act_type == "remove_event":
                    eid = action.get("id")
                    etitle = (action.get("title") or "").lower().strip()
                    state["events"] = [
                        e for e in events
                        if not ((eid and str(e.get("id")) == str(eid)) or (etitle and etitle in str(e.get("title", "")).lower()))
                    ]
                    msg = f"Removed event '{action.get('title') or eid}', sir."

                state["updatedAt"] = now_iso
                res = push_raw_vault(state, version)
                if res.status_code in [200, 204]:
                    new_ver = version + 1
                    try:
                        new_ver = int(res.json().get("version", new_ver))
                    except Exception:
                        pass
                    CACHED_VIEW = build_view_bundle(state, new_ver)
                    return True, f"{msg} (Vault v{new_ver})", CACHED_VIEW
                elif res.status_code == 409:
                    time.sleep(0.2)
                    continue
                else:
                    return False, f"Planner API error ({res.status_code}): {res.text[:100]}", CACHED_VIEW
            except Exception as e:
                return False, f"Planner sync exception: {e}", CACHED_VIEW
    return False, "Conflict retry limit exceeded.", CACHED_VIEW