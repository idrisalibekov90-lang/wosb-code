// ============================================================================
// wosb_mascot_autohook.js — автоматическая привязка MISTER WOSB к чату WOSB AI.
//
// Подключать ПОСЛЕ wosb_mascot.js:
//   <script src="wosb_mascot.js"></script>
//   <script src="wosb_mascot_autohook.js"></script>
//
// Что делает:
//   • Перехватывает fetch/XHR к чат-API → kodit (бегает вдоль линии) на время
//     запроса и стрима, ispravil при успешном завершении, ne_sumel при ошибке.
//   • Пустой Enter/отправка → rugaetsya (сердито дрожит).
//   • Ничего не ломает: оригинальные fetch/XHR вызываются как обычно, тело
//     ответа читается только через clone().
//
// Если на сайте свой способ отправки (WebSocket/SSE), можно управлять вручную:
//   window.WosbMascotTrack.onSending();
//   window.WosbMascotTrack.onResponseReceived();
//   window.WosbMascotTrack.onNetworkError();
//   window.WosbMascotTrack.onInputError();
// ============================================================================

(function () {
  'use strict';

  if (window.__WOSB_MASCOT_AUTOHOOK__) return;
  window.__WOSB_MASCOT_AUTOHOOK__ = true;

  function track() { return window.WosbMascotTrack; }
  function call(name) {
    var t = track();
    if (t && typeof t[name] === 'function') {
      try { t[name](); } catch (e) { /* виджет ещё не готов — не мешаем сайту */ }
    }
  }

  var busy = false;

  function beginThinking() {
    busy = true;
    call('onSending');            // kodit: бегает с лупой
  }
  function thinkDone() {
    if (!busy) return;
    busy = false;
    call('onResponseReceived');   // ispravil: подскок, через 3с → privet
  }
  function thinkFailed() {
    if (!busy) return;
    busy = false;
    call('onNetworkError');       // ne_sumel: грустно замирает
  }

  // ---- Определяем, является ли запрос чат-запросом к нейросети -------------
  function looksLikeChatBody(body) {
    if (typeof body !== 'string') return false;
    // Типичные JSON-тела: {"model":...,"messages":[...]} / {"prompt":...}
    return /"(messages|model|prompt|query|input|content)"\s*:/.test(body);
  }

  function looksLikeChatUrl(url, body) {
    if (looksLikeChatBody(body)) return true;
    url = String(url || '');
    // Статика и служебные запросы — не трогаем.
    if (/\.(js|mjs|css|png|jpe?g|gif|svg|webp|woff2?|ttf|otf|ico|map)(\?|#|$)/i.test(url)) return false;
    if (/(mascot|analytics|telemetry|sentry|metrics|heartbeat)/i.test(url)) return false;
    // Явные чат-эндпоинты: /api/v1/chat/completions, /v1/chat/completions,
    // /api/send_message, /api/chats и любые другие POST /api/... запросы.
    return /(chat|complet|conversation|assistant|ask|generate|stream|openai|api\/v1|send[_-]?message|api\/)/i.test(url);
  }

  // ---- fetch ---------------------------------------------------------------
  var origFetch = window.fetch;
  if (typeof origFetch === 'function') {
    window.fetch = function (input, init) {
      var url = (typeof input === 'string') ? input : ((input && input.url) || '');
      var method = ((init && init.method) || (input && input.method) || 'GET').toUpperCase();
      var body = init && init.body;
      var isChat = method !== 'GET' && looksLikeChatUrl(url, body);

      var promise = origFetch.apply(this, arguments);
      if (!isChat) return promise;

      beginThinking();
      promise.then(function (res) {
        if (!res || !res.ok) { thinkFailed(); return; }
        // Читаем КОПИЮ тела, чтобы узнать момент окончания стрима.
        try {
          var clone = res.clone();
          if (clone.body && typeof clone.body.getReader === 'function') {
            var reader = clone.body.getReader();
            (function pump() {
              reader.read().then(function (r) {
                if (r.done) thinkDone();
                else pump();
              }, function () { thinkDone(); });
            })();
          } else {
            thinkDone();
          }
        } catch (e) {
          thinkDone();
        }
      }, function () {
        thinkFailed();
      });

      return promise;
    };
  }

  // ---- XMLHttpRequest ------------------------------------------------------
  var XHR = window.XMLHttpRequest;
  if (XHR && XHR.prototype) {
    var origOpen = XHR.prototype.open;
    var origSend = XHR.prototype.send;

    XHR.prototype.open = function (method, url) {
      this.__wosbMethod = String(method || 'GET').toUpperCase();
      this.__wosbUrl = url;
      return origOpen.apply(this, arguments);
    };

    XHR.prototype.send = function (body) {
      var isChat = this.__wosbMethod !== 'GET' && looksLikeChatUrl(this.__wosbUrl, body);
      if (isChat) {
        var self = this;
        beginThinking();
        this.addEventListener('loadend', function () {
          if (self.status >= 200 && self.status < 400) thinkDone();
          else thinkFailed();
        });
      }
      return origSend.apply(this, arguments);
    };
  }

  // ---- Пустой ввод / ругань ------------------------------------------------
  function findInput() {
    return document.querySelector('textarea[placeholder*="Напишите сообщение"]')
        || document.querySelector('input[placeholder*="Напишите сообщение"]')
        || document.querySelector('textarea[placeholder*="сообщени" i]')
        || document.querySelector('textarea');
  }

  document.addEventListener('keydown', function (e) {
    if (e.key !== 'Enter' || e.shiftKey || e.isComposing || e.ctrlKey || e.metaKey) return;
    var t = e.target;
    if (!t || (t.tagName !== 'TEXTAREA' && t.tagName !== 'INPUT')) return;
    if (!String(t.value || '').trim()) {
      e.preventDefault();
      call('onInputError');       // rugaetsya
    }
    // Непустой Enter не трогаем: запрос поймает перехват fetch/XHR.
  }, true);

  document.addEventListener('click', function (e) {
    var btn = e.target && e.target.closest ? e.target.closest('button') : null;
    if (!btn) return;
    var label = ((btn.textContent || '') + ' ' + (btn.getAttribute('aria-label') || '')).toLowerCase();
    var looksSend = /отправ|send/.test(label) ||
      (btn.type === 'submit' && btn.closest('form') &&
       btn.closest('form').querySelector('textarea, input[type="text"]'));
    if (!looksSend) return;
    var input = findInput();
    if (input && !String(input.value || '').trim()) {
      call('onInputError');       // rugaetsya
    }
  }, true);

  // ---- Старт: чат открыт → privet, стоит справа над полем ввода ------------
  function boot() {
    if (window.WosbMascotTrack) {
      window.WosbMascotTrack.onChatOpen();
    } else {
      setTimeout(boot, 50);
    }
  }
  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', boot);
  } else {
    boot();
  }
})();
