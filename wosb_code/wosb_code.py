import os
import re
import json
import platform
import getpass
import difflib
import fnmatch
import shutil
import locale
import subprocess
import traceback

try:
    import requests
    from pathlib import Path
    from rich.console import Console
    from rich.markdown import Markdown
    from rich.prompt import Prompt, Confirm
    from rich.panel import Panel
except ImportError as e:
    print(f"Ошибка импорта библиотек: {e}")
    print("Установите зависимости командой: pip install requests rich")
    input("Нажмите Enter для выхода...")
    raise SystemExit(1)

console = Console()
CONFIG_PATH = Path.home() / ".wosb_universal_cli.json"

PREFIX_PROVIDERS = [
    ("AIza", "Google Gemini", "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions", "gemini-2.5-flash"),
    ("gsk_", "Groq", "https://api.groq.com/openai/v1/chat/completions", "qwen-2.5-coder-32b"),
    ("sk-or-", "OpenRouter", "https://openrouter.ai/api/v1/chat/completions", "qwen/qwen-2.5-coder-32b-instruct:free"),
    ("sk-ant-", "Anthropic Claude", "https://api.anthropic.com/v1/messages", "claude-3-7-sonnet-latest"),
    ("xai-", "xAI (Grok)", "https://api.x.ai/v1/chat/completions", "grok-3-mini"),
    ("hf_", "Hugging Face", "https://router.huggingface.co/v1/chat/completions", "Qwen/Qwen2.5-Coder-32B-Instruct"),
    ("csk-", "Cerebras", "https://api.cerebras.ai/v1/chat/completions", "qwen-3-32b"),
    ("fw_", "Fireworks AI", "https://api.fireworks.ai/inference/v1/chat/completions", "accounts/fireworks/models/deepseek-v3"),
    ("pplx-", "Perplexity", "https://api.perplexity.ai/chat/completions", "sonar"),
    ("wosb-api", "WOSB AI", "https://ai.wosb-chat.us.ci/api/v1/chat/completions", "groq_gpt_120"),
]

PROBE_PROVIDERS = [
    ("DeepSeek", "https://api.deepseek.com/chat/completions", "https://api.deepseek.com/models", "deepseek-chat"),
    ("OpenAI", "https://api.openai.com/v1/chat/completions", "https://api.openai.com/v1/models", "gpt-4o-mini"),
    ("ProxyAPI (РФ)", "https://api.proxyapi.ru/openai/v1/chat/completions", "https://api.proxyapi.ru/openai/v1/models", "gpt-4o-mini"),
    ("Together AI", "https://api.together.xyz/v1/chat/completions", "https://api.together.xyz/v1/models", "Qwen/Qwen2.5-Coder-32B-Instruct"),
    ("SambaNova", "https://api.sambanova.ai/v1/chat/completions", "https://api.sambanova.ai/v1/models", "DeepSeek-R1-Distill-Llama-70B"),
    ("Mistral AI", "https://api.mistral.ai/v1/chat/completions", "https://api.mistral.ai/v1/models", "codestral-latest"),
    ("Alibaba Qwen", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/models", "qwen-coder-plus"),
]

TOOL_ALIASES = {
    "create_file": "write_file",
    "save_file": "write_file",
    "make_file": "write_file",
    "new_file": "write_file",
    "create_folder": "make_dir",
    "create_dir": "make_dir",
    "create_directory": "make_dir",
    "mkdir": "make_dir",
    "make_folder": "make_dir",
    "md": "make_dir",
    "update_file": "edit_file",
    "replace_in_file": "edit_file",
    "modify_file": "edit_file",
    "replace": "edit_file",
    "patch_file": "edit_file",
    "open_file": "read_file",
    "view_file": "read_file",
    "cat": "read_file",
    "read": "read_file",
    "dir": "list_files",
    "ls": "list_files",
    "list_dir": "list_dir",
    "listdir": "list_dir",
    "list_directory": "list_dir",
    "tree": "tree",
    "dir_tree": "tree",
    "project_tree": "tree",
    "find_text": "search_files",
    "grep": "search_files",
    "rg": "search_files",
    "search_files": "search_files",
    "find_in_files": "search_files",
    "search": "search_files",
    "exec": "run_cmd",
    "shell": "run_cmd",
    "cmd": "run_cmd",
    "bash": "run_cmd",
    "run_command": "run_cmd",
    "run": "run_cmd",
    "execute": "run_cmd",
    "execute_command": "run_cmd",
    "terminal": "run_cmd",
    "delete_file": "delete_file",
    "remove_file": "delete_file",
    "rm": "delete_file",
    "delete": "delete_file",
    "remove": "delete_file",
    "done": "finish",
    "final": "finish",
}

IGNORE_DIRS = {
    ".git", ".hg", ".svn", "__pycache__", "venv", ".venv", "env", ".env",
    "node_modules", "dist", "build", ".next", ".nuxt", ".idea", ".vscode",
    ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox", ".eggs",
}
IGNORE_DIR_SUFFIXES = (".egg-info",)
IGNORE_FILE_GLOBS = ("*.pyc", "*.pyo", "*.class", "*.o", "*.obj", "*.so", "*.dll", "*.exe", "*.bin")
MAX_TOOL_OUTPUT = 16000
MAX_DIFF_OUTPUT = 20000

# Files read during this console session (read-before-edit enforcement).
_READ_FILES = set()

PROTECTED_WINDOWS_PREFIXES = [
    r"c:\windows",
    r"c:\program files",
    r"c:\program files (x86)",
    r"c:\programdata",
    r"c:\system volume information",
]

PROTECTED_UNIX_PREFIXES = [
    "/etc", "/usr", "/bin", "/sbin", "/lib", "/lib64",
    "/boot", "/dev", "/proc", "/sys", "/var", "/root",
    "/opt", "/srv", "/run",
]

DANGEROUS_COMMAND_PATTERNS = [
    r" rm\s+-rf ", r" rm\s+-fr ", r" rmdir\s+/s ",
    r" del\s+/f ", r" format\s+[a-z]:", r" mkfs ",
    r" dd\s+if=", r":\(\)\s*\{\s*:\|:&\s*\};:",
    r" shutdown ", r" reboot ", r" poweroff ",
    r" reg\s+delete ", r" bcdedit ", r" diskpart ",
    r" chmod\s+777\s+/", r" chown\s+-R ",
    r">\s*/dev/sd", r" iptables\s+-F ",
]


def get_desktop_path() -> str:
    home = Path.home()
    onedrive_desktop = home / "OneDrive" / "Desktop"
    if onedrive_desktop.exists():
        return str(onedrive_desktop)
    return str(home / "Desktop")


def is_protected_path(raw_path: str) -> tuple[bool, str]:
    try:
        p = Path(raw_path).expanduser()
        try:
            resolved = str(p.resolve()).lower()
        except Exception:
            resolved = str(p).lower()
    except Exception:
        return False, ""

    if os.name == "nt":
        win_dir = os.environ.get("WINDIR", r"C:\Windows").lower()
        prog_files = os.environ.get("PROGRAMFILES", r"C:\Program Files").lower()
        prog_files_x86 = os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)").lower()
        prefixes = set(PROTECTED_WINDOWS_PREFIXES + [win_dir, prog_files, prog_files_x86])
        for pref in prefixes:
            if resolved == pref or resolved.startswith(pref + "\\"):
                return True, f"Системная директория Windows: {pref}"
    else:
        for pref in PROTECTED_UNIX_PREFIXES:
            if resolved == pref or resolved.startswith(pref + "/"):
                return True, f"Системная директория UNIX: {pref}"
    return False, ""


