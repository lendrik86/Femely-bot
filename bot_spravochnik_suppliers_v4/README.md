# Бот-справочник поставщиков (access-by-approval)

Функции:
- Доступ только после **одобрения администратором** (кнопка «Отправить запрос на доступ»).
- Поиск **только поставщиков** по теме/брендам/категориям/тегам, без номенклатуры и цен.
- Веса релевантности: **бренд > категории > теги**, плюс буст `priority`, исключение `blacklist`.
- «Мягкие» пресеты (/presets) и «жёсткие» направления (/directions).
- Меню тегов и регионов из БД (/tags, /regions).
- Кнопки в выдаче: «Контакты», «Открыть ЛК», «Сайт».

## Быстрый старт (Windows PowerShell)
```powershell
cd "D:\Линар\bot_spravochnik_suppliers_v4"   # ваш путь
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
# .env
notepad .env
# вставьте:
# BOT_TOKEN=1234567890:AA... (из @BotFather)
# ADMIN_IDS=123456789       (числовые Telegram ID админов через запятую)
# импорт поставщиков
python -m src.import_suppliers "data\templates\suppliers.xlsx"
# запуск
python -m src.bot
```

> Важно: админ должен один раз написать боту `/start`, чтобы тот мог слать ему заявки.

## Формат `data/templates/suppliers.xlsx`
Обязательные поля:
- name, inn, site, lk_url, phone, contact, rating
- regions (через `;`), tags (через `;`), categories (через `;`), brands (через `;`)
- priority (0/1), blacklist (0/1)

## Команды
- `/start`, `/help`
- `/search <тема>` (внутри HELP угловые скобки экранированы — HTML не упадёт)
- `/top <N>`
- `/presets`, `/directions`, `/tags`, `/regions`
