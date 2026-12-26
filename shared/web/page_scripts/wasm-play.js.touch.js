// Touch controls for the walk-throughs, for phones and tablets (package.sh adds this file to the page's wasm-play.js).
// The page takes every touch itself, so the engine's own on-screen sticks never see one (the end of a touch there reached
// the game as a large mouse movement and threw the view at the ground). What the fingers do reaches the game as:
//   walking   a gamepad's left stick (a virtual pad in front of navigator.getGamepads); pushed right out: brisk walk
//   looking   mouse movement under a pointer lock the page only claims to hold (the engine turns the view on nothing else)
//   zooming   mouse wheel steps, from a pinch
//   buttons   the game's own keys
// ?touch=1 shows the controls on any device, ?touch=0 never.
(() => {
  const asked = query.get('touch');
  const coarse = window.matchMedia && matchMedia('(pointer: coarse)').matches && navigator.maxTouchPoints > 0;
  if (asked === '0' || (asked !== '1' && !coarse)) return;
  const canvas = $('canvas'), root = document.documentElement;
  window.ueExtraArgs = [].concat(window.ueExtraArgs || [], '-NoStatusLine');   // the game's line of text: keys, and too small
  root.classList.add('touch', 'any-orientation');   // the controls fit an upright phone too: no "turn sideways" card

  const style = document.createElement('style');
  style.textContent = `
html.touch,html.touch body{overscroll-behavior:none;touch-action:none;-webkit-user-select:none;user-select:none;-webkit-touch-callout:none;-webkit-tap-highlight-color:transparent}
html.touch #hint{display:none}
html.touch #corner{left:calc(12px + env(safe-area-inset-left));top:calc(68px + env(safe-area-inset-top));max-width:min(420px,calc(100vw - 24px));font-size:14px}
#touch{position:fixed;inset:0;z-index:3;touch-action:none;font:600 13px/1.15 system-ui,sans-serif;color:#fff}
#touch[hidden]{display:none}
#touch button{position:relative;min-width:48px;height:44px;padding:0 11px;border:1px solid #ffffff59;border-radius:12px;background:#0b0c0db3;color:#fff;
  font:inherit;touch-action:none;-webkit-user-select:none;user-select:none}
#touch button.on,#touch button:active{background:#f0b429;border-color:#f0b429;color:#1a1408}
#touch-bar{position:absolute;top:calc(8px + env(safe-area-inset-top));left:calc(10px + env(safe-area-inset-left));right:calc(10px + env(safe-area-inset-right));display:flex;gap:6px 14px;flex-wrap:wrap;justify-content:space-between;pointer-events:none}
#touch-bar div{display:flex;gap:6px}
#touch-bar button{pointer-events:auto}
#touch-stick{position:absolute;width:96px;height:96px;margin:-48px 0 0 -48px;border:2px solid #ffffff80;border-radius:50%;background:#0003;pointer-events:none}
#touch-stick i{position:absolute;left:50%;top:50%;width:42px;height:42px;margin:-21px 0 0 -21px;border-radius:50%;background:#ffffffb3}
#touch-stick.idle{opacity:.55}
#touch-help{position:absolute;left:50%;top:50%;transform:translate(-50%,-50%);width:min(440px,calc(100vw - 32px));max-height:calc(100vh - 32px);overflow:auto;box-sizing:border-box;
  padding:14px 18px;border:1px solid #f0b42999;border-radius:12px;background:#0b0c0df2;font:500 15px/1.45 system-ui,sans-serif;touch-action:pan-y}
#touch-help[hidden]{display:none}
#touch-help b{color:#ffe3a3}
#touch-help p{margin:0 0 6px}`;
  document.head.appendChild(style);

  const colosseum = /colosseum/i.test(document.title);
  const ui = document.createElement('div');
  ui.id = 'touch';
  ui.hidden = true;
  ui.innerHTML = `<div id="touch-stick" class="idle"><i></i></div>
<div id="touch-bar"><div id="touch-side"></div><div id="touch-top"></div></div>
<div id="touch-help" role="dialog" hidden><p><b>Walk:</b> drag anywhere on the left. Push right out to go faster.</p><p><b>Look:</b> drag anywhere on the right.</p>
<p><b>Zoom:</b> pinch with two fingers.</p><p><b>Next view:</b> jump to another place.</p><p><b>Fly:</b> then hold Up or Down.</p>
${colosseum ? '<p><b>Then / now:</b> c. 130 AD or today.</p><p><b>People:</b> crowd and games on or off.</p>' : '<p><b>Ghosts:</b> figures in the fog on or off.</p>'}
<p>Tap anywhere to close.</p></div>`;
  document.body.appendChild(ui);
  const stick = $('touch-stick'), knob = stick.firstElementChild, help = $('touch-help');

  // ---- to the game
  const pad = { id: 'Touch controls', index: 0, connected: true, mapping: 'standard', timestamp: 0, axes: [0, 0, 0, 0],
    buttons: Array.from({ length: 17 }, () => ({ pressed: false, touched: false, value: 0 })) };
  const realPads = navigator.getGamepads ? navigator.getGamepads.bind(navigator) : () => [];
  try {
    Object.defineProperty(navigator, 'getGamepads', { configurable: true, value: () => [pad, ...Array.from(realPads() || []).filter(Boolean)] });
  } catch (e) { console.log('PAGE TOUCH no virtual pad: ' + e); }
  const walk = (x, y) => {
    // the game ignores the stick's first fifth
    const r = Math.min(1, Math.hypot(x, y)), k = r > 0.08 ? (0.2 + 0.8 * r) / Math.hypot(x, y) : 0;
    pad.axes[0] = x * k; pad.axes[1] = y * k; pad.timestamp = performance.now();
    const fast = r > 0.95;
    pad.buttons[10] = { pressed: fast, touched: fast, value: fast ? 1 : 0 };
  };
  const codes = { Tab: ['Tab', 9], f: ['KeyF', 70], e: ['KeyE', 69], q: ['KeyQ', 81], t: ['KeyT', 84], g: ['KeyG', 71], h: ['KeyH', 72] };
  const sendKey = (type, key) => canvas.dispatchEvent(new KeyboardEvent(type, { key, code: codes[key][0], keyCode: codes[key][1], which: codes[key][1], bubbles: true, cancelable: true }));
  const press = (key) => { sendKey('keydown', key); setTimeout(() => sendKey('keyup', key), 90); };
  let claimed = false;
  const claimLock = () => {
    if (claimed) return;
    claimed = true;
    Object.defineProperty(document, 'pointerLockElement', { configurable: true, get: () => canvas });
    document.exitPointerLock = () => {};
    canvas.requestPointerLock = () => Promise.resolve();
    document.dispatchEvent(new Event('pointerlockchange'));
    mouse('mousemove', 0, 0);   // the engine drops the first movement after a lock
  };
  const mouse = (type, dx, dy) => {
    const e = new MouseEvent(type, { bubbles: true, cancelable: true, clientX: innerWidth / 2, clientY: innerHeight / 2, button: 0 });
    Object.defineProperty(e, 'movementX', { value: dx });
    Object.defineProperty(e, 'movementY', { value: dy });
    canvas.dispatchEvent(e);
  };
  const LOOK = 0.3;          // degrees the view turns for each CSS pixel a finger moves, on any screen
  const PER_PIXEL = 0.175;   // degrees for a canvas pixel of mouse movement (DefaultInput.ini 0.07, times the engine's 2.5)
  let restX = 0, restY = 0;
  const look = (dx, dy) => {
    const scale = canvas.width / (canvas.clientWidth || 1);   // the engine rounds to whole canvas pixels: carry the rest
    const k = LOOK / (PER_PIXEL * scale), x = restX + dx * k, y = restY + dy * k, sx = Math.round(x * scale) / scale, sy = Math.round(y * scale) / scale;
    restX = x - sx; restY = y - sy;
    if (sx || sy) mouse('mousemove', sx, sy);
  };
  const zoom = (steps) => canvas.dispatchEvent(new WheelEvent('wheel', { bubbles: true, cancelable: true, deltaY: -100 * steps, clientX: innerWidth / 2, clientY: innerHeight / 2 }));

  // ---- the buttons
  const held = new Set();
  const button = (parent, label, down, up) => {
    const b = document.createElement('button');
    b.type = 'button';
    b.textContent = label;
    b.addEventListener('pointerdown', (e) => { e.preventDefault(); e.stopPropagation(); b.classList.add('on'); try { b.setPointerCapture(e.pointerId); } catch (x) { /* gone already */ } down(); });
    const end = (e) => { e.stopPropagation(); if (b.classList.contains('on')) { b.classList.remove('on'); if (up) up(); } };
    b.addEventListener('pointerup', end);
    b.addEventListener('pointercancel', end);
    parent.appendChild(b);
    return b;
  };
  const hold = (key) => [() => { held.add(key); sendKey('keydown', key); }, () => { held.delete(key); sendKey('keyup', key); }];
  const top = $('touch-top'), side = $('touch-side');
  button(top, 'Next view', () => press('Tab'));
  if (colosseum) {
    button(top, 'Then / now', () => press('t'));
    button(top, 'People', () => press('g'));
  } else button(top, 'Ghosts', () => press('g'));
  button(top, '?', () => { help.hidden = !help.hidden; }).setAttribute('aria-label', 'Help');
  button(side, 'Fly', () => press('f'));
  button(side, 'Up', ...hold('e'));
  button(side, 'Down', ...hold('q'));

  // ---- the fingers
  const fingers = new Map();   // pointer id -> { role: 'walk' | 'look' | 'pinch', x, y, x0, y0, t }
  const RADIUS = 48;
  const restStick = () => { stick.classList.add('idle'); stick.style.left = 'calc(84px + env(safe-area-inset-left))'; stick.style.top = 'calc(100% - 84px - env(safe-area-inset-bottom))'; knob.style.transform = ''; };
  restStick();
  const spread = () => { const p = [...fingers.values()].filter((f) => f.role === 'pinch'); return p.length === 2 ? Math.hypot(p[0].x - p[1].x, p[0].y - p[1].y) : 0; };
  let pinch = 0;
  ui.addEventListener('pointerdown', (e) => {
    e.preventDefault();
    help.hidden = true;   // the touch that closes the card also walks or looks
    claimLock();
    try { ui.setPointerCapture(e.pointerId); } catch (x) { /* gone already */ }
    const now = performance.now(), f = { x: e.clientX, y: e.clientY, x0: e.clientX, y0: e.clientY, t: now, role: 'look' };
    // two fingers put down together, neither moved yet: a pinch; so is a second finger beside one that looks
    const other = [...fingers.values()].find((o) => o.role === 'look' || (o.role === 'walk' && now - o.t < 200 && Math.hypot(o.x - o.x0, o.y - o.y0) < 10));
    const walking = [...fingers.values()].some((o) => o.role === 'walk');
    if (fingers.size === 1 && other) {
      if (other.role === 'walk') { walk(0, 0); restStick(); }
      other.role = f.role = 'pinch';
    } else if (!walking && e.clientX < innerWidth * 0.45) {
      f.role = 'walk';
      stick.classList.remove('idle');
      stick.style.left = f.x + 'px'; stick.style.top = f.y + 'px';
    }
    fingers.set(e.pointerId, f);
    pinch = spread();
  });
  ui.addEventListener('pointermove', (e) => {
    const f = fingers.get(e.pointerId);
    if (!f) return;
    const dx = e.clientX - f.x, dy = e.clientY - f.y;
    f.x = e.clientX; f.y = e.clientY;
    if (f.role === 'look') look(dx, dy);
    else if (f.role === 'walk') {
      const x = (f.x - f.x0) / RADIUS, y = (f.y - f.y0) / RADIUS, r = Math.max(1, Math.hypot(x, y));
      walk(x / r, y / r);
      knob.style.transform = `translate(${x / r * RADIUS}px,${y / r * RADIUS}px)`;
    } else {
      const s = spread();
      if (s > 20 && pinch > 20 && Math.abs(s - pinch) > 6) { zoom(Math.log2(s / pinch) * 4); pinch = s; }
    }
  });
  const lift = (e) => {
    const f = fingers.get(e.pointerId);
    if (!f) return;
    fingers.delete(e.pointerId);
    if (f.role === 'walk') { walk(0, 0); restStick(); }
    // the finger left over from a pinch looks on from where it is
    if (f.role === 'pinch') for (const o of fingers.values()) if (o.role === 'pinch') o.role = 'look';
  };
  ui.addEventListener('pointerup', lift);
  ui.addEventListener('pointercancel', lift);
  const release = () => {
    fingers.clear(); walk(0, 0); restStick();
    for (const k of held) sendKey('keyup', k);
    held.clear();
    for (const b of ui.querySelectorAll('button.on')) b.classList.remove('on');
  };
  window.addEventListener('blur', release);
  document.addEventListener('visibilitychange', () => { if (document.visibilityState === 'hidden') release(); });

  // the cover's "click to play"
  const said = $('progress-text');
  if (said) new MutationObserver(() => { const w = said.textContent.replace('click to play', 'tap to play'); if (w !== said.textContent) said.textContent = w; }).observe(said, { childList: true, characterData: true, subtree: true });

  // ---- on while the game plays
  let hidHelp = false;
  setInterval(() => {
    const on = lifted && !failed && !recovering && coverState !== 'ended';
    if (ui.hidden === on) ui.hidden = !on;
    if (on && !hidHelp) { hidHelp = true; setTimeout(() => press('h'), 600); help.hidden = false; }   // the page's help for the game's list of keys
    if (!on && fingers.size) release();
  }, 200);
  window.ueTouch = { pad, fingers };
  console.log('PAGE TOUCH controls on');
})();