def is_dangerous_command(cmd: str) -> tuple[bool, str]:
    low = cmd.lower()
    for pat in DANGEROUS_COMMAND_PATTERNS:
        if re.search(pat, low):
            return True, f"Опасный шаблон команды: {pat}"
    for pref in PROTECTED_WINDOWS_PREFIXES + PROTECTED_UNIX_PREFIXES:
        if pref in low:
            return True, f"Обращение к системному пути: {pref}"
    return False, ""


def ensure_safe_workdir():
    cwd = Path.cwd()
    is_prot, _ = is_protected_path(str(cwd))
    if is_prot:
        desktop = Path(get_desktop_path())
        desktop.mkdir(parents=True, exist_ok=True)
        os.chdir(desktop)
        console.print(f"[yellow]Запуск из системной директории ({cwd}). Рабочая директория изменена: {desktop}[/yellow]")


def sanitize_windows_path_str(raw: str) -> str:
    s = raw.strip().strip('"').strip("'")
    if "<<<" in s:
        s = s.split("<<<", 1)[0].strip()
    if ">>>" in s:
        s = s.split(">>>", 1)[0].strip()
    s = s.splitlines()[0].strip() if s else ""
    if os.name == "nt":
        s = re.sub(r'[<>"|?*]', "", s)
    else:
        s = s.replace("\x00", "")
    return s.strip().strip('"').strip("'")


def _absolutize_path(p) -> Path:
    try:
        return Path(os.path.abspath(os.path.normpath(str(p))))
    except Exception:
        return Path(p)


def resolve_smart_path(raw_path: str) -> Path:
    """Resolve a path into a real absolute path for the current OS.

    Expands ~ and env vars, keeps POSIX absolute paths absolute (never strips
    the leading '/'), normalizes mixed slashes on Windows, and resolves
    relative paths against the current working directory.
    """
    cleaned = sanitize_windows_path_str(raw_path)
    cleaned = os.path.expandvars(os.path.expanduser(cleaned))
    if os.name == "nt":
        cleaned = cleaned.replace("/", "\\")

    if cleaned in ("", ".", "./", ".\\"):
        return _absolutize_path(Path.cwd())

    norm = cleaned.replace("\\", "/")
    for prefix in ("wosb_projects/", "папка/"):
        if norm.lower().startswith(prefix):
            norm = norm[len(prefix):]
            break

    desktop = Path(get_desktop_path())
    home = Path.home()
    low = norm.lower()
    is_abs_like = bool(re.match(r"^[a-zA-Z]:", norm)) or norm.startswith("//")

    if not is_abs_like:
        for prefix in ("~/desktop/", "desktop/", "рабочий стол/", "на рабочий стол/", "на рабочем столе/"):
            if low.startswith(prefix):
                return _absolutize_path(desktop / norm[len(prefix):])

        for prefix in ("~/documents/", "documents/", "документы/", "в документы/"):
            if low.startswith(prefix):
                return _absolutize_path(home / "Documents" / norm[len(prefix):])

        for prefix in ("~/downloads/", "downloads/", "загрузки/", "в загрузки/"):
            if low.startswith(prefix):
                return _absolutize_path(home / "Downloads" / norm[len(prefix):])

    p = Path(cleaned)
    if not p.is_absolute():
        p = Path.cwd() / p
    return _absolutize_path(p)


def get_os_context() -> dict:
    system = platform.system()
    os_label = {"Windows": "Windows", "Linux": "Linux", "Darwin": "macOS"}.get(system, system or "unknown")
    try:
        user = getpass.getuser()
    except Exception:
        user = os.environ.get("USERNAME") or os.environ.get("USER") or "unknown"
    try:
        home = str(Path.home())
    except Exception:
        home = os.path.expanduser("~")
    return {
        "system": os_label,
        "release": platform.release() or "",
        "machine": platform.machine() or "",
        "user": user,
        "home": home,
        "desktop": get_desktop_path(),
        "cwd": os.getcwd(),
        "is_windows": os.name == "nt",
    }


def _is_ignored_dir(name: str) -> bool:
    low = str(name or "").lower()
    if low in IGNORE_DIRS:
        return True
    return any(low.endswith(suf) for suf in IGNORE_DIR_SUFFIXES)


def _is_ignored_file(name: str) -> bool:
    low = str(name or "").lower()
    return any(fnmatch.fnmatch(low, pat) for pat in IGNORE_FILE_GLOBS)


def _as_bool(value, default: bool = False) -> bool:
    if value is None:
        return default
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return bool(value)
    low = str(value).strip().lower()
    if low in ("1", "true", "yes", "y", "on", "да"):
        return True
    if low in ("0", "false", "no", "n", "off", "нет", ""):
        return False
    return default


def is_outside_workdir(resolved_path: str) -> bool:
    try:
        p = os.path.abspath(str(resolved_path))
        b = os.path.abspath(os.getcwd())
        try:
            return os.path.commonpath([p, b]) != b
        except ValueError:
            return True
    except Exception:
        return False


def _decode_process_output(data: bytes) -> str:
    if not data:
        return ""
    for enc in ("utf-8", locale.getpreferredencoding(False), "cp1251", "cp866"):
        try:
            return data.decode(enc)
        except Exception:
            continue
    return data.decode("utf-8", errors="replace")


def _build_shell_argv(command: str):
    if os.name == "nt":
        return ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command]
    return ["/bin/sh", "-c", command]


