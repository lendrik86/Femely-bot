#!/usr/bin/env bash
set -euo pipefail
cd /root/bot_spravochnik_suppliers_v4

echo "== Останавливаю сервис (если запущен)…"
systemctl stop suppliers-bot || true

echo "== Готовлю папки…"
mkdir -p logs data/templates

echo "== Убираю тени pandas в проекте (если вдруг есть)…"
# Переименуем любые локальные pandas.* / папки pandas, чтобы не перекрывали библиотеку
find . -maxdepth 3 \( -type f -iname 'pandas.py' -o -type d -iname 'pandas' \) -print | while read -r item; do
  ts=$(date +%s)
  mv -f "$item" "${item}.bak.$ts" || true
  echo "   переименовал: $item -> ${item}.bak.$ts"
done

echo "== Пересоздаю venv с нормальным pip…"
rm -rf .venv
python3 -m venv .venv --upgrade-deps
source .venv/bin/activate
python -m pip install --upgrade pip setuptools wheel

echo "== Ставлю зависимости начисто…"
python -m pip install --no-cache-dir \
  "python-telegram-bot[job-queue]==21.11.1" \
  "pandas==2.2.2" \
  "openpyxl==3.1.5" \
  "sqlite-utils==3.37" \
  "python-dotenv==1.0.1" \
  "httpx==0.28.1" \
  "rapidfuzz==3.10.0"

echo "== Проверяю pandas и dotenv…"
python - <<'PY'
import sys
try:
    import pandas as pd
    pver = getattr(pd, '__version__', '?')
    has_rx = hasattr(pd, 'read_excel')
except Exception as e:
    print("PANIC pandas import failed:", e); sys.exit(2)
try:
    import dotenv
    dver = getattr(dotenv, '__version__', '?')
except Exception:
    dver = 'MISSING'
print("CHECK pandas", pver, "read_excel", has_rx, "dotenv", dver)
assert has_rx, "pandas.read_excel отсутствует"
PY

echo "== Импортирую Excel (если лежит)…"
if [ -f "data/templates/Поставщики.xlsx" ]; then
  python -m src.import_suppliers "data/templates/Поставщики.xlsx"
elif [ -f "data/templates/suppliers.xlsx" ]; then
  python -m src.import_suppliers "data/templates/suppliers.xlsx"
else
  echo "   Excel не найден — пропустил импорт."
fi

echo "== Перезапускаю сервис…"
systemctl daemon-reload
systemctl restart suppliers-bot

echo "== Короткий статус:"
systemctl status suppliers-bot --no-pager -l | sed -n '1,20p' || true

echo "== Хвост логов:"
tail -n 60 logs/bot.service.log || true

echo "Готово."
