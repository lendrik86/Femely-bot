# Гасим "Query is too old..." для inline-кнопок Telegram (PTB) без правок bot.py.
# Работает через import-hook: как только импортируется telegram._callbackquery — мы патчим CallbackQuery.answer.
from __future__ import annotations
import sys, importlib, importlib.abc, importlib.machinery

def _apply_patch():
    try:
        from telegram.error import BadRequest
        from telegram._callbackquery import CallbackQuery
    except Exception:
        return
    orig = CallbackQuery.answer
    async def _safe_answer(self, *a, **kw):
        try:
            return await orig(self, *a, **kw)
        except BadRequest as e:
            s = str(e)
            if "Query is too old" in s or "query id is invalid" in s:
                return
            raise
    try:
        if getattr(CallbackQuery.answer, "__name__", "") != "_safe_answer":
            CallbackQuery.answer = _safe_answer
    except Exception:
        pass

# Если модуль уже импортирован — патчим сразу
try:
    import telegram._callbackquery as _cbq  # noqa
    _apply_patch()
except Exception:
    pass

# А ещё ставим перехватчик, чтобы патч применился в момент импорта в будущем
class _CBQHook(importlib.abc.MetaPathFinder):
    def find_spec(self, fullname, path, target=None):
        if fullname != "telegram._callbackquery":
            return None
        spec = importlib.machinery.PathFinder.find_spec(fullname, path)
        if not spec or not spec.loader:
            return None
        orig_exec = spec.loader.exec_module
        def exec_module(module):
            orig_exec(module)
            _apply_patch()
        spec.loader.exec_module = exec_module
        return spec

if not any(isinstance(f, _CBQHook) for f in sys.meta_path):
    sys.meta_path.insert(0, _CBQHook())
