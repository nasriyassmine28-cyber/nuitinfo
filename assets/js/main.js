/* THE LAST ARCHIVE // shared interface: digital rain, click bursts, HUD */
(() => {
  'use strict';
  const KEY = 'lastArchive.progress';
  const $ = (s, r = document) => r.querySelector(s);
  const $$ = (s, r = document) => [...r.querySelectorAll(s)];
  const store = {
    get(area, k) { try { return window[area].getItem(k); } catch { return null; } },
    set(area, k, v) { try { window[area].setItem(k, v); } catch { /* storage blocked */ } }
  };

  /* progress, shared with game.js */
  let memory = null;
  const blank = () => ({ solved: [false, false, false], hints: [0, 0, 0] });
  const Archive = window.Archive = {
    load() {
      try {
        const d = JSON.parse(store.get('localStorage', KEY));
        if (d && Array.isArray(d.solved) && Array.isArray(d.hints)) return d;
      } catch { /* ignore damaged data */ }
      return memory || blank();
    },
    save(d) { memory = d; store.set('localStorage', KEY, JSON.stringify(d)); },
    reset() { this.save(blank()); }
  };

  const reduced = matchMedia('(prefers-reduced-motion: reduce)').matches;

  /* ---------- digital rain ---------- */
  const makeCanvas = id => {
    const c = document.createElement('canvas');
    c.id = id; c.setAttribute('aria-hidden', 'true');
    document.body.appendChild(c);
    return c;
  };
  const rain = makeCanvas('rain'), fx = makeCanvas('burst');
  const rx = rain.getContext('2d'), bx = fx.getContext('2d');
  let w = 0, h = 0, drops = [], sparks = [], boost = 0, last = 0;
  let paused = store.get('localStorage', 'lastArchive.rain') === 'off';

  // pre-rendered digits are far cheaper than fillText with shadows every frame
  function sprite(ch, color, blur) {
    const c = document.createElement('canvas'); c.width = c.height = 64;
    const x = c.getContext('2d');
    x.font = 'bold 40px monospace'; x.textAlign = 'center'; x.textBaseline = 'middle';
    x.fillStyle = color; x.shadowColor = '#2bff88'; x.shadowBlur = blur;
    x.fillText(ch, 32, 32);
    return c;
  }
  const body = [sprite('0', '#19e873', 6), sprite('1', '#19e873', 6)];
  const head = [sprite('0', '#e6fff0', 16), sprite('1', '#e6fff0', 16)];
  const bit = () => Math.random() < .5 ? 0 : 1;

  function newDrop(x, depth, anywhere) {
    const size = [11, 15, 20][depth];
    const len = 8 + Math.floor(Math.random() * 18);
    return {
      x: x + (Math.random() - .5) * 6, size, depth, len,
      y: anywhere ? Math.random() * (h + len * size) : -Math.random() * h * .6,
      speed: [45, 85, 140][depth] * (.75 + Math.random() * .6),
      alpha: [.28, .45, .72][depth],
      bits: Array.from({ length: len }, bit)
    };
  }
  function resize() {
    const dpr = Math.min(devicePixelRatio || 1, 2);
    w = innerWidth; h = innerHeight;
    for (const [c, x] of [[rain, rx], [fx, bx]]) {
      c.width = w * dpr; c.height = h * dpr; x.setTransform(dpr, 0, 0, dpr, 0, 0);
    }
    drops = [];
    const gap = w < 640 ? 20 : 22;
    for (let x = gap / 2, i = 0; x < w; x += gap, i++) {
      const depth = [0, 1, 0, 2, 1][i % 5];
      drops.push(newDrop(x, depth, true));
      if (i % 3 === 0) drops.push(newDrop(x + 9, 0, true));
    }
    drawRain(0);
  }
  function drawRain(dt) {
    rx.clearRect(0, 0, w, h);
    const rate = (reduced ? .3 : 1) * (1 + boost * 3.2);
    for (let i = 0; i < drops.length; i++) {
      const d = drops[i];
      d.y += d.speed * rate * dt;
      if (Math.random() < dt * (3 + boost * 14)) d.bits[Math.floor(Math.random() * d.len)] = bit();
      const box = d.size * 1.6, step = d.size * 1.08;
      for (let j = 0; j < d.len; j++) {
        const y = d.y - j * step;
        if (y < -step || y > h + step) continue;
        const fade = Math.pow(1 - j / d.len, 1.35);
        rx.globalAlpha = Math.min(1, fade * d.alpha * (1 + boost * .8));
        rx.drawImage((j ? body : head)[d.bits[j]], d.x - box / 2, y - box / 2, box, box);
      }
      if (d.y - d.len * step > h) drops[i] = newDrop(d.x, d.depth, false);
    }
    rx.globalAlpha = 1;
  }
  function drawSparks(dt) {
    bx.clearRect(0, 0, w, h);
    sparks = sparks.filter(s => (s.life -= dt) > 0);
    for (const s of sparks) {
      if (s.ring) {
        const t = 1 - s.life / s.max;
        bx.globalAlpha = 1 - t; bx.strokeStyle = '#2bff88'; bx.lineWidth = 2;
        bx.beginPath(); bx.arc(s.x, s.y, 8 + t * 90, 0, Math.PI * 2); bx.stroke();
        continue;
      }
      s.x += s.vx * dt; s.y += s.vy * dt; s.vy += 420 * dt; s.vx *= 1 - dt * 1.4;
      bx.globalAlpha = Math.min(1, s.life / s.max * 1.5);
      bx.drawImage(body[s.b], s.x - s.size, s.y - s.size, s.size * 2, s.size * 2);
    }
    bx.globalAlpha = 1;
  }
  function frame(t) {
    const dt = Math.min((t - last) / 1000 || 0, .05); last = t;
    boost *= Math.exp(-dt * 1.25); if (boost < .01) boost = 0;
    if (!paused) drawRain(dt);
    drawSparks(dt);
    requestAnimationFrame(frame);
  }
  function surge(amount = 1) {
    if (reduced || paused) return;
    boost = Math.min(1.6, boost + amount);
  }
  function burst(x, y) {
    if (reduced) return;
    for (let i = 0; i < 36; i++) {
      const a = Math.random() * Math.PI * 2, v = 90 + Math.random() * 300, life = .5 + Math.random() * .55;
      sparks.push({ x, y, vx: Math.cos(a) * v, vy: Math.sin(a) * v - 110, size: 7 + Math.random() * 9, b: bit(), life, max: life });
    }
    sparks.push({ ring: true, x, y, life: .55, max: .55 });
    document.body.classList.remove('surge'); void document.body.offsetWidth; document.body.classList.add('surge');
  }
  window.ArchiveFX = { burst, surge, get boost() { return boost; }, get sparkCount() { return sparks.length; } };

  resize();
  let timer;
  addEventListener('resize', () => {
    clearTimeout(timer);
    // mobile browsers resize on scroll when the address bar moves; ignore those
    timer = setTimeout(() => { if (innerWidth !== w || Math.abs(innerHeight - h) > 120) resize(); }, 150);
  });
  requestAnimationFrame(frame);
  if (store.get('sessionStorage', 'lastArchive.surge') === '1') {
    store.set('sessionStorage', 'lastArchive.surge', '0'); surge(1);
  }

  /* ---------- button interaction ---------- */
  const PRESSABLE = 'button, .btn, .nav-cta, .main-nav a, .text-link, summary';
  document.addEventListener('click', e => {
    const el = e.target.closest(PRESSABLE);
    if (!el || el.disabled) return;
    const r = el.getBoundingClientRect();
    const pointer = e.clientX || e.clientY;
    burst(pointer ? e.clientX : r.left + r.width / 2, pointer ? e.clientY : r.top + r.height / 2);
    surge(1);
    el.classList.remove('clicked'); void el.offsetWidth; el.classList.add('clicked');
    setTimeout(() => el.classList.remove('clicked'), 520);

    if (el.id === 'replayBtn') Archive.reset();
    // hold navigation briefly so the burst can be seen
    const plain = e.button === 0 && !e.metaKey && !e.ctrlKey && !e.shiftKey && !e.altKey;
    if (el.tagName === 'A' && plain && !el.target && !reduced && !e.defaultPrevented) {
      e.preventDefault();
      store.set('sessionStorage', 'lastArchive.surge', '1');
      setTimeout(() => { location.href = el.href; }, 380);
    }
  });

  /* ---------- menu ---------- */
  const toggle = $('.menu-toggle'), nav = $('.main-nav');
  if (toggle && nav) {
    toggle.setAttribute('aria-label', 'Open menu');
    toggle.setAttribute('aria-expanded', 'false');
    toggle.addEventListener('click', () => toggle.setAttribute('aria-expanded', String(nav.classList.toggle('open'))));
  }

  /* ---------- security HUD ---------- */
  const beam = document.createElement('div');
  beam.className = 'scanbeam'; beam.setAttribute('aria-hidden', 'true');
  document.body.appendChild(beam);
  const hud = document.createElement('div');
  hud.className = 'hud-bar';
  const done = Archive.load().solved.filter(Boolean).length;
  hud.innerHTML = `<span class="live">● SECURE LINK</span><span>RECORDS ${done}/3</span><span class="wide">NODE ARC-2046</span><span class="wide" id="hudClock"></span><span class="spacer"></span><button type="button" id="rainToggle"></button>`;
  document.body.appendChild(hud);
  const rainBtn = $('#rainToggle');
  const label = () => { rainBtn.textContent = paused ? 'RAIN: OFF' : 'RAIN: ON'; rainBtn.setAttribute('aria-pressed', String(!paused)); };
  rainBtn.addEventListener('click', () => { paused = !paused; store.set('localStorage', 'lastArchive.rain', paused ? 'off' : 'on'); label(); });
  label();
  const tick = () => { $('#hudClock').textContent = `UPLINK ${new Date().toTimeString().slice(0, 8)}`; };
  tick(); setInterval(tick, 1000);
  window.ArchiveHUD = n => { hud.children[1].textContent = `RECORDS ${n}/3`; };

  /* ---------- home terminal ---------- */
  const log = $('#terminalLog');
  if (log) {
    const text = [
      '> connect --node ARCHIVE_CORE',
      '  handshake ........ OK',
      '> scan --sectors 5',
      '  S01 solar revolution ..... ' + (Archive.load().solved[0] ? 'RESTORED' : 'RECORD MISSING'),
      '  S02 open network ......... ' + (Archive.load().solved[1] ? 'RESTORED' : 'RECORD MISSING'),
      '  S03 next frontier ........ ' + (Archive.load().solved[2] ? 'RESTORED' : 'RECORD MISSING'),
      '  S04 healing code ......... ONLINE',
      '  S05 orbital commons ...... ONLINE',
      done === 3 ? '> archive integrity restored' : '> awaiting cyber agent'
    ].join('\n') + ' ';
    if (reduced) log.textContent = text;
    else {
      let i = 0;
      const type = () => { log.textContent = text.slice(0, i += 2); if (i < text.length) setTimeout(type, 28); };
      type();
    }
  }

  /* ---------- museum: recovered records open their exhibits ---------- */
  const solved = Archive.load().solved;
  $$('.collection-card[data-record]').forEach(card => {
    if (!solved[+card.dataset.record]) return;
    const pill = $('.status-pill', card);
    pill.textContent = 'RECORD RECOVERED ✓'; pill.className = 'status-pill recovered';
    $('.sealed', card).classList.add('hidden');
    $('.exhibit', card).classList.remove('hidden');
  });
  const note = $('#museumNote');
  if (note) {
    const left = 3 - done;
    note.textContent = left === 0 ? 'All three missing records are recovered. Every collection is open.'
      : left === 3 ? 'Sectors 04 and 05 are open. Sectors 01 to 03 stay sealed until their records are recovered.'
      : `${left} sealed collection${left > 1 ? 's' : ''} remaining.`;
  }

  /* ---------- success page reflects real progress ---------- */
  const records = $$('.success-records div');
  if (records.length && done < 3) {
    records.forEach((r, i) => { if (!solved[i]) { r.classList.add('pending'); $('b', r).textContent = 'MISSING'; } });
    $('.success-page .eyebrow').textContent = 'ARCHIVE RESTORATION INCOMPLETE';
    $('.success-page h1').innerHTML = 'THE FUTURE<br><em>IS WAITING.</em>';
    $('.success-page > p').textContent = `You have recovered ${done} of 3 records. Return to Mission Control to finish the restoration.`;
    $('.success-mark').textContent = '!';
    const b = $('#replayBtn'); b.textContent = 'CONTINUE MISSION ↗'; b.removeAttribute('id');
  }
})();
