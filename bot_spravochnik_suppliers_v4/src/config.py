# -*- coding: utf-8 -*-
import os

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DB_PATH = os.path.join(BASE_DIR, "data", "suppliers.db")

# Локальный файл-шаблон (если нет Google Sheets)
XLSX_LOCAL = os.path.join(BASE_DIR, "data", "templates", "Поставщики.xlsx")
