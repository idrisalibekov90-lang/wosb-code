import os
import re
import json
import platform
import getpass
import difflib
import fnmatch
import shutil
import subprocess
import locale
from pathlib import Path

try:
    import requests
except ImportError:
    requests = None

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
    ("ProxyAPI (RU)", "https://api.proxyapi.ru/openai/v1/chat/completions", "https://api.proxyapi.ru/openai/v1/models", "gpt-4o-mini"),
    ("Together AI", "https://api.together.xyz/v1/chat/completions", "https://api.together.xyz/v1/models", "Qwen/Qwen2.5-Coder-32B-Instruct"),
    ("SambaNova", "https://api.sambanova.ai/v1/chat/completions", "https://api.sambanova.ai/v1/models", "DeepSeek-R1-Distill-Llama-70B"),
    ("Mistral AI", "https://api.mistral.ai/v1/chat/completions", "https://api.mistral.ai/v1/models", "codestral-latest"),
    ("Alibaba Qwen", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/chat/completions", "https://dashscope-intl.aliyuncs.com/compatible-mode/v1/models", "qwen-coder-plus"),
]

TOOL_ALIASES = {
    # file creation / overwrite
    "create_file": "write_file", "save_file": "write_file", "make_file": "write_file", "new_file": "write_file",
    # folders
    "create_folder": "make_dir", "create_dir": "make_dir", "create_directory": "make_dir",
    "mkdir": "make_dir", "make_folder": "make_dir", "md": "make_dir",
    # edits
    "update_file": "edit_file", "replace_in_file": "edit_file", "modify_file": "edit_file",
    "replace": "edit_file", "patch_file": "edit_file",
    # reads
    "open_file": "read_file", "view_file": "read_file", "cat": "read_file", "read": "read_file",
    # directories
    "dir": "list_files", "ls": "list_files",
    "list_dir": "list_dir", "listdir": "list_dir", "list_directory": "list_dir",
    "tree": "tree", "dir_tree": "tree", "project_tree": "tree", "ls_tree": "tree",
    # search
    "find_text": "search_files", "grep": "search_files", "rg": "search_files",
    "search_files": "search_files", "find_in_files": "search_files", "search": "search_files",
    # shell
    "exec": "run_cmd", "shell": "run_cmd", "cmd": "run_cmd",
    "bash": "run_cmd", "run_command": "run_cmd", "run": "run_cmd",
    "execute": "run_cmd", "execute_command": "run_cmd", "terminal": "run_cmd",
    # delete
    "delete_file": "delete_file", "remove_file": "delete_file", "rm": "delete_file",
    "delete": "delete_file", "remove": "delete_file",
    # stop
    "done": "finish", "final": "finish",
}

# Directories ignored by list_dir / tree / search_files / list_files.
IGNORE_DIRS = {
    ".git", ".hg", ".svn", "__pycache__", "venv", ".venv", "env", ".env",
    "node_modules", "dist", "build", ".next", ".nuxt", ".idea", ".vscode",
    ".mypy_cache", ".pytest_cache", ".ruff_cache", ".tox", ".eggs",
}
IGNORE_DIR_SUFFIXES = (".egg-info",)
IGNORE_FILE_GLOBS = ("*.pyc", "*.pyo", "*.class", "*.o", "*.obj", "*.so", "*.dll", "*.exe", "*.bin")

MAX_TOOL_OUTPUT = 16000
MAX_DIFF_OUTPUT = 20000

PROTECTED_WINDOWS_PREFIXES = [
    r"c:\windows", r"c:\program files", r"c:\program files (x86)",
    r"c:\programdata", r"c:\system volume information",
]
PROTECTED_UNIX_PREFIXES = ["/etc", "/usr", "/bin", "/sbin", "/lib", "/lib64", "/boot", "/dev", "/proc", "/sys", "/var", "/root", "/opt", "/srv", "/run"]
DANGEROUS_COMMAND_PATTERNS = [
    r" rm\s+-rf ", r" rm\s+-fr ", r" rmdir\s+/s ", r" del\s+/f ", r" format\s+[a-z]:", r" mkfs ",
    r" dd\s+if=", r" shutdown ", r" reboot ", r" poweroff ", r" reg\s+delete ", r" bcdedit ", r" diskpart ",
    r" chmod\s+777\s+/", r" chown\s+-R ", r">\s*/dev/sd", r" iptables\s+-F ",
]