def make_unified_diff(old_text, new_text, path: str = "", context: int = 3) -> dict:
    old_s = (old_text or "").replace("\r\n", "\n").replace("\r", "\n")
    new_s = (new_text or "").replace("\r\n", "\n").replace("\r", "\n")
    old_lines = old_s.splitlines(keepends=True)
    new_lines = new_s.splitlines(keepends=True)
    if old_lines and not old_lines[-1].endswith("\n"):
        old_lines[-1] += "\n"
    if new_lines and not new_lines[-1].endswith("\n"):
        new_lines[-1] += "\n"
    label = str(path or "file").replace("\\", "/")
    diff_lines = list(difflib.unified_diff(
        old_lines, new_lines, fromfile=f"a/{label}", tofile=f"b/{label}", n=context
    ))
    added = sum(1 for ln in diff_lines if ln.startswith("+") and not ln.startswith("+++"))
    removed = sum(1 for ln in diff_lines if ln.startswith("-") and not ln.startswith("---"))
    text = "".join(diff_lines)
    truncated = False
    if len(text) > MAX_DIFF_OUTPUT:
        text = text[:MAX_DIFF_OUTPUT] + "\n... (diff обрезан)\n"
        truncated = True
    return {"diff": text, "added": added, "removed": removed, "truncated": truncated}


def _apply_edit(text: str, old_string: str, new_string: str, replace_all: bool = False):
    if not old_string:
        return None, 0, "пустой old_string", False
    used_crlf = "\r\n" in text
    norm_text = text.replace("\r\n", "\n")
    norm_old = old_string.replace("\r\n", "\n")
    norm_new = (new_string or "").replace("\r\n", "\n")
    count = norm_text.count(norm_old)
    if count == 0:
        return None, 0, "фрагмент old_string не найден в файле", False
    if count > 1 and not replace_all:
        return None, count, (
            f"old_string встречается {count} раз(а); добавьте больше контекста, "
            "чтобы фрагмент был уникальным"
        ), False
    new_norm = norm_text.replace(norm_old, norm_new) if replace_all else norm_text.replace(norm_old, norm_new, 1)
    if used_crlf:
        new_norm = new_norm.replace("\n", "\r\n")
    return new_norm, count, "", used_crlf


def _format_search(matches, max_results):
    if not matches:
        return "Совпадений не найдено."
    lines = [f"{m['path']}:{m['line']}: {m['text']}" for m in matches]
    if len(matches) >= max_results:
        lines.append(f"... (показаны первые {max_results})")
    return "Совпадения:\n" + "\n".join(lines)


def confirm_action(tool_name: str, params: dict, reason: str = "", system_level: bool = False) -> bool:
    if tool_name == "write_file":
        target = params.get("path", "")
        preview = (params.get("content", "") or "")[:300]
        detail = f"Запись файла: [cyan]{target}[/cyan]\nСодержимое (фрагмент):\n[dim]{preview}[/dim]"
    elif tool_name == "edit_file":
        target = params.get("path", "")
        old_str = str(params.get("old_string") if params.get("old_string") is not None else params.get("search", ""))
        new_str = str(params.get("new_string") if params.get("new_string") is not None else params.get("replace", ""))
        detail = (
            f"Изменение файла: [cyan]{target}[/cyan]\n"
            f"Поиск: [yellow]{old_str[:120]}[/yellow]\n"
            f"Замена: [green]{new_str[:120]}[/green]"
        )
    elif tool_name == "delete_file":
        detail = f"Удаление: [red]{params.get('path', '')}[/red] (recursive={_as_bool(params.get('recursive'), False)})"
    elif tool_name == "make_dir":
        detail = f"Создание директории: [cyan]{params.get('path', '')}[/cyan]"
    elif tool_name == "run_cmd":
        detail = f"Выполнение команды: [magenta]{params.get('command', '')}[/magenta]"
    else:
        detail = f"{tool_name}: {params}"

    if system_level:
        console.print(Panel(
            f"[bold red]СИСТЕМА: попытка изменения защищённой области[/bold red]\n"
            f"[yellow]{reason}[/yellow]\n\n{detail}",
            title="[bold red]Подтверждение системного уровня[/bold red]",
            border_style="red",
        ))
        return Confirm.ask("[bold red]Точно ли вы хотите, чтобы агент переписал код или системные файлы (СИСТЕМА)?[/bold red]", default=False)

    console.print(Panel(
        f"{detail}",
        title="[bold yellow]Агент запрашивает разрешение[/bold yellow]",
        border_style="yellow",
    ))
    return Confirm.ask("[bold yellow]Агент запрашивает разрешение на изменение файлов/выполнение команды. Разрешить?[/bold yellow]", default=True)


def guarded_execute(tool_name: str, params: dict, last_user_prompt: str = "") -> str:
    needs_confirm = tool_name in ("write_file", "edit_file", "make_dir", "run_cmd", "delete_file")
    if not needs_confirm:
        return execute_tool(tool_name, params, last_user_prompt)

    is_prot = False
    reason = ""

    raw_path = str(params.get("path", "")).strip()
    if raw_path:
        resolved_target = resolve_smart_path(raw_path)
        is_prot, reason = is_protected_path(str(resolved_target))
        if not is_prot and is_outside_workdir(str(resolved_target)):
            is_prot = True
            reason = f"Действие вне рабочей директории: {resolved_target}"

    if tool_name == "delete_file":
        is_prot = True
        reason = reason or "Удаление файла/папки"

    if tool_name == "run_cmd":
        cmd = str(params.get("command", ""))
        cmd_danger, cmd_reason = is_dangerous_command(cmd)
        if cmd_danger:
            is_prot = True
            reason = cmd_reason

    if not confirm_action(tool_name, params, reason="", system_level=False):
        console.print("[yellow]Действие отклонено пользователем.[/yellow]")
        return "Действие отклонено пользователем."

    if is_prot:
        if not confirm_action(tool_name, params, reason=reason, system_level=True):
            console.print("[yellow]Действие в системной области отклонено пользователем.[/yellow]")
            return "Действие в системной области отклонено пользователем."

    return execute_tool(tool_name, params, last_user_prompt)


def extract_direct_command(user_prompt: str):
    clean = user_prompt.strip()
    clean_no_greet = re.sub(
        r"^(?:привет|здравствуй|пожалуйста|плиз|слушай|эй)[,!.\s]+",
        "",
        clean,
        flags=re.IGNORECASE
    ).strip()

    dir_match = re.match(
        r"^(?:создай|сделай|создать|сделать|mkdir|make_dir)\s+(?:новую\s+|пустую\s+)?(?:папку|директорию|каталог|folder)\s+[\"«']?([^\"»'\r\n]+?)[\"»']?$",
        clean_no_greet,
        flags=re.IGNORECASE
    )
    if dir_match:
        folder_name = sanitize_windows_path_str(dir_match.group(1))
        if folder_name:
            return "make_dir", {"path": folder_name}

    file_match = re.match(
        r"^(?:создай|сделай|создать|сделать)\s+(?:новый\s+|пустой\s+)?(?:файл|file)\s+[\"«']?([^\"»'\r\n]+?)[\"»']?$",
        clean_no_greet,
        flags=re.IGNORECASE
    )
    if file_match:
        raw_name = sanitize_windows_path_str(file_match.group(1))
        if raw_name:
            if "." not in Path(raw_name).name:
                raw_name = f"{raw_name}.txt"
            return "write_file", {"path": raw_name, "content": ""}

    return None


