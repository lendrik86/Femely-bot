# -*- coding: utf-8 -*-
import os
import re
import html
import sqlite3
import string
import logging
import asyncio
from typing import List, Tuple

from dotenv import load_dotenv
from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup, Message
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    ContextTypes, filters
)

# наш код
from .supplier_search import search_suppliers, get_supplier
from .config import DB_PATH
from .sync import sync_from_gsheet

# ---------------------- настройка логов ----------------------
log = logging.getLogger("suppliers.bot")
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s | %(message)s",
)

# ---------------------- конфиг из .env -----------------------
load_dotenv()
BOT_TOKEN = os.getenv("BOT_TOKEN", "").strip()
SYNC_MINUTES = int(os.getenv("SYNC_MINUTES", os.getenv("SYNC_INTERVAL_MIN", "120")))
if not BOT_TOKEN:
    raise RuntimeError("BOT_TOKEN не задан в .env")

# ---------------------- константы UI -------------------------
PAGE_SIZE = 5            # результатов поиска на страницу
LIST_PAGE = 15           # элементов в каталогах (бренды/категории/регионы)
ABC_RU = "АБВГДЕЖЗИЙКЛМНОПРСТУФХЦЧШЩЭЮЯ"
ABC_EN = string.ascii_uppercase

HELP = (
    "Напишите, что ищем (бренд, регион, категория, теги и т.п.).\n"
    "Короткие карточки — для быстрого скролла; «Подробнее» раскрывает всю информацию.\n"
    "Меню: /menu  •  Синхронизация: /sync"
)

# ---------------------- утилиты UI ---------------------------
def _short(s: str, n: int = 120) -> str:
    if not s:
        return ""
    return s if len(s) <= n else s[: n - 1] + "…"

async def _safe_answer(q):
    """Безопасно гасим/подтверждаем нажатие inline-кнопки (устраняет BadRequest: Query is too old)."""
    try:
        await q.answer()
    except Exception as e:
        log.debug("callback answer ignored: %s", e)

# ---------------------- выборки из БД ------------------------
_SPLIT_RX = re.compile(r"[;,/|]\s*")

def _distinct_values(column: str) -> List[str]:
    """
    Возвращает отсортированный список уникальных значений из текстового столбца таблицы suppliers,
    учитывая, что в ячейках значения могут быть перечислены через , ; / | .
    """
    vals = set()
    with sqlite3.connect(DB_PATH) as con:
        for (raw,) in con.execute(f"SELECT {column} FROM suppliers WHERE {column} IS NOT NULL"):
            for piece in _SPLIT_RX.split(str(raw)):
                v = piece.strip()
                if v:
                    vals.add(v)
    return sorted(vals, key=lambda x: (x.upper()))

def _values_by_letter(values: List[str], letter: str) -> List[str]:
    L = letter.upper()
    return [v for v in values if v.upper().startswith(L)]

# Кешируем в памяти каталоги (пересчёт после синка)
_CATALOG_CACHE = {"brands": None, "categories": None, "regions": None}

def _get_catalog(name: str) -> List[str]:
    if _CATALOG_CACHE.get(name) is None:
        if name == "brands":
            _CATALOG_CACHE[name] = _distinct_values("brands")
        elif name == "categories":
            _CATALOG_CACHE[name] = _distinct_values("categories")
        elif name == "regions":
            _CATALOG_CACHE[name] = _distinct_values("regions")
        else:
            _CATALOG_CACHE[name] = []
    return _CATALOG_CACHE[name]

def _invalidate_catalogs():
    for k in _CATALOG_CACHE:
        _CATALOG_CACHE[k] = None

# ---------------------- рендер карточек ----------------------
def _render_small_card(i: int, s: dict) -> Tuple[str, InlineKeyboardMarkup]:
    head = f"{i}. <b>{html.escape(s.get('name',''))}</b>"
    if s.get("rating") not in (None, ""):
        head += f" ★ {s['rating']}"
    lines = [head]
    if s.get("inn"): lines.append(f"ИНН: {html.escape(str(s['inn']))}")
    reg = (s.get("regions") or "").split(";")[0].strip() or "—"
    lines.append(f"Регион: {html.escape(reg)}")
    if s.get("tags"):
        lines.append(f"Теги: {html.escape(_short(s['tags'], 70))}")
    kb = InlineKeyboardMarkup([[InlineKeyboardButton("Подробнее", callback_data=f"more:{s['id']}")]])
    return "\n".join(lines), kb

