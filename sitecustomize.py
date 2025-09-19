# Гасим "Query is too old..." для inline-кнопок Telegram (PTB),
# чтобы не засорять логи после перезапуска бота.
from __future__ import annotations

def _patch_tg_callback_answer():
    try:
        from telegram.error import BadRequest
        from telegram._callbackquery import CallbackQuery
    except Exception:
        return  # PTB ещё не установлен/не загружен — ничего не делаем

    _orig_answer = CallbackQuery.answer

    async def _safe_answer(self: "CallbackQuery", *args, **kwargs):
        try:
            return await _orig_answer(self, *args, **kwargs)
        except BadRequest as e:
            msg = str(e)
            if ("Query is too old" in msg) or ("query id is invalid" in msg):
                # Тихо игнорируем просроченные колбэки
                return
            raise

    try:
        if getattr(CallbackQuery.answer, "__name__", "") != "_safe_answer":
            CallbackQuery.answer = _safe_answer
    except Exception:
        pass

_patch_tg_callback_answer()