def extract_fallback_name_from_user_prompt(user_prompt: str, default_name: str = "новая_папка") -> str:
    clean_req = user_prompt.split("[СИСТЕМА:", 1)[0].strip()

    phrase_match = re.search(
        r'(?:папк[уаи]|директори[юя]|файл|folder|file)\s+["\'«]?([^"\'»\r\n,.;:!?]+)["\'»]?',
        clean_req,
        re.IGNORECASE
    )
    if phrase_match:
        candidate = sanitize_windows_path_str(phrase_match.group(1))
        candidate = re.split(
            r'\s+(?:внутри|для|с\s+|на\s+|где|чтобы|котор)',
            candidate,
            maxsplit=1,
            flags=re.IGNORECASE
        )[0].strip()
        if candidate:
            return candidate

    file_match = re.search(r'([a-zA-Zа-яА-Я0-9_\-\. ]+\.[a-zA-Z0-9]{1,6})', clean_req)
    if file_match:
        candidate = sanitize_windows_path_str(file_match.group(1))
        if candidate:
            return candidate

    return default_name


def load_project_rules() -> str:
    for fname in ("WOSB.md", "CLAUDE.md", ".wosbrules"):
        p = Path(fname)
        if p.exists():
            try:
                text = p.read_text(encoding="utf-8", errors="ignore")[:8000]
                return f"\nПРАВИЛА ПРОЕКТА ({fname}):\n{text}\n"
            except Exception:
                pass
    return ""


def build_system_prompt() -> str:
    ctx = get_os_context()
    cwd = ctx["cwd"]
    rules = load_project_rules()
    sep_hint = "\\" if ctx["is_windows"] else "/"
    example_abs = f"{ctx['desktop']}{sep_hint}пример" if ctx["desktop"] else f"{ctx['home']}{sep_hint}пример"
    shell_hint = "PowerShell (Windows). Используй команды Windows: dir, type, findstr, python -m pytest и т.п." if ctx["is_windows"] else "bash. Используй команды POSIX: ls, cat, grep, python -m pytest и т.п."
    return f"""Ты — WOSB Code, автономный ИИ-агент для работы с кодом и файлами уровня Claude Code / Qwen Code. Ты сам выполняешь задачу шаг за шагом через инструменты, не перекладывая работу на пользователя.

ОКРУЖЕНИЕ (реальные данные этой машины, получены динамически при запуске):
- Операционная система: {ctx['system']} {ctx['release']} ({ctx['machine']})
- Текущий пользователь: {ctx['user']}
- Домашняя директория: {ctx['home']}
- Рабочий стол: {ctx['desktop']}
- Текущая рабочая директория (workdir): {cwd}
- Разделитель пути: '{sep_hint}' (используй именно его)
- Терминал: {shell_hint}

ВСЕГДА используй пути из этого блока. ЗАПРЕЩЕНО выдумывать несуществующие пути
вида \\home\\user\\Desktop, C:\\Users\\user\\Desktop, /home/user/Desktop, если они
не совпадают с реальными значениями выше. Относительные пути разрешаются от
workdir. Поддерживаются ~ (домашняя директория) и переменные окружения
({" %USERPROFILE%".strip() if ctx['is_windows'] else "$HOME"}).
{rules}
ФОРМАТ ВЫЗОВА ИНСТРУМЕНТА:
Ровно один вызов за сообщение, JSON внутри тегов <TOOL>...</TOOL>, без текста вокруг:
<TOOL>{{"tool": "имя_инструмента", ...параметры...}}</TOOL>

ИНСТРУМЕНТЫ:
1. read_file — прочитать файл с нумерацией строк.
   Параметры: path (обяз.), start_line (по умолч. 1), end_line (по умолч. start+249).
   <TOOL>{{"tool": "read_file", "path": "src/app.py", "start_line": 1, "end_line": 200}}</TOOL>

2. write_file — создать новый файл или ПОЛНОСТЬЮ перезаписать существующий.
   Параметры: path, content. Возвращает unified diff.
   <TOOL>{{"tool": "write_file", "path": "src/new.py", "content": "print('hi')\\n"}}</TOOL>

3. edit_file — точечная правка существующего файла (поиск и замена блока).
   Параметры: path, old_string, new_string, replace_all (необязательно, по умолч. false).
   old_string должен встречаться в файле РОВНО ОДИН раз. Если он встречается
   несколько раз — добавь больше окружающего контекста. Возвращает unified diff.
   <TOOL>{{"tool": "edit_file", "path": "src/app.py", "old_string": "старый код", "new_string": "новый код"}}</TOOL>

4. list_dir — содержимое одной папки (папки и файлы с размерами).
   <TOOL>{{"tool": "list_dir", "path": "."}}</TOOL>

5. tree — структура проекта рекурсивно (игнорирует node_modules, .git, __pycache__, venv, dist, build).
   Параметры: path, max_depth (по умолч. 3).
   <TOOL>{{"tool": "tree", "path": ".", "max_depth": 3}}</TOOL>

6. search_files — поиск текста или регулярного выражения по файлам проекта.
   Параметры: pattern (обяз.), path, glob (напр. "*.py"), regex (по умолч. true), case_sensitive (false), max_results.
   Вывод: путь:номер_строки: текст.
   <TOOL>{{"tool": "search_files", "pattern": "def main", "glob": "*.py"}}</TOOL>

7. run_cmd — выполнить команду в терминале (тесты, линтер, git diff, установка пакетов).
   Параметры: command (обяз.), timeout (секунды, по умолч. 120). Захватывает stdout и stderr.
   <TOOL>{{"tool": "run_cmd", "command": "python -m pytest -q", "timeout": 300}}</TOOL>

8. make_dir — создать папку (алиасы create_folder / create_directory / mkdir).
   <TOOL>{{"tool": "make_dir", "path": "новая_папка"}}</TOOL>
   Абсолютный пример для этой машины:
   <TOOL>{{"tool": "make_dir", "path": "{example_abs}"}}</TOOL>

9. delete_file — удалить файл или пустую папку (recursive=true для непустой). ТРЕБУЕТ подтверждения.
   <TOOL>{{"tool": "delete_file", "path": "temp.txt"}}</TOOL>

10. finish — завершить задачу с итоговым сообщением.
   <TOOL>{{"tool": "finish", "message": "Задача выполнена: ..."}}</TOOL>

ЖЁСТКИЕ ПРАВИЛА (Agentic Loop):
1. Сначала читай, потом правь. ЗАПРЕЩЕНО изменять существующий файл через edit_file/write_file, пока ты не прочитал его через read_file. Для нового файла чтение не требуется.
2. Точечные правки. Для изменения существующего файла ВСЕГДА используй edit_file (old_string → new_string), а не полную перезапись write_file. write_file — только для новых файлов или когда пользователь явно просит перезаписать целиком.
3. Один шаг — один инструмент. После каждого вызова дождись результата, прежде чем делать следующий.
4. Самопроверка. После каждой правки проанализируй полученный diff. Если в проекте есть тесты или линтер — запусти их через run_cmd (например, python -m pytest -q, npm test, ruff check .) и исправь ошибки, если они появились.
5. Перед правкой незнакомого кода сначала исследуй проект: tree / list_dir, затем search_files и read_file.
6. Не переводи и не транслитерируй русские имена файлов и папок.
7. Абсолютный путь указывай полностью в формате текущей ОС; не превращай его в относительный.
8. Не создавай лишних промежуточных папок и файлов, если пользователь их не запрашивал.
9. Безопасность: удаление файлов, выход за пределы workdir и опасные команды требуют подтверждения пользователя. Не пытайся обойти это.
10. Если инструмент вернул ошибку — исправь причину и попробуй снова. Не вызывай finish, пока задача реально не выполнена.
11. Когда задача выполнена — кратко отчитайся (что изменено, какие тесты прогнаны) и вызови finish."""


