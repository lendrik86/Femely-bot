# -*- coding: utf-8 -*-
# src/brand_menu.py
import re
import sqlite3
from collections import defaultdict
from typing import Dict, List, Tuple

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ContextTypes

# Сколько брендов показывать на странице
PAGE_SIZE = 20

# --- Вспомогательные ---------------------------------------------------------

def _first_letter(s: str) -> str:
    s = (s or "").strip()
    if not s:
        return "#"
    ch = s[0].upper()
    # Латиница
    if "A" <= ch <= "Z":
        return ch
    # Кириллица
    if "А" <= ch <= "Я" or ch == "Ё":
        return ch
    return "#"

def _split_brands(raw: str) -> List[str]:
    out = []
    for token in re.split(r"[,\|;/]+", raw or ""):
        t = token.strip()
        if len(t) > 1:
            out.append(t)
    return out

def _load_all_brands(con: sqlite3.Connection) -> List[str]:
    rows = con.execute("SELECT COALESCE(brands,'') FROM suppliers;").fetchall()
    uniq = set()
    for (raw,) in rows:
        for b in _split_brands(raw):
            uniq.add(b)
    # Сортируем красиво: локалезависимый почти, но достаточно
    return sorted(uniq, key=lambda x: (x.upper(), x))

def _group_by_letter(brands: List[str]) -> Dict[str, List[str]]:
    by = defaultdict(list)
    for b in brands:
        by[_first_letter(b)].append(b)
    # сортировка внутри буквы уже есть
    return dict(by)

def _chunk(lst: List[str], n: int) -> List[List[str]]:
    return [lst[i : i + n] for i in range(0, len(lst), n)]

# --- Рендеры ------------------------------------------------------------------

def _letters_keyboard(letters: List[str]) -> InlineKeyboardMarkup:
    # рисуем буквы рядками по 8
    rows = []
    for row in _chunk(sorted(letters), 8):
        rows.append([InlineKeyboardButton(l, callback_data=f"BR:L:{l}:0") for l in row])
    # нижняя панель
    rows.append(
        [
            InlineKeyboardButton("🔎 Поиск бренда", switch_inline_query_current_chat="бренд: "),
            InlineKeyboardButton("❓ Как искать", callback_data="BR:HELP"),
        ]
    )
    return InlineKeyboardMarkup(rows)

def _page_keyboard(letter: str, page: int, total_pages: int, page_items: List[str]) -> InlineKeyboardMarkup:
    rows = []
    # Бренды — по 2 в ряд, чтобы было аккуратно
    for pair in _chunk(page_items, 2):
        rows.append(
            [InlineKeyboardButton(b, switch_inline_query_current_chat=f"бренд: {b} ") for b in pair]
        )

    nav = []
    if page > 0:
        nav.append(InlineKeyboardButton("‹ Назад", callback_data=f"BR:L:{letter}:{page-1}"))
    if page + 1 < total_pages:
        nav.append(InlineKeyboardButton("Вперёд ›", callback_data=f"BR:L:{letter}:{page+1}"))
    if nav:
        rows.append(nav)

    rows.append(
        [
            InlineKeyboardButton("↩︎ К буквам", callback_data="BR:BACK"),
            InlineKeyboardButton("🔎 Поиск", switch_inline_query_current_chat="бренд: "),
        ]
    )
    return InlineKeyboardMarkup(rows)

# --- Публичные обработчики ----------------------------------------------------

async def brands_entry(update: Update, context: ContextTypes.DEFAULT_TYPE, con: sqlite3.Connection) -> None:
    """Стартовая точка: алфавит с буквами, где есть бренды."""
    brands = _load_all_brands(con)
    if not brands:
        await update.effective_chat.send_message("Справочник брендов пуст.")
        return
    grouped = _group_by_letter(brands)
    kb = _letters_keyboard(list(grouped.keys()))
    await update.effective_chat.send_message("Выберите букву бренда:", reply_markup=kb)
    # Кешируем в памяти приложения, чтобы не читать БД каждый клик
    context.application.chat_data.setdefault(update.effective_chat.id, {})
    context.application.chat_data[update.effective_chat.id]["__brands_by_letter__"] = grouped

async def brands_callback(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """Обработчик всех callback'ов BR:*"""
    q = update.callback_query
    try:
        await q.answer()
    except Exception:
        pass

    data = q.data or ""
    chat_id = update.effective_chat.id
    cache = context.application.chat_data.get(chat_id, {})
    grouped = cache.get("__brands_by_letter__")

    # Если жмут "Как искать"
    if data == "BR:HELP":
        text = (
            "Как быстро искать:\n"
            "— Введите в чат, например:  <code>бренд: BOSCH</code>\n"
            "— Можно комбинировать: <code>бренд: BOSCH регион: Москва рейтинг>=4.5</code>\n"
            "— Кнопка «🔎 Поиск бренда» подставит шаблон автоматически.\n"
        )
        await q.edit_message_text(text, parse_mode="HTML")
        return

    # Назад к буквам
    if data == "BR:BACK" or not grouped:
        # Перестрахуемся: если кеша нет — перечитаем бренды через /brands
        from src.config import DB_PATH
        import sqlite3
        con = sqlite3.connect(DB_PATH)
        try:
            grouped = _group_by_letter(_load_all_brands(con))
        finally:
            con.close()
        cache["__brands_by_letter__"] = grouped
        kb = _letters_keyboard(list(grouped.keys()))
        await q.edit_message_text("Выберите букву бренда:", reply_markup=kb)
        return

    # Показ страницы для буквы
    # формат: BR:L:{LETTER}:{PAGE}
    if data.startswith("BR:L:"):
        try:
            _, _, letter, page_s = data.split(":")
            page = int(page_s)
        except Exception:
            await q.edit_message_text("Ошибка формата запроса брендов.")
            return

        letter_list = grouped.get(letter, [])
        if not letter_list:
            await q.edit_message_text("Для этой буквы брендов не найдено.")
            return

        total_pages = max(1, (len(letter_list) + PAGE_SIZE - 1) // PAGE_SIZE)
        page = max(0, min(page, total_pages - 1))
        start = page * PAGE_SIZE
        items = letter_list[start : start + PAGE_SIZE]

        title = f"Буква «{letter}» — страница {page+1}/{total_pages}\nВыберите бренд:"
        await q.edit_message_text(title, reply_markup=_page_keyboard(letter, page, total_pages, items))
        return

    # На всякий случай
    await q.edit_message_text("Неизвестная команда.")