def _render_full_card(s: dict) -> Tuple[str, InlineKeyboardMarkup]:
    title = f"<b>{html.escape(s.get('name',''))}</b>"
    if s.get("rating") not in (None, ""):
        title += f" ★ {s['rating']}"
    lines = [title]

    pairs = [
        ("ИНН", "inn"),
        ("Регионы", "regions"),
        ("Категории", "categories"),
        ("Бренды", "brands"),
        ("Теги", "tags"),
        ("Оплата", "payment"),
        ("Срок отгрузки", "lead_time"),
        ("Приоритет", "priority"),
        ("Контакты", "contacts"),
        ("ЛК", "lk_url"),
        ("Сайт", "site"),
    ]
    for label, key in pairs:
        v = s.get(key)
        if v:
            lines.append(f"{label}: {html.escape(str(v))}")

    buttons = []
    if s.get("lk_url"): buttons.append(InlineKeyboardButton("ЛК", url=s["lk_url"]))
    if s.get("site"): buttons.append(InlineKeyboardButton("Сайт", url=s["site"]))
    # назад
    buttons2 = [InlineKeyboardButton("🔙 Назад к списку", callback_data="back:list")]
    kb_rows = []
    if buttons: kb_rows.append(buttons)
    kb_rows.append(buttons2)

    return "\n".join(lines), InlineKeyboardMarkup(kb_rows)

# ---------------------- общие помощники ----------------------
def _store_query(context: ContextTypes.DEFAULT_TYPE, chat_id: int, q: str) -> str:
    """
    Сохраняем запрос в user_data, возвращаем короткий ключ.
    Чтобы не упираться в лимит 64 символа callback_data.
    """
    ud = context.user_data.setdefault("queries", {})
    idx = str(1 + len(ud))
    ud[idx] = q
    # чистим сверх 20 последних
    if len(ud) > 20:
        for k in sorted(ud.keys(), key=int)[:-20]:
            ud.pop(k, None)
    return idx

def _get_query(context: ContextTypes.DEFAULT_TYPE, chat_id: int, key: str) -> str:
    return context.user_data.get("queries", {}).get(key, "")

async def _send_search_page(
    update_or_msg, context: ContextTypes.DEFAULT_TYPE, q: str, page: int
):
    """Рисуем страницу результатов поиска."""
    limit = PAGE_SIZE
    offset = (page - 1) * limit
    items, total = search_suppliers(q, limit=limit, offset=offset)
    if update_or_msg is None:
        return
    if isinstance(update_or_msg, Message):
        send = update_or_msg.reply_html
    else:
        send = update_or_msg.message.reply_html

    if total == 0:
        await send("Ничего не нашлось.")
        return

    # заголовок
    await send(f"Нашёл: {total}  •  стр. {page}/{(total + limit - 1)//limit}")

    # элементы
    for i, s in enumerate(items, start=offset + 1):
        text, kb = _render_small_card(i, s)
        await send(text, reply_markup=kb)

    # пагинация
    qkey = _store_query(context, update_or_msg.effective_chat.id, q)
    nav = []
    if page > 1:
        nav.append(InlineKeyboardButton("◀️", callback_data=f"page:{qkey}:{page-1}"))
    nav.append(InlineKeyboardButton("🧾 Меню", callback_data="menu"))
    if offset + limit < total:
        nav.append(InlineKeyboardButton("▶️", callback_data=f"page:{qkey}:{page+1}"))
    await send("Навигация:", reply_markup=InlineKeyboardMarkup([nav]))

# ---------------------- команды ------------------------------
async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_html(HELP)
    await _show_menu(update.message, context)

async def cmd_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await _show_menu(update.message, context)

async def _show_menu(msg: Message, context: ContextTypes.DEFAULT_TYPE):
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("Бренды", callback_data="cat:brands"),
         InlineKeyboardButton("Категории", callback_data="cat:categories"),
         InlineKeyboardButton("Регионы", callback_data="cat:regions")],
    ])
    await msg.reply_text("Выберите раздел:", reply_markup=kb)

async def cmd_sync(update: Update, context: ContextTypes.DEFAULT_TYPE):
    m = await update.message.reply_html("Синхронизирую с Google Sheets…")
    try:
        # выполняем в отдельном потоке
        msg = await asyncio.to_thread(sync_from_gsheet)
        _invalidate_catalogs()
        await m.edit_text(f"Готово: {msg}")
    except Exception as e:
        await m.edit_text(f"Синк упал: {e}")

async def on_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = (update.message.text or "").strip()
    if not q:
        await update.message.reply_text("Пустой запрос.")
        return
    await _send_search_page(update, context, q, page=1)

# ---------------------- обработка callback -------------------
def _letters_keyboard(section: str) -> InlineKeyboardMarkup:
    rows = []
    row = []
    for ch in ABC_RU:
        row.append(InlineKeyboardButton(ch, callback_data=f"letter:{section}:{ch}"))
        if len(row) == 7:
            rows.append(row); row = []
    if row: rows.append(row)
    # англ.
    row = []
    for ch in ABC_EN:
        row.append(InlineKeyboardButton(ch, callback_data=f"letter:{section}:{ch}"))
        if len(row) == 8:
            rows.append(row); row = []
    if row: rows.append(row)
    rows.append([InlineKeyboardButton("🔙 Назад", callback_data="menu")])
    return InlineKeyboardMarkup(rows)