def get_desktop_path() -> str:
    home = Path.home()
    onedrive = home / "OneDrive" / "Desktop"
    if onedrive.exists():
        return str(onedrive)
    return str(home / "Desktop")


def is_protected_path(raw_path: str):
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
                return True, f"Защищённый системный путь: {pref}"
    else:
        for pref in PROTECTED_UNIX_PREFIXES:
            if resolved == pref or resolved.startswith(pref + "/"):
                return True, f"Защищённый системный путь: {pref}"
    return False, ""


def is_dangerous_command(cmd: str):
    low = f" {cmd.lower()} "
    for pat in DANGEROUS_COMMAND_PATTERNS:
        if re.search(pat, low):
            return True, f"Обнаружена опасная команда: {pat}"
    for pref in PROTECTED_WINDOWS_PREFIXES + PROTECTED_UNIX_PREFIXES:
        if pref in low:
            return True, f"Команда затрагивает защищённый путь: {pref}"
    return False, ""


def sanitize_windows_path_str(raw: str) -> str:
    s = (raw or "").strip().strip('"').strip("'")
    # Expand Windows env vars early (e.g. %USERPROFILE%, %APPDATA%)
    s = os.path.expandvars(os.path.expanduser(s))
    if "<<<" in s:
        s = s.split("<<<", 1)[0].strip()
    if ">>>" in s:
        s = s.split(">>>", 1)[0].strip()
    s = s.splitlines()[0].strip() if s else ""
    # Windows forbids <>:"|?* in names; on POSIX ? and * are legal, so only
    # strip them on Windows to avoid corrupting valid paths.
    if os.name == "nt":
        s = re.sub(r'[<>"|?*]', "", s)
    else:
        s = s.replace("\x00", "")
    return s.strip().strip('"').strip("'")


def _absolutize_path(p) -> Path:
    """Return a normalized absolute Path for the current OS.

    Uses os.path.abspath/normpath so it works for non-existent paths too
    (no filesystem access, no accidental ~ expansion loss)."""
    try:
        return Path(os.path.abspath(os.path.normpath(str(p))))
    except Exception:
        return Path(p)


def format_display_path(p, base: str) -> str:
    """Format a path for UI/tool output.

    Keeps a short relative path only when the target is inside the workdir;
    otherwise shows the real absolute path instead of ../../../../...
    """
    try:
        p_abs = Path(os.path.abspath(os.path.normpath(str(p))))
        base_abs = Path(os.path.abspath(os.path.normpath(str(base))))
        rel = os.path.relpath(str(p_abs), str(base_abs))
        if rel == os.pardir or rel.startswith(os.pardir + os.sep) or os.path.isabs(rel):
            return str(p_abs)
        return rel.replace("\\", "/")
    except Exception:
        return str(p)


def resolve_smart_path(raw_path: str, workdir: str = None) -> Path:
    """Resolve a user/model supplied path into a real absolute path.

    - Expands ``~`` (home) and environment variables (%USERPROFILE%, $HOME).
    - Is OS-aware: on Windows normalizes ``/`` to ``\\`` (mixed paths like
      ``C:\\Users\\555/Desktop/x``); on Linux/macOS keeps POSIX separators and
      NEVER strips the leading ``/`` of an absolute path.
    - Resolves relative paths against ``workdir`` (or cwd).
    - Returns a normalized absolute Path.
    """
    cleaned = sanitize_windows_path_str(raw_path)
    cleaned = os.path.expandvars(os.path.expanduser(cleaned))
    # Normalize separators for the CURRENT OS only. Do not force Windows
    # backslashes on Linux/macOS (that was corrupting absolute paths).
    if os.name == "nt":
        cleaned = cleaned.replace("/", "\\")

    base = Path(workdir).expanduser() if workdir else Path.cwd()
    if not base.is_absolute():
        base = _absolutize_path(base)

    if cleaned in ("", ".", "./", ".\\"):
        return _absolutize_path(base)

    # Build an OS-native variant for the friendly-alias checks.
    norm = cleaned.replace("\\", "/")
    for prefix in ("wosb_projects/", "проекты/", "папка/"):
        if norm.lower().startswith(prefix):
            norm = norm[len(prefix):]
            break

    home = Path.home()
    desktop = Path(get_desktop_path())
    low = norm.lower()

    # Friendly aliases only for relative-looking inputs (no drive/UNC).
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
        p = base / p
    return _absolutize_path(p)


