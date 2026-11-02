"""
Plan memory v2 - parameterised with slots + drift detection
"""
import hashlib
import json
import os
import re
import threading
import time

ROOT_DIR = os.path.abspath(os.path.join(os.path.dirname(__file__), ".."))
try:
    from core.paths import get_storage_dir
    STORAGE_DIR = get_storage_dir()
except Exception:
    STORAGE_DIR = os.path.join(ROOT_DIR, "storage")
PLAN_FILE = os.path.join(STORAGE_DIR, "plan_memory.json")

MAX_PLANS = 200
MIN_OVERLAP = 0.72
MIN_TOKENS = 2
STOPWORDS = {"a","an","the","to","of","in","on","at","for","with","and","or","my","me","i","please","jarvis","can","you","could","would","will","it","this","that","is","are","be","do","does","from","into","up","some","any","all","just","now","then","again","about"}
SYNONYMS = {"pc":"computer","machine":"computer","laptop":"computer","ram":"memory","mem":"memory","disc":"disk","drive":"disk","storage":"disk","space":"disk","proc":"process","processes":"process","tasks":"process","docs":"file","document":"file","documents":"file","folder":"directory","dir":"directory","pic":"screenshot","picture":"screenshot","screen":"screenshot","net":"internet","web":"internet","online":"internet"}
_LOCK = threading.Lock()
_CACHE = {"loaded": False, "plans": []}
def _read_json(path, default):
    try:
        with open(path,"r",encoding="utf-8") as fh:
            return json.load(fh)
    except Exception:
        return default
def _write_json(path, payload):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp=path+".tmp"
        with open(tmp,"w",encoding="utf-8") as fh:
            json.dump(payload,fh,indent=2,ensure_ascii=False)
        os.replace(tmp,path)
        return True
    except Exception:
        return False
def normalise(text: str) -> str:
    low=str(text or "").lower()
    low=re.sub(r"^(agent[:\s]+|hey\s+jarvis[,\s]+|jarvis[,\s]+)","",low).strip()
    low=re.sub(r"[^a-z0-9\s./:_-]+"," ",low)
    return re.sub(r"\s+"," ",low).strip()
def tokens(text: str) -> list:
    out=[]
    for raw in normalise(text).split(" "):
        if not raw or raw in STOPWORDS:
            continue
        out.append(SYNONYMS.get(raw,raw))
    return out
def signature(goal: str) -> str:
    joined=" ".join(sorted(set(tokens(goal))))
    return hashlib.sha1(joined.encode("utf-8")).hexdigest()[:16]
def overlap(goal_a: str, goal_b: str) -> float:
    a,b=set(tokens(goal_a)),set(tokens(goal_b))
    if not a or not b:
        return 0.0
    return len(a & b)/float(len(a|b))
def extract_slots(text: str):
    slots={}
    m=re.search(r"([\w.-]+\.(?:md|txt|json|py|js|ts|csv|pdf|docx|xlsx))", text or "")
    if m:
        slots["path"]=m.group(1)
        slots["file"]=m.group(1)
        slots["name"]=m.group(1)
    else:
        m2=re.search(r"([A-Za-z]:\\\\[^\s\"\']+|/[\w./-]{3,})", text or "")
        if m2:
            slots["path"]=m2.group(1)
            slots["file"]=m2.group(1)
    q=re.search(r"(?:search|query|for|about)\s+(.+)$", str(text or ""), re.I)
    if q:
        slots["query"]=q.group(1).strip()[:200]
    n=re.search(r"(?:open|read|show)\s+([\w.-]+)", str(text or ""), re.I)
    if n:
        slots["name"]=n.group(1)
    return slots
