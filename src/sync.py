# -*- coding: utf-8 -*-
import os, tempfile, httpx
from pathlib import Path
from src.import_suppliers import import_suppliers
from src.config import DB_PATH

def _download_gsheet_xlsx(sheet_id: str) -> str:
    url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=xlsx"
    with httpx.Client(timeout=60.0, follow_redirects=True) as cl:
        r = cl.get(url)
        r.raise_for_status()
    fd, tmp = tempfile.mkstemp(prefix="suppliers_", suffix=".xlsx")
    os.close(fd)
    Path(tmp).write_bytes(r.content)
    return tmp

def _clean_db():
    for sfx in ("", "-wal", "-shm"):
        try:
            os.remove(DB_PATH + sfx)
        except FileNotFoundError:
            pass

def sync_from_gsheet(env=None) -> str:
    """
    env — ПАРАМЕТР НЕОБЯЗАТЕЛЕН (обратная совместимость),
    берём GSHEET_ID из переменных окружения/.env.
    """
    if env is None:
        env = os.environ
    sheet_id = (env.get("GSHEET_ID") or os.getenv("GSHEET_ID") or "").strip()
    if not sheet_id:
        return "GSHEET_ID is empty; skip"

    tmp = _download_gsheet_xlsx(sheet_id)
    try:
        _clean_db()              # Полная пересборка БД с нуля
        n = import_suppliers(tmp)
        return f"OK: {n} suppliers"
    finally:
        try:
            os.remove(tmp)
        except OSError:
            pass