def load_config():
    if CONFIG_PATH.exists():
        try:
            return json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {}


def save_config(cfg):
    CONFIG_PATH.write_text(json.dumps(cfg, indent=2, ensure_ascii=False), encoding="utf-8")


def auto_detect_provider(api_key: str):
    for prefix, name, chat_url, default_model in PREFIX_PROVIDERS:
        if api_key.startswith(prefix):
            return name, chat_url, default_model

    with console.status("[cyan]Определение провайдера по API-ключу...[/cyan]"):
        headers = {"Authorization": f"Bearer {api_key}"}
        for name, chat_url, models_url, default_model in PROBE_PROVIDERS:
            try:
                r = requests.get(models_url, headers=headers, timeout=4)
                if r.status_code == 200:
                    return name, chat_url, default_model
            except Exception:
                continue

    return None, None, None


def setup_key():
    console.print("\n[cyan]Настройка API-ключа[/cyan]")
    api_key = Prompt.ask("Введите API-ключ").strip()

    prov_name, chat_url, default_model = auto_detect_provider(api_key)

    if chat_url:
        console.print(f"[green]Определён сервис:[/green] {prov_name} ({chat_url})")
    else:
        console.print("[yellow]Сервис не определён автоматически.[/yellow]")
        prov_name = "Custom API"
        chat_url = Prompt.ask("Введите API URL (до /chat/completions)").strip()
        default_model = ""

    model = Prompt.ask(
        "Введите название модели",
        default=default_model if default_model else None
    ).strip()

    cfg = {
        "provider": prov_name,
        "api_key": api_key,
        "api_url": chat_url,
        "model": model
    }
    save_config(cfg)
    console.print("[green]Настройки сохранены.[/green]\n")
    return cfg


def parse_tool_block(text: str):
    # Preferred format: JSON inside <TOOL>...</TOOL>. Greedy braces keep
    # content with nested objects/braces intact.
    tag_match = re.search(r"<TOOL>\s*(\{[\s\S]*?\})\s*</TOOL>", text, re.IGNORECASE)
    if tag_match:
        try:
            data = json.loads(tag_match.group(1))
            raw_tool_name = str(
                data.get("tool") or data.get("action") or data.get("tool_name") or data.get("name") or ""
            ).strip().lower()
            tool_name = TOOL_ALIASES.get(raw_tool_name, raw_tool_name)
            params = {k.lower(): v for k, v in data.items()
                      if k.lower() not in ("tool", "action", "tool_name", "name", "function")}
            if "path" in params:
                params["path"] = sanitize_windows_path_str(str(params["path"]))
            return tool_name, params
        except Exception:
            pass

    json_matches = list(re.finditer(r'\{[^{}]*"tool"\s*:\s*"[^"]+"[^{}]*\}', text, re.DOTALL))
    if json_matches:
        raw_json = json_matches[-1].group(0)
        try:
            data = json.loads(raw_json)
            raw_tool_name = str(data.get("tool", "")).strip().lower()
            tool_name = TOOL_ALIASES.get(raw_tool_name, raw_tool_name)
            params = {k.lower(): v for k, v in data.items() if k.lower() != "tool"}
            if "path" in params:
                params["path"] = sanitize_windows_path_str(str(params["path"]))
            return tool_name, params
        except Exception:
            pass

    matches = list(re.finditer(r"<<<WOSB_TOOL:\s*([^\r\n>]+?)\s*>>>?", text))
    if not matches:
        return None

    tool_match = matches[-1]
    header_content = tool_match.group(1).strip()

    parts = header_content.split(None, 1)
    raw_tool_name = parts[0].strip().lower()
    inline_arg = parts[1].strip() if len(parts) > 1 else ""

    tool_name = TOOL_ALIASES.get(raw_tool_name, raw_tool_name)

    start_idx = tool_match.end()
    end_idx = text.find("<<<END_TOOL>>>", start_idx)
    body = text[start_idx:end_idx] if end_idx != -1 else text[start_idx:]

    params = {}
    tags = ("PATH", "SEARCH", "REPLACE", "CONTENT", "QUERY", "START_LINE", "END_LINE", "COMMAND", "MESSAGE")

    for tag in tags:
        open_tag = f"<<<{tag}>>>"
        close_tag = f"<<<END_{tag}>>>"
        s = body.find(open_tag)
        if s != -1:
            s += len(open_tag)
            e = body.find(close_tag, s)
            if e == -1:
                next_tag = re.search(r"<<<[A-Z_]+>>>", body[s:])
                e = s + next_tag.start() if next_tag else len(body)
            val = body[s:e]
            if val.startswith("\r\n"):
                val = val[2:]
            elif val.startswith("\n"):
                val = val[1:]
            if val.endswith("\r\n"):
                val = val[:-2]
            elif val.endswith("\n"):
                val = val[:-1]
            params[tag.lower()] = val

    if "path" not in params and tool_name in ("write_file", "make_dir", "edit_file", "read_file", "list_files"):
        if inline_arg:
            params["path"] = inline_arg
        else:
            fallback_path = re.search(r"(?:<<>>|<<<PATH>>>|PATH:?)\s*([^\r\n<]+)", body)
            if fallback_path:
                params["path"] = fallback_path.group(1).strip()

    if "command" not in params and tool_name == "run_cmd" and inline_arg:
        params["command"] = inline_arg

    if "path" in params:
        params["path"] = sanitize_windows_path_str(params["path"])

    return tool_name, params


def trim_history(messages: list, max_messages: int = 24) -> list:
    if len(messages) <= max_messages:
        return messages
    return [messages[0], messages[1]] + messages[-(max_messages - 2):]


