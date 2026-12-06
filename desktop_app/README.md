# WOSB Code Desktop

Десктопное приложение WOSB Code (Electron + Python backend) в стиле Claude Code / OpenCode Desktop.

## Возможности
- Чат с локальным агентом (до 40 шагов)
- Инструменты уровня Claude Code / Qwen Code:
  - `read_file` — чтение с диапазоном строк и нумерацией
  - `write_file` — создание/перезапись с unified diff
  - `edit_file` — точечная замена `old_string` → `new_string` (ровно одно вхождение) с unified diff
  - `list_dir`, `tree` — структура проекта (игнорируются `node_modules`, `.git`, `__pycache__`, `venv`, `dist`, `build`)
  - `search_files` — regex/текстовый поиск (ripgrep, с fallback)
  - `run_cmd` / `bash` — команды с stdout/stderr и таймаутом
  - `delete_file` — удаление с обязательным подтверждением
- Правила агента: сначала `read_file`, потом правка; точечные правки вместо перезаписи; самопроверка diff и запуск тестов/линтера
- Подтверждения действий (Разрешить / Разрешить всё в сессии / Отклонить), двойное подтверждение для опасных операций
- Авто-режим (YOLO)
- Выбор рабочей папки
- История сессий
- Undo последнего изменения файла
- Упоминание файлов через `@`
- Настройка API-ключа/модели

## Запуск в режиме разработки
1. Установите Python 3.10+ и Node.js LTS.
2. Установите Python-зависимости:
   ```bat
   py -3 -m pip install -r ..\requirements.txt
   ```
3. Установите Node-зависимости:
   ```bat
   npm install
   ```
4. Запустите приложение:
   ```bat
   npm start
   ```

## Сборка .exe
Запустите:
```bat
build_exe.bat
```

Скрипт:
- собирает Python backend в `backend-bin\wosb_backend.exe` (PyInstaller)
- устанавливает npm-зависимости
- собирает Electron-приложение через electron-builder

Готовый установщик появится в `dist\`.
