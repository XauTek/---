# Простой Telegram бот (вопрос-ответ)

Бот читает вопросы/ответы из Excel-файла и работает через кнопки.

## Установка

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
```

## Настройка

1. Создай бота через `@BotFather` и получи токен.
2. Открой `bot.py` и вставь токен в константу:

```python
BOT_TOKEN = "PASTE_YOUR_BOT_TOKEN_HERE"
```

3. Если нужно, измени путь к таблице в `bot.py`:

```python
DEFAULT_EXCEL_PATH = r"c:\Users\Пользователь\Downloads\Telegram Desktop\ТЗ на бота.xlsx"
```

## Запуск

```powershell
python bot.py
```

## Что умеет

- `/start` показывает главное меню.
- Эмоциональные сценарии: пошагово с кнопками `Помогло` / `Не помогает`.
- Сценарии `Еда вне дома`: выводит сразу все пункты из таблицы.