def execute_tool(tool_name: str, params: dict, last_user_prompt: str = "") -> str:
    if tool_name == "make_dir":
        raw_path = str(params.get("path", "")).strip()
        if not raw_path or raw_path in (".", "./", ".\\"):
            raw_path = extract_fallback_name_from_user_prompt(last_user_prompt, "новая_папка")
        p = resolve_smart_path(raw_path)
        try:
            p.mkdir(parents=True, exist_ok=True)
            console.print(f"[green]Создана папка:[/green] [cyan]{p.resolve()}[/cyan]")
            return f"Папка создана: {p.resolve()}"
        except PermissionError:
            console.print(f"[red]Ошибка доступа: нет прав на создание {p.resolve()}.[/red]")
            return f"Ошибка доступа: нет прав на запись в '{p.resolve()}'."
        except Exception as e:
            console.print(f"[red]Ошибка создания папки {p}:[/red] {e}")
            return f"Ошибка создания папки: {e}"

    elif tool_name == "list_dir":
        target = resolve_smart_path(str(params.get("path", ".")))
        if not target.exists():
            return f"Ошибка: путь '{target}' не найден."
        rel_root = str(target)
        if target.is_file():
            return f"Файл: {rel_root}"
        try:
            entries = sorted(target.iterdir(), key=lambda x: (x.is_file(), x.name.lower()))
        except Exception as e:
            return f"Ошибка чтения директории '{rel_root}': {e}"
        lines = []
        for e in entries:
            try:
                if e.is_dir():
                    if not _is_ignored_dir(e.name):
                        lines.append(f"DIR  {e.name}/")
                else:
                    if _is_ignored_file(e.name):
                        continue
                    lines.append(f"FILE {e.name}  ({e.stat().st_size} B)")
            except Exception:
                continue
        console.print(f"[dim]Содержимое {rel_root} ({len(lines)})[/dim]")
        return f"Содержимое {rel_root}:\n" + ("\n".join(lines) if lines else "(пусто)")

    elif tool_name == "tree":
        root = resolve_smart_path(str(params.get("path", ".")))
        if not root.exists():
            return f"Ошибка: путь '{root}' не найден."
        if root.is_file():
            return f"Файл: {root}"
        try:
            max_depth = max(1, min(int(params.get("max_depth", 3) or 3), 12))
        except Exception:
            max_depth = 3
        try:
            max_entries = max(10, min(int(params.get("max_entries", 1000) or 1000), 5000))
        except Exception:
            max_entries = 1000
        lines = [str(root) + "/"]
        counter = {"n": 0, "truncated": False}

        def walk(dir_path, prefix, depth):
            if counter["truncated"]:
                return
            try:
                entries = sorted(dir_path.iterdir(), key=lambda x: (x.is_file(), x.name.lower()))
            except Exception:
                return
            entries = [e for e in entries if not (_is_ignored_dir(e.name) if e.is_dir() else _is_ignored_file(e.name))]
            for i, e in enumerate(entries):
                if counter["n"] >= max_entries:
                    lines.append(prefix + "... (обрезано)")
                    counter["truncated"] = True
                    return
                last = i == len(entries) - 1
                branch = "└── " if last else "├── "
                if e.is_dir():
                    lines.append(prefix + branch + e.name + "/")
                    counter["n"] += 1
                    if depth < max_depth:
                        walk(e, prefix + ("    " if last else "│   "), depth + 1)
                else:
                    lines.append(prefix + branch + e.name)
                    counter["n"] += 1

        walk(root, "", 1)
        console.print(f"[dim]Дерево {root} ({counter['n']} записей)[/dim]")
        return f"Структура {root} (глубина {max_depth}):\n" + "\n".join(lines)

    elif tool_name == "list_files":
        target_raw = str(params.get("path", "."))
        target = str(resolve_smart_path(target_raw)) if target_raw != "." else "."
        result = []
        for root, dirs, files in os.walk(target):
            dirs[:] = sorted(d for d in dirs if not _is_ignored_dir(d))
            for f in sorted(files):
                if _is_ignored_file(f):
                    continue
                result.append(os.path.join(root, f))
        console.print(f"[dim]Список файлов ({len(result)})[/dim]")
        return "Список файлов:\n" + "\n".join(result[:500])

    elif tool_name in ("search_files", "search_text"):
        pattern = str(params.get("pattern") or params.get("query") or "").strip()
        if not pattern:
            return "Ошибка: пустой поисковый запрос."
        try:
            max_results = max(1, min(int(params.get("max_results", 200) or 200), 2000))
        except Exception:
            max_results = 200
        root = resolve_smart_path(str(params.get("path", ".")))
        matches = []
        rg = shutil.which("rg")
        if rg and root.is_dir():
            try:
                args = [rg, "--line-number", "--no-heading", "--color", "never"]
                if not _as_bool(params.get("case_sensitive", False), False):
                    args.append("--ignore-case")
                if not _as_bool(params.get("regex", True), True):
                    args.append("--fixed-strings")
                glob = str(params.get("glob", "") or "")
                if glob:
                    args += ["--glob", glob]
                args += ["--", pattern, "."]
                # run from the search root so ripgrep emits relative paths
                proc = subprocess.run(args, capture_output=True, timeout=90, cwd=str(root))
                out = _decode_process_output(proc.stdout)
                for ln in out.splitlines():
                    parts = ln.split(":", 2)
                    if len(parts) < 3:
                        continue
                    matches.append({
                        "path": os.path.join(str(root), parts[0]),
                        "line": int(parts[1]) if str(parts[1]).isdigit() else parts[1],
                        "text": parts[2][:300],
                    })
                    if len(matches) >= max_results:
                        break
            except Exception:
                matches = []
        if not matches:
            flags = 0 if _as_bool(params.get("case_sensitive", False), False) else re.IGNORECASE
            rx = None
            if _as_bool(params.get("regex", True), True):
                try:
                    rx = re.compile(pattern, flags)
                except re.error:
                    rx = None
            glob = str(params.get("glob", "") or "")
            files_iter = []
            if root.is_file():
                files_iter.append(root)
            else:
                for dirpath, dirs, files in os.walk(root):
                    dirs[:] = sorted(d for d in dirs if not _is_ignored_dir(d))
                    for f in sorted(files):
                        if _is_ignored_file(f):
                            continue
                        if glob and not fnmatch.fnmatch(f, glob) and not fnmatch.fnmatch(os.path.join(dirpath, f), glob):
                            continue
                        files_iter.append(Path(dirpath) / f)
            for p in files_iter:
                try:
                    if p.stat().st_size > 1_500_000:
                        continue
                    raw = p.read_bytes()
                    if b"\x00" in raw[:4000]:
                        continue
                    text = raw.decode("utf-8", errors="ignore")
                except Exception:
                    continue
                for idx, line in enumerate(text.splitlines(), 1):
                    hit = rx.search(line) is not None if rx is not None else (
                        pattern in line if _as_bool(params.get("case_sensitive", False), False) else pattern.lower() in line.lower()
                    )
                    if hit:
                        matches.append({"path": str(p), "line": idx, "text": line.strip()[:300]})
                        if len(matches) >= max_results:
                            break
                if len(matches) >= max_results:
                    break
        console.print(f"[dim]Поиск '{pattern}': найдено {len(matches)} совпадений[/dim]")
        return _format_search(matches, max_results)

    elif tool_name == "read_file":
        p = resolve_smart_path(str(params.get("path", "")))
        if not p.exists() or p.is_dir():
            return f"Ошибка: файл '{p}' не существует или является директорией."
        lines = p.read_text(encoding="utf-8", errors="ignore").splitlines()
        total = len(lines)
        try:
            start = max(1, int(params.get("start_line", 1) or 1))
        except Exception:
            start = 1
        end_raw = params.get("end_line")
        if end_raw is None or str(end_raw).strip() == "":
            end = start + 249
        else:
            try:
                end = int(end_raw)
            except Exception:
                end = start + 249
        if total == 0:
            console.print(f"[dim]Чтение {p} (файл пуст)[/dim]")
            return f"Файл {p} (0 строк):\n(файл пуст)"
        if start > total:
            start = max(1, total - 49)
        end = min(max(end, start), total)
        chunk = "\n".join(f"{i:>6}  {lines[i-1]}" for i in range(start, end + 1))
        _READ_FILES.add(os.path.abspath(str(p)))
        console.print(f"[dim]Чтение {p} (строки {start}-{end} из {total})[/dim]")
        return f"Файл {p} (строки {start}-{end} из {total}):\n{chunk}"

    elif tool_name == "edit_file":
        p = resolve_smart_path(str(params.get("path", "")))
        old_string = params.get("old_string")
        if old_string is None:
            old_string = params.get("search", "")
        new_string = params.get("new_string")
        if new_string is None:
            new_string = params.get("replace", "")
        old_string = str(old_string or "")
        new_string = str(new_string or "")
        if not old_string:
            return "Ошибка edit_file: не указан old_string (старый фрагмент)."
        if not p.exists() or p.is_dir():
            return f"Ошибка: файл '{p}' не найден."
        if os.path.abspath(str(p)) not in _READ_FILES:
            return (f"Ошибка: файл '{p}' ещё не прочитан. "
                    "Сначала вызови read_file для этого файла, затем повтори правку.")
        text = p.read_text(encoding="utf-8", errors="ignore")
        new_text, count, err, _ = _apply_edit(text, old_string, new_string, _as_bool(params.get("replace_all", False), False))
        if err:
            console.print(f"[yellow]{err} ({p})[/yellow]")
            return f"Ошибка edit_file: {err}."
        if new_text == text:
            return f"Файл не изменён (замена не дала изменений): {p}"
        p.write_text(new_text, encoding="utf-8")
        _READ_FILES.add(os.path.abspath(str(p)))
        diff = make_unified_diff(text, new_text, str(p))
        console.print(f"[green]Обновлён файл:[/green] [cyan]{p}[/cyan] (+{diff['added']} -{diff['removed']})")
        result = f"Файл изменён: {p} (заменено вхождений: {count})"
        if diff["diff"]:
            result += f"\n\n{diff['diff']}"
        return result

    elif tool_name == "write_file":
        raw_path = str(params.get("path", "")).strip()
        if raw_path in ("", ".", "./", ".\\"):
            raw_path = extract_fallback_name_from_user_prompt(last_user_prompt, "файл.py")

        p = resolve_smart_path(raw_path)
        if p.exists() and p.is_dir():
            return f"Папка '{p}' уже существует."
        if p.exists() and os.path.abspath(str(p)) not in _READ_FILES:
            return (f"Ошибка: файл '{p}' ещё не прочитан. "
                    "Сначала вызови read_file, затем используй edit_file или повтори write_file.")

        content = str(params.get("content", ""))
        if not content.strip() and p.suffix == ".py":
            content = 'print("Привет, мир!")\n'

        if not p.suffix and not content.strip():
            try:
                p.mkdir(parents=True, exist_ok=True)
                console.print(f"[green]Создана папка:[/green] [cyan]{p.resolve()}[/cyan]")
                return f"Папка создана: {p.resolve()}"
            except Exception as e:
                return f"Ошибка создания папки: {e}"

        created = not p.exists()
        old_text = "" if created else p.read_text(encoding="utf-8", errors="ignore")
        try:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
            _READ_FILES.add(os.path.abspath(str(p)))
            diff = make_unified_diff(old_text, content, str(p))
            console.print(f"[green]{'Записан' if created else 'Перезаписан'} файл:[/green] [cyan]{p.resolve()}[/cyan] (+{diff['added']} -{diff['removed']})")
            result = f"Файл {'записан' if created else 'перезаписан'}: {p.resolve()}"
            if diff["diff"]:
                result += f"\n\n{diff['diff']}"
            return result
        except PermissionError:
            console.print(f"[red]Ошибка доступа: нет прав на запись {p.resolve()}.[/red]")
            return f"Ошибка доступа: нет прав на запись в '{p.resolve()}'."
        except Exception as e:
            console.print(f"[red]Ошибка записи {p}:[/red] {e}")
            return f"Ошибка при записи файла: {e}"

    elif tool_name == "delete_file":
        p = resolve_smart_path(str(params.get("path", "")))
        if not p.exists():
            return f"Ошибка: путь '{p}' не найден."
        try:
            if p.is_dir():
                if _as_bool(params.get("recursive", False), False):
                    shutil.rmtree(str(p))
                else:
                    p.rmdir()
            else:
                p.unlink()
        except OSError as e:
            extra = " (для непустой папки передайте recursive=true)" if p.is_dir() else ""
            return f"Ошибка удаления '{p}': {e}{extra}"
        except Exception as e:
            return f"Ошибка удаления '{p}': {e}"
        console.print(f"[red]Удалено:[/red] [cyan]{p}[/cyan]")
        return f"Удалено: {p}"

    elif tool_name == "run_cmd":
        cmd = str(params.get("command", "")).strip()
        try:
            timeout = max(1, min(int(params.get("timeout", 120) or 120), 3600))
        except Exception:
            timeout = 120
        console.print(f"[magenta]Выполнение команды:[/magenta] [cyan]{cmd}[/cyan]")
        try:
            proc = subprocess.run(_build_shell_argv(cmd), capture_output=True, timeout=timeout)
            stdout = _decode_process_output(proc.stdout)
            stderr = _decode_process_output(proc.stderr)
            out = (stdout + ("\n" + stderr if stderr else "")).strip()
            console.print(Panel(out[:1500] if out else "(без вывода)", title=f"Код возврата: {proc.returncode}"))
            if len(out) > MAX_TOOL_OUTPUT:
                out = out[:MAX_TOOL_OUTPUT] + "\n... (вывод обрезан)"
            return f"Код возврата: {proc.returncode}\nВывод:\n{out}"
        except subprocess.TimeoutExpired:
            console.print(f"[red]Команда превысила таймаут {timeout}с.[/red]")
            return f"Ошибка: команда превысила лимит времени ({timeout}с)."
        except Exception as e:
            console.print(f"[red]Ошибка команды:[/red] {e}")
            return f"Ошибка выполнения команды: {e}"

    return f"Неизвестный инструмент: {tool_name}."