def _list_keyboard(section: str, letter: str, values: List[str], page: int) -> InlineKeyboardMarkup:
    start = (page - 1) * LIST_PAGE
    chunk = values[start : start + LIST_PAGE]
    rows = [[InlineKeyboardButton(v, callback_data=f"q:{section}={v}")]
            for v in chunk]

    nav = []
    if start > 0:
        nav.append(InlineKeyboardButton("◀️", callback_data=f"plist:{section}:{letter}:{page-1}"))
    nav.append(InlineKeyboardButton("🔤 Буквы", callback_data=f"cat:{section}"))
    if start + LIST_PAGE < len(values):
        nav.append(InlineKeyboardButton("▶️", callback_data=f"plist:{section}:{letter}:{page+1}"))
    rows.append(nav)
    return InlineKeyboardMarkup(rows)

async def on_cb(update: Update, context: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await _safe_answer(q)
    data = q.data or ""

    # навигация по страницам результатов поиска
    if data.startswith("page:"):
        _, key, spage = data.split(":")
        query = _get_query(context, update.effective_chat.id, key)
        page = int(spage)
        await _send_search_page(q, context, query, page)
        return

    if data.startswith("more:"):
        s_id = int(data.split(":", 1)[1])
        s = get_supplier(s_id)
        if not s:
            await q.message.reply_text("Карточка не найдена.")
            return
        text, kb = _render_full_card(s)
        await q.message.reply_html(text, reply_markup=kb)
        return

    if data == "back:list":
        # вернуться к последней странице списка (если есть ключ)
        last = context.user_data.get("queries") or {}
        if last:
            key = sorted(last.keys(), key=int)[-1]
            await _send_search_page(q, context, last[key], page=1)
        else:
            await _show_menu(q.message, context)
        return

    if data == "menu":
        await _show_menu(q.message, context)
        return

    # вход в разделы каталога
    if data.startswith("cat:"):
        section = data.split(":", 1)[1]   # brands|categories|regions
        await q.message.reply_text("Выберите первую букву:",
                                   reply_markup=_letters_keyboard(section))
        return

    # список значений по букве
    if data.startswith("letter:"):
        _, section, letter = data.split(":", 2)
        all_vals = _get_catalog(section)
        vals = _values_by_letter(all_vals, letter)
        if not vals:
            await q.message.reply_text("Пусто для этой буквы.",
                                       reply_markup=_letters_keyboard(section))
            return
        await q.message.reply_text(
            f"{section.capitalize()}: «{letter}»",
            reply_markup=_list_keyboard(section, letter, vals, page=1)
        )
        return

    # пагинация списков каталога
    if data.startswith("plist:"):
        _, section, letter, spage = data.split(":")
        all_vals = _get_catalog(section)
        vals = _values_by_letter(all_vals, letter)
        page = int(spage)
        await q.message.reply_text(
            f"{section.capitalize()}: «{letter}»",
            reply_markup=_list_keyboard(section, letter, vals, page=page)
        )
        return

    # кнопка «поиск по выбранному значению из каталога»
    if data.startswith("q:"):
        # формат q:brands=Makita  /  q:categories=...
        _, expr = data.split(":", 1)
        section, value = expr.split("=", 1)
        # строим человеко–понятный запрос для search_suppliers:
        # используем префиксы: бренд:, категория:, регион:
        prefix = {"brands": "бренд", "categories": "категория", "regions": "регион"}[section]
        query = f"{prefix}:{value}"
        await _send_search_page(q, context, query, page=1)
        return

# ---------------------- сборка и запуск ----------------------
def build_app() -> Application:
    app = Application.builder().token(BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", cmd_start))
    app.add_handler(CommandHandler("menu", cmd_menu))
    app.add_handler(CommandHandler("sync", cmd_sync))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_message))
    app.add_handler(CallbackQueryHandler(on_cb))

    # периодический синк — каждые SYNC_MINUTES минут
    try:
        async def _job_sync(_ctx: ContextTypes.DEFAULT_TYPE):
            await asyncio.to_thread(sync_from_gsheet)
            _invalidate_catalogs()
        app.job_queue.run_repeating(
            _job_sync, interval=SYNC_MINUTES * 60, first=30, name="_job_sync"
        )
    except Exception as e:
        log.warning("Job queue not enabled: %s", e)

    return app

def main():
    log.info("Starting bot…")
    app = build_app()
    app.run_polling(allowed_updates=Update.ALL_TYPES, drop_pending_updates=True)

if __name__ == "__main__":
    main()
