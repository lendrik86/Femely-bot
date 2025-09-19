#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")"

mkdir -p logs data/templates

# 1) venv + зависимости
python3 -m venv .venv >/dev/null 2>&1 || true
source .venv/bin/activate
python -m pip -q install --upgrade pip
python -m pip -q install -r requirements.txt

# 2) сброс webhook
if [ -f .env ]; then
  TOKEN=$(awk -F= '/^BOT_TOKEN=/{print $2}' .env | tr -d '\r')
  [ -n "${TOKEN:-}" ] && curl -s "https://api.telegram.org/bot${TOKEN}/deleteWebhook?drop_pending_updates=true" >/dev/null || true
fi

# 3) импорт Excel (если есть)
[ -f "data/templates/Поставщики.xlsx" ] && python -m src.import_suppliers "data/templates/Поставщики.xlsx" || true
[ -f "data/templates/suppliers.xlsx"   ] && python -m src.import_suppliers "data/templates/suppliers.xlsx"   || true

echo "Готово. Среда собрана и данные импортированы."
