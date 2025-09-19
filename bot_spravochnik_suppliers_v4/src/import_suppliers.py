# -*- coding: utf-8 -*-
import os, sqlite3, pandas as pd
from typing import Dict, Any
from .config import DB_PATH

SCHEMA_SQL = """
DROP TABLE IF EXISTS suppliers;
CREATE TABLE suppliers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT,
    inn TEXT,
    regions TEXT,
    tags TEXT,
    categories TEXT,
    brands TEXT,
    payment TEXT,
    lead_time TEXT,
    rating REAL,
    priority INTEGER,
    contacts TEXT,
    lk_url TEXT,
    site TEXT
);
"""

FTS_SQL = """
DROP TABLE IF EXISTS supplier_fts;
CREATE VIRTUAL TABLE supplier_fts USING fts5(
    name, regions, tags, categories, brands, contacts, content='suppliers', content_rowid='id'
);
"""

def _map_columns(df: pd.DataFrame) -> Dict[str, str]:
    mapping: Dict[str, str] = {}
    for col in df.columns:
        key = (str(col) or "").strip().lower()
        dest = None
        if "инн" in key: dest = "inn"
        elif "назван" in key or "компан" in key or key in ("name","company"): dest = "name"
        elif "регион" in key: dest = "regions"
        elif "тег" in key: dest = "tags"
        elif "категор" in key: dest = "categories"
        elif "бренд" in key: dest = "brands"
        elif "оплат" in key: dest = "payment"
        elif "срок" in key: dest = "lead_time"
        elif "рейт" in key: dest = "rating"
        elif "приор" in key: dest = "priority"
        elif "контакт" in key: dest = "contacts"
        elif "кабинет" in key or key=="лк" or "лк" in key: dest = "lk_url"
        elif "сайт" in key or "url" in key: dest = "site"
        if dest:
            mapping[col] = dest
    return mapping

def _rebuild_fts(con: sqlite3.Connection) -> None:
    con.executescript(FTS_SQL)
    con.execute(
        "INSERT INTO supplier_fts(rowid,name,regions,tags,categories,brands,contacts) "
        "SELECT id,name,regions,tags,categories,brands,contacts FROM suppliers"
    )
    con.commit()

def import_suppliers(xlsx_path: str) -> int:
    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    df = pd.read_excel(xlsx_path, sheet_name=0, dtype=str).fillna("")
    mapping = _map_columns(df)

    recs = []
    for _, row in df.iterrows():
        rec: Dict[str, Any] = {
            "name":"", "inn":"", "regions":"", "tags":"", "categories":"", "brands":"",
            "payment":"", "lead_time":"", "rating":None, "priority":0, "contacts":"",
            "lk_url":"", "site":"",
        }
        for src, dst in mapping.items():
            v = str(row.get(src, "")).strip()
            if dst == "rating":
                try:
                    v = float(v.replace(",", ".")) if v else None
                except Exception:
                    v = None
            elif dst == "priority":
                try:
                    v = int(float(v)) if v else 0
                except Exception:
                    v = 0
            rec[dst] = v
        if rec["name"]:
            recs.append(rec)

    con = sqlite3.connect(DB_PATH)
    con.executescript(SCHEMA_SQL)
    con.executemany(
        "INSERT INTO suppliers(name,inn,regions,tags,categories,brands,payment,lead_time,rating,priority,contacts,lk_url,site) "
        "VALUES(:name,:inn,:regions,:tags,:categories,:brands,:payment,:lead_time,:rating,:priority,:contacts,:lk_url,:site)",
        recs
    )
    _rebuild_fts(con)
    con.close()
    return len(recs)

if __name__ == "__main__":
    import sys
    if len(sys.argv) < 2:
        print("Usage: python -m src.import_suppliers path/to/file.xlsx")
        raise SystemExit(2)
    n = import_suppliers(sys.argv[1])
    print("Imported", n)