def _is_ignored_dir(name: str) -> bool:
    low = str(name or "").lower()
    if low in IGNORE_DIRS:
        return True
    return any(low.endswith(suf) for suf in IGNORE_DIR_SUFFIXES)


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


def _is_ignored_file(name: str) -> bool:
    low = str(name or "").lower()
    return any(fnmatch.fnmatch(low, pat) for pat in IGNORE_FILE_GLOBS)


def is_outside_workdir(raw_path: str, base: str) -> bool:
    """True if raw_path resolves outside of base (including other drives)."""
    try:
        p = os.path.abspath(str(resolve_smart_path(raw_path, base)))
        b = os.path.abspath(str(resolve_smart_path(base, None)))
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
    """Return argv that runs a command with the platform's native shell."""
    if os.name == "nt":
        return ["powershell", "-NoProfile", "-ExecutionPolicy", "Bypass", "-Command", command]
    return ["/bin/sh", "-c", command]


def make_unified_diff(old_text, new_text, path: str = "", context: int = 3):
    """Return dict {diff, added, removed, truncated} with a unified diff."""
    old_s = (old_text or "").replace("\r\n", "\n").replace("\r", "\n")
    new_s = (new_text or "").replace("\r\n", "\n").replace("\r", "\n")
    old_lines = old_s.splitlines(keepends=True)
    new_lines = new_s.splitlines(keepends=True)
    # unified_diff renders better with trailing newlines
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
    """Apply a single-block replacement.

    Returns (new_text, count, error, used_crlf). Matching is done on
    LF-normalized text, then the original CRLF style is restored.
    """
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


def get_os_context(workdir: str = None) -> dict:
    """Collect real runtime OS/user/path info to embed into the system prompt."""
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
    desktop = get_desktop_path()
    cwd = str(Path(workdir).expanduser()) if workdir else os.getcwd()
    return {
        "system": os_label,
        "release": platform.release() or "",
        "machine": platform.machine() or "",
        "user": user,
        "home": home,
        "desktop": desktop,
        "workdir": cwd,
        "is_windows": os.name == "nt",
    }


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
    if requests:
        headers = {"Authorization": f"Bearer {api_key}"}
        for name, chat_url, models_url, default_model in PROBE_PROVIDERS:
            try:
                r = requests.get(models_url, headers=headers, timeout=4)
                if r.status_code == 200:
                    return name, chat_url, default_model
            except Exception:
                continue
    return None, None, None


