# -*- coding: utf-8 -*-
import os, json, re
from pathlib import Path

DATA_PATH = Path(os.path.dirname(os.path.dirname(__file__))) / "data" / "auth.json"

def _load():
    if not DATA_PATH.exists():
        return {"approved": [], "pending": []}
    try:
        with open(DATA_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return {"approved": [], "pending": []}

def _save(obj):
    DATA_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(DATA_PATH, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)

def get_admin_ids():
    raw = os.getenv("ADMIN_IDS", "")
    return [int(x) for x in re.findall(r"\d+", raw)]

def is_approved(user_id: int) -> bool:
    data = _load()
    return str(user_id) in set(map(str, data.get("approved", [])))

def request_access(user_id: int):
    data = _load()
    suid = str(user_id)
    if suid not in data.get("pending", []):
        data.setdefault("pending", []).append(suid)
        _save(data)

def approve(user_id: int):
    data = _load()
    suid = str(user_id)
    data["pending"] = [x for x in data.get("pending", []) if x != suid]
    if suid not in data.get("approved", []):
        data.setdefault("approved", []).append(suid)
    _save(data)

def reject(user_id: int):
    data = _load()
    suid = str(user_id)
    data["pending"] = [x for x in data.get("pending", []) if x != suid]
    data["approved"] = [x for x in data.get("approved", []) if x != suid]
    _save(data)