def patternize(goal: str):
    pat=goal
    pat=re.sub(r"[\w.-]+\.(?:md|txt|json|py|js|ts|csv|pdf|docx|xlsx)", "<path>", pat)
    pat=re.sub(r"[A-Za-z]:\\\\[^\s\"\']+", "<path>", pat)
    pat=re.sub(r"/[\w./-]{3,}", "<path>", pat)
    pat=re.sub(r'"[^"]*"',"<query>", pat)
    pat=re.sub(r"'[^\']*'","<query>", pat)
    return pat
def _fingerprint(steps):
    try:
        from core.tool_registry import get as get_tool
        fps=[]
        for s in steps:
            name=s.get("tool")
            spec=get_tool(name)
            perm=spec.permission if spec else "safe"
            fps.append(f"{name}:{perm}")
        fps=sorted(fps)
        return hashlib.sha1("|".join(fps).encode()).hexdigest()[:12]
    except Exception:
        return "|".join(sorted(s.get("tool","") for s in steps))
def _load(force=False):
    with _LOCK:
        if _CACHE["loaded"] and not force:
            return _CACHE["plans"]
        data=_read_json(PLAN_FILE,{})
        if isinstance(data, dict) and "plans" in data:
            raw_plans=data.get("plans") or []
        elif isinstance(data, list):
            raw_plans=data
        else:
            raw_plans=[]
        plans=[p for p in raw_plans if isinstance(p,dict) and p.get("steps")]
        for p in plans:
            if p.get("version") is None:
                p["version"]=1
            if p.get("toolFingerprint") is None:
                p["toolFingerprint"]=_fingerprint(p.get("steps",[]))
            if "pattern" not in p:
                p["pattern"]=patternize(p.get("goal",""))
                p["slots"]=extract_slots(p.get("goal",""))
        _CACHE["plans"]=plans
        _CACHE["loaded"]=True
        return _CACHE["plans"]
def _save(plans: list):
    with _LOCK:
        _CACHE["plans"]=plans[:MAX_PLANS]
        _CACHE["loaded"]=True
    return _write_json(PLAN_FILE, {"version":2,"plans":_CACHE["plans"]})
def list_plans():
    plans=sorted(_load(), key=lambda p: p.get("updatedAt",0), reverse=True)
    return [{"id":p.get("id"),"goal":p.get("goal",""),"pattern":p.get("pattern",""),"slots":p.get("slots",{}),"steps":[{"tool":s.get("tool"),"args":s.get("args") or {}} for s in p.get("steps",[])],"tools":[s.get("tool") for s in p.get("steps",[])],"uses":p.get("uses",0),"okRuns":p.get("okRuns",0),"createdAt":p.get("createdAt"),"updatedAt":p.get("updatedAt"),"toolFingerprint":p.get("toolFingerprint"),"version":p.get("version",2)} for p in plans]
def stats():
    plans=_load()
    return {"plans":len(plans),"uses":sum(int(p.get("uses",0)) for p in plans),"hits":sum(int(p.get("hits",0)) for p in plans),"path":PLAN_FILE,"maxPlans":MAX_PLANS,"version":2}
def remember(goal: str, steps: list, ok: bool=True) -> dict:
    clean=[]
    for step in steps or []:
        if not isinstance(step,dict) or not step.get("tool"):
            continue
        if step.get("needsConfirm") or step.get("ok") is False:
            continue
        clean.append({"tool":step["tool"],"args":step.get("args") or {}})
    if not clean or not ok:
        return {"stored":False,"reason":"nothing_worth_storing"}
    sig=signature(goal)
    plans=_load()
    now=int(time.time()*1000)
    fingerprint=_fingerprint(clean)
    pat=patternize(goal)
    slots=extract_slots(goal)
    for plan in plans:
        if plan.get("id")==sig or plan.get("signature")==sig:
            plan["goal"]=goal[:400]
            plan["pattern"]=pat
            plan["slots"]=slots
            plan["steps"]=clean
            plan["toolFingerprint"]=fingerprint
            plan["version"]=2
            plan["uses"]=int(plan.get("uses",0))+1
            plan["okRuns"]=int(plan.get("okRuns",0))+1
            plan["updatedAt"]=now
            _save(plans)
            return {"stored":True,"id":sig,"updated":True,"steps":len(clean)}
    plans.insert(0,{"id":sig,"signature":sig,"goal":goal[:400],"pattern":pat,"slots":slots,"steps":clean,"toolFingerprint":fingerprint,"version":2,"uses":1,"hits":0,"okRuns":1,"createdAt":now,"updatedAt":now})
    _save(plans)
    return {"stored":True,"id":sig,"updated":False,"steps":len(clean)}
