# -*- coding: utf-8 -*-
import json, os, sqlite3
from pathlib import Path
from src.config import DB_PATH

LINKS_PATH = Path(os.path.dirname(os.path.dirname(__file__))) / "data" / "links.json"

def _load():
    if not LINKS_PATH.exists():
        return {}
    try:
        with open(LINKS_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except:
        return {}

def _save(obj):
    LINKS_PATH.parent.mkdir(parents=True, exist_ok=True)
    with open(LINKS_PATH, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)

def get_link(user_id: int, supplier_id: int):
    data = _load()
    return (data.get(str(user_id), {}) or {}).get(str(supplier_id))

def set_link(user_id: int, supplier_name: str, url: str):
    # ищем id по имени
    con = sqlite3.connect(DB_PATH)
    cur = con.cursor()
    cur.execute("SELECT id FROM suppliers WHERE name = ? COLLATE NOCASE LIMIT 1", (supplier_name,))
    row = cur.fetchone()
    con.close()
    if not row:
        raise ValueError("Поставщик с таким именем не найден в базе.")
    sid = str(row[0])

    data = _load()
    bucket = data.setdefault(str(user_id), {})
    bucket[sid] = url
    _save(data)
    return sid
