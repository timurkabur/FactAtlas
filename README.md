# FactAtlas Bot

Telegram-бот на Python, который отправляет интересные и необычные факты о странах на русском языке.

Сейчас в базе:
- 193 страны
- 1290+ фактов
- защита от повторов уже выданных фактов
- обычные команды в личке и группе
- inline-режим через `@FactAtlas_bot`
- эмодзи флагов рядом со странами
- webhook-режим для деплоя на web-хостинги

## Возможности

- `/fact` — случайный новый факт
- `/fact страна` — факт о конкретной стране
- `/countries` — список доступных стран
- `/start` — инструкция
- inline-вызов в любом чате:
  - `@FactAtlas_bot Япония`
  - `@FactAtlas_bot Исландия`

В inline-режиме факт не показывается заранее в подсказке, а появляется только после отправки сообщения в чат.

## Структура проекта

- `bot.py` — основной код бота
- `facts_data.py` — основная база фактов
- `facts_extra.py` — дополнительная база фактов
- `flags_data.py` — карта стран и эмодзи флагов
- `used_facts.json` — локальная история уже выданных фактов
- `bot_state.json` — локальное состояние offset для Telegram

## Запуск

Требования:
- Python 3.10+

Локальный запуск в PowerShell:

```powershell
$env:TELEGRAM_BOT_TOKEN="ВАШ_НОВЫЙ_ТОКЕН"
python bot.py
```

Для webhook-режима на хостинге также нужен публичный адрес:

```powershell
$env:WEBHOOK_BASE_URL="https://your-app.onrender.com"
```

## Важно про токен

Если токен уже где-то публиковался или отправлялся в чат, его лучше перевыпустить через `@BotFather` и использовать новый.

Никогда не сохраняй токен в коде и не загружай его в GitHub.

## Публикация на GitHub

Перед публикацией проверь:
- токен не записан в файлах проекта
- в репозиторий не попадают `bot_state.json`, `used_facts.json`, логи и `__pycache__`
- бот запускается локально командой `python bot.py`

Пример команд:

```powershell
git init
git add .
git commit -m "Initial commit: FactAtlas Telegram bot"
git branch -M main
git remote add origin https://github.com/USERNAME/REPOSITORY.git
git push -u origin main
```

## Деплой на Render

Теперь бот работает через webhook, поэтому на Render нужен именно `Web Service`.

### Вариант 1: через `render.yaml`

В проект уже добавлен файл [render.yaml](d:/botiki/факты2/render.yaml).

Шаги:
- запушить проект на GitHub
- в Render нажать `New +`
- выбрать `Blueprint`
- подключить репозиторий
- при создании сервиса задать переменную окружения `TELEGRAM_BOT_TOKEN`
- задать переменную окружения `WEBHOOK_BASE_URL`
  - пример: `https://factatlas-bot.onrender.com`
- дождаться деплоя

### Вариант 2: вручную

Если создаешь сервис руками:
- тип сервиса: `Web Service`
- environment: `Python`
- build command:

```text
python -m py_compile bot.py facts_data.py facts_extra.py flags_data.py
```

- start command:

```text
python bot.py
```

- environment variable:

```text
TELEGRAM_BOT_TOKEN=твой_новый_токен
WEBHOOK_BASE_URL=https://твой-сервис.onrender.com
```

Важно:
- теперь бот использует `PORT`, который выдает хостинг
- токен и `WEBHOOK_BASE_URL` нужно добавить в `Environment`, а не в код
- после первого старта бот сам зарегистрирует webhook в Telegram

## Лицензия

Пока лицензия не добавлена. Если хочешь, можно выбрать, например, `MIT`.