def build_system_prompt(workdir: str) -> str:
    ctx = get_os_context(workdir)
    sep_hint = "\\" if ctx["is_windows"] else "/"
    example_abs = f"{ctx['desktop']}{sep_hint}пример" if ctx["desktop"] else f"{ctx['home']}{sep_hint}пример"
    shell_hint = "PowerShell (Windows). Используй команды Windows: dir, type, findstr, python -m pytest и т.п." if ctx["is_windows"] else "bash. Используй команды POSIX: ls, cat, grep, python -m pytest и т.п."
    return f"""Ты — WOSB Code, автономный ИИ-агент для работы с кодом и файлами уровня Claude Code / Qwen Code. Ты сам выполняешь задачу шаг за шагом через инструменты, не перекладывая работу на пользователя.

ОКРУЖЕНИЕ (реальные данные этой машины, получены динамически при запуске):
- Операционная система: {ctx['system']} {ctx['release']} ({ctx['machine']})
- Текущий пользователь: {ctx['user']}
- Домашняя директория: {ctx['home']}
- Рабочий стол: {ctx['desktop']}
- Текущая рабочая директория (workdir): {ctx['workdir']}
- Разделитель пути: '{sep_hint}' (используй именно его)
- Терминал: {shell_hint}

ВСЕГДА используй пути из этого блока. ЗАПРЕЩЕНО выдумывать несуществующие пути
вида \\home\\user\\Desktop, C:\\Users\\user\\Desktop, /home/user/Desktop, если они
не совпадают с реальными значениями выше. Относительные пути разрешаются от
workdir. Поддерживаются ~ (домашняя директория) и переменные окружения
({" %USERPROFILE%".strip() if ctx['is_windows'] else "$HOME"}).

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


def parse_tool_block(text: str):
    m = re.search(r"<TOOL>\s*(\{[\s\S]*?\})\s*</TOOL>", text, re.IGNORECASE)
    raw = None
    if m:
        raw = m.group(1)
    else:
        # accept tool/action/tool_name/name keys
        json_matches = list(re.finditer(r'\{[^{}]*"(?:tool|action|tool_name|name|function)"\s*:\s*"[^"]+"[^{}]*\}', text, re.DOTALL | re.IGNORECASE))
        if json_matches:
            raw = json_matches[-1].group(0)
        else:
            m2 = re.search(r'(\{[\s\S]*?"(?:tool|action|tool_name|name|function)"\s*:\s*"[^"]+"[\s\S]*?\})', text, re.IGNORECASE)
            if m2:
                raw = m2.group(1)
    if not raw:
        return None
    try:
        data = json.loads(raw)
    except Exception:
        try:
            data = json.loads(raw.strip().strip('`'))
        except Exception:
            return None
    raw_tool_name = str(
        data.get("tool")
        or data.get("action")
        or data.get("tool_name")
        or data.get("name")
        or data.get("function")
        or ""
    ).strip().lower()
    tool_name = TOOL_ALIASES.get(raw_tool_name, raw_tool_name)
    params = {str(k).lower(): v for k, v in data.items() if str(k).lower() not in ("tool", "action", "tool_name", "name", "function")}
    for k in ("path", "command", "query", "search", "replace", "content", "message"):
        if k in params and isinstance(params[k], str) and k == "path":
            params[k] = sanitize_windows_path_str(params[k])
    return tool_name, params


def trim_history(messages, max_messages=24):
    if len(messages) <= max_messages:
        return messages
    return [messages[0], messages[1]] + messages[-(max_messages - 2):]


def list_files(base: str, target: str = "."):
    """Flat recursive file list (legacy helper)."""
    root = resolve_smart_path(target, base)
    if not root.exists():
        return f"Ошибка: путь '{root}' не найден.", []
    if root.is_file():
        rel = format_display_path(root, base)
        return f"Файл: {rel}", [rel]
    result = []
    for r, dirs, files in os.walk(root):
        dirs[:] = sorted(d for d in dirs if not _is_ignored_dir(d))
        for f in sorted(files):
            if _is_ignored_file(f):
                continue
            result.append(format_display_path(os.path.join(r, f), base))
            if len(result) >= 500:
                return "Список файлов (первые 500):\n" + "\n".join(result), result
    return "Список файлов:\n" + ("\n".join(result) if result else "(пусто)"), result


def list_dir(base: str, target: str = "."):
    """List one directory (directories first, then files with sizes)."""
    root = resolve_smart_path(target, base)
    if not root.exists():
        return f"Ошибка: путь '{root}' не найден.", None
    rel_root = format_display_path(root, base)
    if root.is_file():
        return f"Файл: {rel_root}", {"path": rel_root, "type": "file", "items": []}
    try:
        entries = sorted(root.iterdir(), key=lambda x: (x.is_file(), x.name.lower()))
    except Exception as e:
        return f"Ошибка чтения директории '{rel_root}': {e}", None
    dirs_out, files_out = [], []
    for e in entries:
        try:
            if e.is_dir():
                if not _is_ignored_dir(e.name):
                    dirs_out.append(f"{e.name}/")
            else:
                if _is_ignored_file(e.name):
                    continue
                try:
                    size = e.stat().st_size
                except Exception:
                    size = 0
                files_out.append(f"{e.name}  ({size} B)")
        except Exception:
            continue
    lines = ["DIR  " + d for d in dirs_out] + ["FILE " + f for f in files_out]
    items = dirs_out + files_out
    return (f"Содержимое {rel_root}:\n" + ("\n".join(lines) if lines else "(пусто)"),
            {"path": rel_root, "type": "dir", "items": items, "entries": len(items)})


def tree(base: str, target: str = ".", max_depth: int = 3, max_entries: int = 1000):
    """Recursive project tree with ignored dirs."""
    root = resolve_smart_path(target, base)
    if not root.exists():
        return f"Ошибка: путь '{root}' не найден.", None
    if root.is_file():
        rel = format_display_path(root, base)
        return f"Файл: {rel}", {"path": rel, "entries": 1, "truncated": False}
    try:
        max_depth = max(1, min(int(max_depth or 3), 12))
    except Exception:
        max_depth = 3
    try:
        max_entries = max(10, min(int(max_entries or 1000), 5000))
    except Exception:
        max_entries = 1000
    rel_root = format_display_path(root, base)
    lines = [rel_root + "/"]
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
    text = f"Структура {rel_root} (глубина {max_depth}):\n" + "\n".join(lines)
    return text, {"path": rel_root, "entries": counter["n"], "truncated": counter["truncated"]}


def _format_search(matches, max_results):
    if not matches:
        return "Совпадений не найдено."
    lines = [f"{m['path']}:{m['line']}: {m['text']}" for m in matches]
    if len(matches) >= max_results:
        lines.append(f"... (показаны первые {max_results}; увеличьте path/glob или max_results)")
    return "Совпадения:\n" + "\n".join(lines)


def search_files(base: str, pattern: str, target: str = ".", glob: str = "",
                 regex: bool = True, case_sensitive: bool = False, max_results: int = 200):
    """Search text or a regular expression across project files.

    Uses ripgrep when available, otherwise a pure-Python fallback.
    """
    if not str(pattern or "").strip():
        return "Ошибка: пустой поисковый запрос.", []
    try:
        max_results = max(1, min(int(max_results or 200), 2000))
    except Exception:
        max_results = 200
    root = resolve_smart_path(target or ".", base)
    if not root.exists():
        return f"Ошибка: путь '{root}' не найден.", []

    matches = []
    rg = shutil.which("rg")
    if rg and root.is_dir():
        try:
            args = [rg, "--line-number", "--no-heading", "--color", "never"]
            if not case_sensitive:
                args.append("--ignore-case")
            if not regex:
                args.append("--fixed-strings")
            if glob:
                args += ["--glob", str(glob)]
            args += ["--", str(pattern), "."]
            # run from the search root so ripgrep emits relative paths
            # (absolute Windows paths contain ':' and break the line parser)
            proc = subprocess.run(args, capture_output=True, timeout=90, cwd=str(root))
            out = _decode_process_output(proc.stdout)
            for ln in out.splitlines():
                parts = ln.split(":", 2)
                if len(parts) < 3:
                    continue
                fpath, line_no, text_ = parts
                matches.append({
                    "path": format_display_path(os.path.join(str(root), fpath), base),
                    "line": int(line_no) if str(line_no).isdigit() else line_no,
                    "text": text_[:300],
                })
                if len(matches) >= max_results:
                    break
            if matches:
                return _format_search(matches, max_results), matches
        except Exception:
            matches = []

    flags = 0 if case_sensitive else re.IGNORECASE
    rx = None
    if regex:
        try:
            rx = re.compile(str(pattern), flags)
        except re.error:
            rx = None

    def line_matches(line):
        if rx is not None:
            return rx.search(line) is not None
        if case_sensitive:
            return str(pattern) in line
        return str(pattern).lower() in line.lower()

    files_iter = [root] if root.is_file() else None
    if files_iter is None:
        for dirpath, dirs, files in os.walk(root):
            dirs[:] = sorted(d for d in dirs if not _is_ignored_dir(d))
            for f in sorted(files):
                if _is_ignored_file(f):
                    continue
                if glob and not fnmatch.fnmatch(f, glob) and not fnmatch.fnmatch(os.path.join(dirpath, f), glob):
                    continue
                files_iter = files_iter or []
                files_iter.append(Path(dirpath) / f)
    for p in (files_iter or []):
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
            if line_matches(line):
                matches.append({"path": format_display_path(p, base), "line": idx, "text": line.strip()[:300]})
                if len(matches) >= max_results:
                    break
        if len(matches) >= max_results:
            break
    return _format_search(matches, max_results), matches


def search_text(base: str, query: str):
    """Legacy literal search (kept for backward compatibility)."""
    return search_files(base, query, target=".", regex=False)


def read_file(base: str, path: str, start_line: int = 1, end_line: int = None):
    p = resolve_smart_path(path, base)
    if not p.exists() or p.is_dir():
        return f"Ошибка: файл '{p}' не найден.", None
    try:
        raw = p.read_text(encoding="utf-8", errors="ignore")
    except Exception as e:
        return f"Ошибка чтения файла '{p}': {e}", None
    lines = raw.splitlines()
    total = len(lines)
    try:
        start = max(1, int(start_line or 1))
    except Exception:
        start = 1
    if end_line is None or str(end_line).strip() == "":
        end = start + 249
    else:
        try:
            end = int(end_line)
        except Exception:
            end = start + 249
    if total == 0:
        start = end = 0
        body = "(файл пуст)"
    else:
        if start > total:
            start = max(1, total - 49)
        end = min(max(end, start), total)
        body = "\n".join(f"{i:>6}  {lines[i-1]}" for i in range(start, end + 1))
    rel = format_display_path(p, base)
    meta = {
        "path": rel,
        "total_lines": total,
        "start_line": start,
        "end_line": end,
        "returned_lines": (end - start + 1) if total else 0,
    }
    return f"Файл {rel} (строки {start}-{end} из {total}):\n{body}", meta


def make_dir(base: str, path: str):
    raw = str(path or "").strip()
    if not raw:
        return "Ошибка: не указан путь для create_folder/make_dir.", None
    p = resolve_smart_path(raw, base)
    try:
        os.makedirs(str(p), exist_ok=True)
    except Exception as e:
        return f"Ошибка создания папки '{p}': {e}", None
    rel = format_display_path(p, base)
    return f"Папка создана: {rel}", {"path": rel}


def write_file(base: str, path: str, content: str):
    raw = str(path or "").strip()
    if not raw:
        return "Ошибка: не указан путь для write_file.", None
    p = resolve_smart_path(raw, base)
    if p.exists() and p.is_dir():
        return f"Ошибка: '{p}' это папка.", None
    created = not p.exists()
    old = "" if created else p.read_text(encoding="utf-8", errors="ignore")
    new = content or ""
    try:
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(new, encoding="utf-8")
    except Exception as e:
        return f"Ошибка записи файла '{p}': {e}", None
    rel = format_display_path(p, base)
    diff = make_unified_diff(old, new, rel)
    result = f"Файл {'создан' if created else 'перезаписан'}: {rel}"
    if diff["diff"]:
        result += f"\n\n{diff['diff']}"
    meta = {"path": rel, "old": old, "new": new, "created": created, **diff}
    return result, meta


def edit_file(base: str, path: str, old_string: str = "", new_string: str = "",
              replace_all: bool = False, search: str = None, replace: str = None):
    """Exact single-block edit with unified diff.

    Accepts Claude-Code style old_string/new_string (preferred) and the legacy
    search/replace names. old_string must be unique unless replace_all=true.
    """
    if not old_string and search is not None:
        old_string = search
    if new_string == "" and replace is not None:
        new_string = replace
    old_string = str(old_string or "")
    new_string = str(new_string or "")
    if not old_string:
        return "Ошибка edit_file: не указан old_string (старый фрагмент).", None
    p = resolve_smart_path(path, base)
    if not p.exists() or p.is_dir():
        return f"Ошибка: файл '{p}' не найден.", None
    try:
        text = p.read_text(encoding="utf-8", errors="ignore")
    except Exception as e:
        return f"Ошибка чтения файла '{p}': {e}", None
    new_text, count, err, _ = _apply_edit(text, old_string, new_string, bool(replace_all))
    if err:
        return f"Ошибка edit_file: {err}.", None
    rel = format_display_path(p, base)
    if new_text == text:
        return f"Файл не изменён (замена не дала изменений): {rel}", {
            "path": rel, "old": text, "new": text, "matched": count,
            "diff": "", "added": 0, "removed": 0, "truncated": False,
        }
    try:
        p.write_text(new_text, encoding="utf-8")
    except Exception as e:
        return f"Ошибка записи файла '{p}': {e}", None
    diff = make_unified_diff(text, new_text, rel)
    result = f"Файл изменён: {rel} (заменено вхождений: {count})"
    if diff["diff"]:
        result += f"\n\n{diff['diff']}"
    meta = {"path": rel, "old": text, "new": new_text, "matched": count, **diff}
    return result, meta


def delete_file(base: str, path: str, recursive: bool = False):
    raw = str(path or "").strip()
    if not raw:
        return "Ошибка: не указан путь для delete_file.", None
    p = resolve_smart_path(raw, base)
    if not p.exists():
        return f"Ошибка: путь '{p}' не найден.", None
    rel = format_display_path(p, base)
    try:
        if p.is_dir():
            if recursive:
                shutil.rmtree(str(p))
            else:
                p.rmdir()
        else:
            p.unlink()
    except OSError as e:
        extra = " (для непустой папки передайте recursive=true)" if p.is_dir() else ""
        return f"Ошибка удаления '{rel}': {e}{extra}", None
    except Exception as e:
        return f"Ошибка удаления '{rel}': {e}", None
    return f"Удалено: {rel}", {"path": rel, "was_dir": p.is_dir() if p.exists() else False}


def run_cmd(base: str, command: str, timeout: int = 120):
    try:
        t = max(1, min(int(timeout or 120), 3600))
    except Exception:
        t = 120
    proc = subprocess.run(_build_shell_argv(command), cwd=base, capture_output=True, timeout=t)
    stdout = _decode_process_output(proc.stdout)
    stderr = _decode_process_output(proc.stderr)
    out = (stdout + ("\n" + stderr if stderr else "")).strip()
    if len(out) > MAX_TOOL_OUTPUT:
        out = out[:MAX_TOOL_OUTPUT] + "\n... (вывод обрезан)"
    meta = {
        "exit_code": proc.returncode,
        "stdout": stdout[:MAX_TOOL_OUTPUT],
        "stderr": stderr[:MAX_TOOL_OUTPUT],
        "output": out,
        "timeout": t,
    }
    return proc.returncode, out, meta


def tool_needs_confirm(tool_name: str):
    name = TOOL_ALIASES.get(str(tool_name or "").strip().lower(), str(tool_name or "").strip().lower())
    return name in ("write_file", "edit_file", "make_dir", "create_folder", "run_cmd", "delete_file")


def describe_action(tool_name: str, params: dict, base: str):
    tool_name = TOOL_ALIASES.get(str(tool_name or "").strip().lower(), str(tool_name or "").strip().lower())
    if tool_name == "write_file":
        path = str(resolve_smart_path(str(params.get("path", "")), base))
        content = str(params.get("content", "") or "")
        return {"kind": "write_file", "title": f"Записать файл {params.get('path', '')}", "path": path, "preview": content[:4000]}
    if tool_name == "edit_file":
        old_string = str(params.get("old_string") or params.get("search") or "")
        new_string = str(params.get("new_string") if params.get("new_string") is not None else params.get("replace") or "")
        return {
            "kind": "edit_file",
            "title": f"Изменить файл {params.get('path', '')}",
            "path": str(resolve_smart_path(str(params.get('path', '')), base)),
            "search": old_string[:2000],
            "replace": new_string[:2000],
            "old_string": old_string[:2000],
            "new_string": new_string[:2000],
        }
    if tool_name == "delete_file":
        return {"kind": "delete_file", "title": f"Удалить {params.get('path', '')}",
                "path": str(resolve_smart_path(str(params.get('path', '')), base)),
                "recursive": bool(params.get("recursive"))}
    if tool_name in ("make_dir", "create_folder"):
        return {"kind": "make_dir", "title": f"Создать папку {params.get('path', '')}", "path": str(resolve_smart_path(str(params.get('path', '')), base))}
    if tool_name == "run_cmd":
        return {"kind": "run_cmd", "title": "Выполнить команду", "command": str(params.get('command', '')),
                "timeout": params.get("timeout", 120)}
    if tool_name == "tree":
        return {"kind": "tree", "title": f"Структура {params.get('path', '.')}", "path": str(resolve_smart_path(str(params.get('path', '.')), base)),
                "max_depth": params.get("max_depth", 3)}
    if tool_name == "search_files":
        return {"kind": "search_files", "title": f"Поиск: {params.get('pattern', '')}", "pattern": str(params.get('pattern', '')),
                "path": str(resolve_smart_path(str(params.get('path', '.')), base)), "glob": params.get("glob", "")}
    return {"kind": tool_name, "title": tool_name, "params": params}


def execute_tool(tool_name: str, params: dict, base: str):
    raw_name = str(tool_name or "").strip().lower()
    tool_name = TOOL_ALIASES.get(raw_name, raw_name)
    if not isinstance(params, dict):
        params = {}

    def _p(*names, default=""):
        for n in names:
            v = params.get(n)
            if v is not None and str(v).strip() != "":
                return v
        return default

    # explicit support for folder-creation tool names
    if tool_name in ("make_dir", "create_folder", "create_directory", "mkdir", "makedir", "make_folder", "md"):
        return make_dir(base, str(_p("path", "folder", "dir", "directory", "name")))
    if tool_name == "list_dir":
        return list_dir(base, str(_p("path", "dir", "directory", "target", default=".")))
    if tool_name == "tree":
        return tree(base, str(_p("path", "dir", "directory", "target", default=".")),
                    _p("max_depth", "depth", default=3), _p("max_entries", default=1000))
    if tool_name == "list_files":
        msg, _ = list_files(base, str(_p("path", "dir", "directory", "target", default=".")))
        return msg, None
    if tool_name == "search_files":
        pattern = _p("pattern", "query", "text", "q")
        return search_files(
            base, str(pattern),
            target=str(_p("path", "dir", "directory", "target", default=".")),
            glob=str(_p("glob", "include", "file_glob", default="")),
            regex=_as_bool(params.get("regex", True), True),
            case_sensitive=_as_bool(params.get("case_sensitive", False), False),
            max_results=_p("max_results", "limit", default=200),
        )
    if tool_name == "search_text":
        return search_files(base, str(_p("query", "pattern", "text")), target=str(_p("path", default=".")), regex=False)
    if tool_name == "read_file":
        return read_file(base, str(_p("path", "file", "filename")),
                         _p("start_line", "start", default=1),
                         params.get("end_line", params.get("end")))
    if tool_name == "write_file":
        return write_file(base, str(_p("path", "file", "filename")), str(params.get("content", "")))
    if tool_name == "edit_file":
        old_string = params.get("old_string")
        if old_string is None:
            old_string = params.get("search", "")
        new_string = params.get("new_string")
        if new_string is None:
            new_string = params.get("replace", "")
        return edit_file(base, str(_p("path", "file", "filename")), old_string, new_string,
                         _as_bool(params.get("replace_all", False)))
    if tool_name == "delete_file":
        return delete_file(base, str(_p("path", "file", "filename")), _as_bool(params.get("recursive", False)))
    if tool_name == "run_cmd":
        code, out, meta = run_cmd(base, str(_p("command", "cmd", "script")), _p("timeout", default=120))
        msg = f"Код выхода: {code}\nВывод:\n{out}" if out else f"Код выхода: {code}\n(нет вывода)"
        return msg, meta
    if tool_name == "finish":
        return str(params.get("message", "Готово.")), None
    return f"Неизвестный инструмент: {tool_name}", None


def call_llm(cfg, messages, timeout=120):
    if requests is None:
        raise RuntimeError("Пакет requests не установлен")
    url = cfg["api_url"]
    key = cfg["api_key"]
    model = cfg["model"]
    if "api.anthropic.com" in url:
        headers = {"x-api-key": key, "anthropic-version": "2023-06-01", "Content-Type": "application/json"}
        system_msg = messages[0]["content"] if messages and messages[0]["role"] == "system" else ""
        msgs = [m for m in messages if m["role"] != "system"]
        payload = {"model": model, "max_tokens": 4096, "system": system_msg, "messages": msgs}
        resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
        resp.raise_for_status()
        data = resp.json()
        return data["content"][0]["text"]
    headers = {"Authorization": f"Bearer {key}", "Content-Type": "application/json"}
    payload = {"model": model, "messages": messages, "temperature": 0.1}
    resp = requests.post(url, headers=headers, json=payload, timeout=timeout)
    resp.raise_for_status()
    data = resp.json()
    choice = data["choices"][0]
    msg = choice.get("message", {})
    content = msg.get("content")
    if content is None:
        content = msg.get("reasoning_content") or msg.get("text") or ""
    return content
