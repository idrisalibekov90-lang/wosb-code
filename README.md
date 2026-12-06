# WOSB Code

Бесплатный открытый консольный кодинг-агент **WOSB Code** для работы с нейросетями через WOSB AI.

## Возможности

- Поддержка популярных провайдеров: Google Gemini, Groq, OpenRouter, Anthropic Claude, xAI, Hugging Face, Cerebras, Fireworks AI, Perplexity и WOSB AI.
- Инструменты уровня Claude Code / Qwen Code: `read_file`, `write_file`, `edit_file`, `list_dir`, `tree`, `search_files`, `run_cmd`, `make_dir`, `delete_file`, `finish`.
- Подтверждения действий, защита системных директорий и опасных команд.
- Десктопное приложение (Electron + Python backend) с той же логикой агента.

## Установка

```bash
pip install wosb-code
```

## Запуск

```bash
wosb
```

Для десктопного приложения:

```bash
wosb-app
```

## Как получить API-ключ

1. Регистрируйтесь на [ai.wosb-chat.us.ci](https://ai.wosb-chat.us.ci).
2. Получите бесплатный API-ключ.
3. При первом запуске агент запросит ключ и сохранит его локально.

## Структура репозитория

- `wosb_code/` — консольный CLI-агент.
- `desktop_app/` — десктопный клиент (Electron + Python backend).

## Лицензия

MIT
