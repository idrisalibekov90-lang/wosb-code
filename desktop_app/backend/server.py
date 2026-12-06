import os
import sys
import json
import threading
import uuid
import time
import traceback
import re
from pathlib import Path

from flask import Flask, request, jsonify
from flask_cors import CORS

# Allow importing agent_core from wosb_cli root
ROOT = Path(__file__).resolve().parents[2]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from agent_core import (  # noqa: E402
    load_config, save_config, auto_detect_provider, build_system_prompt,
    parse_tool_block, trim_history, execute_tool, call_llm, tool_needs_confirm,
    describe_action, resolve_smart_path, get_desktop_path, is_protected_path,
    is_dangerous_command, format_display_path, TOOL_ALIASES, is_outside_workdir
)

app = Flask(__name__)
CORS(app)

SESSIONS_FILE = Path.home() / ".wosb_desktop_sessions.json"
SESSIONS_FILE.parent.mkdir(parents=True, exist_ok=True)

_state_lock = threading.Lock()
_jobs = {}
_pending = {}  # confirm_id -> event/response


def _load_sessions():
    if SESSIONS_FILE.exists():
        try:
            return json.loads(SESSIONS_FILE.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save_sessions(data):
    SESSIONS_FILE.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def _ensure_session(sessions, session_id=None, workdir=None):
    if not session_id:
        session_id = uuid.uuid4().hex[:12]
    s = sessions.get(session_id)
    if not s:
        wd = os.path.expandvars(os.path.expanduser((workdir or os.getcwd()).strip()))
        s = {
            "id": session_id,
            "title": "Новый чат",
            "workdir": wd,
            "messages": [],  # UI messages
            "llm_history": [],
            "created_at": int(time.time()),
            "updated_at": int(time.time()),
        }
        sessions[session_id] = s
    return s


def _append_ui(session, item):
    session.setdefault("messages", []).append(item)
    session["updated_at"] = int(time.time())
    # title from first user message
    if session.get("title") in (None, "", "Новый чат"):
        if item.get("role") == "user" and item.get("text"):
            t = item["text"].strip().replace("\n", " ")
            session["title"] = (t[:40] + "…") if len(t) > 40 else t


def _set_job(job_id, patch):
    with _state_lock:
        job = _jobs.setdefault(job_id, {"id": job_id, "events": [], "done": False, "error": None, "status": "running"})
        job.update(patch)
        return job


def _push_event(job_id, event):
    with _state_lock:
        job = _jobs.setdefault(job_id, {"id": job_id, "events": [], "done": False, "error": None, "status": "running"})
        job["events"].append(event)


def _request_confirm(job_id, session_id, tool_name, params, base, reason="", risky=False):
    confirm_id = uuid.uuid4().hex[:10]
    ev = threading.Event()
    payload = {
        "confirm_id": confirm_id,
        "session_id": session_id,
        "tool": tool_name,
        "params": params,
        "description": describe_action(tool_name, params, base),
        "reason": reason,
        "risky": risky,
    }
    with _state_lock:
        _pending[confirm_id] = {"event": ev, "result": None, "payload": payload}
    _push_event(job_id, {"type": "confirm_request", **payload})
    # wait up to 30 minutes
    ev.wait(timeout=1800)
    with _state_lock:
        item = _pending.pop(confirm_id, None)
    if not item:
        return {"approved": False, "scope": "once"}
    return item.get("result") or {"approved": False, "scope": "once"}


def _is_risky(tool_name, params, base):
    raw_path = ""
    for key in ("path", "folder", "dir", "directory", "file"):
        if params.get(key):
            raw_path = str(params.get(key)).strip()
            break
    if raw_path:
        resolved = resolve_smart_path(raw_path, base)
        prot, reason = is_protected_path(str(resolved))
        if prot:
            return True, reason
        try:
            if is_outside_workdir(str(resolved), base):
                return True, f"Действие вне рабочей директории: {resolved}"
        except Exception:
            pass
    if tool_name == "delete_file":
        recursive = bool(params.get("recursive"))
        return True, "Удаление файла/папки" + (" (рекурсивно)" if recursive else "")
    if tool_name == "run_cmd":
        cmd = str(params.get("command", ""))
        bad, reason = is_dangerous_command(cmd)
        if bad:
            return True, reason
    return False, ""


def _run_agent(job_id, session_id, user_text, auto_mode=False):
    try:
        sessions = _load_sessions()
        session = _ensure_session(sessions, session_id)
        base = session.get("workdir") or os.getcwd()
        Path(base).mkdir(parents=True, exist_ok=True)

        cfg = load_config()
        if not cfg.get("api_key") or not cfg.get("api_url") or not cfg.get("model"):
            _push_event(job_id, {"type": "error", "message": "Не настроен API-ключ/модель. Откройте настройки и сохраните конфигурацию."})
            _set_job(job_id, {"done": True, "status": "error", "error": "config_missing"})
            return

        # Build/restore llm history
        history = session.get("llm_history") or []
        if not history or history[0].get("role") != "system":
            history = [{"role": "system", "content": build_system_prompt(base)}]
        else:
            history[0] = {"role": "system", "content": build_system_prompt(base)}  # refresh cwd

        user_msg_ui = {"role": "user", "text": user_text, "ts": int(time.time())}
        _append_ui(session, user_msg_ui)
        sessions[session_id] = session
        _save_sessions(sessions)
        _push_event(job_id, {"type": "user_ack", "session_id": session_id})

        enforced = user_text + "\n\n[Служебно: отвечай инструментами через <TOOL>{...}</TOOL> когда нужно действовать. В конце вызови finish.]"
        history.append({"role": "user", "content": enforced})

        session_allow_all = bool(auto_mode)
        max_steps = 40
        for step in range(max_steps):
            _push_event(job_id, {"type": "status", "step": step + 1, "max_steps": max_steps, "message": f"Шаг {step+1}/{max_steps}: запрос к модели..."})
            history = trim_history(history)
            try:
                raw_reply = call_llm(cfg, history)
            except Exception as e:
                err = f"Ошибка вызова модели: {e}"
                _push_event(job_id, {"type": "error", "message": err})
                _append_ui(session, {"role": "assistant", "text": err, "ts": int(time.time())})
                session["llm_history"] = history
                sessions[session_id] = session
                _save_sessions(sessions)
                _set_job(job_id, {"done": True, "status": "error", "error": str(e)})
                return

            parsed = parse_tool_block(raw_reply or "")
            if not parsed:
                # plain answer
                text = (raw_reply or "").strip() or "(пустой ответ)"
                _append_ui(session, {"role": "assistant", "text": text, "ts": int(time.time())})
                history.append({"role": "assistant", "content": raw_reply or ""})
                session["llm_history"] = history
                sessions[session_id] = session
                _save_sessions(sessions)
                _push_event(job_id, {"type": "assistant_message", "text": text})
                _push_event(job_id, {"type": "done", "message": "Ответ получен"})
                _set_job(job_id, {"done": True, "status": "done"})
                return

            tool_name, params = parsed
            tool_name = TOOL_ALIASES.get(str(tool_name or "").strip().lower(), str(tool_name or "").strip().lower())
            history.append({"role": "assistant", "content": raw_reply or ""})
            _push_event(job_id, {"type": "tool_call", "step": step + 1, "tool": tool_name, "params": params, "description": describe_action(tool_name, params, base)})

            if tool_name == "finish":
                msg = str(params.get("message", "Готово."))
                _append_ui(session, {"role": "assistant", "text": msg, "ts": int(time.time())})
                session["llm_history"] = history
                sessions[session_id] = session
                _save_sessions(sessions)
                _push_event(job_id, {"type": "assistant_message", "text": msg})
                _push_event(job_id, {"type": "done", "message": msg})
                _set_job(job_id, {"done": True, "status": "done"})
                return

            # confirmation
            if tool_needs_confirm(tool_name) and not session_allow_all:
                risky, reason = _is_risky(tool_name, params, base)
                confirm = _request_confirm(job_id, session_id, tool_name, params, base, reason=reason, risky=risky)
                approved = bool(confirm.get("approved"))
                scope = confirm.get("scope", "once")
                if not approved:
                    result = "Действие отклонено пользователем."
                    _push_event(job_id, {"type": "tool_result", "tool": tool_name, "ok": False, "result": result})
                    history.append({"role": "user", "content": f"Результат {tool_name}:\n{result}\nЕсли нужно, предложи безопасную альтернативу или заверши через finish."})
                    continue
                if scope == "session":
                    session_allow_all = True
                # extra confirmation for risky action even in session mode? keep safe: if risky and scope once -> already asked once; for session allow_all we skip.
                if risky and scope == "once":
                    # Ask second explicit confirm
                    confirm2 = _request_confirm(job_id, session_id, tool_name, params, base, reason=reason + " (требуется повторное подтверждение)", risky=True)
                    if not bool(confirm2.get("approved")):
                        result = "Рискованное действие отклонено пользователем."
                        _push_event(job_id, {"type": "tool_result", "tool": tool_name, "ok": False, "result": result})
                        history.append({"role": "user", "content": f"Результат {tool_name}:\n{result}\nПредложи безопасную альтернативу или заверши через finish."})
                        continue
                    if confirm2.get("scope") == "session":
                        session_allow_all = True

            # execute
            try:
                # Normalize path params in an OS-aware way (expand ~/%VAR%, keep
                # POSIX absolute paths intact; normalize mixed slashes on Windows).
                tname = str(tool_name or "").strip().lower()

                # read-before-edit guard: never modify a file the model has not read
                if tname in ("edit_file", "write_file"):
                    raw_target = ""
                    if isinstance(params, dict):
                        for pk in ("path", "file", "filename"):
                            if params.get(pk):
                                raw_target = str(params.get(pk)).strip()
                                break
                    if raw_target:
                        try:
                            target_abs = os.path.abspath(str(resolve_smart_path(raw_target, base)))
                        except Exception:
                            target_abs = ""
                        read_files = set(session.get("read_files") or [])
                        exists = bool(target_abs) and os.path.exists(target_abs)
                        needs_read = (tname == "edit_file" and exists) or (tname == "write_file" and exists)
                        if needs_read and target_abs not in read_files:
                            result = (f"Ошибка: файл '{format_display_path(target_abs, base)}' ещё не прочитан. "
                                      "Сначала вызови read_file для этого файла, затем повтори правку.")
                            _push_event(job_id, {"type": "tool_result", "tool": tool_name, "ok": False, "result": result, "meta": None})
                            history.append({"role": "user", "content": f"Результат {tool_name} (ОШИБКА):\n{result}"})
                            session["llm_history"] = history
                            sessions[session_id] = session
                            _save_sessions(sessions)
                            continue

                if isinstance(params, dict):
                    for pk in ("path", "folder", "dir", "directory", "name"):
                        if pk in params and isinstance(params.get(pk), str) and params.get(pk, "").strip():
                            pv = os.path.expandvars(os.path.expanduser(params[pk]))
                            params[pk] = os.path.normpath(pv)

                # explicit dispatcher for folder creation tool names (delegates
                # path resolution to the shared, OS-aware resolve_smart_path)
                if tname in ("create_folder", "make_dir", "mkdir", "create_directory", "makedir", "make_folder", "md", "create_dir"):
                    raw_folder = ""
                    if isinstance(params, dict):
                        raw_folder = params.get("path") or params.get("folder") or params.get("dir") or params.get("directory") or params.get("name") or ""
                    raw_folder = str(raw_folder or "").strip()
                    if not raw_folder:
                        result, meta = "Ошибка: не указан путь для create_folder.", None
                    else:
                        folder_path = resolve_smart_path(raw_folder, base)
                        os.makedirs(str(folder_path), exist_ok=True)
                        rel = format_display_path(folder_path, base)
                        result, meta = f"Папка создана: {rel}", {"path": rel}
                else:
                    result, meta = execute_tool(tool_name, params, base)
                rtext = str(result or "")
                rlow = rtext.lower()
                ok = not (
                    rlow.startswith("ошибка")
                    or rlow.startswith("неизвестный инструмент")
                    or rlow.startswith("unknown tool")
                )
                # remember successfully read/edited files so read-before-edit works
                if ok and tname in ("read_file", "edit_file", "write_file"):
                    raw_track = ""
                    if isinstance(params, dict):
                        for pk in ("path", "file", "filename"):
                            if params.get(pk):
                                raw_track = str(params.get(pk)).strip()
                                break
                    if raw_track:
                        try:
                            track_abs = os.path.abspath(str(resolve_smart_path(raw_track, base)))
                            rf = session.setdefault("read_files", [])
                            if track_abs not in rf:
                                rf.append(track_abs)
                                if len(rf) > 200:
                                    del rf[:-200]
                        except Exception:
                            pass
                if tool_name == "run_cmd":
                    meta = dict(meta or {})
                    meta["command"] = str(params.get("command", ""))
                _push_event(job_id, {"type": "tool_result", "tool": tool_name, "ok": ok, "result": result, "meta": meta, "params": {"command": params.get("command")} if tool_name == "run_cmd" else None})
                # save undo snapshot for file-changing tools
                if tool_name in ("write_file", "edit_file") and isinstance(meta, dict):
                    undo = session.setdefault("undo_stack", [])
                    undo.append({
                        "ts": int(time.time()),
                        "tool": tool_name,
                        "path": meta.get("path"),
                        "old": meta.get("old"),
                        "created": meta.get("created", False),
                        "base": base,
                    })
                    # cap
                    if len(undo) > 50:
                        del undo[:-50]
                if ok:
                    history.append({"role": "user", "content": f"Результат {tool_name}:\n{result}\nЕсли задача выполнена, вызови finish."})
                else:
                    history.append({"role": "user", "content": f"Результат {tool_name} (ОШИБКА):\n{result}\nИсправь причину и попробуй снова другим инструментом/путём. Не вызывай finish, пока задача не выполнена."})
            except subprocess.TimeoutExpired:
                result = "Ошибка: команда превысила лимит времени."
                _push_event(job_id, {"type": "tool_result", "tool": tool_name, "ok": False, "result": result})
                history.append({"role": "user", "content": f"Результат {tool_name}:\n{result}\nПопробуй другой подход или заверши через finish."})
            except Exception as e:
                result = f"Ошибка выполнения инструмента: {e}"
                _push_event(job_id, {"type": "tool_result", "tool": tool_name, "ok": False, "result": result})
                history.append({"role": "user", "content": f"Результат {tool_name} (ОШИБКА):\n{result}\nИсправь причину и попробуй снова. Не вызывай finish, пока задача не выполнена."})

            session["llm_history"] = history
            sessions[session_id] = session
            _save_sessions(sessions)

        # step limit reached
        msg = "Достигнут лимит 40 шагов. Остановлено."
        _append_ui(session, {"role": "assistant", "text": msg, "ts": int(time.time())})
        session["llm_history"] = history
        sessions[session_id] = session
        _save_sessions(sessions)
        _push_event(job_id, {"type": "assistant_message", "text": msg})
        _push_event(job_id, {"type": "done", "message": msg})
        _set_job(job_id, {"done": True, "status": "done"})
    except Exception as e:
        traceback.print_exc()
        _push_event(job_id, {"type": "error", "message": f"Критическая ошибка: {e}"})
        _set_job(job_id, {"done": True, "status": "error", "error": str(e)})


@app.get('/api/health')
def health():
    return jsonify({"ok": True})


@app.get('/api/config')
def get_config():
    cfg = load_config()
    safe = {
        "provider": cfg.get("provider", ""),
        "api_url": cfg.get("api_url", ""),
        "model": cfg.get("model", ""),
        "has_key": bool(cfg.get("api_key")),
    }
    return jsonify(safe)


@app.post('/api/config')
def set_config():
    data = request.get_json(force=True) or {}
    cfg = load_config()
    api_key = (data.get("api_key") or "").strip()
    model = (data.get("model") or "").strip()
    api_url = (data.get("api_url") or "").strip()
    provider = (data.get("provider") or "").strip()

    if api_key:
        cfg["api_key"] = api_key
        if not api_url or not provider:
            p, url, default_model = auto_detect_provider(api_key)
            if p and not provider:
                provider = p
            if url and not api_url:
                api_url = url
            if not model and default_model:
                model = default_model
    if provider:
        cfg["provider"] = provider
    if api_url:
        cfg["api_url"] = api_url
    if model:
        cfg["model"] = model
    save_config(cfg)
    return jsonify({"ok": True, "provider": cfg.get("provider",""), "api_url": cfg.get("api_url",""), "model": cfg.get("model",""), "has_key": bool(cfg.get("api_key"))})


@app.post('/api/detect_provider')
def detect_provider():
    data = request.get_json(force=True) or {}
    api_key = (data.get("api_key") or "").strip()
    if not api_key:
        return jsonify({"ok": False, "error": "Пустой ключ"})
    provider, api_url, model = auto_detect_provider(api_key)
    return jsonify({"ok": True, "provider": provider, "api_url": api_url, "model": model})


@app.get('/api/sessions')
def list_sessions():
    sessions = _load_sessions()
    items = []
    for s in sessions.values():
        items.append({
            "id": s.get("id"),
            "title": s.get("title") or "Новый чат",
            "workdir": s.get("workdir"),
            "updated_at": s.get("updated_at", 0),
        })
    items.sort(key=lambda x: x.get("updated_at", 0), reverse=True)
    return jsonify({"items": items})


@app.post('/api/sessions')
def create_session():
    data = request.get_json(silent=True) or {}
    workdir = data.get("workdir") or get_desktop_path()
    sessions = _load_sessions()
    s = _ensure_session(sessions, None, workdir=workdir)
    sessions[s["id"]] = s
    _save_sessions(sessions)
    return jsonify({"ok": True, "session": {"id": s["id"], "title": s["title"], "workdir": s["workdir"]}})


@app.get('/api/sessions/<sid>')
def get_session(sid):
    sessions = _load_sessions()
    s = sessions.get(sid)
    if not s:
        return jsonify({"error": "Сессия не найдена"}), 404
    return jsonify({"session": s})


@app.delete('/api/sessions/<sid>')
def delete_session(sid):
    sessions = _load_sessions()
    if sid in sessions:
        del sessions[sid]
        _save_sessions(sessions)
    return jsonify({"ok": True})


@app.post('/api/sessions/<sid>/set_workdir')
def set_workdir(sid):
    data = request.get_json(force=True) or {}
    workdir = os.path.expandvars((data.get("workdir") or "").strip())
    if not workdir:
        return jsonify({"error": "Путь пустой"}), 400
    p = Path(workdir).expanduser()
    if not p.exists() or not p.is_dir():
        return jsonify({"error": "Папка не существует"}), 400
    sessions = _load_sessions()
    s = _ensure_session(sessions, sid, workdir=workdir)
    s["workdir"] = str(p)
    # reset llm history system on dir change
    s["llm_history"] = [{"role": "system", "content": build_system_prompt(s["workdir"])}]
    s["updated_at"] = int(time.time())
    sessions[sid] = s
    _save_sessions(sessions)
    return jsonify({"ok": True, "workdir": s["workdir"]})


@app.post('/api/sessions/<sid>/clear')
def clear_session(sid):
    sessions = _load_sessions()
    s = sessions.get(sid)
    if not s:
        return jsonify({"error": "Сессия не найдена"}), 404
    base = s.get("workdir") or os.getcwd()
    s["messages"] = []
    s["llm_history"] = [{"role": "system", "content": build_system_prompt(base)}]
    s["updated_at"] = int(time.time())
    sessions[sid] = s
    _save_sessions(sessions)
    return jsonify({"ok": True})


@app.get('/api/sessions/<sid>/files')
def session_files(sid):
    sessions = _load_sessions()
    s = sessions.get(sid)
    if not s:
        return jsonify({"error": "Сессия не найдена"}), 404
    base = s.get("workdir") or os.getcwd()
    rels = []
    ignore = {".git", "__pycache__", "venv", ".venv", "node_modules", "dist", "build", ".next", ".idea", ".vscode"}
    for root, dirs, files in os.walk(base):
        dirs[:] = [d for d in dirs if d not in ignore and not d.endswith('.egg-info')]
        for f in files:
            p = os.path.join(root, f)
            try:
                rel = os.path.relpath(p, base).replace('\\', '/')
            except Exception:
                continue
            rels.append(rel)
            if len(rels) >= 500:
                return jsonify({"items": rels, "truncated": True})
    rels.sort()
    return jsonify({"items": rels, "truncated": False})


@app.post('/api/sessions/<sid>/undo')
def undo_last(sid):
    sessions = _load_sessions()
    s = sessions.get(sid)
    if not s:
        return jsonify({"error": "Сессия не найдена"}), 404
    undo = s.get("undo_stack") or []
    if not undo:
        return jsonify({"error": "Нет изменений для отката"}), 400
    last = undo.pop()
    base = last.get("base") or s.get("workdir") or os.getcwd()
    path = last.get("path")
    if not path:
        return jsonify({"error": "В записи отката нет пути"}), 400
    target = Path(base) / path
    try:
        if last.get("created"):
            if target.exists() and target.is_file():
                target.unlink()
        else:
            old = last.get("old")
            if old is None:
                return jsonify({"error": "Нет старого содержимого для отката"}), 400
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(old, encoding="utf-8")
        s["undo_stack"] = undo
        s["updated_at"] = int(time.time())
        sessions[sid] = s
        _save_sessions(sessions)
        return jsonify({"ok": True, "message": f"Откат выполнен: {path}"})
    except Exception as e:
        return jsonify({"error": f"Ошибка отката: {e}"}), 500


@app.post('/api/chat')
def chat():
    data = request.get_json(force=True) or {}
    session_id = data.get("session_id")
    text = (data.get("message") or "").strip()
    auto_mode = bool(data.get("auto_mode"))
    if not text:
        return jsonify({"error": "Пустое сообщение"}), 400
    sessions = _load_sessions()
    s = _ensure_session(sessions, session_id, workdir=data.get("workdir"))
    sessions[s["id"]] = s
    _save_sessions(sessions)

    job_id = uuid.uuid4().hex[:12]
    _set_job(job_id, {"status": "running", "done": False, "error": None, "session_id": s["id"]})
    t = threading.Thread(target=_run_agent, args=(job_id, s["id"], text, auto_mode), daemon=True)
    t.start()
    return jsonify({"ok": True, "job_id": job_id, "session_id": s["id"]})


@app.get('/api/jobs/<job_id>')
def get_job(job_id):
    with _state_lock:
        job = _jobs.get(job_id)
        if not job:
            return jsonify({"error": "job not found"}), 404
        # return and clear events to avoid duplicates
        events = list(job.get("events", []))
        job["events"] = []
        return jsonify({"id": job_id, "done": job.get("done", False), "status": job.get("status"), "error": job.get("error"), "events": events})


@app.post('/api/confirm/<confirm_id>')
def confirm(confirm_id):
    data = request.get_json(force=True) or {}
    approved = bool(data.get("approved"))
    scope = data.get("scope") or "once"  # once | session
    with _state_lock:
        item = _pending.get(confirm_id)
        if not item:
            return jsonify({"error": "confirm not found"}), 404
        item["result"] = {"approved": approved, "scope": scope}
        ev = item.get("event")
    if ev:
        ev.set()
    return jsonify({"ok": True})


def main():
    port = int(os.environ.get("WOSB_DESKTOP_PORT", "8765"))
    host = os.environ.get("WOSB_DESKTOP_HOST", "127.0.0.1")
    print(f"WOSB desktop backend running on http://{host}:{port}")
    app.run(host=host, port=port, debug=False, threaded=True)


if __name__ == "__main__":
    main()