def recall(goal: str, min_overlap: float=MIN_OVERLAP) -> dict:
    if len(tokens(goal)) < MIN_TOKENS:
        return {}
    best,best_score=None,0.0
    for plan in _load():
        current_fp=_fingerprint(plan.get("steps",[]))
        if plan.get("toolFingerprint") and plan.get("toolFingerprint")!=current_fp:
            continue
        score=overlap(goal, plan.get("goal",""))
        if score < min_overlap:
            pat_score=overlap(patternize(goal), plan.get("pattern","") or plan.get("goal",""))
            if pat_score > score:
                score=pat_score
            old_has_path = bool(re.search(r"\.md|\.txt|/|\\\\", plan.get("goal","")))
            new_has_path = bool(re.search(r"\.md|\.txt|/|\\\\", goal))
            if old_has_path and new_has_path:
                old_tokens=set(tokens(plan.get("goal","")))
                new_tokens=set(tokens(goal))
                if old_tokens & new_tokens:
                    score = max(score, 0.75)
        if score > best_score:
            best,best_score=plan,score
    if best is None or best_score < min_overlap:
        return {}
    plans=_load()
    stale=[p for p in plans if p.get("toolFingerprint") and p.get("toolFingerprint")!=_fingerprint(p.get("steps",[]))]
    if stale:
        plans=[p for p in plans if p not in stale]
        _save(plans)
    for plan in plans:
        if plan is best:
            plan["hits"]=int(plan.get("hits",0))+1
            plan["lastHitsAt"]=int(time.time()*1000)
    _save(plans)
    new_slots=extract_slots(goal)
    steps_out=[]
    for s in best.get("steps",[]):
        args=dict(s.get("args") or {})
        for k,v in list(args.items()):
            if isinstance(v,str):
                if k in ("path","file","filepath","name","target") and new_slots.get("path"):
                    if v.endswith((".md",".txt",".json",".py",".csv",".pdf")) or "<path>" in str(best.get("pattern","")) or v==best.get("slots",{}).get("path"):
                        args[k]=new_slots["path"]
                        continue
                if v=="<path>" and new_slots.get("path"):
                    args[k]=new_slots["path"]
                elif "<path>" in v and new_slots.get("path"):
                    args[k]=v.replace("<path>", new_slots["path"])
                if v=="<query>" and new_slots.get("query"):
                    args[k]=new_slots["query"]
        if "path" in args and new_slots.get("path") and args["path"] != new_slots["path"]:
            if args["path"].endswith((".md",".txt",".json",".py")) or "<path>" in str(best.get("pattern","")) or "file" in best.get("pattern",""):
                args["path"]=new_slots["path"]
        steps_out.append({"tool":s.get("tool"),"args":args})
    return {"id":best.get("id"),"goal":best.get("goal",""),"pattern":best.get("pattern",""),"score":round(best_score,3),"steps":steps_out,"toolFingerprint":best.get("toolFingerprint")}
def forget(plan_id: str) -> bool:
    plan_id=str(plan_id or "")
    plans=[p for p in _load() if p.get("id")!=plan_id]
    changed=len(plans)!=len(_load())
    if changed:
        _save(plans)
    return changed
def clear() -> int:
    count=len(_load())
    _save([])
    return count
def reset_cache():
    _CACHE["loaded"]=False
    _CACHE["plans"]=[]
