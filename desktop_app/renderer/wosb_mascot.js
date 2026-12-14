// ============================================================================
// wosb_mascot.js — автономный виджет маскота MISTER WOSB для сайта WOSB AI.
// Полностью изолирован через Shadow DOM. 5 эмоций: privet, kodit, ispravil,
// ne_sumel, rugaetsya. Умеет «бегать» вдоль линии над полем ввода чата.
//
// Отключить авто-создание дорожки (например, в pywebview CLI):
//   window.WOSB_MASCOT_NO_AUTO = true;  // ДО подключения этого скрипта
// ============================================================================

(function () {
  'use strict';

  const WIDGET_CLASS = 'mister-wosb-widget';
  const CONTAINER_ID = 'wosb-mascot-box';
  const STATE_ATTR = 'data-wosb-state';

  // Все 5 состояний.
  const STATES = {
    privet:   { label: 'Привет, я MISTER WOSB!', color: '#4caf50', eyes: 'vertical',     magnifier: false, sweat: false },
    kodit:    { label: 'Думаю и собираю ответ…', color: '#ffffff', eyes: 'right',         magnifier: true,  sweat: false },
    ispravil: { label: 'Готово!',                color: '#4caf50', eyes: 'caret',         magnifier: false, sweat: false },
    ne_sumel: { label: 'Упс, тут я бессилен…',   color: '#ffffff', eyes: 'square-right',  magnifier: false, sweat: true  },
    rugaetsya:{ label: 'Спокойно, уже чиню!',    color: '#f44336', eyes: 'angry',         magnifier: false, sweat: false },
  };

  // CSS — жёстко изолирован внутри Shadow DOM.
  const CSS = `
    :host {
      display: inline-block;
      width: 340px;
      height: 320px;
      position: relative;
      font-family: 'Courier New', monospace;
      background: transparent;
    }

    /* Компактный режим (угол) */
    :host(.compact) { width: 140px; height: 130px; }
    :host(.compact) .mw-stage { top: 6px; left: 50%; width: 130px; height: 115px; }
    :host(.compact) svg { width: 130px; height: 115px; }
    :host(.compact) .mw-label { bottom: -22px; font-size: 12px; }

    /* Режим дорожки над полем ввода */
    :host(.track) {
      width: 100px;
      height: 75px;
      overflow: visible;
    }
    :host(.track) .mw-bg { display: none; }
    :host(.track) .mw-stage {
      top: auto;
      left: 0;
      bottom: 0;
      transform: none;
      width: 100px;
      height: 88px;
      overflow: visible;
    }
    :host(.track) svg { width: 100px; height: 88px; }
    :host(.track) .mw-label { display: none; }

    :host([hidden]) { display: none !important; }

    .mw-bg { position: absolute; inset: 0; background: #121212; border-radius: 12px; z-index: 0; }

    .mw-stage {
      position: absolute;
      top: 20px; left: 50%;
      transform: translateX(-50%);
      width: 320px; height: 280px;
      z-index: 1;
    }

    .mw-mascot {
      width: 320px; height: 250px;
      cursor: pointer;
      transform-origin: center;
      transition: transform 0.2s ease-out;
    }
    .mw-mascot:hover { transform: rotate(2deg); }

    .mw-label {
      position: absolute;
      bottom: -34px; left: 50%;
      transform: translateX(-50%);
      font-size: 16px; font-weight: bold;
      pointer-events: none;
      text-shadow: 0 0 4px rgba(0,0,0,0.6);
      white-space: nowrap;
    }

    :host([data-wosb-state="privet"])   .mw-label { color: #4caf50; text-shadow: 0 0 5px rgba(76,175,80,0.5); }
    :host([data-wosb-state="ispravil"]) .mw-label { color: #4caf50; text-shadow: 0 0 5px rgba(76,175,80,0.5); }
    :host([data-wosb-state="kodit"])    .mw-label { color: #ffffff; text-shadow: 1px 1px 2px rgba(0,0,0,0.5); }
    :host([data-wosb-state="ne_sumel"]) .mw-label { color: #ffffff; text-shadow: 1px 1px 2px rgba(0,0,0,0.5); }
    :host([data-wosb-state="rugaetsya"]).mw-label { color: #f44336; text-shadow: 0 0 5px rgba(244,67,54,0.5); }

    :host([data-wosb-state="ne_sumel"]) .mw-bg { background: #1a1a1a; }

    svg { width: 320px; height: 250px; overflow: visible; display: block; }

    /* Руки */
    .mw-arm { fill: #E87A00; stroke: #000; stroke-width: 4; }
    .mw-arm-left { transform-origin: top center; transform-box: fill-box; }
    .mw-arm-right { transform-origin: top center; transform-box: fill-box; }

    /* Ножки */
    .mw-leg { fill: #E87A00; stroke: #000; stroke-width: 4; transform-origin: top center; transform-box: fill-box; }
    .mw-leg-1 { x: 65;  y: 170; width: 22; height: 48; }
    .mw-leg-2 { x: 120; y: 170; width: 22; height: 48; }
    .mw-leg-3 { x: 178; y: 170; width: 22; height: 48; }
    .mw-leg-4 { x: 233; y: 170; width: 22; height: 48; }

    /* Корпус */
    .mw-body { fill: #E87A00; stroke: #000; stroke-width: 4; }
    .mw-body-inner { fill: none; stroke: #000; stroke-width: 3; }

    /* Табличка */
    .mw-badge-text { fill: #000; font-family: monospace, sans-serif; font-weight: 900; font-size: 16px; text-anchor: middle; user-select: none; }

    /* Глаза */
    .mw-eye-vert { fill: #000; }
    .mw-eye-caret { stroke: #000; stroke-width: 6; fill: none; }
    .mw-eye-square { fill: #000; rx: 2; ry: 2; }
    .mw-eye-angry { fill: none; stroke: #000; stroke-width: 6; font-family: Arial, sans-serif; font-size: 42px; font-weight: bold; }

    /* Лупа (kodit) — поверх тела */
    .mw-magnifier { fill: #e0e0e0; stroke: #888; stroke-width: 3; }
    .mw-magnifier-handle { fill: none; stroke: #555; stroke-width: 4; stroke-linecap: round; }

    /* Пот (ne_sumel) */
    .mw-sweat-drop { fill: #2B65EC; }

    /* ==================== АНИМАЦИИ ==================== */
    @keyframes mw-jump-joy {
      0%,100% { transform: translateY(0) scale(1); }
      20% { transform: translateY(-50px) scale(1.1,0.9); }
      40% { transform: translateY(0) scale(0.9,1.1); }
      60% { transform: translateY(-25px) scale(1.05,0.95); }
      80% { transform: translateY(0) scale(0.98,1.02); }
    }
    @keyframes mw-pulse-green {
      0%,100% { box-shadow: 0 0 20px rgba(76,175,80,0.4); }
      50% { box-shadow: 0 0 40px rgba(76,175,80,0.8); }
    }
    @keyframes mw-breathe-stress {
      0%,100% { transform: scale(1); }
      50% { transform: scale(1.02,0.98); }
    }
    @keyframes mw-tag-sway {
      0%,100% { transform: translateY(0) rotate(0deg); }
      25% { transform: translateY(-2px) rotate(-1deg); }
      75% { transform: translateY(2px) rotate(1deg); }
    }
    @keyframes mw-drip-sweat {
      0%,60% { opacity: 0; transform: translateY(0); }
      65% { opacity: 1; transform: translateY(0); }
      100% { opacity: 0; transform: translateY(30px); }
    }
    @keyframes mw-sway-guilty {
      0%,100% { transform: translateX(0); }
      25% { transform: translateX(-10px); }
      75% { transform: translateX(10px); }
    }
    @keyframes mw-arm-guilty {
      0%,100% { transform: rotate(0deg); }
      50% { transform: rotate(20deg); }
    }
    @keyframes mw-leg-bend {
      0%,100% { transform: scaleY(1); }
      50% { transform: scaleY(0.8); }
    }
    @keyframes mw-stress-shake {
      0% { transform: translateX(0); }
      25% { transform: translateX(-2px); }
      50% { transform: translateX(2px); }
      75% { transform: translateX(-2px); }
      100% { transform: translateX(0); }
    }
    @keyframes mw-tag-shake {
      0%,100% { transform: translateY(0) rotate(0deg); }
      25% { transform: translateY(-1px) rotate(-2deg); }
      50% { transform: translateY(1px) rotate(2deg); }
      75% { transform: translateY(-1px) rotate(-2deg); }
    }
    @keyframes mw-arm-panic {
      0%,100% { transform: rotate(0deg); }
      50% { transform: rotate(30deg); }
    }
    @keyframes mw-leg-run {
      0%,100% { transform: scaleY(1); }
      50% { transform: scaleY(0.7); }
    }
    @keyframes mw-breathe {
      0%,100% { transform: scale(1); }
      100% { transform: scale(1.04,0.96); }
    }
    @keyframes mw-kodit-walk {
      0%,100% { transform: translateX(-4px); }
      50%     { transform: translateX(4px); }
    }
    @keyframes mw-idle-sway {
      0%,100% { transform: translateX(0); }
      50%     { transform: translateX(-4px); }
    }
    /* Дорожка: переступание ножками при беге */
    @keyframes mw-track-bob {
      0%,100% { transform: translateY(0); }
      50%     { transform: translateY(-4px); }
    }
    /* Дорожка: плавный ПЛОСКИЙ бег «туда-сюда» — только по горизонтали,
       строго в границах дорожки (от правого края left: calc(100% - 100px)
       до левого left: 0), без scaleX/rotate/сплющивания.
       Сама анимация применяется к контейнеру-бегуну через Web Animations API
       (см. onSending), чтобы 100% считались от ширины дорожки, а не от хоста. */
    @keyframes mw-track-run {
      0%   { left: calc(100% - 100px); }
      100% { left: 0px; }
    }
    /* Дорожка: одиночный радостный подскок */
    @keyframes mw-jump-once {
      0%   { transform: translateY(0) scale(1); }
      30%  { transform: translateY(-22px) scale(1.08,0.92); }
      55%  { transform: translateY(0) scale(0.94,1.06); }
      75%  { transform: translateY(-8px) scale(1.02,0.98); }
      100% { transform: translateY(0) scale(1); }
    }

    /* ==================== АНИМАЦИИ ПО СОСТОЯНИЯМ ==================== */
    :host([data-wosb-state="privet"]) .mw-mascot { animation: mw-jump-joy 1.5s ease-in-out infinite; }
    :host([data-wosb-state="privet"]) .mw-body { animation: mw-pulse-green 2s infinite; }

    :host([data-wosb-state="ispravil"]) .mw-mascot { animation: mw-jump-joy 1.5s ease-in-out infinite; }
    :host([data-wosb-state="ispravil"]) .mw-body { animation: mw-pulse-green 2s infinite; }

    :host([data-wosb-state="kodit"]) .mw-mascot { animation: mw-kodit-walk 1.2s ease-in-out infinite; }
    :host([data-wosb-state="kodit"]) .mw-body { animation: mw-breathe-stress 3s ease-in-out infinite; }
    :host([data-wosb-state="kodit"]) .mw-badge { animation: mw-tag-sway 3s ease-in-out infinite; }

    :host([data-wosb-state="ne_sumel"]) .mw-mascot { animation: mw-sway-guilty 2s ease-in-out infinite; }
    :host([data-wosb-state="ne_sumel"]) .mw-body { animation: mw-breathe-stress 3s ease-in-out infinite; }
    :host([data-wosb-state="ne_sumel"]) .mw-badge { animation: mw-tag-sway 3s ease-in-out infinite; }
    :host([data-wosb-state="ne_sumel"]) .mw-arm-left  { animation: mw-arm-guilty 2s ease-in-out infinite; }
    :host([data-wosb-state="ne_sumel"]) .mw-arm-right { animation: mw-arm-guilty 2s ease-in-out infinite; animation-delay: 0.5s; }
    :host([data-wosb-state="ne_sumel"]) .mw-leg { animation: mw-leg-bend 2s ease-in-out infinite; }
    :host([data-wosb-state="ne_sumel"]) .mw-leg-1 { animation-delay: 0s; }
    :host([data-wosb-state="ne_sumel"]) .mw-leg-2 { animation-delay: 0.5s; }
    :host([data-wosb-state="ne_sumel"]) .mw-leg-3 { animation-delay: 1s; }
    :host([data-wosb-state="ne_sumel"]) .mw-leg-4 { animation-delay: 1.5s; }
    .mw-sweat { animation: mw-drip-sweat 2s infinite; }

    :host([data-wosb-state="rugaetsya"]) .mw-mascot { animation: mw-stress-shake 0.08s infinite; }
    :host([data-wosb-state="rugaetsya"]) .mw-body { animation: mw-breathe 0.6s ease-in-out infinite alternate; }
    :host([data-wosb-state="rugaetsya"]) .mw-badge { animation: mw-tag-shake 0.1s infinite; }
    :host([data-wosb-state="rugaetsya"]) .mw-arm-left  { animation: mw-arm-panic 0.1s infinite; }
    :host([data-wosb-state="rugaetsya"]) .mw-arm-right { animation: mw-arm-panic 0.1s infinite; animation-delay: 0.05s; }
    :host([data-wosb-state="rugaetsya"]) .mw-leg { animation: mw-leg-run 0.1s infinite; }
    :host([data-wosb-state="rugaetsya"]) .mw-leg-1 { animation-delay: 0s; }
    :host([data-wosb-state="rugaetsya"]) .mw-leg-2 { animation-delay: 0.02s; }
    :host([data-wosb-state="rugaetsya"]) .mw-leg-3 { animation-delay: 0.04s; }
    :host([data-wosb-state="rugaetsya"]) .mw-leg-4 { animation-delay: 0.06s; }

    /* ==================== ДОРОЖКА (track) ПОВЕДЕНИЕ ==================== */
    /* privet на дорожке — лёгкое покачивание на месте (без прыжков) */
    :host(.track[data-wosb-state="privet"]) .mw-mascot { animation: mw-idle-sway 2.5s ease-in-out infinite !important; }
    :host(.track[data-wosb-state="privet"]) .mw-body { animation: none !important; }
    /* kodit на дорожке — плавный бег от правого края поля ввода до левого и обратно.
       Позицией управляет onSending() через Web Animations API (анимация на .mw-runner),
       CSS-правило на .mw-stage не используется, чтобы не сплющивать и не гнать за край. */
    :host(.track[data-wosb-state="kodit"]) .mw-mascot { animation: mw-track-bob 0.45s ease-in-out infinite !important; }
    /* ispravil на дорожке — стоит, подскок запускается классом .jumping */
    :host(.track[data-wosb-state="ispravil"]) .mw-mascot { animation: none !important; }
    :host(.track[data-wosb-state="ispravil"]) .mw-body { animation: none !important; }
    :host(.track[data-wosb-state="ispravil"].jumping) .mw-mascot { animation: mw-jump-once 0.75s ease-out 1 !important; }
    /* ne_sumel на дорожке — грустно замирает */
    :host(.track[data-wosb-state="ne_sumel"]) .mw-mascot { animation: none !important; }
    /* rugaetsya на дорожке — дрожит на месте */
    :host(.track[data-wosb-state="rugaetsya"]) .mw-mascot { animation: mw-stress-shake 0.08s infinite !important; }

    /* Обычный (idle) покачивание в компактном режиме */
    :host(.compact:not([data-wosb-state="kodit"]):not([data-wosb-state="rugaetsya"]):not([data-wosb-state="ne_sumel"])) .mw-mascot {
      animation: mw-idle-sway 2.5s ease-in-out infinite;
    }
  `;

  // SVG-разметка маскота
  function buildSVG(state) {
    const s = STATES[state];
    const hasSweat = s.sweat;
    const hasMagnifier = s.magnifier;

    const armLeft = `<rect class="mw-arm mw-arm-left" x="15" y="125" width="35" height="22"/>`;
    const armRight = `<rect class="mw-arm mw-arm-right" x="270" y="125" width="35" height="22"/>`;

    // Вторая ножка слева — приклеена к низу тела (y=170), в kodit короче (height=18)
    let leg2Y = '170';
    let leg2H = '48';
    if (state === 'kodit') {
      leg2Y = '170';
      leg2H = '18';
    }
    const legs = `
      <rect class="mw-leg mw-leg-1" x="65" y="170" width="22" height="48"/>
      <rect class="mw-leg mw-leg-2" x="120" y="${leg2Y}" width="22" height="${leg2H}"/>
      <rect class="mw-leg mw-leg-3" x="178" y="170" width="22" height="48"/>
      <rect class="mw-leg mw-leg-4" x="233" y="170" width="22" height="48"/>
    `;

    const body = `
      <g class="mw-body-group">
        <rect class="mw-body" x="50" y="60" width="220" height="110"/>
        <rect class="mw-body-inner" x="58" y="68" width="204" height="94"/>
        <g class="mw-badge">
          <rect x="70" y="22" width="145" height="38" fill="#FFFFFF" stroke="#000" stroke-width="4"/>
          <text class="mw-badge-text" x="142" y="47">MISTER WOSB</text>
        </g>
    `;

    let eyes = '';
    if (s.eyes === 'vertical') {
      eyes = `
        <rect class="mw-eye-vert" x="95" y="90" width="18" height="45"/>
        <rect class="mw-eye-vert" x="205" y="90" width="18" height="45"/>
      `;
    } else if (s.eyes === 'caret') {
      eyes = `
        <path class="mw-eye-caret" d="M95 115 L 105 85 L 115 115"/>
        <path class="mw-eye-caret" d="M205 115 L 215 85 L 225 115"/>
      `;
    } else if (s.eyes === 'square-right') {
      eyes = `
        <rect class="mw-eye-square" x="185" y="120" width="16" height="16"/>
        <rect class="mw-eye-square" x="215" y="120" width="16" height="16"/>
      `;
    } else if (s.eyes === 'angry') {
      eyes = `
        <text class="mw-eye-angry" x="95" y="115">&gt;</text>
        <text class="mw-eye-angry" x="205" y="115">&lt;</text>
      `;
    } else if (s.eyes === 'right') {
      eyes = `
        <rect class="mw-eye-vert" x="185" y="90" width="18" height="45"/>
        <rect class="mw-eye-vert" x="216" y="90" width="18" height="45"/>
      `;
    }

    const sweat = hasSweat ? `
      <path class="mw-sweat-drop" d="M68 58 Q 70 55, 70 70 L 70 85 Q 68 82, 68 75 Q 68 68, 68 60"/>
      <path class="mw-sweat-drop" d="M78 58 Q 80 55, 80 70 L 80 85 Q 78 82, 78 75 Q 78 68, 78 60"/>
    ` : '';

    // Лупа — в самом конце SVG, чтобы рисоваться ПОВЕРХ тела
    const magnifier = hasMagnifier ? `
        <circle class="mw-magnifier" cx="258" cy="70" r="20"/>
        <line class="mw-magnifier-handle" x1="274" y1="86" x2="300" y2="136"/>
    ` : '';

    return `
      <svg class="mw-mascot" viewBox="0 0 320 250">
        ${armLeft}
        ${armRight}
        ${legs}
        ${body}
        ${sweat}
        ${eyes}
        ${magnifier}
        </g>
      </svg>
    `;
  }

  class WosbMascotWidget extends HTMLElement {
    constructor() {
      super();
      const shadow = this.attachShadow({ mode: 'closed' });
      const style = document.createElement('style');
      style.textContent = CSS;
      const stage = document.createElement('div');
      stage.className = 'mw-stage';
      stage.innerHTML = buildSVG('privet');
      const label = document.createElement('div');
      label.className = 'mw-label';
      label.textContent = STATES.privet.label;
      const bg = document.createElement('div');
      bg.className = 'mw-bg';
      stage.appendChild(bg);
      shadow.appendChild(style);
      shadow.appendChild(stage);
      shadow.appendChild(label);

      this._stage = stage;
      this._label = label;
      this._state = 'privet';
    }

    connectedCallback() { this.setState(this._state); }

    setCompact(compact) { this.classList.toggle('compact', !!compact); }
    setTrack(on) { this.classList.toggle('track', !!on); }

    setState(state) {
      if (!STATES[state]) { console.warn(`[wosb_mascot] неизвестное состояние: ${state}`); return; }
      this._state = state;
      this.setAttribute(STATE_ATTR, state);
      this._stage.innerHTML = buildSVG(state);
      this._label.textContent = STATES[state].label;
    }

    getState() { return this._state; }
  }

  if (!customElements.get('wosb-mascot')) {
    customElements.define('wosb-mascot', WosbMascotWidget);
  }

  // Глобальный API встраивания в блок <div id="wosb-mascot-box"></div>
  window.WosbMascot = {
    instances: new Map(),

    embed(containerIdOrElem) {
      let container = (typeof containerIdOrElem === 'string')
        ? document.getElementById(containerIdOrElem)
        : containerIdOrElem;
      if (!container) { console.error('[wosb_mascot] контейнер не найден:', containerIdOrElem); return null; }
      container.innerHTML = '';
      const el = document.createElement('wosb-mascot');
      el.className = WIDGET_CLASS;
      container.appendChild(el);
      const api = {
        setState(state) { el.setState(state); },
        getState() { return el.getState(); },
        setCompact(c) { el.setCompact(c); },
        setTrack(on) { el.setTrack(on); },
        element: el,
        container,
      };
      this.instances.set(container.id || container, api);
      return api;
    },

    remove(containerIdOrElem) {
      let container = (typeof containerIdOrElem === 'string')
        ? document.getElementById(containerIdOrElem)
        : containerIdOrElem;
      if (!container) return;
      this.instances.delete(container.id || container);
      container.innerHTML = '';
    },
  };

  // =========================================================================
  // ДОРОЖКА НАД ПОЛЕМ ВВОДА: маскот «бегает» вдоль линии
  // =========================================================================
  const TRACK_ID = 'wosb-mascot-track';

  function createTrack() {
    // Высота нижнего отступа настраивается (по умолчанию 68px — над полем ввода).
    const bottom = (window.WOSB_MASCOT_TRACK_BOTTOM != null)
      ? Number(window.WOSB_MASCOT_TRACK_BOTTOM)
      : 68;
    const track = document.createElement('div');
    track.id = TRACK_ID;
    track.style.cssText =
      'position:fixed;bottom:' + (isFinite(bottom) ? bottom : 68) + 'px;left:20px;right:20px;height:75px;' +
      'pointer-events:none;z-index:9999;overflow:visible;';

    // Границы дорожки: измеряем реальный контейнер поля ввода (если он есть),
    // иначе берём явные переопределения (WOSB_MASCOT_TRACK_LEFT/RIGHT),
    // иначе безопасный дефолт 20px. Дорожка НИКОГДА не заходит на боковую панель.
    function boundsFromInput() {
      // Явные границы из index.html имеют приоритет:
      //   сайт WOSB AI — left: 290px, right: 30px;
      //   WOSB Code desktop — left: 260px, right: 24px.
      // Это гарантирует, что дорожка лежит строго над полем ввода чата.
      const ovLeft = window.WOSB_MASCOT_TRACK_LEFT;
      const ovRight = window.WOSB_MASCOT_TRACK_RIGHT;
      if ((ovLeft != null && isFinite(ovLeft)) || (ovRight != null && isFinite(ovRight))) {
        return {
          left: (ovLeft != null && isFinite(ovLeft)) ? Number(ovLeft) : 20,
          right: (ovRight != null && isFinite(ovRight)) ? Number(ovRight) : 20
        };
      }
      // Иначе привязываем дорожку к реальному контейнеру поля ввода.
      const el = document.querySelector('textarea[placeholder*="Напишите сообщение" i], textarea[placeholder*="сообщени" i], .input-area, #msgInput');
      if (el && el.getBoundingClientRect) {
        const r = el.getBoundingClientRect();
        return {
          left: Math.max(0, Math.round(r.left + 4)),
          right: Math.max(0, Math.round(window.innerWidth - r.right + 4))
        };
      }
      return { left: 20, right: 20 };
    }
    function applyBounds() {
      const b = boundsFromInput();
      track.style.left = b.left + 'px';
      track.style.right = b.right + 'px';
    }
    applyBounds();

    const wrap = document.createElement('div');
    wrap.className = 'mw-runner';
    wrap.style.cssText =
      'position:absolute;bottom:0;left:0;width:100px;height:75px;' +
      'pointer-events:none;will-change:left,transform;transform-origin:50% 100%;';

    const el = document.createElement('wosb-mascot');
    el.className = WIDGET_CLASS + ' track';
    el.setAttribute('data-wosb-state', 'privet');
    el.setTrack(true);
    wrap.appendChild(el);
    track.appendChild(wrap);
    document.body.appendChild(track);
    return { track, wrap, el, applyBounds };
  }

  window.WosbMascotTrack = {
    _track: null,
    _wrap: null,
    _el: null,
    _raf: null,
    _runAnim: null,
    _x: 0,
    _dir: -1,
    _speed: 2.4,
    _running: false,
    _returnTimer: null,
    _initialized: false,

    init() {
      if (this._initialized) return this;
      const t = createTrack();
      this._track = t.track;
      this._wrap = t.wrap;
      this._el = t.el;
      this._applyBounds = t.applyBounds;
      this._initialized = true;
      this._el.setState('privet');
      this._placeRight();
      window.addEventListener('resize', () => this._onResize());
      return this;
    },

    _maxX() {
      return Math.max(0, (this._track.clientWidth || 0) - (this._wrap.offsetWidth || 100));
    },

    _apply() {
      this._wrap.style.left = this._x + 'px';
    },

    _flip(dir) {
      // Плоский бег: никакого зеркалирования/scaleX/rotate —
      // маскот всегда остаётся лицом к пользователю в полную ширину.
      this._wrap.style.transform = '';
    },

    _placeRight() {
      this._x = this._maxX();
      this._dir = -1;
      this._flip(-1);
      this._apply();
    },

    _onResize() {
      if (this._applyBounds) this._applyBounds();
      const max = this._maxX();
      if (this._x > max) this._x = max;
      this._apply();
    },

    _startRun() {
      this._stopAnim();
      // Основной путь: Web Animations API на контейнере-бегуне.
      // left считается от ширины дорожки: от правого края calc(100% - 100px)
      // до левого края 0px и обратно (alternate). Никакого scaleX/rotate.
      if (this._wrap && typeof this._wrap.animate === 'function') {
        this._runAnim = this._wrap.animate(
          [{ left: 'calc(100% - 100px)' }, { left: '0px' }],
          { duration: 3500, iterations: Infinity, direction: 'alternate', easing: 'ease-in-out' }
        );
        return;
      }
      // Запасной вариант для очень старых движков — rAF строго в [0, maxX].
      if (this._running) return;
      this._running = true;
      const tick = () => {
        if (!this._running) return;
        const max = this._maxX();
        this._x += this._speed * this._dir;
        if (this._x >= max) { this._x = max; this._dir = -1; }
        else if (this._x <= 0) { this._x = 0; this._dir = 1; }
        this._apply();
        this._raf = requestAnimationFrame(tick);
      };
      this._raf = requestAnimationFrame(tick);
    },

    _stopAnim() {
      if (this._runAnim) {
        // Замораживаем текущую позицию, чтобы маскот не телепортировался.
        try {
          const cur = window.getComputedStyle(this._wrap).left;
          if (cur && cur !== 'auto') this._wrap.style.left = cur;
        } catch (e) {}
        try { this._runAnim.cancel(); } catch (e) {}
        this._runAnim = null;
      }
      this._stopRun();
    },

    _stopRun() {
      this._running = false;
      if (this._raf) cancelAnimationFrame(this._raf);
      this._raf = null;
    },

    // ---- публичные методы, привязанные к событиям чата ----

    // Открытие чата / покой: стоит справа и покачивается
    onChatOpen() {
      this.init();
      this._stopAnim();
      clearTimeout(this._returnTimer);
      this._el.classList.remove('jumping');
      this._el.setState('privet');
      this._placeRight();
    },

    // Отправка сообщения / генерация: бегает туда-сюда вдоль линии
    onSending() {
      this.init();
      clearTimeout(this._returnTimer);
      this._el.classList.remove('jumping');
      this._el.setState('kodit');
      // Стартовая позиция — правый край дорожки (left: calc(100% - 100px)).
      // Плоская alternate-анимация ведёт до left: 0px и обратно, не выходя за края.
      this._x = this._maxX();
      this._wrap.style.left = this._x + 'px';
      this._wrap.style.transform = '';
      this._startRun();
    },

    // Ответ получен: остановиться, подпрыгнуть 1 раз, через 3с → privet
    onResponseReceived() {
      this.init();
      this._stopAnim();
      clearTimeout(this._returnTimer);
      this._el.classList.remove('jumping');
      this._el.setState('ispravil');
      // принудительный reflow, чтобы заново запустить анимацию подскока
      void this._el.offsetWidth;
      this._el.classList.add('jumping');
      this._returnTimer = setTimeout(() => {
        this._el.classList.remove('jumping');
        this.onChatOpen();
      }, 3000);
    },

    // Ошибка сети / API: остановиться и грустно замереть
    onNetworkError() {
      this.init();
      this._stopAnim();
      clearTimeout(this._returnTimer);
      this._el.classList.remove('jumping');
      this._el.setState('ne_sumel');
    },

    // Пустой ввод / ругань: сердито дрожит на месте
    onInputError() {
      this.init();
      this._stopAnim();
      clearTimeout(this._returnTimer);
      this._el.classList.remove('jumping');
      this._el.setState('rugaetsya');
    },

    // Прямая установка (без спец-поведения бега)
    setState(state) {
      this.init();
      if (state === 'kodit') return this.onSending();
      if (state === 'ispravil') return this.onResponseReceived();
      if (state === 'ne_sumel') return this.onNetworkError();
      if (state === 'rugaetsya') return this.onInputError();
      return this.onChatOpen();
    },
  };

  // Глобальная удобная функция: drives и дорожку, и встроенный блок (если есть)
  window.setWosbMascotState = function (state) {
    if (window.WosbMascotTrack && window.WosbMascotTrack._initialized) {
      window.WosbMascotTrack.setState(state);
    }
    const box = document.getElementById(CONTAINER_ID);
    if (box) {
      const w = box.querySelector('wosb-mascot');
      if (w) { w.setState(state); }
      else { const api = window.WosbMascot.embed(box); if (api) api.setState(state); }
    }
  };

  // ---- Авто-создание дорожки при загрузке страницы ----
  function autoInit() {
    if (window.WOSB_MASCOT_NO_AUTO) return;      // отключено (напр. pywebview CLI)
    if (!document.getElementById(TRACK_ID)) {
      window.WosbMascotTrack.init();
    }
  }

  if (document.readyState === 'loading') {
    document.addEventListener('DOMContentLoaded', autoInit);
  } else {
    autoInit();
  }

})();
