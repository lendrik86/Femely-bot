@echo off
ssh root@109.71.247.61 "echo === bot.py ===; grep -nE 'ReplyKeyboardMarkup|KeyboardButton' /root/family_bot/bot.py || echo NO_MATCH; echo; echo === .env ===; grep -E '^OWNER_ID=' /root/family_bot/.env || echo NO_OWNER_ID; echo; echo === logs ===; journalctl -u family-bot -n 40 --no-pager"
pause
