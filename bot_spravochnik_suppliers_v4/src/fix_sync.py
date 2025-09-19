# -*- coding: utf-8 -*-
# src/fix_sync.py — разовый фикс: скачивает Google Sheet и полностью пересобирает БД.
import os, sqlite3, tempfile
from pathlib import Path
import httpx

BASE_DIR = Path(__file__).resolve().parents[1]
DB = BASE_DIR / "data" / "suppliers.db"

def apply_env_from_dotenv(dotenv_path=BASE_DIR/".env"):
    p = Path(dotenv_path)
    if not p.exists():
        return
    for line in p.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        k, v = line.split("=", 1)
        os.environ.setdefault(k.strip(), v.strip())

def download_sheet(sheet_id: str) -> bytes:
    url = f"https://docs.google.com/spreadsheets/d/{sheet_id}/export?format=xlsx"
    with httpx.Client(timeout=60.0, follow_redirects=True) as cl:
        r = cl.get(url)
        r.raise_for_status()
        return r.content

def reset_db():
    DB.parent.mkdir(parents=True, exist_ok=True)
    for sfx in ("", "-wal", "-shm"):
        try:
            (DB.parent / (DB.name + sfx)).unlink()
        except FileNotFoundError:
            pass

def main():
    apply_env_from_dotenv()
    sid = (os.getenv("GSHEET_ID") or "").strip()
    if not sid:
        print("ERROR: GSHEET_ID not set in .env")
        return 2
    print("Downloading Google Sheet…")
    data = download_sheet(sid)

    print("Rebuilding SQLite…")
    reset_db()
    tmp = tempfile.NamedTemporaryFile(delete=False, suffix=".xlsx")
    tmp.write(data)
    tmp.close()

    from src.import_suppliers import import_suppliers
    n = import_suppliers(tmp.name)

    try:
        Path(tmp.name).unlink()
    except Exception:
        pass

    con = sqlite3.connect(DB)
    cnt = con.execute("select count(*) from suppliers").fetchone()[0]
    con.close()
    print(f"OK: imported {n} rows; table now has {cnt} rows; DB = {DB}")
    return 0

if __name__ == "__main__":
    raise SystemExit(main())
