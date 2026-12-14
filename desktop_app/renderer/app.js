(() => {
  const API = 'http://127.0.0.1:8765';
  const state = {
    sessionId: null,
    sessions: [],
    workdir: '',
    files: [],
    autoMode: false,
    busy: false,
    activeJobId: null,
    pollTimer: null,
    step: 0,
    maxSteps: 40,
    pendingConfirmEls: new Map(),
  };

  const $ = (id) => document.getElementById(id);
  const messagesEl = $('messages');
  const sessionsListEl = $('sessionsList');
  const promptInput = $('promptInput');
  const sendBtn = $('sendBtn');
  const stepPill = $('stepPill');
  const workdirPathEl = $('workdirPath');
  const cwdMetaEl = $('cwdMeta');
  const chatTitleEl = $('chatTitle');
  const mentionPopover = $('mentionPopover');

  function esc(s) {
    return String(s ?? '')
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function scrollToBottom() {
    messagesEl.scrollTop = messagesEl.scrollHeight;
  }

  function setBusy(busy) {
    state.busy = busy;
    sendBtn.disabled = false;
    sendBtn.classList.toggle('stop', busy);
    $('sendBtnIcon').textContent = busy ? '■' : '➤';
    sendBtn.title = busy ? 'Идёт выполнение...' : 'Отправить';
  }

  function setStep(step, maxSteps = 40) {
    state.step = step || 0;
    state.maxSteps = maxSteps || 40;
    stepPill.textContent = `Шаг ${state.step}/${state.maxSteps}`;
    stepPill.classList.toggle('active', state.step > 0 && state.busy);
  }

  function setWorkdir(path) {
    state.workdir = path || '';
    workdirPathEl.textContent = state.workdir || 'Папка не выбрана';
    workdirPathEl.title = state.workdir || 'Папка не выбрана';
    cwdMetaEl.textContent = `Рабочая папка: ${state.workdir || 'не выбрана'}`;
  }

  function toastError(msg) {
    addAssistantMessage(msg, true);
  }

  async function api(path, opts = {}) {
    const res = await fetch(API + path, {
      headers: { 'Content-Type': 'application/json', ...(opts.headers || {}) },
      ...opts,
    });
    const text = await res.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch { data = { raw: text }; }
    if (!res.ok) {
      const err = (data && (data.error || data.message)) || `HTTP ${res.status}`;
      throw new Error(err);
    }
    return data;
  }

  function clearWelcomeIfNeeded() {
    const welcome = messagesEl.querySelector('.welcome-card');
    if (welcome) welcome.remove();
  }

  function addUserMessage(text) {
    clearWelcomeIfNeeded();
    const row = document.createElement('div');
    row.className = 'msg-row user';
    row.innerHTML = `<div class="bubble">${esc(text)}</div>`;
    messagesEl.appendChild(row);
    scrollToBottom();
  }

  function addAssistantMessage(text, isError = false) {
    clearWelcomeIfNeeded();
    const row = document.createElement('div');
    row.className = 'msg-row assistant';
    row.innerHTML = `<div class="bubble ${isError ? 'error' : ''}">${esc(text)}</div>`;
    messagesEl.appendChild(row);
    scrollToBottom();
    return row;
  }

  function addSystemMessage(text) {
    clearWelcomeIfNeeded();
    const row = document.createElement('div');
    row.className = 'msg-row system';
    row.innerHTML = `<div class="bubble muted-bubble">${esc(text)}</div>`;
    messagesEl.appendChild(row);
    scrollToBottom();
    return row;
  }

  function makeToolCard({ title, detail, status = 'running', meta = '' }) {
    clearWelcomeIfNeeded();
    const row = document.createElement('div');
    row.className = 'msg-row assistant';
    const card = document.createElement('div');
    card.className = `tool-card ${status}`;
    card.innerHTML = `
      <div class="tool-head">
        <div class="tool-icon">${status === 'ok' ? '✓' : status === 'fail' ? '!' : '●'}</div>
        <div class="tool-title">${esc(title)}</div>
        <div class="tool-meta">${esc(meta || '')}</div>
        <div class="tool-chevron">▶</div>
      </div>
      <div class="tool-body">
        <div class="tool-detail">${esc(detail || '')}</div>
      </div>
    `;
    card.querySelector('.tool-head').addEventListener('click', () => {
      card.classList.toggle('expanded');
    });
    row.appendChild(card);
    messagesEl.appendChild(row);
    scrollToBottom();
    return { row, card };
  }

  function updateToolCard(card, { status, meta, detailAppend, detailReplace }) {
    if (!card) return;
    card.classList.remove('running', 'ok', 'fail');
    if (status) card.classList.add(status);
    const icon = card.querySelector('.tool-icon');
    if (icon) icon.textContent = status === 'ok' ? '✓' : status === 'fail' ? '!' : '●';
    if (meta !== undefined) {
      const m = card.querySelector('.tool-meta');
      if (m) m.textContent = meta;
    }
    const detailEl = card.querySelector('.tool-detail');
    if (detailEl && detailReplace !== undefined) detailEl.textContent = detailReplace;
    if (detailEl && detailAppend) detailEl.textContent += detailAppend;
  }

  function simpleDiff(oldStr, newStr) {
    const oldLines = String(oldStr || '').replace(/\r\n/g, '\n').split('\n');
    const newLines = String(newStr || '').replace(/\r\n/g, '\n').split('\n');
    // Simple LCS-based diff for small files; fallback to compact diff for large
    const max = 400;
    if (oldLines.length + newLines.length > max) {
      return { lines: [{ t: 'ctx', s: `Изменение слишком большое для полного diff (${oldLines.length} -> ${newLines.length} строк).` }], added: 0, removed: 0, truncated: true };
    }
    const n = oldLines.length, m = newLines.length;
    const dp = Array(n + 1).fill(null).map(() => Array(m + 1).fill(0));
    for (let i = n - 1; i >= 0; i--) {
      for (let j = m - 1; j >= 0; j--) {
        dp[i][j] = oldLines[i] === newLines[j] ? dp[i + 1][j + 1] + 1 : Math.max(dp[i + 1][j], dp[i][j + 1]);
      }
    }
    const out = [];
    let i = 0, j = 0, added = 0, removed = 0;
    while (i < n && j < m) {
      if (oldLines[i] === newLines[j]) { out.push({ t: 'ctx', s: ' ' + oldLines[i] }); i++; j++; }
      else if (dp[i + 1][j] >= dp[i][j + 1]) { out.push({ t: 'del', s: '-' + oldLines[i] }); i++; removed++; }
      else { out.push({ t: 'add', s: '+' + newLines[j] }); j++; added++; }
    }
    while (i < n) { out.push({ t: 'del', s: '-' + oldLines[i++] }); removed++; }
    while (j < m) { out.push({ t: 'add', s: '+' + newLines[j++] }); added++; }
    // compact context: keep lines around changes
    const keep = new Array(out.length).fill(false);
    for (let k = 0; k < out.length; k++) {
      if (out[k].t !== 'ctx') {
        for (let x = Math.max(0, k - 2); x <= Math.min(out.length - 1, k + 2); x++) keep[x] = true;
      }
    }
    const compact = [];
    let skipped = false;
    for (let k = 0; k < out.length; k++) {
      if (keep[k]) { compact.push(out[k]); skipped = false; }
      else if (!skipped) { compact.push({ t: 'ctx', s: ' …' }); skipped = true; }
    }
    return { lines: compact.length ? compact : out.slice(0, 120), added, removed, truncated: false };
  }

  function appendDiffCard(containerEl, title, oldStr, newStr) {
    const diff = simpleDiff(oldStr || '', newStr || '');
    const card = document.createElement('div');
    card.className = 'diff-card';
    const head = document.createElement('div');
    head.className = 'diff-head';
    head.innerHTML = `<span>${esc(title)}</span><span style="color:#86efac">+${diff.added}</span> <span style="color:#fca5a5">-${diff.removed}</span>`;
    const body = document.createElement('div');
    body.className = 'diff-body';
    diff.lines.forEach((l) => {
      const d = document.createElement('div');
      d.className = `diff-line ${l.t}`;
      d.textContent = l.s;
      body.appendChild(d);
    });
    card.appendChild(head);
    card.appendChild(body);
    containerEl.appendChild(card);
    scrollToBottom();
  }

  function addConfirmCard(payload) {
    clearWelcomeIfNeeded();
    const row = document.createElement('div');
    row.className = 'msg-row assistant';
    const card = document.createElement('div');
    card.className = `confirm-card ${payload.risky ? 'risky' : ''}`;
    const desc = payload.description || {};
    const title = desc.title || `Подтвердить: ${payload.tool}`;
    let detail = '';
    if (payload.tool === 'run_cmd') detail = desc.command || '';
    else if (payload.tool === 'write_file') detail = desc.path || '';
    else if (payload.tool === 'edit_file') detail = desc.path || '';
    else if (payload.tool === 'make_dir') detail = desc.path || '';
    else detail = JSON.stringify(payload.params || {}, null, 2);

    card.innerHTML = `
      <div class="confirm-title">${payload.risky ? '⚠ Требуется подтверждение (риск)' : '⚡ Требуется подтверждение'}</div>
      <div class="confirm-desc">${esc(title)}</div>
      ${payload.reason ? `<div class="confirm-desc" style="color:#fca5a5">${esc(payload.reason)}</div>` : ''}
      <div class="confirm-path">${esc(detail)}</div>
      <div class="confirm-actions">
        <button class="btn-allow" data-scope="once">Разрешить</button>
        <button class="btn-allow-session" data-scope="session">Разрешить всё в этой сессии</button>
        <button class="btn-deny" data-scope="deny">Отклонить</button>
      </div>
      <div class="confirm-resolved" style="display:none;"></div>
    `;

    // For file edits/writes show preview/diff
    if (payload.tool === 'write_file') {
      const preview = document.createElement('div');
      preview.className = 'tool-detail';
      preview.style.marginTop = '4px';
      preview.textContent = (desc.preview || '').slice(0, 4000) || '(пустое содержимое)';
      card.insertBefore(preview, card.querySelector('.confirm-actions'));
    }
    if (payload.tool === 'edit_file') {
      const diffWrap = document.createElement('div');
      appendDiffCard(diffWrap, 'Изменение (поиск → замена)', desc.search || '', desc.replace || '');
      card.insertBefore(diffWrap, card.querySelector('.confirm-actions'));
    }

    const actions = card.querySelector('.confirm-actions');
    const resolved = card.querySelector('.confirm-resolved');
    actions.querySelectorAll('button').forEach((btn) => {
      btn.addEventListener('click', async () => {
        const scope = btn.getAttribute('data-scope');
        const approved = scope !== 'deny';
        try {
          actions.style.display = 'none';
          resolved.style.display = 'block';
          resolved.textContent = approved ? (scope === 'session' ? 'Разрешено для этой сессии.' : 'Разрешено (один раз).') : 'Отклонено.';
          await api(`/api/confirm/${encodeURIComponent(payload.confirm_id)}`, {
            method: 'POST',
            body: JSON.stringify({ approved, scope: approved ? scope : 'once' }),
          });
        } catch (e) {
          resolved.textContent = `Ошибка отправки ответа: ${e.message}`;
          actions.style.display = 'flex';
        }
      });
    });

    row.appendChild(card);
    messagesEl.appendChild(row);
    scrollToBottom();
  }

  function addTerminalOutput(command, output, exitCode) {
    clearWelcomeIfNeeded();
    const row = document.createElement('div');
    row.className = 'msg-row assistant';
    const card = document.createElement('div');
    card.className = 'terminal-card';
    card.innerHTML = `
      <div class="terminal-head">
        <span>Терминал</span>
        <span>${exitCode === 0 ? 'exit 0' : `exit ${exitCode ?? '?'}`}</span>
      </div>
      <div class="terminal-body">${esc(`$ ${command || ''}\n${output || '(нет вывода)'}`)}</div>
    `;
    row.appendChild(card);
    messagesEl.appendChild(row);
    scrollToBottom();
  }

  async function loadConfig() {
    try {
      const cfg = await api('/api/config');
      const ok = cfg.has_key && cfg.api_url && cfg.model;
      $('configStatus').textContent = ok ? `API: ${cfg.provider || 'настроен'} / ${cfg.model}` : 'API не настроен';
      $('modelName').textContent = cfg.model || 'Модель не выбрана';
      // preload modal fields
      $('providerInput').value = cfg.provider || '';
      $('apiUrlInput').value = cfg.api_url || '';
      $('modelInput').value = cfg.model || '';
      // don't fill key
      return cfg;
    } catch (e) {
      $('configStatus').textContent = 'Бэкенд не запущен';
      $('modelName').textContent = 'Нет связи с бэкендом';
      return null;
    }
  }

  async function loadSessions() {
    try {
      const data = await api('/api/sessions');
      state.sessions = data.items || [];
      renderSessions();
    } catch (e) {
      // backend may not be ready
      sessionsListEl.innerHTML = `<div class="empty-note">Нет связи с бэкендом</div>`;
    }
  }

  function renderSessions() {
    sessionsListEl.innerHTML = '';
    if (!state.sessions.length) {
      sessionsListEl.innerHTML = '<div class="empty-note">Нет сессий</div>';
      return;
    }
    state.sessions.forEach((s) => {
      const item = document.createElement('div');
      item.className = `session-item ${s.id === state.sessionId ? 'active' : ''}`;
      item.innerHTML = `<div class="title" title="${esc(s.title || 'Новый чат')}">${esc(s.title || 'Новый чат')}</div><button class="del" title="Удалить">✕</button>`;
      item.querySelector('.title').addEventListener('click', () => openSession(s.id));
      item.querySelector('.del').addEventListener('click', async (e) => {
        e.stopPropagation();
        try {
          await api(`/api/sessions/${encodeURIComponent(s.id)}`, { method: 'DELETE' });
          if (state.sessionId === s.id) {
            state.sessionId = null;
            messagesEl.innerHTML = '';
            addWelcome();
            chatTitleEl.textContent = 'Новый чат';
          }
          await loadSessions();
        } catch (err) {
          toastError('Не удалось удалить сессию: ' + err.message);
        }
      });
      sessionsListEl.appendChild(item);
    });
  }

  function addWelcome() {
    messagesEl.innerHTML = `
      <div class="welcome-card">
        <div class="welcome-title">WOSB Code Desktop</div>
        <div class="welcome-text">Минималистичный локальный агент в стиле Claude Code / OpenCode. Выберите рабочую папку, настройте API-ключ и дайте задачу.</div>
        <div class="welcome-hints">
          <button class="hint" data-prompt="Покажи структуру проекта и кратко объясни, что здесь находится.">Обзор проекта</button>
          <button class="hint" data-prompt="Найди возможные ошибки в проекте и предложи исправления.">Найти ошибки</button>
          <button class="hint" data-prompt="Создай файл README.md с описанием проекта.">Создать README</button>
        </div>
      </div>`;
    bindHintButtons();
  }

  function bindHintButtons() {
    messagesEl.querySelectorAll('.hint[data-prompt]').forEach((btn) => {
      btn.addEventListener('click', () => {
        promptInput.value = btn.getAttribute('data-prompt') || '';
        promptInput.focus();
        autoResizePrompt();
      });
    });
  }

  async function openSession(id) {
    try {
      const data = await api(`/api/sessions/${encodeURIComponent(id)}`);
      const s = data.session;
      state.sessionId = s.id;
      setWorkdir(s.workdir || '');
      chatTitleEl.textContent = s.title || 'Новый чат';
      messagesEl.innerHTML = '';
      const msgs = s.messages || [];
      if (!msgs.length) addWelcome();
      for (const m of msgs) {
        if (m.role === 'user') addUserMessage(m.text || '');
        else addAssistantMessage(m.text || '');
      }
      renderSessions();
      await loadFilesForMentions();
      scrollToBottom();
    } catch (e) {
      toastError('Не удалось открыть сессию: ' + e.message);
    }
  }

  async function createSession() {
    try {
      const data = await api('/api/sessions', { method: 'POST', body: JSON.stringify({ workdir: state.workdir || undefined }) });
      state.sessionId = data.session.id;
      chatTitleEl.textContent = data.session.title || 'Новый чат';
      setWorkdir(data.session.workdir || state.workdir);
      messagesEl.innerHTML = '';
      addWelcome();
      await loadSessions();
      await loadFilesForMentions();
    } catch (e) {
      toastError('Не удалось создать сессию: ' + e.message);
    }
  }

  async function loadFilesForMentions() {
    if (!state.sessionId) { state.files = []; return; }
    try {
      const data = await api(`/api/sessions/${encodeURIComponent(state.sessionId)}/files`);
      state.files = data.items || [];
    } catch {
      state.files = [];
    }
  }

  function autoResizePrompt() {
    promptInput.style.height = 'auto';
    promptInput.style.height = Math.min(promptInput.scrollHeight, 180) + 'px';
  }

  function getMentionContext() {
    const val = promptInput.value;
    const pos = promptInput.selectionStart || 0;
    const left = val.slice(0, pos);
    const m = left.match(/(^|\s)@([^\s@]*)$/);
    if (!m) return null;
    return { query: m[2] || '', start: pos - (m[2] || '').length - 1, end: pos };
  }

  function renderMentionPopover() {
    const ctx = getMentionContext();
    if (!ctx || !state.files.length) {
      mentionPopover.style.display = 'none';
      mentionPopover.innerHTML = '';
      return;
    }
    const q = ctx.query.toLowerCase();
    const items = state.files.filter((f) => f.toLowerCase().includes(q)).slice(0, 12);
    if (!items.length) {
      mentionPopover.style.display = 'block';
      mentionPopover.innerHTML = '<div class="mention-empty">Файлы не найдены</div>';
      return;
    }
    mentionPopover.style.display = 'block';
    mentionPopover.innerHTML = items.map((f, i) => `<div class="mention-item ${i === 0 ? 'active' : ''}" data-file="${esc(f)}">${esc(f)}</div>`).join('');
    mentionPopover.querySelectorAll('.mention-item').forEach((el) => {
      el.addEventListener('mousedown', (e) => {
        e.preventDefault(); // keep focus
        insertMention(el.getAttribute('data-file') || '');
      });
    });
  }

  function insertMention(file) {
    const ctx = getMentionContext();
    if (!ctx) return;
    const val = promptInput.value;
    const before = val.slice(0, ctx.start);
    const after = val.slice(ctx.end);
    const insert = '@' + file + ' ';
    promptInput.value = before + insert + after;
    const newPos = (before + insert).length;
    promptInput.setSelectionRange(newPos, newPos);
    mentionPopover.style.display = 'none';
    autoResizePrompt();
    promptInput.focus();
  }

  async function sendMessage() {
    const text = promptInput.value.trim();
    if (!text || state.busy) return;
    if (!state.sessionId) {
      await createSession();
      if (!state.sessionId) return;
    }
    const cfg = await loadConfig();
    if (!cfg || !cfg.has_key || !cfg.api_url || !cfg.model) {
      openSettings();
      addSystemMessage('Сначала настройте API-ключ и модель в настройках.');
      return;
    }

    addUserMessage(text);
    promptInput.value = '';
    autoResizePrompt();
    mentionPopover.style.display = 'none';
    setBusy(true);
    setStep(0, 40);

    let toolCards = new Map(); // key by step+tool index
    let lastToolCard = null;

    try {
      const data = await api('/api/chat', {
        method: 'POST',
        body: JSON.stringify({ session_id: state.sessionId, message: text, auto_mode: state.autoMode }),
      });
      state.activeJobId = data.job_id;
      await pollJob(state.activeJobId, toolCards, () => lastToolCard, (v) => { lastToolCard = v; });
      await loadSessions(); // title may update
      await loadFilesForMentions();
    } catch (e) {
      toastError('Ошибка: ' + e.message);
    } finally {
      setBusy(false);
      state.activeJobId = null;
      setStep(0, 40);
      promptInput.focus();
    }
  }

  async function pollJob(jobId, toolCards, getLast, setLast) {
    while (true) {
      let data;
      try {
        data = await api(`/api/jobs/${encodeURIComponent(jobId)}`);
      } catch (e) {
        // transient network issue
        await new Promise(r => setTimeout(r, 800));
        continue;
      }
      const events = data.events || [];
      for (const ev of events) handleEvent(ev, toolCards, getLast, setLast);
      if (data.done) return;
      await new Promise(r => setTimeout(r, 700));
    }
  }

  function handleEvent(ev, toolCards, getLast, setLast) {
    switch (ev.type) {
      case 'status':
        setStep(ev.step || 0, ev.max_steps || 40);
        if (ev.message) {
          // show lightweight status as tool-like line only when no active card
          // (avoid chat spam)
        }
        break;
      case 'tool_call': {
        const t = ev.tool;
        const title = toolTitle(t, ev.params || {}, ev.description || {});
        const detail = toolDetail(t, ev.params || {});
        const { card } = makeToolCard({ title, detail, status: 'running', meta: `шаг ${ev.step || ''}` });
        setLast(card);
        toolCards.set(`${ev.step}:${t}:${toolCards.size}`, card);
        break;
      }
      case 'tool_result': {
        const card = getLast();
        if (card) {
          updateToolCard(card, { status: ev.ok ? 'ok' : 'fail', detailAppend: `\n\n---\nРезультат:\n${ev.result || ''}` });
          // Special rendering for run_cmd and file diffs
          if (ev.tool === 'run_cmd' && ev.meta) {
            addTerminalOutput(ev?.meta?.command || (ev.params?.command || ''), ev.meta.output || ev.result || '', ev.meta.exit_code);
          }
          if ((ev.tool === 'write_file' || ev.tool === 'edit_file') && ev.meta && ev.meta.old !== undefined && ev.meta.new !== undefined) {
            const body = card.querySelector('.tool-body');
            if (body) appendDiffCard(body, `Diff: ${ev.meta.path || ''}`, ev.meta.old || '', ev.meta.new || '');
            card.classList.add('expanded');
          }
        } else {
          addSystemMessage(ev.result || 'Результат инструмента');
        }
        break;
      }
      case 'confirm_request':
        addConfirmCard(ev);
        break;
      case 'assistant_message':
        addAssistantMessage(ev.text || '');
        break;
      case 'error':
        addAssistantMessage(ev.message || 'Ошибка', true);
        break;
      case 'done':
        setStep(state.maxSteps, state.maxSteps);
        setTimeout(() => setStep(0, 40), 800);
        break;
      default:
        break;
    }
  }

  function toolTitle(tool, params, desc) {
    const p = params || {};
    switch (tool) {
      case 'read_file': return `Читаю файл ${p.path || ''}`;
      case 'list_files': return `Смотрю список файлов ${p.path || '.'}`;
      case 'list_dir': return `Открываю папку ${p.path || '.'}`;
      case 'tree': return `Строю дерево проекта ${p.path || '.'}`;
      case 'search_text': return `Ищу по проекту: ${p.query || ''}`;
      case 'search_files': return `Ищу по проекту: ${p.pattern || ''}`;
      case 'write_file': return `Записываю файл ${p.path || ''}`;
      case 'edit_file': return `Изменяю файл ${p.path || ''}`;
      case 'delete_file': return `Удаляю ${p.path || ''}`;
      case 'make_dir':
      case 'create_folder': return `Создаю папку ${p.path || ''}`;
      case 'run_cmd': return `Выполняю команду`;
      case 'finish': return 'Завершаю задачу';
      default: return desc.title || tool;
    }
  }

  function toolDetail(tool, params) {
    const p = params || {};
    if (tool === 'run_cmd') return `$ ${p.command || ''}`;
    if (tool === 'write_file') return `Путь: ${p.path || ''}\n\nСодержимое (предпросмотр):\n${(p.content || '').slice(0, 3000)}`;
    if (tool === 'edit_file') {
      const oldStr = p.old_string !== undefined ? p.old_string : (p.search || '');
      const newStr = p.new_string !== undefined ? p.new_string : (p.replace || '');
      return `Путь: ${p.path || ''}\n\nБыло:\n${oldStr.slice(0, 1500)}\n\nСтало:\n${newStr.slice(0, 1500)}`;
    }
    if (tool === 'search_files') return `Шаблон: ${p.pattern || ''}\nПуть: ${p.path || '.'}\nGlob: ${p.glob || '*'}`;
    if (tool === 'tree') return `Путь: ${p.path || '.'}\nГлубина: ${p.max_depth || 3}`;
    if (tool === 'delete_file') return `Путь: ${p.path || ''}\nRecursive: ${p.recursive ? 'да' : 'нет'}`;
    return Object.keys(p).map((k) => `${k}: ${typeof p[k] === 'string' ? p[k] : JSON.stringify(p[k])}`).join('\n');
  }

  // Settings modal
  function openSettings() { $('settingsModal').classList.add('open'); }
  function closeSettings() { $('settingsModal').classList.remove('open'); $('detectStatus').textContent = ''; }

  async function saveSettings() {
    const payload = {
      api_key: $('apiKeyInput').value.trim(),
      provider: $('providerInput').value.trim(),
      api_url: $('apiUrlInput').value.trim(),
      model: $('modelInput').value.trim(),
    };
    try {
      $('saveSettingsBtn').disabled = true;
      const res = await api('/api/config', { method: 'POST', body: JSON.stringify(payload) });
      $('apiKeyInput').value = '';
      await loadConfig();
      closeSettings();
      addSystemMessage(`Настройки сохранены. Провайдер: ${res.provider || '—'}, модель: ${res.model || '—'}`);
    } catch (e) {
      $('detectStatus').textContent = 'Ошибка: ' + e.message;
    } finally {
      $('saveSettingsBtn').disabled = false;
    }
  }

  async function detectProvider() {
    const key = $('apiKeyInput').value.trim();
    if (!key) { $('detectStatus').textContent = 'Сначала вставьте API ключ.'; return; }
    $('detectStatus').textContent = 'Определяю провайдера...';
    try {
      const res = await api('/api/detect_provider', { method: 'POST', body: JSON.stringify({ api_key: key }) });
      if (res.provider) $('providerInput').value = res.provider;
      if (res.api_url) $('apiUrlInput').value = res.api_url;
      if (res.model && !$('modelInput').value.trim()) $('modelInput').value = res.model;
      $('detectStatus').textContent = res.provider ? `Найдено: ${res.provider}` : 'Не удалось определить автоматически. Заполните URL и модель вручную.';
    } catch (e) {
      $('detectStatus').textContent = 'Ошибка: ' + e.message;
    }
  }

  async function pickFolder() {
    try {
      const folder = await window.wosbDesktop.selectFolder();
      if (!folder) return;
      setWorkdir(folder);
      if (state.sessionId) {
        await api(`/api/sessions/${encodeURIComponent(state.sessionId)}/set_workdir`, {
          method: 'POST', body: JSON.stringify({ workdir: folder })
        });
        await loadSessions();
        await loadFilesForMentions();
        addSystemMessage(`Рабочая папка изменена: ${folder}`);
      } else {
        // create a session bound to this folder
        const data = await api('/api/sessions', { method: 'POST', body: JSON.stringify({ workdir: folder }) });
        state.sessionId = data.session.id;
        chatTitleEl.textContent = data.session.title || 'Новый чат';
        await loadSessions();
        await loadFilesForMentions();
        addSystemMessage(`Рабочая папка выбрана: ${folder}`);
      }
    } catch (e) {
      toastError('Не удалось выбрать папку: ' + e.message);
    }
  }

  async function undoLast() {
    if (!state.sessionId) { addSystemMessage('Нет активной сессии.'); return; }
    try {
      const res = await api(`/api/sessions/${encodeURIComponent(state.sessionId)}/undo`, { method: 'POST', body: JSON.stringify({}) });
      addSystemMessage(res.message || 'Откат выполнен.');
    } catch (e) {
      addSystemMessage('Откат: ' + e.message);
    }
  }

  function bindEvents() {
    $('settingsBtn').addEventListener('click', openSettings);
    $('closeSettingsBtn').addEventListener('click', closeSettings);
    $('cancelSettingsBtn').addEventListener('click', closeSettings);
    $('saveSettingsBtn').addEventListener('click', saveSettings);
    $('detectProviderBtn').addEventListener('click', detectProvider);
    $('settingsModal').addEventListener('click', (e) => { if (e.target.id === 'settingsModal') closeSettings(); });

    $('newChatBtn').addEventListener('click', createSession);
    $('chooseFolderBtn').addEventListener('click', pickFolder);
    $('undoBtn').addEventListener('click', undoLast);

    sendBtn.addEventListener('click', sendMessage);
    promptInput.addEventListener('input', () => { autoResizePrompt(); renderMentionPopover(); });
    promptInput.addEventListener('keydown', (e) => {
      if (e.key === 'Enter' && !e.shiftKey) {
        e.preventDefault();
        sendMessage();
      }
      if (e.key === 'Escape') {
        mentionPopover.style.display = 'none';
      }
    });
    promptInput.addEventListener('click', renderMentionPopover);
    promptInput.addEventListener('blur', () => setTimeout(() => { mentionPopover.style.display = 'none'; }, 150));

    $('autoModeToggle').addEventListener('change', (e) => {
      state.autoMode = e.target.checked;
      $('modeLabel').textContent = state.autoMode ? 'Авто-режим (YOLO)' : 'С подтверждением';
      addSystemMessage(state.autoMode ? 'Авто-режим включён: действия будут выполняться без подтверждения в этой сессии.' : 'Авто-режим выключен: опасные действия требуют подтверждения.');
    });

    // --- MISTER WOSB: привязка к событиям чата ---
    // Глобальный API маскота уже доступен через window.setWosbMascotState
    // (подключён в index.html). Привязываем его к событиям интерфейса.
    function bindMascot() {
      // Старт чата / открытие сессии — приветствие
      window.addEventListener('wosb-chat-open', () => {
        if (typeof window.setWosbMascotState === 'function') {
          window.setWosbMascotState('privet');
        }
      });

      // Отправка сообщения — генерация ответа (kodit)
      const origSendMessage = sendMessage;
      window.sendMessage = function () {
        if (typeof window.setWosbMascotState === 'function') {
          window.setWosbMascotState('kodit');
        }
        return origSendMessage.apply(this, arguments);
      };

      // Ошибка сети / API — ne_sumel
      const origToastError = toastError;
      window.toastError = function (msg) {
        if (typeof window.setWosbMascotState === 'function') {
          window.setWosbMascotState('ne_sumel');
        }
        return origToastError.apply(this, arguments);
      };

      // Пустой ввод (Enter без текста) — ругается
      const origPromptKeydown = promptInput.onkeydown;
      promptInput.onkeydown = function (e) {
        if (e.key === 'Enter' && !e.shiftKey && !this.value.trim()) {
          if (typeof window.setWosbMascotState === 'function') {
            window.setWosbMascotState('rugaetsya');
          }
        }
        if (typeof origPromptKeydown === 'function') {
          origPromptKeydown.apply(this, arguments);
        }
      };

      // Успешное завершение задачи — ispravil
      const origHandleDone = handleEvent;
      window.handleEvent = function (ev, toolCards, getLast, setLast) {
        if (ev.type === 'done') {
          if (typeof window.setWosbMascotState === 'function') {
            window.setWosbMascotState('ispravil');
          }
        }
        return origHandleDone.apply(this, arguments);
      };
    }

    // sidebar toggle (desktop)
    $('toggleSidebarBtn').addEventListener('click', () => {
      const sb = $('sidebar');
      const showBtn = $('showSidebarBtn');
      sb.classList.toggle('collapsed');
      showBtn.style.display = sb.classList.contains('collapsed') ? 'inline-flex' : 'none';
    });
    $('showSidebarBtn').addEventListener('click', () => {
      $('sidebar').classList.remove('collapsed');
      $('showSidebarBtn').style.display = 'none';
    });

    bindMascot();

    bindHintButtons();
  }

  async function init() {
    bindEvents();
    autoResizePrompt();
    setStep(0, 40);
    setWorkdir('');
    await loadConfig();
    await loadSessions();
    if (state.sessions.length) {
      await openSession(state.sessions[0].id);
    } else {
      addWelcome();
    }
  }

  window.addEventListener('DOMContentLoaded', init);
})();
