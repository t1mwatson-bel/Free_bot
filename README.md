# FOOTBALL INTELLIGENCE

Модульный Telegram-проект для мониторинга OddsPortal Dropping Odds.

## Жёсткий охват
- Только футбол.
- Только 1X2 полного матча.
- Только П1 и П2.
- X, первые таймы, тоталы, форы и другие рынки исключены.

## Установка (Windows / PowerShell)
\x60\x60\x60powershell
py -m venv .venv
.venv\\Scripts\\Activate.ps1
python -m pip install -r requirements.txt
playwright install chromium
Copy-Item .env.example .env
python main.py
\x60\x60\x60

Заполнить BOT_TOKEN в .env.

## Важно
Сканер использует браузерный рендеринг и DOM, не выдумывает публичный API. Наблюдения П1/П2 сохраняются в SQLite. Условия превращения дропа в клиентский сигнал не зашиты: пороги и алгоритм не были утверждены. DOM парсер требует проверки на актуальном HTML OddsPortal перед боевым запуском; сайт может менять разметку. Ошибка/пустой скан не удаляет историю.
