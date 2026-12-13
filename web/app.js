/*
 * Neo Pétanque HD 1080p — Native WebAssembly Display-List + GPU 1440x1080 60 FPS Renderer
 * Optimized for LG Smart TV (webOS), Xbox Series X|S / One (Edge), Mobile & Desktop.
 */
(() => {
  'use strict';

  let CANVAS_W = 1920;
  let CANVAS_H = 1080;
  const VIRT_W = 320;
  const VIRT_H = 224;
  // Échelle uniforme -> zéro déformation, terrain/décors natifs en 16:9 plein écran
  let SCALE_U = CANVAS_H / VIRT_H;
  let OX = (CANVAS_W - VIRT_W * SCALE_U) / 2;
  const FIX_COLS = 40;
  const FIX_ROWS = 28;
  let CELL_W = (VIRT_W * SCALE_U) / FIX_COLS;
  let CELL_H = CANVAS_H / FIX_ROWS;

  // Offsets exacts de HdFramePacket (src/web/hal_web.c)
  const OFF_BG_RGBA     = 0;
  const OFF_SPR_COUNT   = 4;
  const OFF_FRAME_NUM   = 8;
  const OFF_LOGO_SHINE  = 12;
  const OFF_FIX_PAL_FG  = 16;
  const OFF_FIX_PAL_SH  = 80;
  const OFF_FIX_CH      = 144;
  const OFF_FIX_PAL     = 1264;
  const OFF_SPRITES     = 2384;
  const SPR_CMD_BYTES   = 12;

  const CNT = {
    UP:    0x01,
    DOWN:  0x02,
    LEFT:  0x04,
    RIGHT: 0x08,
    A:     0x10,
    B:     0x20,
    C:     0x40,
    D:     0x80,
  };
  const STAT = {
    START1:  0x01,
    SELECT1: 0x02,
    START2:  0x04,
    SELECT2: 0x08,
  };

  const SFX_NAMES = {
    4: 'choc',
    5: 'chute',
    6: 'roule',
    7: 'applaudissements',
    8: 'deception',
    9: 'applaudissements_courts',
    10: 'ovation',
    11: 'cigales',
    12: 'bip',
    13: 'valide',
  };
  const MUSIC_NAMES = {
    14: 'provence',
    15: 'sieste',
    16: 'fin',
    17: 'intro',
    18: 'titre',
  };
  const SND_MUSIQUE_STOP = 19;

  const KEY_P1 = {
    ArrowUp: CNT.UP, KeyW: CNT.UP,
    ArrowDown: CNT.DOWN, KeyS: CNT.DOWN,
    ArrowLeft: CNT.LEFT, KeyA: CNT.LEFT,
    ArrowRight: CNT.RIGHT, KeyD: CNT.RIGHT,
    KeyJ: CNT.A, KeyZ: CNT.A, Space: CNT.A,
    KeyK: CNT.B, KeyX: CNT.B, Escape: CNT.B, Backspace: CNT.B,
    KeyL: CNT.C, KeyC: CNT.C,
    KeyI: CNT.D, KeyV: CNT.D,
  };
  const KEY_STAT = {
    Enter: STAT.START1,
    Digit1: STAT.START1,
    Digit2: STAT.START2,
  };

  const ua = navigator.userAgent || '';
  const isXbox = /xbox/i.test(ua);
  const isSmartTV = isXbox || /web0s|webos|tizen|smart-?tv|googletv|android tv|crkey|aft[a-z]|netcast|viera|bravia/i.test(ua);
  const isTouchDevice = !isSmartTV && ((navigator.maxTouchPoints > 0) || ('ontouchstart' in window));

  // DOM
  const arcadeRoot = document.getElementById('arcade-stage');
  const canvas = document.getElementById('screen');
  const ctx = canvas.getContext('2d', { alpha: false });
  const screenOverlay = document.getElementById('screen-overlay');
  const overlayTitle = document.getElementById('overlay-title');
  const overlayDesc = document.getElementById('overlay-desc');
  const loadProgress = document.getElementById('load-progress');
  const audioUnlockBanner = document.getElementById('audio-unlock-banner');
  const xboxHintBanner = document.getElementById('xbox-hint-banner');
  const btnXboxHintClose = document.getElementById('btn-xbox-hint-close');
  const statusDot = document.getElementById('status-dot');
  const statusText = document.getElementById('status-text');
  const fpsCounter = document.getElementById('fps-counter');
  const gamepadBadge = document.getElementById('gamepad-badge');
  const btnRes = document.getElementById('btn-res');
  const btnAudio = document.getElementById('btn-audio');
  const btnTouchToggle = document.getElementById('btn-touch-toggle');
  const btnFullscreen = document.getElementById('btn-fullscreen');
  const btnHelp = document.getElementById('btn-help');
  const helpModal = document.getElementById('help-modal');
  const btnHelpClose = document.getElementById('btn-help-close');
  const virtualStick = document.getElementById('virtual-stick');
  const stickPuck = document.getElementById('stick-puck');
  const keepAwakeVideo = document.getElementById('keep-awake');

  let wakeLockSentinel = null;
  function ensureKeepAwake() {
    if (navigator.wakeLock && !wakeLockSentinel) {
      navigator.wakeLock.request('screen').then((s) => {
        wakeLockSentinel = s;
        s.addEventListener('release', () => { wakeLockSentinel = null; });
      }).catch(() => {});
    }
    if (keepAwakeVideo && keepAwakeVideo.paused) {
      const p = keepAwakeVideo.play();
      if (p && p.catch) p.catch(() => {});
    }
  }
  document.addEventListener('visibilitychange', () => {
    if (document.visibilityState === 'visible') ensureKeepAwake();
  });

  // Filtrage bilinéaire GPU matériel (évite le ralentissement Lanczos CPU sur TV LG webOS)
  ctx.imageSmoothingEnabled = true;
  ctx.imageSmoothingQuality = 'low';

  // Calque texte hors-écran mis en cache (redessiné uniquement quand le texte change -> 100x plus rapide sur TV)
  const fixCanvas = document.createElement('canvas');
  const fixCtx = fixCanvas.getContext('2d');
  const lastFixCh = new Uint8Array(FIX_ROWS * FIX_COLS);
  const lastFixPal = new Uint8Array(FIX_ROWS * FIX_COLS);
  let fixDirtyForce = true;
  let is720p = isSmartTV && !isXbox;

  function applyResolution(use720p) {
    is720p = !!use720p;
    CANVAS_W = is720p ? 1280 : 1920;
    CANVAS_H = is720p ? 720 : 1080;
    canvas.width = CANVAS_W;
    canvas.height = CANVAS_H;
    SCALE_U = CANVAS_H / VIRT_H;
    OX = (CANVAS_W - VIRT_W * SCALE_U) / 2;
    CELL_W = (VIRT_W * SCALE_U) / FIX_COLS;
    CELL_H = CANVAS_H / FIX_ROWS;
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'low';
    fixCanvas.width = Math.ceil(VIRT_W * SCALE_U);
    fixCanvas.height = CANVAS_H;
    fixDirtyForce = true;
    btnRes.textContent = is720p ? '720p' : '1080p';
    btnRes.classList.toggle('active', !is720p);
    if (running) setStatus(is720p ? '720p 16:9 · 30 FPS' : '1080p 16:9 · 30 FPS', 'running');
  }

  let Module = null;
  let pktPtr = 0;
  let logoDef = -1;
  let hdAtlases = [];
  let hdSprites = [];
  let bouleStrips = {};
  let wideSet = new Set();
  let tileWideSet = new Set();
  let running = false;

  // Pré-calcule 16 rotations nettes (0..337.5°) pour boule, boule_rouge et cochonnet dans de petites bandes dédiées :
  // zéro ctx.setTransform() pendant le jeu -> zéro lag et zéro bug de découpe/transparence sur LG webOS.
  function buildBouleStrips() {
    bouleStrips = {};
    const defs = [
      { def: 14, sz: 96 }, // SPR_BOULE
      { def: 15, sz: 96 }, // SPR_BOULE_ROUGE
      { def: 16, sz: 64 }, // SPR_COCHONNET
    ];
    for (const { def, sz } of defs) {
      const rect = hdSprites[def];
      if (!rect) continue;
      const atlas = hdAtlases[rect[0]];
      if (!atlas) continue;

      // Isoler d'abord la boule dans un carré propre (aucun pixel voisin de l'atlas)
      const iso = document.createElement('canvas');
      iso.width = sz;
      iso.height = sz;
      const ictx = iso.getContext('2d');
      ictx.imageSmoothingEnabled = true;
      ictx.imageSmoothingQuality = 'high';
      ictx.drawImage(atlas, rect[1], rect[2], rect[3], rect[4], 0, 0, sz, sz);

      // Générer la bande horizontale de 16 angles (16 * sz x sz)
      const strip = document.createElement('canvas');
      strip.width = sz * 16;
      strip.height = sz;
      const sctx = strip.getContext('2d');
      sctx.imageSmoothingEnabled = true;
      sctx.imageSmoothingQuality = 'high';
      const half = sz * 0.5;
      for (let k = 0; k < 16; k++) {
        const ang = (k * Math.PI * 2) / 16;
        sctx.save();
        sctx.translate(k * sz + half, half);
        sctx.rotate(ang);
        sctx.drawImage(iso, -half, -half, sz, sz);
        sctx.restore();
      }
      bouleStrips[def] = { canvas: strip, sz };
    }
  }

  // Inputs
  let keyP1 = 0;
  let keyStat = 0;
  let touchStick = 0;
  let touchBtns = 0;
  let touchStat = 0;
  let gamepadsConnected = 0;
  let hudHideTimer = null;
  let prevHelpCombo = false;

  // 30 FPS pacing (logique interne 60 Hz = 2 pas par image -> vitesse 100 % normale, charge GPU /2)
  const FRAME_MS = 1000 / 30;
  let lastTick = 0;
  let accum = 0;
  let fpsCount = 0;
  let fpsStamp = performance.now();

  // Audio
  let audioCtx = null;
  let masterGain = null;
  let audioMuted = false;
  const sfxRaw = {};
  const sfxBuffers = {};
  let musiquesData = null;
  let currentMusic = null;
  let musicTimer = null;
  let musicVoices = [null, null, null, null];

  // Cache couleurs CSS pour palettes texte & fond (zéro allocation string par frame)
  const palFgCss = new Array(16).fill('#ffffff');
  const palShCss = new Array(16).fill('#000000');
  const palFgRaw = new Uint32Array(16);
  const palShRaw = new Uint32Array(16);
  let lastBgRaw = 0xffffffff;
  let lastBgCss = '#000000';

  function u32ToCss(c) {
    const r = c & 0xff;
    const g = (c >>> 8) & 0xff;
    const b = (c >>> 16) & 0xff;
    return `rgb(${r},${g},${b})`;
  }

  function setStatus(text, mode = 'idle') {
    statusText.textContent = text;
    statusDot.className = 'status-dot ' + mode;
  }

  function setTouchEnabled(enabled) {
    arcadeRoot.classList.toggle('touch-enabled', enabled);
    btnTouchToggle.classList.toggle('active', enabled);
  }

  function showHudTemporarily() {
    arcadeRoot.classList.remove('hud-hidden');
    if (hudHideTimer) {
      clearTimeout(hudHideTimer);
      hudHideTimer = null;
    }
    if ((isSmartTV || gamepadsConnected > 0) && !arcadeRoot.classList.contains('touch-enabled') && helpModal.classList.contains('hidden')) {
      hudHideTimer = setTimeout(() => {
        if (running && helpModal.classList.contains('hidden') && !arcadeRoot.classList.contains('touch-enabled')) {
          arcadeRoot.classList.add('hud-hidden');
        }
      }, 4500);
    }
  }

  function requestFullscreenSafe() {
    if (document.fullscreenElement) return;
    const fn = arcadeRoot.requestFullscreen || arcadeRoot.webkitRequestFullscreen;
    if (typeof fn === 'function') {
      try {
        const res = fn.call(arcadeRoot);
        if (res && res.catch) res.catch(() => {});
      } catch {}
    }
  }

  // ---- Web Audio ----

  function midiToFreq(midi) {
    return 440 * Math.pow(2, (midi - 69) / 12);
  }

  function stopVoice(ch) {
    const v = musicVoices[ch];
    if (!v) return;
    try {
      const now = audioCtx.currentTime;
      v.gain.gain.cancelScheduledValues(now);
      v.gain.gain.setTargetAtTime(0.0001, now, 0.02);
      v.osc.stop(now + 0.08);
    } catch {}
    musicVoices[ch] = null;
  }

  function stopMusic(keepName = false) {
    if (musicTimer) {
      clearInterval(musicTimer);
      musicTimer = null;
    }
    for (let ch = 0; ch < 4; ch++) stopVoice(ch);
    if (!keepName) currentMusic = null;
  }

  function startMusicVoice(ch, midi, volByte) {
    if (!audioCtx || audioMuted || !masterGain) return;
    stopVoice(ch);
    const osc = audioCtx.createOscillator();
    const gain = audioCtx.createGain();
    const now = audioCtx.currentTime;

    if (ch === 0) osc.type = 'triangle';
    else if (ch === 1) osc.type = 'sawtooth';
    else osc.type = 'sine';
    osc.frequency.setValueAtTime(midiToFreq(midi), now);

    const baseVol = (volByte / 127) * (ch === 0 ? 0.14 : ch === 1 ? 0.09 : 0.055);
    gain.gain.setValueAtTime(0.0001, now);
    gain.gain.linearRampToValueAtTime(baseVol, now + 0.015);
    gain.gain.exponentialRampToValueAtTime(Math.max(0.0005, baseVol * 0.55), now + 0.25);

    let lpf = null;
    if (ch === 1) {
      lpf = audioCtx.createBiquadFilter();
      lpf.type = 'lowpass';
      lpf.frequency.setValueAtTime(420, now);
      osc.connect(lpf);
      lpf.connect(gain);
    } else {
      osc.connect(gain);
    }
    gain.connect(masterGain);
    osc.onended = () => {
      try { osc.disconnect(); gain.disconnect(); if (lpf) lpf.disconnect(); } catch {}
    };
    osc.start(now);
    musicVoices[ch] = { osc, gain };
  }

  function playMusic(name) {
    stopMusic();
    if (!musiquesData || !musiquesData[name]) return;
    currentMusic = name;
    if (!audioCtx || audioCtx.state !== 'running' || audioMuted) return;

    const song = musiquesData[name];
    const rowMs = (song.vitesse / 60) * 1000;
    const maps = song.voices.map((evs) => {
      const m = new Map();
      for (const e of evs) m.set(e[0], e);
      return m;
    });

    let row = 0;
    const step = () => {
      if (currentMusic !== name || !audioCtx || audioMuted) return;
      for (let ch = 0; ch < 4; ch++) {
        const ev = maps[ch].get(row);
        if (!ev) continue;
        if (ev[1] < 0) stopVoice(ch);
        else startMusicVoice(ch, ev[1], ev[3]);
      }
      row++;
      if (row >= song.rows) {
        if (song.boucle) row = 0;
        else stopMusic();
      }
    };
    step();
    musicTimer = setInterval(step, rowMs);
  }

  function decodeAllSfx() {
    if (!audioCtx) return;
    for (const [id, ab] of Object.entries(sfxRaw)) {
      if (sfxBuffers[id]) continue;
      audioCtx.decodeAudioData(ab.slice(0)).then((buf) => {
        sfxBuffers[id] = buf;
      }).catch(() => {});
    }
  }

  function playSfx(name) {
    if (!audioCtx || audioCtx.state !== 'running' || audioMuted || !masterGain) return;
    const buf = sfxBuffers[name];
    if (!buf) return;
    try {
      const src = audioCtx.createBufferSource();
      const g = audioCtx.createGain();
      g.gain.value = 0.65;
      src.buffer = buf;
      src.connect(g);
      g.connect(masterGain);
      src.onended = () => { try { src.disconnect(); g.disconnect(); } catch {} };
      src.start();
    } catch {}
  }

  function ensureAudio() {
    ensureKeepAwake();
    const Ctor = window.AudioContext || window.webkitAudioContext;
    if (!Ctor) return;
    if (!audioCtx) {
      try {
        audioCtx = new Ctor();
        masterGain = audioCtx.createGain();
        masterGain.gain.value = audioMuted ? 0 : 1;
        masterGain.connect(audioCtx.destination);
        decodeAllSfx();
      } catch {
        return;
      }
    }
    if (audioCtx.state === 'suspended') {
      audioCtx.resume().then(() => {
        audioUnlockBanner.classList.add('hidden');
        if (currentMusic && !musicTimer) playMusic(currentMusic);
      }).catch(() => {});
    } else {
      audioUnlockBanner.classList.add('hidden');
      if (currentMusic && !musicTimer) playMusic(currentMusic);
    }
  }

  window.__neoPlaySound = (cmd) => {
    if (cmd === 3 || cmd === SND_MUSIQUE_STOP) {
      stopMusic();
      return;
    }
    if (SFX_NAMES[cmd]) {
      playSfx(SFX_NAMES[cmd]);
      return;
    }
    if (MUSIC_NAMES[cmd]) {
      playMusic(MUSIC_NAMES[cmd]);
    }
  };

  // ---- Rendu GPU HD 1440x1080 (Display-List -> Canvas2D) ----

  window.__neoPresentFrame = () => {
    if (!Module || !pktPtr) return;

    const u8 = Module.HEAPU8;
    const u16 = Module.HEAPU16;
    const i16 = Module.HEAP16;
    const u32 = Module.HEAPU32;
    const base32 = pktPtr >>> 2;

    const bgRgba = u32[base32 + (OFF_BG_RGBA >>> 2)];
    const sprCount = u32[base32 + (OFF_SPR_COUNT >>> 2)];
    const logoShine = u32[base32 + (OFF_LOGO_SHINE >>> 2)];

    // 1. Fond (cache string CSS)
    if (bgRgba !== lastBgRaw) {
      lastBgRaw = bgRgba;
      lastBgCss = u32ToCss(bgRgba);
    }
    ctx.fillStyle = lastBgCss;
    ctx.fillRect(0, 0, CANVAS_W, CANVAS_H);

    // 2. Sprites HD ordonnés (LSPC 0..383) — coordonnées entières + setTransform sans save/restore
    const sprBase = pktPtr + OFF_SPRITES;
    for (let i = 0; i < sprCount; i++) {
      const off = sprBase + i * SPR_CMD_BYTES;
      const o16 = off >>> 1;
      const def = u16[o16];
      const rect = hdSprites[def];
      if (!rect) continue;

      const x = i16[o16 + 1];
      const y = i16[o16 + 2];
      const outW = u16[o16 + 3];
      const outH = u16[o16 + 4];
      const miroir = u8[off + 10];
      const angle = u8[off + 11];

      const atlas = hdAtlases[rect[0]];
      if (!atlas) continue;

      const isWide = wideSet.has(def);
      const isTileWide = tileWideSet.has(def);
      const dx = isWide ? 0 : ((OX + x * SCALE_U) | 0);
      const dy = (y * SCALE_U) | 0;
      const dw = isWide ? CANVAS_W : (((outW * SCALE_U) + 0.5) | 0);
      const dh = ((outH * SCALE_U) + 0.5) | 0;
      if (dx + dw <= 0 || dx >= CANVAS_W || dy + dh <= 0 || dy >= CANVAS_H) continue;

      const stripInfo = bouleStrips[def];
      if (stripInfo) {
        // Carré parfait (side = dh) pour éviter tout effet ovale (zoom H Neo Geo quantifié) + zéro setTransform
        const side = dh;
        const bx = (dx + ((dw - side) >> 1)) | 0;
        const frame = (angle >>> 4) & 15;
        const sz = stripInfo.sz;
        ctx.drawImage(stripInfo.canvas, frame * sz, 0, sz, sz, bx, dy, side, side);
      } else if (miroir) {
        ctx.setTransform(-1, 0, 0, 1, dx + dw, dy);
        ctx.drawImage(atlas, rect[1], rect[2], rect[3], rect[4], 0, 0, dw, dh);
        ctx.setTransform(1, 0, 0, 1, 0, 0);
      } else {
        ctx.drawImage(atlas, rect[1], rect[2], rect[3], rect[4], dx, dy, dw, dh);
      }

      // Étendre les bandes de vitesse / sol cinématique sur les marges 16:9 gauche/droite
      if (isTileWide && dw > 0) {
        if (x <= 0) {
          for (let tx = dx - dw; tx + dw > 0; tx -= dw) {
            ctx.drawImage(atlas, rect[1], rect[2], rect[3], rect[4], tx, dy, dw, dh);
          }
        }
        if (x + outW >= VIRT_W) {
          for (let tx = dx + dw; tx < CANVAS_W; tx += dw) {
            ctx.drawImage(atlas, rect[1], rect[2], rect[3], rect[4], tx, dy, dw, dh);
          }
        }
      }

      // Reflet lumineux animé sur le logo titre HD (sans allocation de dégradé sur TV)
      if (def === logoDef && logoShine !== 0xffffffff && !is720p) {
        const t = logoShine / 900;
        const bandY = (dy + dh * t) | 0;
        const bandH = (dh * 0.16) | 0;
        ctx.globalCompositeOperation = 'lighter';
        ctx.fillStyle = 'rgba(255,248,200,0.22)';
        ctx.fillRect(dx, Math.max(dy, bandY - (bandH >> 1)), dw, bandH);
        ctx.globalCompositeOperation = 'source-over';
      }
    }

    // 3. Calque fixe 40x28 mis en cache LIGNE PAR LIGNE sur fixCanvas (zéro strokeText -> ultra-fluide TV)
    const fgBase = base32 + (OFF_FIX_PAL_FG >>> 2);
    const shBase = base32 + (OFF_FIX_PAL_SH >>> 2);
    let palDirty = fixDirtyForce;
    for (let p = 0; p < 16; p++) {
      const f = u32[fgBase + p];
      const s = u32[shBase + p];
      if (f !== palFgRaw[p]) { palFgRaw[p] = f; palFgCss[p] = u32ToCss(f); palDirty = true; }
      if (s !== palShRaw[p]) { palShRaw[p] = s; palShCss[p] = u32ToCss(s); palDirty = true; }
    }

    const chBase = pktPtr + OFF_FIX_CH;
    const palBase = pktPtr + OFF_FIX_PAL;
    if (palDirty) {
      fixDirtyForce = false;
      fixCtx.clearRect(0, 0, fixCanvas.width, fixCanvas.height);
    }

    const fontPx = Math.round(CELL_H * 0.80);
    const shOff = is720p ? 2.5 : 3.5;
    let fontReady = false;

    for (let row = 0; row < FIX_ROWS; row++) {
      const rowOff = row * FIX_COLS;
      let rowDirty = palDirty;
      if (!rowDirty) {
        for (let col = 0; col < FIX_COLS; col++) {
          const idx = rowOff + col;
          if (u8[chBase + idx] !== lastFixCh[idx] || u8[palBase + idx] !== lastFixPal[idx]) {
            rowDirty = true;
            break;
          }
        }
      }
      if (!rowDirty) continue;

      if (!fontReady) {
        fixCtx.font = `800 ${fontPx}px "DejaVu Sans Mono", "JetBrains Mono", "Liberation Mono", ui-monospace, monospace`;
        fixCtx.textAlign = 'center';
        fixCtx.textBaseline = 'middle';
        fontReady = true;
      }
      const ry = (row * CELL_H) | 0;
      const rh = Math.ceil(CELL_H) + 2;
      if (!palDirty) fixCtx.clearRect(0, ry, fixCanvas.width, rh);

      const cy = row * CELL_H + CELL_H * 0.54;
      for (let col = 0; col < FIX_COLS; col++) {
        const idx = rowOff + col;
        const ch = u8[chBase + idx];
        const pal = u8[palBase + idx] & 15;
        lastFixCh[idx] = ch;
        lastFixPal[idx] = pal;
        if (ch <= 32 || ch >= 128) continue;
        const cx = col * CELL_W + CELL_W * 0.5;
        const txt = String.fromCharCode(ch);
        fixCtx.fillStyle = palShCss[pal];
        fixCtx.fillText(txt, cx + shOff, cy + shOff);
        fixCtx.fillText(txt, cx - 1, cy - 1);
        fixCtx.fillStyle = palFgCss[pal];
        fixCtx.fillText(txt, cx, cy);
      }
    }

    ctx.drawImage(fixCanvas, OX | 0, 0);

    fpsCount++;
  };

  // ---- Gamepads (1P & 2P — Xbox, LG TV USB/BT, PS4/PS5, 8BitDo) ----

  let _gpOutP = 0, _gpOutSt = 0, _gpOutCombo = false;
  function readPad(gp) {
    let p = 0;
    let st = 0;
    const ax = gp.axes;
    const bt = gp.buttons;
    const axX = ax[0] || 0;
    const axY = ax[1] || 0;
    const dz = 0.28;
    if (axY < -dz || (bt[12] && bt[12].pressed)) p |= CNT.UP;
    if (axY >  dz || (bt[13] && bt[13].pressed)) p |= CNT.DOWN;
    if (axX < -dz || (bt[14] && bt[14].pressed)) p |= CNT.LEFT;
    if (axX >  dz || (bt[15] && bt[15].pressed)) p |= CNT.RIGHT;

    if (bt[0] && bt[0].pressed) p |= CNT.A;
    if (bt[1] && bt[1].pressed) p |= CNT.B;
    if (bt[2] && bt[2].pressed) p |= CNT.C;
    if (bt[3] && bt[3].pressed) p |= CNT.D;
    if (bt[9] && bt[9].pressed) st |= 1;
    if (bt[8] && bt[8].pressed) st |= 2;
    _gpOutP = p;
    _gpOutSt = st;
    _gpOutCombo = !!(bt[4] && bt[4].pressed && bt[5] && bt[5].pressed);
  }

  function updateGamepadState() {
    let gp1 = 0, gp2 = 0, st = 0, combo = false;
    let count = 0;
    let pad0 = null, pad1 = null;
    if (navigator.getGamepads) {
      const raw = navigator.getGamepads();
      for (let i = 0; i < raw.length; i++) {
        const g = raw[i];
        if (g && g.connected) {
          if (count === 0) pad0 = g;
          else if (count === 1) pad1 = g;
          count++;
        }
      }
    }
    if (count !== gamepadsConnected) {
      gamepadsConnected = count;
      if (count > 0) {
        gamepadBadge.textContent = count >= 2 ? '🎮 2P' : '🎮 1P';
        gamepadBadge.classList.remove('hidden');
        if (!isTouchDevice) {
          setTouchEnabled(false);
          showHudTemporarily();
        }
      } else {
        gamepadBadge.classList.add('hidden');
        arcadeRoot.classList.remove('hud-hidden');
      }
    }

    if (pad0) {
      readPad(pad0);
      gp1 = _gpOutP;
      if (_gpOutSt & 1) st |= STAT.START1;
      if (_gpOutSt & 2) st |= STAT.SELECT1;
      if (_gpOutCombo) combo = true;
    }
    if (pad1) {
      readPad(pad1);
      gp2 = _gpOutP;
      if (_gpOutSt & 1) st |= STAT.START2;
      if (_gpOutSt & 2) st |= STAT.SELECT2;
      if (_gpOutCombo) combo = true;
    }

    if (combo && !prevHelpCombo) {
      helpModal.classList.toggle('hidden');
      if (!helpModal.classList.contains('hidden')) arcadeRoot.classList.remove('hud-hidden');
      else showHudTemporarily();
    }
    prevHelpCombo = combo;

    if (gp1 || gp2 || st) {
      ensureAudio();
      if (xboxHintBanner && !xboxHintBanner.classList.contains('hidden')) {
        xboxHintBanner.classList.add('hidden');
      }
      if (!hudHideTimer && !arcadeRoot.classList.contains('hud-hidden')) {
        showHudTemporarily();
      }
    }

    const p1 = keyP1 | touchStick | touchBtns | gp1;
    const statAll = keyStat | touchStat | st;
    return (p1 & 0xff) | ((gp2 & 0xff) << 8) | ((statAll & 0xff) << 16);
  }

  // ---- Boucle 60 Hz (Asyncify sans ré-entrance WASM) ----

  function rafLoop(now) {
    requestAnimationFrame(rafLoop);
    if (!running) {
      lastTick = now;
      return;
    }
    const packedInput = updateGamepadState();

    const dt = Math.min(now - lastTick, 100);
    lastTick = now;
    accum += dt;

    // Tolérance 3.5 ms pour caler exactement à 30 FPS sur écran 60 Hz / 120 Hz sans sauter d'image
    if (accum >= FRAME_MS - 3.5 && window.__neoNextFrame) {
      accum -= FRAME_MS;
      if (accum < 0) accum = 0;
      else if (accum > FRAME_MS) accum = FRAME_MS;
      const wake = window.__neoNextFrame;
      window.__neoNextFrame = null;
      wake(packedInput);
    }

    if (now - fpsStamp >= 500) {
      if (!arcadeRoot.classList.contains('hud-hidden')) {
        const fps = Math.round((fpsCount * 1000) / (now - fpsStamp));
        fpsCounter.textContent = `${fps} FPS`;
      }
      fpsCount = 0;
      fpsStamp = now;
    }
  }

  // ---- Contrôles tactiles & clavier / télécommande LG ----

  function setupTouch() {
    let activeId = null;
    const maxR = 40;
    const dead = 10;

    const moveStick = (cx0, cy0) => {
      const r = virtualStick.getBoundingClientRect();
      let dx = cx0 - (r.left + r.width / 2);
      let dy = cy0 - (r.top + r.height / 2);
      const dist = Math.hypot(dx, dy);
      if (dist > maxR) { dx = (dx / dist) * maxR; dy = (dy / dist) * maxR; }
      stickPuck.style.transform = `translate(${dx.toFixed(1)}px, ${dy.toFixed(1)}px)`;
      let m = 0;
      if (dist > dead) {
        const a = Math.atan2(dy, dx);
        if (Math.cos(a) > 0.38)  m |= CNT.RIGHT;
        if (Math.cos(a) < -0.38) m |= CNT.LEFT;
        if (Math.sin(a) > 0.38)  m |= CNT.DOWN;
        if (Math.sin(a) < -0.38) m |= CNT.UP;
      }
      touchStick = m;
    };

    const endStick = () => {
      activeId = null;
      touchStick = 0;
      stickPuck.style.transform = 'translate(0px, 0px)';
    };

    virtualStick.addEventListener('pointerdown', (e) => {
      e.preventDefault();
      ensureAudio();
      activeId = e.pointerId;
      virtualStick.setPointerCapture(e.pointerId);
      moveStick(e.clientX, e.clientY);
    });
    virtualStick.addEventListener('pointermove', (e) => {
      if (e.pointerId === activeId) { e.preventDefault(); moveStick(e.clientX, e.clientY); }
    });
    virtualStick.addEventListener('pointerup', (e) => { if (e.pointerId === activeId) endStick(); });
    virtualStick.addEventListener('pointercancel', (e) => { if (e.pointerId === activeId) endStick(); });

    const activeBtns = new Map();
    const btnEls = Array.from(document.querySelectorAll('[data-btn]'));
    const recompute = () => {
      let bm = 0, sm = 0;
      const names = new Set(activeBtns.values());
      for (const n of names) {
        if (n === 'START') sm |= STAT.START1;
        else if (CNT[n]) bm |= CNT[n];
      }
      touchBtns = bm;
      touchStat = sm;
      for (const el of btnEls) el.classList.toggle('pressed', names.has(el.dataset.btn));
    };

    for (const el of btnEls) {
      el.addEventListener('pointerdown', (e) => {
        e.preventDefault();
        ensureAudio();
        el.setPointerCapture(e.pointerId);
        activeBtns.set(e.pointerId, el.dataset.btn);
        recompute();
      });
      const rel = (e) => {
        if (!activeBtns.has(e.pointerId)) return;
        e.preventDefault();
        activeBtns.delete(e.pointerId);
        recompute();
      };
      el.addEventListener('pointerup', rel);
      el.addEventListener('pointercancel', rel);
      el.addEventListener('contextmenu', (e) => e.preventDefault());
    }
  }

  function mapKeyEvent(e) {
    if (isSmartTV && !isXbox) {
      if (e.code === 'Enter' || e.keyCode === 13) return { b: CNT.A, s: 0 };
      if (e.keyCode === 461 || e.keyCode === 404) return { b: CNT.B, s: 0 };
      if (e.keyCode === 403 || e.keyCode === 415 || e.keyCode === 19 || e.keyCode === 179) return { b: 0, s: STAT.START1 };
      if (e.keyCode === 405) return { b: CNT.C, s: 0 };
      if (e.keyCode === 406) return { b: CNT.D, s: 0 };
    }
    return { b: KEY_P1[e.code] || 0, s: KEY_STAT[e.code] || 0 };
  }

  function setupKeyboard() {
    window.addEventListener('keydown', (e) => {
      if (e.code === 'Escape' && !helpModal.classList.contains('hidden')) {
        helpModal.classList.add('hidden');
        return;
      }
      const { b, s } = mapKeyEvent(e);
      if (b || s) {
        e.preventDefault();
        ensureAudio();
        if (b) keyP1 |= b;
        if (s) keyStat |= s;
      }
    });
    window.addEventListener('keyup', (e) => {
      const { b, s } = mapKeyEvent(e);
      if (b) { e.preventDefault(); keyP1 &= ~b; }
      if (s) { e.preventDefault(); keyStat &= ~s; }
    });
    window.addEventListener('blur', () => { keyP1 = 0; keyStat = 0; });
  }

  function setupUI() {
    applyResolution(isSmartTV && !isXbox);
    btnRes.addEventListener('click', () => applyResolution(!is720p));

    if (isSmartTV) {
      arcadeRoot.classList.add('tv-mode');
      setTouchEnabled(false);
      if (isXbox) xboxHintBanner.classList.remove('hidden');
    } else if (isTouchDevice) {
      setTouchEnabled(true);
    } else {
      setTouchEnabled(false);
    }

    btnXboxHintClose.addEventListener('click', () => xboxHintBanner.classList.add('hidden'));
    audioUnlockBanner.addEventListener('click', () => {
      ensureAudio();
      requestFullscreenSafe();
      showHudTemporarily();
    });

    btnAudio.addEventListener('click', () => {
      ensureAudio();
      audioMuted = !audioMuted;
      if (masterGain) masterGain.gain.value = audioMuted ? 0 : 1;
      if (audioMuted) stopMusic(true);
      else if (currentMusic) playMusic(currentMusic);
      btnAudio.textContent = audioMuted ? '🔇' : '🔊';
      btnAudio.classList.toggle('active', !audioMuted);
    });

    btnTouchToggle.addEventListener('click', () => {
      const on = !arcadeRoot.classList.contains('touch-enabled');
      setTouchEnabled(on);
      if (on) arcadeRoot.classList.remove('hud-hidden');
    });

    btnFullscreen.addEventListener('click', () => {
      ensureAudio();
      if (!document.fullscreenElement) requestFullscreenSafe();
      else document.exitFullscreen?.().catch(() => {});
    });

    btnHelp.addEventListener('click', () => helpModal.classList.remove('hidden'));
    btnHelpClose.addEventListener('click', () => helpModal.classList.add('hidden'));
    helpModal.addEventListener('click', (e) => { if (e.target === helpModal) helpModal.classList.add('hidden'); });

    window.addEventListener('mousemove', () => {
      if (arcadeRoot.classList.contains('hud-hidden')) showHudTemporarily();
    }, { passive: true });
    window.addEventListener('gamepadconnected', updateGamepadState);
    window.addEventListener('gamepaddisconnected', updateGamepadState);
  }

  function loadImage(url) {
    return new Promise((resolve, reject) => {
      const img = new Image();
      img.decoding = 'async';
      img.onload = () => {
        // Pré-décoder en mémoire avant le démarrage (évite les bugs de sous-rectangles ImageBitmap sur webOS)
        if (typeof img.decode === 'function') {
          img.decode().then(() => resolve(img)).catch(() => resolve(img));
        } else {
          resolve(img);
        }
      };
      img.onerror = () => reject(new Error(`Impossible de charger ${url}`));
      img.src = url;
    });
  }

  async function bootstrap() {
    setupUI();
    setupKeyboard();
    setupTouch();

    try {
      if (typeof window.createNeoPetanqueModule !== 'function') {
        throw new Error('core/neopetanque.js introuvable — exécutez ./tools/build_wasm.sh');
      }

      setStatus('Chargement WASM & manifeste HD…', 'idle');
      const [mod, manifestRes, musRes] = await Promise.all([
        window.createNeoPetanqueModule(),
        fetch(`assets/hd/manifest.json?t=${Date.now()}`, { cache: 'no-store' }),
        fetch('assets/musiques.json'),
      ]);
      if (!manifestRes.ok) throw new Error('assets/hd/manifest.json introuvable');
      const manifest = await manifestRes.json();
      if (musRes.ok) musiquesData = await musRes.json();

      Module = mod;
      hdSprites = manifest.sprites;
      wideSet = new Set(manifest.wide || []);
      tileWideSet = new Set(manifest.tileWide || []);
      const assetVer = manifest.v || String(Date.now());

      // Charger les atlas WebP HD en parallèle avec versionnement anti-cache
      const total = manifest.atlases.length;
      let loaded = 0;
      overlayDesc.textContent = `Chargement des sprites HD 1080p (0/${total})…`;
      hdAtlases = await Promise.all(
        manifest.atlases.map(async (name) => {
          const img = await loadImage(`assets/hd/${name}?v=${assetVer}`);
          loaded++;
          loadProgress.style.width = `${Math.round((loaded / total) * 100)}%`;
          overlayDesc.textContent = `Chargement des sprites HD 1080p (${loaded}/${total})…`;
          return img;
        })
      );
      buildBouleStrips();

      // Précharger les 10 bruitages MP3 en arrière-plan
      Promise.all(
        Object.values(SFX_NAMES).map(async (name) => {
          try {
            const r = await fetch(`assets/sons/${name}.mp3`);
            if (r.ok) sfxRaw[name] = await r.arrayBuffer();
          } catch {}
        })
      ).then(() => decodeAllSfx());

      pktPtr = Module._web_get_frame_packet();
      logoDef = Module._web_get_logo_def();
      running = true;
      ensureKeepAwake();
      lastTick = performance.now();
      screenOverlay.classList.add('hidden');
      audioUnlockBanner.classList.remove('hidden');
      setStatus(is720p ? '720p 16:9 · 30 FPS' : '1080p 16:9 · 30 FPS', 'running');

      requestAnimationFrame(rafLoop);
      Module._web_start_game();
    } catch (err) {
      console.error(err);
      overlayTitle.textContent = 'Erreur de démarrage';
      overlayDesc.textContent = err.message;
      setStatus(err.message, 'error');
    }
  }

  bootstrap();
})();
