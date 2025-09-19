# -*- coding: utf-8 -*-
import sqlite3
import re
from typing import Any, Dict, List, Tuple, Optional

from src.config import DB_PATH

# ---- базовые утилиты ----

def connect() -> sqlite3.Connection:
    con = sqlite3.connect(DB_PATH)
    con.row_factory = sqlite3.Row
    return con

def _row_to_dict(row: sqlite3.Row) -> Dict[str, Any]:
    if row is None:
        return {}
    return {k: row[k] for k in row.keys()}

def _tokenize(q: str) -> List[str]:
    return [w for w in re.findall(r"[A-Za-zА-Яа-я0-9\-\+_]+", q or "", flags=re.IGNORECASE) if len(w) > 1]

def _fts_available(cur: sqlite3.Cursor) -> bool:
    cur.execute("SELECT name FROM sqlite_master WHERE type='table' AND name='supplier_fts'")
    return cur.fetchone() is not None

def _fts_query_from_tokens(tokens: List[str]) -> str:
    # Превращаем ["кабель", "медь"] -> 'кабель* AND медь*'
    if not tokens:
        return ""
    esc = [t.replace('"', ' ').replace("'", " ") for t in tokens]
    return " AND ".join(f'{t}*' for t in esc)

# ---- API, которое ждёт bot.py ----

def get_supplier(supplier_id: int) -> Optional[Dict[str, Any]]:
    """
    Вернёт полную карточку поставщика по ID или None.
    """
    with connect() as con:
        cur = con.cursor()
        # Поддержим как id, так и rowid (если в БД так заведено)
        try:
            cur.execute("SELECT * FROM suppliers WHERE id = ?", (supplier_id,))
            row = cur.fetchone()
            if row is None:
                # fallback: возможно в таблице ключ rowid
                cur.execute("SELECT * FROM suppliers WHERE rowid = ?", (supplier_id,))
                row = cur.fetchone()
        except sqlite3.OperationalError:
            # если схема другая — достанем первую подходящую строку
            cur.execute("SELECT * FROM suppliers LIMIT 1")
            row = cur.fetchone()

        return _row_to_dict(row) if row else None


def search_suppliers(query: str, limit: int = 10, offset: int = 0) -> Tuple[List[Dict[str, Any]], int]:
    """
    Универсальный поиск. Возвращает (items, total).
    items — список словарей строк из таблицы suppliers.
    """
    q = (query or "").strip()
    tokens = _tokenize(q)

    with connect() as con:
        cur = con.cursor()

        # Если есть FTS — используем его
        if _fts_available(cur) and tokens:
            fts_q = _fts_query_from_tokens(tokens)

            # total
            cur.execute("""
                SELECT COUNT(1)
                FROM supplier_fts
                JOIN suppliers ON suppliers.rowid = supplier_fts.rowid
                WHERE supplier_fts MATCH ?
            """, (fts_q,))
            total = int(cur.fetchone()[0])

            # items
            cur.execute("""
                SELECT suppliers.*
                FROM supplier_fts
                JOIN suppliers ON suppliers.rowid = supplier_fts.rowid
                WHERE supplier_fts MATCH ?
                LIMIT ? OFFSET ?
            """, (fts_q, int(limit), int(offset)))
            rows = cur.fetchall()
            return ([_row_to_dict(r) for r in rows], total)

        # Иначе — простой LIKE по ключевым полям
        fields = [
            "name", "description", "brands", "categories",
            "regions", "tags", "payments", "website", "email", "phone"
        ]

        where = []
        params: List[Any] = []

        if tokens:
            for t in tokens:
                or_clause = " OR ".join([f"COALESCE({f},'') LIKE ?" for f in fields])
                where.append(f"({or_clause})")
                like = f"%{t}%"
                params.extend([like] * len(fields))
        else:
            # пустой запрос — вернём всё
            where.append("1=1")

        where_sql = " AND ".join(where)

        # total
        cur.execute(f"SELECT COUNT(1) FROM suppliers WHERE {where_sql}", params)
        total = int(cur.fetchone()[0])

        # items
        cur.execute(
            f"SELECT * FROM suppliers WHERE {where_sql} LIMIT ? OFFSET ?",
            params + [int(limit), int(offset)]
        )
        rows = cur.fetchall()
        return ([_row_to_dict(r) for r in rows], total)