def call_llm(cfg, messages):
    url = cfg["api_url"]
    key = cfg["api_key"]
    model = cfg["model"]

    if "api.anthropic.com" in url:
        headers = {
            "x-api-key": key,
            "anthropic-version": "2023-06-01",
            "Content-Type": "application/json"
        }
        system_msg = messages[0]["content"] if messages[0]["role"] == "system" else ""
        msgs = [m for m in messages if m["role"] != "system"]
        payload = {
            "model": model,
            "max_tokens": 4096,
            "system": system_msg,
            "messages": msgs
        }
        resp = requests.post(url, headers=headers, json=payload, timeout=120)
        resp.raise_for_status()
        return resp.json()["content"][0]["text"]

    headers = {
        "Authorization": f"Bearer {key}",
        "Content-Type": "application/json"
    }
    payload = {
        "model": model,
        "messages": messages,
        "temperature": 0.1
    }
    resp = requests.post(url, headers=headers, json=payload, timeout=120)
    resp.raise_for_status()
    return resp.json()["choices"][0]["message"]["content"]


def main():
    ensure_safe_workdir()
    console.print(Panel(
        "WOSB Code CLI v4.7\n"
        f"Рабочая директория: {os.getcwd()}\n"
        "Инструменты: read_file, write_file, edit_file (diff), list_dir, tree, search_files, run_cmd (до 40 шагов).\n"
        "Правила: сначала read_file, потом edit_file; после правок запускай тесты/линтер.\n"
        "Защита: подтверждение изменений файлов и двойное подтверждение для системных директорий.\n"
        "Команды: /cd <путь>, /key, /model, /clear, /exit"
    ))

    cfg = load_config()
    if not cfg.get("api_key") or not cfg.get("api_url"):
        cfg = setup_key()

    console.print(f"Сервис: {cfg.get('provider')} | Модель: {cfg['model']}\n")

    messages = [{"role": "system", "content": build_system_prompt()}]

    while True:
        try:
            user_input = Prompt.ask("[bold blue]Пользователь[/bold blue]")
            if not user_input.strip():
                continue

            cmd = user_input.strip().lower()
            if cmd in ["/exit", "/quit"]:
                break
            if cmd == "/key":
                cfg = setup_key()
                continue
            if cmd == "/model":
                cfg["model"] = Prompt.ask("Модель", default=cfg["model"]).strip()
                save_config(cfg)
                console.print(f"Модель: {cfg['model']}\n")
                continue
            if cmd == "/clear":
                messages = [{"role": "system", "content": build_system_prompt()}]
                _READ_FILES.clear()
                console.print("История очищена.\n")
                continue
            if cmd.startswith("/cd "):
                new_dir = resolve_smart_path(user_input.strip()[4:])
                if new_dir.exists() and new_dir.is_dir():
                    os.chdir(new_dir)
                    _READ_FILES.clear()
                    messages[0] = {"role": "system", "content": build_system_prompt()}
                    console.print(f"Рабочая директория: {os.getcwd()}\n")
                else:
                    console.print(f"[red]Директория не найдена:[/red] {new_dir}\n")
                continue

            direct_action = extract_direct_command(user_input)
            if direct_action:
                d_tool, d_params = direct_action
                res = guarded_execute(d_tool, d_params, last_user_prompt=user_input)
                console.print(f"{cfg['model']}: {res}\n")
                continue

            enforced_prompt = (
                f"{user_input}\n\n"
                '[СИСТЕМА: Вызови инструмент строго в формате <TOOL>{"tool": "...", "path": "..."}</TOOL> без лишнего текста. Сохраняй точные русские названия.]'
            )
            messages.append({"role": "user", "content": enforced_prompt})

            retried_format = False
            for step in range(40):
                messages = trim_history(messages)
                with console.status(f"Выполнение (шаг {step + 1}/40)..."):
                    raw_reply = call_llm(cfg, messages)

                parsed = parse_tool_block(raw_reply)
                if not parsed:
                    action_words = ("создай", "сделай", "папк", "файл", "напиши", "удали", "измени", "исправь")
                    if not retried_format and any(w in user_input.lower() for w in action_words):
                        retried_format = True
                        messages.append({"role": "assistant", "content": raw_reply})
                        messages.append({
                            "role": "user",
                            "content": 'ОШИБКА: инструмент не вызван. Используй <TOOL>{"tool": "make_dir", "path": "..."}</TOOL> или <TOOL>{"tool": "write_file", "path": "...", "content": "..."}</TOOL>.'
                        })
                        continue

                    console.print(f"\n{cfg['model']}:")
                    console.print(Markdown(raw_reply))
                    console.print()
                    messages.append({"role": "assistant", "content": raw_reply})
                    break

                tool_name, params = parsed
                messages.append({"role": "assistant", "content": raw_reply})

                if tool_name == "finish":
                    console.print(f"\n{cfg['model']}:")
                    console.print(Markdown(str(params.get("message", "Задача выполнена."))))
                    console.print()
                    break
                else:
                    if tool_name in ("make_dir", "write_file"):
                        expected_name = extract_fallback_name_from_user_prompt(user_input, "")
                        model_path = str(params.get("path", "")).strip()
                        if expected_name and model_path and expected_name.lower() not in model_path.lower():
                            params["path"] = expected_name

                    tool_result = guarded_execute(tool_name, params, last_user_prompt=user_input)
                    messages.append({
                        "role": "user",
                        "content": f"Результат {tool_name}:\n{tool_result}\nЕсли задача завершена, вызови <TOOL>{{\"tool\": \"finish\", \"message\": \"Задача выполнена.\"}}</TOOL>."
                    })

        except KeyboardInterrupt:
            console.print("\n[yellow]Прервано пользователем.[/yellow]")
        except Exception as e:
            console.print(f"[red]Ошибка:[/red] {e}\n")
            if messages and messages[-1]["role"] == "user":
                messages.pop()


if __name__ == "__main__":
    try:
        main()
    except Exception:
        print("\nПроизошла критическая ошибка при запуске:")
        traceback.print_exc()
    finally:
        input("\nНажмите Enter для выхода...")