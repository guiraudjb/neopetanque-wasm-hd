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
  const OFF_FADE_ALPHA  = 16;
  const OFF_FIX_PAL_FG  = 20;
  const OFF_FIX_PAL_SH  = 84;
  const OFF_FIX_CH      = 148;
  const OFF_FIX_PAL     = 1268;
  const OFF_SPRITES     = 2388;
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
    20: 'parc',
    21: 'plage',
    22: 'dakar',
    23: 'bangkok',
  };
  const VOICE_NAMES = {
    24: 'voix_titre',
    25: 'voix_carreau',
    26: 'voix_tir',
    27: 'voix_biberon',
    28: 'voix_parfait',
    29: 'voix_devant',
    30: 'voix_bonus',
    31: 'voix_challenger',
    32: 'voix_championne',
    33: 'voix_partie',
    34: 'voix_victoire',
    35: 'voix_perdu',
    36: 'voix_boule_devant',
    37: 'voix_bec',
    38: 'voix_poussee',
    39: 'voix_palet',
    40: 'voix_casquette',
    41: 'voix_double',
    42: 'voix_but_noye',
    43: 'voix_sautee',
    44: 'voix_mene_pleine',
    45: 'voix_fanny',
  };
  const SND_MUSIQUE_STOP = 19;
  const MUSIC_VER = 32;
  const WT_DECOR_SET = new Set([113, 114, 115, 297, 298]);
  const WT_ABORDS_SET = new Set([196, 197, 198, 299, 300]);
  const WT_PERSO_BASES = [17, 38, 59, 80, 333, 354];
  const WT_INTRO_BASES = [229, 259, 266, 273, 377, 384];
  const WT_SHEET_W = 1960;
  const WT_SHEET_H = 1176;
  // Planches de gestes : la version (gf, gm, gt) est tenue par pays dans assets/wt/manifest.json (tools/integrer_gestes.py).
  const gesteVer = (n) => (n ? `${MUSIC_VER}g${n}` : MUSIC_VER);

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
  const urlParams = new URLSearchParams(window.location.search || '');
  const forceMode = (urlParams.get('mode') || '').toLowerCase();
  const isXbox = /xbox/i.test(ua);
  const isLGWebOS = !!(window.webOS || window.PalmSystem || window.NetCastBack) || /web0s|webos|lgbrowser|lgtv|netcast/i.test(ua);
  const isLowMem = typeof navigator.deviceMemory === 'number' && navigator.deviceMemory <= 2;
  const isSmartTV = forceMode === 'tv' || (forceMode !== 'hd' && (isXbox || isLGWebOS || isLowMem || /tizen|smart-?tv|googletv|android tv|crkey|aft[a-z]|viera|bravia|hisense|philips|sonycebrowser|hbbtv/i.test(ua)));
  const useTvPack = forceMode === 'tv' || (forceMode !== 'hd' && isSmartTV && !isXbox);
  const isTouchDevice = !isSmartTV && ((navigator.maxTouchPoints > 0) || ('ontouchstart' in window));

  // DOM
  const arcadeRoot = document.getElementById('arcade-stage');
  const canvas = document.getElementById('screen');

  // Renderer GPU : WebGL 1 prioritaire (batching GPU natif, zéro overhead Skia 2D sur TV LG),
  // avec repli transparent vers Canvas 2D si WebGL indisponible.
  let gl = null;
  let ctx = null;
  if (forceMode !== '2d') {
    const glOpts = { alpha: false, antialias: false, depth: false, stencil: false, powerPreference: 'high-performance', preserveDrawingBuffer: false };
    gl = canvas.getContext('webgl', glOpts) || canvas.getContext('experimental-webgl', glOpts);
  }
  if (!gl) {
    ctx = canvas.getContext('2d', { alpha: false });
  }
  const useWebGL = !!gl;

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

  // Filtrage bilinéaire GPU matériel (mode Canvas 2D fallback)
  if (ctx) {
    ctx.imageSmoothingEnabled = true;
    ctx.imageSmoothingQuality = 'low';
  }

  // ---- Police arcade 7x7 (dessinée pour le jeu) : traits de 2 pixels, lettres qui remplissent la case ----
  // Une chaîne de 7 lignes de 7 colonnes par caractère ('#' = pixel allumé). Minuscules -> majuscules ;
  // un caractère absent retombe sur la police système.
  const ARCADE_GLYPHS = {
    A: ['  ###  ', ' ## ## ', '##   ##', '##   ##', '#######', '##   ##', '##   ##'],
    B: ['###### ', '##   ##', '##   ##', '###### ', '##   ##', '##   ##', '###### '],
    C: ['  #### ', ' ##  ##', '##     ', '##     ', '##     ', ' ##  ##', '  #### '],
    D: ['#####  ', '##  ## ', '##   ##', '##   ##', '##   ##', '##  ## ', '#####  '],
    E: ['#######', '##     ', '##     ', '###### ', '##     ', '##     ', '#######'],
    F: ['#######', '##     ', '##     ', '###### ', '##     ', '##     ', '##     '],
    G: ['  #####', ' ##    ', '##     ', '##  ###', '##   ##', ' ##  ##', '  #####'],
    H: ['##   ##', '##   ##', '##   ##', '#######', '##   ##', '##   ##', '##   ##'],
    I: [' ######', '   ##  ', '   ##  ', '   ##  ', '   ##  ', '   ##  ', ' ######'],
    J: ['   ####', '     ##', '     ##', '     ##', '##   ##', '##   ##', ' ##### '],
    K: ['##   ##', '##  ## ', '## ##  ', '####   ', '#####  ', '## ### ', '##  ###'],
    L: ['##     ', '##     ', '##     ', '##     ', '##     ', '##     ', '#######'],
    M: ['##   ##', '### ###', '#######', '## # ##', '##   ##', '##   ##', '##   ##'],
    N: ['##   ##', '###  ##', '#### ##', '## ####', '##  ###', '##   ##', '##   ##'],
    O: [' ##### ', '##   ##', '##   ##', '##   ##', '##   ##', '##   ##', ' ##### '],
    P: ['###### ', '##   ##', '##   ##', '###### ', '##     ', '##     ', '##     '],
    Q: [' ##### ', '##   ##', '##   ##', '##   ##', '## # ##', '##  ## ', ' #### #'],
    R: ['###### ', '##   ##', '##   ##', '###### ', '## ##  ', '##  ## ', '##   ##'],
    S: [' ##### ', '##   ##', '##     ', ' ##### ', '     ##', '##   ##', ' ##### '],
    T: ['#######', '  ##   ', '  ##   ', '  ##   ', '  ##   ', '  ##   ', '  ##   '],
    U: ['##   ##', '##   ##', '##   ##', '##   ##', '##   ##', '##   ##', ' ##### '],
    V: ['##   ##', '##   ##', '##   ##', '### ###', ' ##### ', '  ###  ', '   #   '],
    W: ['##   ##', '##   ##', '##   ##', '## # ##', '#######', '### ###', '##   ##'],
    X: ['##   ##', '### ###', ' ##### ', '  ###  ', ' ##### ', '### ###', '##   ##'],
    Y: ['##   ##', '##   ##', '### ###', ' ##### ', '  ###  ', '  ###  ', '  ###  '],
    Z: ['#######', '    ###', '   ### ', '  ###  ', ' ###   ', '###    ', '#######'],
    0: [' ##### ', '##   ##', '##  ###', '## # ##', '###  ##', '##   ##', ' ##### '],
    1: ['  ##   ', ' ###   ', '####   ', '  ##   ', '  ##   ', '  ##   ', '###### '],
    2: [' ##### ', '##   ##', '     ##', '  #### ', ' ##    ', '##     ', '#######'],
    3: [' ##### ', '##   ##', '     ##', '  #### ', '     ##', '##   ##', ' ##### '],
    4: ['   ### ', '  #### ', ' ## ## ', '##  ## ', '#######', '    ## ', '    ## '],
    5: ['#######', '##     ', '###### ', '     ##', '     ##', '##   ##', ' ##### '],
    6: ['  #### ', ' ##    ', '##     ', '###### ', '##   ##', '##   ##', ' ##### '],
    7: ['#######', '##   ##', '    ## ', '   ##  ', '  ##   ', '  ##   ', '  ##   '],
    8: [' ##### ', '##   ##', '##   ##', ' ##### ', '##   ##', '##   ##', ' ##### '],
    9: [' ##### ', '##   ##', '##   ##', ' ######', '     ##', '    ## ', ' ####  '],
    '!': ['  ##   ', '  ##   ', '  ##   ', '  ##   ', '  ##   ', '       ', '  ##   '],
    '.': ['       ', '       ', '       ', '       ', '       ', '  ##   ', '  ##   '],
    ',': ['       ', '       ', '       ', '       ', '  ##   ', '  ##   ', ' ##    '],
    ':': ['       ', '  ##   ', '  ##   ', '       ', '  ##   ', '  ##   ', '       '],
    ';': ['       ', '  ##   ', '  ##   ', '       ', '  ##   ', '  ##   ', ' ##    '],
    '-': ['       ', '       ', '       ', ' ##### ', '       ', '       ', '       '],
    '+': ['       ', '  ##   ', '  ##   ', '###### ', '  ##   ', '  ##   ', '       '],
    '=': ['       ', '       ', '###### ', '       ', '###### ', '       ', '       '],
    '/': ['     ##', '    ## ', '   ##  ', '  ##   ', ' ##    ', '##     ', '#      '],
    '<': ['    ## ', '   ##  ', '  ##   ', ' ##    ', '  ##   ', '   ##  ', '    ## '],
    '>': [' ##    ', '  ##   ', '   ##  ', '    ## ', '   ##  ', '  ##   ', ' ##    '],
    '?': [' ##### ', '##   ##', '    ## ', '   ##  ', '   ##  ', '       ', '   ##  '],
    '(': ['   ##  ', '  ##   ', ' ##    ', ' ##    ', ' ##    ', '  ##   ', '   ##  '],
    ')': ['  ##   ', '   ##  ', '    ## ', '    ## ', '    ## ', '   ##  ', '  ##   '],
    '[': [' ####  ', ' ##    ', ' ##    ', ' ##    ', ' ##    ', ' ##    ', ' ####  '],
    ']': ['  #### ', '    ## ', '    ## ', '    ## ', '    ## ', '    ## ', '  #### '],
    '*': ['       ', ' ## ## ', '  ###  ', '#######', '  ###  ', ' ## ## ', '       '],
    '%': ['##   ##', '##  ## ', '   ##  ', '  ##   ', ' ##    ', '##  ## ', '#   ## '],
    '&': [' ####  ', '##  ## ', ' ####  ', '#### ##', '## ### ', '##  ## ', ' ### ##'],
    '#': [' ## ## ', '#######', ' ## ## ', ' ## ## ', ' ## ## ', '#######', ' ## ## '],
    "'": ['  ##   ', '  ##   ', ' ##    ', '       ', '       ', '       ', '       '],
    '"': [' ## ## ', ' ## ## ', '       ', '       ', '       ', '       ', '       '],
    '_': ['       ', '       ', '       ', '       ', '       ', '       ', '#######'],
    '|': ['  ##   ', '  ##   ', '  ##   ', '  ##   ', '  ##   ', '  ##   ', '  ##   '],
  };
  let arcadeAtlas = {};          // palette -> { canvas, sw, sh, ox, oy }
  let arcadeAtlasCell = '';
  function arcadeGlyph(ch) {
    let c = String.fromCharCode(ch);
    if (c >= 'a' && c <= 'z') c = c.toUpperCase();
    return ARCADE_GLYPHS[c] || null;
  }
  // Planche des 95 caractères imprimables pour une palette : contour + ombre portée (couleur d'ombre),
  // lettre pleine dont le haut est éclairci (dégradé façon borne d'arcade).
  function arcadeAtlasFor(pal) {
    const key = `${CELL_W}x${CELL_H}`;
    if (arcadeAtlasCell !== key) { arcadeAtlas = {}; arcadeAtlasCell = key; }
    if (arcadeAtlas[pal]) return arcadeAtlas[pal];
    const pw = Math.max(1, Math.floor(CELL_W / 8.5));
    const ph = Math.max(1, Math.floor((CELL_H - 3) / 7));
    const o = 1;
    const d = Math.max(1, Math.round(ph * 0.4));
    const gw = 7 * pw, gh = 7 * ph;
    const sw = gw + o + Math.max(o, d), sh = gh + o + Math.max(o, d);
    const cv = document.createElement('canvas');
    cv.width = sw * 96; cv.height = sh;
    const g = cv.getContext('2d');
    const glyphCv = document.createElement('canvas');
    glyphCv.width = gw; glyphCv.height = gh;
    const gg = glyphCv.getContext('2d');
    const paint = (rows, color) => {
      gg.globalCompositeOperation = 'source-over';
      gg.clearRect(0, 0, gw, gh);
      gg.fillStyle = color;
      for (let y = 0; y < 7; y++) {
        const r = rows[y];
        for (let x = 0; x < 7; x++) if (r.charCodeAt(x) === 35) gg.fillRect(x * pw, y * ph, pw, ph);
      }
    };
    for (let ch = 33; ch < 128; ch++) {
      const rows = arcadeGlyph(ch);
      if (!rows) continue;
      const x0 = (ch - 32) * sw;
      paint(rows, palShCss[pal]);
      for (const [dx, dy] of [[-o, 0], [o, 0], [0, -o], [0, o], [-o, -o], [o, -o], [-o, o], [o, o], [d, d]]) {
        g.drawImage(glyphCv, x0 + o + dx, o + dy);
      }
      paint(rows, palFgCss[pal]);
      gg.globalCompositeOperation = 'source-atop';
      gg.fillStyle = 'rgba(255,255,255,0.38)';
      gg.fillRect(0, 0, gw, ph * 3);
      gg.fillStyle = 'rgba(0,0,0,0.12)';
      gg.fillRect(0, ph * 5, gw, ph * 2);
      g.drawImage(glyphCv, x0 + o, o);
    }
    return (arcadeAtlas[pal] = { canvas: cv, sw, sh, ox: o + gw / 2, oy: o + gh / 2 });
  }

  // Calque texte hors-écran mis en cache LIGNE PAR LIGNE (upload/blit uniquement des lignes non vides)
  const fixCanvas = document.createElement('canvas');
  const fixCtx = fixCanvas.getContext('2d');
  const rowCanvas = document.createElement('canvas');
  const rowCtx = rowCanvas.getContext('2d');
  const lastFixCh = new Uint8Array(FIX_ROWS * FIX_COLS);
  const lastFixPal = new Uint8Array(FIX_ROWS * FIX_COLS);
  const rowHasText = new Uint8Array(FIX_ROWS);
  let fixDirtyForce = true;
  let is720p = isSmartTV && !isXbox;

  // ---- État WebGL 1 (batching GPU sans allocation par image) ----
  const GL_MAX_QUADS = 600;
  let glProg = null;
  let glVbo = null;
  let glURes = null;
  let glTextures = [];
  let glTexW = [];
  let glTexH = [];
  let glFixTex = null;
  let glFixW = 0;
  let glFixH = 0;
  let glWhiteTex = null;
  let glBlackTex = null;
  const glVerts = new Float32Array(GL_MAX_QUADS * 24);
  const glRunTex = new Int32Array(GL_MAX_QUADS);
  const glRunStart = new Int32Array(GL_MAX_QUADS);
  const glRunCount = new Int32Array(GL_MAX_QUADS);
  let glVertCount = 0;
  let glRunLen = 0;
  let glCurTex = -1;

  function initWebGL() {
    if (!gl) return;
    const vsSrc =
      'attribute vec2 aPos;attribute vec2 aUv;uniform vec2 uRes;varying vec2 vUv;' +
      'void main(){vec2 z=aPos/uRes;gl_Position=vec4(z.x*2.0-1.0,1.0-z.y*2.0,0.0,1.0);vUv=aUv;}';
    const fsSrc =
      'precision mediump float;uniform sampler2D uTex;varying vec2 vUv;' +
      'void main(){gl_FragColor=texture2D(uTex,vUv);}';

    const compile = (type, src) => {
      const sh = gl.createShader(type);
      gl.shaderSource(sh, src);
      gl.compileShader(sh);
      return sh;
    };
    const prog = gl.createProgram();
    gl.attachShader(prog, compile(gl.VERTEX_SHADER, vsSrc));
    gl.attachShader(prog, compile(gl.FRAGMENT_SHADER, fsSrc));
    gl.linkProgram(prog);
    gl.useProgram(prog);
    glProg = prog;

    glVbo = gl.createBuffer();
    gl.bindBuffer(gl.ARRAY_BUFFER, glVbo);
    gl.bufferData(gl.ARRAY_BUFFER, glVerts.byteLength, gl.DYNAMIC_DRAW);

    const aPos = gl.getAttribLocation(prog, 'aPos');
    const aUv = gl.getAttribLocation(prog, 'aUv');
    gl.enableVertexAttribArray(aPos);
    gl.enableVertexAttribArray(aUv);
    gl.vertexAttribPointer(aPos, 2, gl.FLOAT, false, 16, 0);
    gl.vertexAttribPointer(aUv, 2, gl.FLOAT, false, 16, 8);

    glURes = gl.getUniformLocation(prog, 'uRes');
    gl.uniform1i(gl.getUniformLocation(prog, 'uTex'), 0);

    gl.pixelStorei(gl.UNPACK_PREMULTIPLY_ALPHA_WEBGL, true);
    gl.enable(gl.BLEND);
    gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);

    // Texture 1x1 blanche (pour le reflet métallique du logo en 1080p)
    glWhiteTex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, glWhiteTex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([255, 248, 200, 56]));

    // Texture 1x1 noire (pour le fondu au noir entre écrans)
    glBlackTex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, glBlackTex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.NEAREST);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.NEAREST);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([0, 0, 0, 255]));

    canvas.addEventListener('webglcontextlost', (e) => e.preventDefault(), false);
  }

  function glUploadAtlas(img) {
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
    return tex;
  }

  function glRecreateFixTexture(w, h) {
    if (!gl) return;
    if (glFixTex) gl.deleteTexture(glFixTex);
    glFixW = w;
    glFixH = h;
    glFixTex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, glFixTex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, w, h, 0, gl.RGBA, gl.UNSIGNED_BYTE, null);
  }

  function glPushQuad(texIdx, x0, y0, x1, y1, u0, v0, u1, v1) {
    if (glVertCount + 6 > GL_MAX_QUADS * 6) return;
    const b = glVertCount * 4;
    glVerts[b]      = x0; glVerts[b + 1]  = y0; glVerts[b + 2]  = u0; glVerts[b + 3]  = v0;
    glVerts[b + 4]  = x1; glVerts[b + 5]  = y0; glVerts[b + 6]  = u1; glVerts[b + 7]  = v0;
    glVerts[b + 8]  = x0; glVerts[b + 9]  = y1; glVerts[b + 10] = u0; glVerts[b + 11] = v1;
    glVerts[b + 12] = x1; glVerts[b + 13] = y0; glVerts[b + 14] = u1; glVerts[b + 15] = v0;
    glVerts[b + 16] = x1; glVerts[b + 17] = y1; glVerts[b + 18] = u1; glVerts[b + 19] = v1;
    glVerts[b + 20] = x0; glVerts[b + 21] = y1; glVerts[b + 22] = u0; glVerts[b + 23] = v1;

    if (texIdx === glCurTex && glRunLen > 0) {
      glRunCount[glRunLen - 1] += 6;
    } else {
      glRunTex[glRunLen] = texIdx;
      glRunStart[glRunLen] = glVertCount;
      glRunCount[glRunLen] = 6;
      glRunLen++;
      glCurTex = texIdx;
    }
    glVertCount += 6;
  }

  initWebGL();

  const targetFps = useTvPack ? 30 : 60;

  function statusLabel() {
    const res = is720p ? '720p' : '1080p';
    const pack = useTvPack ? ' TV' : '';
    const api = useWebGL ? 'WebGL' : '2D';
    return `${res}${pack} · ${api} · ${targetFps} FPS`;
  }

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
    if (ctx) {
      ctx.imageSmoothingEnabled = true;
      ctx.imageSmoothingQuality = 'low';
    }
    const fw = Math.ceil(VIRT_W * SCALE_U);
    fixCanvas.width = fw;
    fixCanvas.height = CANVAS_H;
    rowCanvas.width = fw;
    rowCanvas.height = Math.ceil(CELL_H);
    if (gl) {
      gl.viewport(0, 0, CANVAS_W, CANVAS_H);
      gl.uniform2f(glURes, CANVAS_W, CANVAS_H);
      glRecreateFixTexture(fw, CANVAS_H);
    }
    fixDirtyForce = true;
    btnRes.textContent = is720p ? '720p' : '1080p';
    btnRes.classList.toggle('active', !is720p);
    if (running) setStatus(statusLabel(), 'running');
  }

  let Module = null;
  let pktPtr = 0;
  let logoDef = -1;
  let hdAtlases = [];
  let hdSprites = [];
  let hdRot = [];
  let hdAnim = [];
  let hdReac = {};
  let wideSet = new Set();
  let tileWideSet = new Set();
  let portraitSet = new Set();
  let hudFrameCanvas = null;
  let glHudFrameIdx = -1;
  let running = false;

  // World Tour (115 pays / 230 joueurs) : chargement paresseux zéro-bloat VRAM
  let wtManifest = null;
  let speciaux = null;                // personnages spéciaux (identifiants 231..232)
  const WT_ID_SPECIAL = 231, WT_ID_MAX = 232;
  let glWtDecorIdx = -1;
  let glWtAbordsIdx = -1;
  let glWtPortraitIdx = -1;
  let glWtSheetFIdx = -1;
  let glWtSheetMIdx = -1;
  let wtDecorImg = null;
  let wtAbordsImg = null;
  let wtSheetFImg = null;
  let wtSheetMImg = null;
  // Ambiance d'un pays (passants, animaux) : planche assets/wt/ambiance/NNN_slug.webp. Le moteur
  // marque ses sprites génériques d'un tag d'angle 32 + 8 * emplacement + image (ambiance.c).
  let ambIndex = null;
  let ambDefs = new Set();
  const ambState = { pays: -1, ready: false, img: null, tex: -1, t: null };
  function ambTagged(def, angle) { return angle >= 32 && angle < 88 && ambDefs.has(def); }
  // [sx, sy, w, h, centré, pose de marche de référence] de la case d'un tag dans la planche du pays
  function ambCell(angle) {
    const slot = (angle - 32) >> 3, img = angle & 7, C = ambIndex.case;
    let row = slot, col = img % 6, key = ambIndex.slots[slot], ref = null;
    if (slot === 3 && img === 6) { key = 'oiseau_2'; [row, col] = ambIndex.fixes.oiseau_2; ref = ambState.t.oiseau; }
    else if (slot === 6) { key = 'bord_repos'; [row, col] = ambIndex.fixes.bord_repos; ref = ambState.t.bord; }
    const t = ambState.t[key];
    if (!t) return null;
    const centre = slot === 4;
    return [col * C + ((C - t[0]) >> 1), row * C + (centre ? ((C - t[1]) >> 1) : C - t[1]), t[0], t[1], centre, ref];
  }
  // Rectangle d'arrivée. La boîte du sprite générique donne la taille voulue par le moteur
  // (ambiance.c, placement du pays) : la case au sol est posée par sa HAUTEUR (un chameau reste
  // plus haut qu'un homme, quelle que soit sa longueur), centrée et posée en bas ; une pose fixe
  // (repos, picore) prend la longueur de la pose de marche de la même bête ; le vol tient dans la boîte.
  function ambDest(cell, dx, dy, dw, dh) {
    const ref = cell[5];
    const k = cell[4] ? Math.min(dw / cell[2], dh / cell[3])
      : ref ? (dh / ref[1]) * ref[0] / cell[2]
      : dh / cell[3];
    const ow = cell[2] * k, oh = cell[3] * k;
    const ox = dx + (dw - ow) / 2;
    const oy = cell[4] ? dy + (dh - oh) / 2 : dy + dh - oh;
    return [ox, oy, ow, oh];
  }
  function ambCharger(pays) {
    const e = ambIndex && ambIndex.pays && ambIndex.pays[String(pays)];
    if (!e) { ambState.pays = -1; ambState.ready = false; return; }
    if (ambState.pays === pays && (ambState.ready || ambState.loading)) return;
    ambState.pays = pays; ambState.ready = false; ambState.t = e.t; ambState.loading = true;
    loadImage(`assets/wt/ambiance/${e.f}?v=${MUSIC_VER}`, 0).then((img) => {
      ambState.loading = false;
      if (ambState.pays !== pays) return;
      ambState.img = img;
      if (ambState.tex >= 0) glUpdateDynamicTex(ambState.tex, img);
      ambState.ready = true;
    }).catch(() => { ambState.loading = false; });
  }

  // Équipes composées (partie libre, en ligne) : 6 emplacements de planches World Tour,
  // emplacement e*3+k (équipe e, membre k). Tag de sprite 128 + 16 * emplacement.
  const COMPO_SLOTS = 6;
  const compoState = {
    active: false,
    ids: new Array(COMPO_SLOTS).fill(0),
    imgs: new Array(COMPO_SLOTS).fill(null),
    ready: new Array(COMPO_SLOTS).fill(false),
    req: 0,
  };
  const glCompoIdx = new Array(COMPO_SLOTS).fill(-1);

  // Quiz de Fanny (bonus World Tour) : tenue du pays affichée en grand (sprite portrait de Fanny
  // tagué angle 6) et tenue portée par Fanny dans tout le jeu (portrait recadré sur le buste).
  // Images assets/wt/fanny/NNN.webp (512x704), voix assets/wt/quiz/voix/<clé>.mp3.
  let FANNY_PORTRAIT_DEF = -1;
  const FANNY_BUSTE = [0.28, 0.005, 0.72, 0.325];    // u0, v0, u1, v1 du portrait recadré
  const fannyImg = {
    quiz: { pays: -1, img: null, ready: false, tex: -1, req: 0 },
    tenue: { pays: -1, img: null, ready: false, tex: -1, req: 0 },
    gestes: { pays: -1, img: null, ready: false, tex: -1, req: 0 },
    bustes: { pays: -1, img: null, ready: false, tex: -1, req: 0, gb: null },   // joie / déception, voir integrer_bustes_tenues.py
  };
  // Fanny en jeu (attente, pointer, tirer) dans la tenue portée : planche 1960x456, mêmes cases que les
  // lignes 720 et 948 des planches World Tour. null : sprite d'origine (réactions, ou planche absente).
  function fannyGesteCell(def, angle) {
    if (!fannyImg.gestes.ready || angle >= 128) return null;
    const off = def - WT_PERSO_BASES[0];
    if (off < 0 || off >= 21 || off === 1 || off === 2) return null;
    const c = wtSheetCell(def, angle);
    return [c[0], c[1] - 720, c[2], c[3]];
  }
  // Buste pour l'écran VS : 64 % de la largeur de l'image, hauteur au format du sprite.
  function fannyBusteVs(dw, dh) {
    const cw = 0.64, ch = Math.min(0.6, cw * (512 / 704) * (dh / Math.max(1, dw)));
    return [(1 - cw) / 2, 0, (1 + cw) / 2, ch];
  }
  function fannyCharger(slot, pays) {
    const st = fannyImg[slot];
    if (st.pays === pays && (st.ready || pays < 0)) return;
    st.pays = pays;
    st.ready = false;
    st.img = null;
    const req = ++st.req;
    if (pays < 0) return;
    const img = new Image();
    img.decoding = 'async';
    img.onload = () => {
      if (st.req !== req) return;
      st.img = img;
      if (useWebGL) glUpdateDynamicTex(st.tex, img);
      st.ready = true;
    };
    const num = String(pays + 1).padStart(3, '0');
    if (slot === 'gestes') {
      const c = wtManifest && wtManifest.countries && wtManifest.countries[pays];
      if (!c || !c.gt) { st.pays = -1; return; }          // tenue sans planche de gestes, ou manifeste pas encore lu
      img.src = `assets/wt/fanny/gestes/${num}.webp?v=${gesteVer(c.gt)}`;
      return;
    }
    if (slot === 'bustes') {
      const c = wtManifest && wtManifest.countries && wtManifest.countries[pays];
      if (!c || !c.gb) { st.pays = -1; return; }          // pas encore de bustes : Fanny en tenue classique
      st.gb = c.gb;
      img.src = `assets/wt/fanny/bustes/${num}.webp?v=${gesteVer(c.gb[0])}`;
      return;
    }
    img.src = `assets/wt/fanny/${num}.webp?v=${MUSIC_VER}`;
  }
  // Mode triche, seulement en local (localhost, 127.0.0.1, *.localhost) : un bouton « Gagner »
  // termine la partie, l'épreuve ou la question du quiz en cours sur une victoire du joueur.
  // Absent du site publié : le bouton n'est jamais créé hors d'un hôte local.
  function installerTricheLocale() {
    const h = location.hostname;
    const local = h === 'localhost' || h === '127.0.0.1' || h === '[::1]' || h === '::1' || h.endsWith('.localhost');
    if (!local || document.getElementById('triche-gagner') || typeof Module._web_triche_gagner !== 'function') return;
    const b = document.createElement('button');
    b.id = 'triche-gagner';
    b.type = 'button';
    b.textContent = '🏆 Gagner';
    b.title = 'Mode triche (local) : gagner la partie ou le quiz en cours';
    b.style.cssText = 'position:fixed;left:8px;bottom:8px;z-index:9999;padding:6px 12px;border-radius:999px;' +
      'border:1px solid #f5c352;background:rgba(120,20,20,.85);color:#fde68a;font:800 13px system-ui,sans-serif;cursor:pointer';
    b.addEventListener('click', (e) => {
      e.preventDefault();
      b.blur();
      Module._web_triche_gagner();
    });
    document.body.appendChild(b);
  }

  window.__neoFannyQuiz = (pays) => fannyCharger('quiz', pays);
  let fannyTenuePays = -1;
  window.__neoFannyTenue = (pays) => {
    fannyTenuePays = pays;
    fannyCharger('tenue', pays);
    fannyCharger('gestes', pays);
    fannyCharger('bustes', pays);
  };

  // Voix du quiz : clés séparées par des virgules, lues l'une après l'autre ; '' coupe.
  let quizVoixReq = 0;
  let quizVoixSrc = null;
  const quizVoixCache = new Map();
  window.__neoQuizVoix = (liste) => {
    const req = ++quizVoixReq;
    if (quizVoixSrc) { try { quizVoixSrc.stop(); } catch {} quizVoixSrc = null; }
    const cles = (liste || '').split(',').filter(Boolean);
    const charger = (k) => {
      if (quizVoixCache.has(k)) return quizVoixCache.get(k);
      const pr = fetch(`assets/wt/quiz/voix/${k}.mp3`).then((r) => r.arrayBuffer())
        .then((b) => audioCtx.decodeAudioData(b)).catch(() => null);
      quizVoixCache.set(k, pr);
      while (quizVoixCache.size > 12) quizVoixCache.delete(quizVoixCache.keys().next().value);
      return pr;
    };
    const suivante = async (i) => {
      if (i >= cles.length || req !== quizVoixReq) return;
      if (!audioCtx || audioCtx.state !== 'running' || audioMuted || !masterGain) return;
      cles.slice(i + 1, i + 3).forEach(charger);
      const buf = await charger(cles[i]);
      if (req !== quizVoixReq) return;
      if (!buf) { suivante(i + 1); return; }
      try {
        const src = audioCtx.createBufferSource();
        const g = audioCtx.createGain();
        g.gain.value = 1.0;
        src.buffer = buf;
        src.connect(g);
        g.connect(masterGain);
        quizVoixSrc = src;
        src.onended = () => {
          try { src.disconnect(); g.disconnect(); } catch {}
          if (quizVoixSrc === src) quizVoixSrc = null;
          if (req === quizVoixReq) setTimeout(() => suivante(i + 1), 350);
        };
        src.start();
      } catch {}
    };
    if (cles.length && audioCtx) suivante(0);
  };
  let wtPortraitCanvas = null;
  const wtImgCache = new Map();       // LRU max 8 entrées (4 pays decor+abords)
  const wtAnthemCache = new Map();    // LRU max 4 hymnes décodés
  let wtAnthemSource = null;
  let wtAnthemReq = 0;
  let wtReqId = 0;
  const wtState = {
    pays: -1,
    advMode: 0,
    advArch: 0,
    decorReady: false,
    abordsReady: false,
    portraitReady: false,
    sheetFReady: false,
    sheetMReady: false,
    decorOnly: false,
  };

  function isIntroDef(def) {
    for (let i = 0; i < WT_INTRO_BASES.length; i++) {
      if (def >= WT_INTRO_BASES[i] && def < WT_INTRO_BASES[i] + 7) return true;
    }
    return false;
  }

  function wtSheetCell(def, angle) {
    if (portraitSet.has(def)) return [0, 0, 240, 240];
    for (let i = 0; i < WT_INTRO_BASES.length; i++) {
      const ib = WT_INTRO_BASES[i];
      if (def >= ib && def < ib + 7) return [240 + (def - ib) * 220, 0, 220, 240];
    }
    for (let i = 0; i < WT_PERSO_BASES.length; i++) {
      const pb = WT_PERSO_BASES[i];
      if (def >= pb && def < pb + 21) {
        const off = def - pb;
        if (off === 0) return [0, 720, 196, 228];
        if (off === 1) return [((angle & 15) % 6) * 220, 240, 220, 240];
        if (off === 2) return [((angle & 15) % 6) * 220, 480, 220, 240];
        if (off <= 11) return [196 + (off - 3) * 196, 720, 196, 228];
        return [(off - 12) * 196, 948, 196, 228];
      }
    }
    return null;
  }

  // Les 4 joueurs du World Tour qui sont des personnages principaux : planche -> rang dans WT_PERSO_BASES.
  function canonDe(pays, male) {
    if (pays === 12) return male ? 1 : 0;       // France : Marius, Fanny
    if (pays === 59 && !male) return 4;         // Sénégal : Amina
    if (pays === 86 && !male) return 5;         // Thaïlande : Mei
    return -1;
  }

  // Bustes joie / déception des personnages principaux : cases d'atlas plus larges que le sprite (bras levés).
  // Rend [case, demi-largeur de la pose finale] ou null (autre sprite, ou planche d'un joueur du World Tour).
  function reacCase(def, angle) {
    let rang = -1, off = 0;
    for (let i = 0; i < WT_PERSO_BASES.length; i++) {
      off = def - WT_PERSO_BASES[i];
      if (off === 1 || off === 2) { rang = i; break; }
    }
    if (rang < 0) return null;
    if (angle >= 128) {
      const sl = (angle - 128) >> 4;
      if (compoState.active) {
        const id = compoState.ids[sl];
        const c = id && id < WT_ID_SPECIAL ? canonDe((id - 1) >> 1, (id - 1) & 1) : -1;
        if (c >= 0) rang = c;
        else if (compoState.ready[sl]) return null;
      } else if (wtState.pays >= 0 && !wtState.decorOnly) {
        const male = angle >= 144;
        const c = canonDe(wtState.pays, male);
        if (c >= 0) rang = c;
        else if (male ? wtState.sheetMReady : wtState.sheetFReady) return null;
      }
    }
    const fb = fannyImg.bustes;
    if (rang === 0 && angle < 128 && fb.ready) {          // Fanny dans la tenue portée
      const k = (angle & 15) % 6, w = fb.gb[1];
      return [[fb.tex, (k % 3) * w, (((off - 1) * 2) + ((k / 3) | 0)) * 499, w, 499, fb.img], fb.gb[1 + off]];
    }
    const d = WT_PERSO_BASES[rang] + off;
    const demi = hdReac[d];
    return demi && hdAnim[d] ? [hdAnim[d][(angle & 15) % 6], demi] : null;
  }

  // Place du buste : même hauteur et même centre que le sprite ; seul, il est décalé pour garder les poings à l'écran.
  function reacDest(rc, dx, dw, dh, seul) {
    const w = (dh * rc[0][3] / rc[0][4]) | 0;
    let cx = dx + dw / 2;
    if (seul) cx = Math.max(cx, rc[1] * dh);
    return [(cx - w / 2) | 0, w];
  }

  // Un seul gros plan de réaction dans la liste d'affichage ?
  function reacSeule(n, defDe) {
    let k = 0;
    for (let i = 0; i < n; i++) {
      const d = defDe(i);
      for (let j = 0; j < WT_PERSO_BASES.length; j++) {
        if (d === WT_PERSO_BASES[j] + 1 || d === WT_PERSO_BASES[j] + 2) k++;
      }
    }
    return k < 2;
  }

  function glCreateDynamicTex() {
    const tex = gl.createTexture();
    gl.bindTexture(gl.TEXTURE_2D, tex);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_S, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_WRAP_T, gl.CLAMP_TO_EDGE);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MIN_FILTER, gl.LINEAR);
    gl.texParameteri(gl.TEXTURE_2D, gl.TEXTURE_MAG_FILTER, gl.LINEAR);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, 1, 1, 0, gl.RGBA, gl.UNSIGNED_BYTE, new Uint8Array([0, 0, 0, 0]));
    return tex;
  }

  function glUpdateDynamicTex(texIdx, img) {
    if (!useWebGL || texIdx < 0 || !glTextures[texIdx]) return;
    gl.bindTexture(gl.TEXTURE_2D, glTextures[texIdx]);
    gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, img);
    glTexW[texIdx] = img.naturalWidth || img.width || 1;
    glTexH[texIdx] = img.naturalHeight || img.height || 1;
  }

  function wtCachePut(key, val) {
    if (wtImgCache.has(key)) wtImgCache.delete(key);
    wtImgCache.set(key, val);
    while (wtImgCache.size > (useTvPack ? 4 : 8)) {
      const oldest = wtImgCache.keys().next().value;
      wtImgCache.delete(oldest);
    }
  }

  function drawWtFlag(g, w, h, layout, cols) {
    const c0 = cols[0] || '#1f4e8c';
    const c1 = cols[1] || '#ffffff';
    const c2 = cols[2] || '#c8372d';
    g.fillStyle = c0;
    g.fillRect(0, 0, w, h);
    if (layout === 'v3') {
      g.fillStyle = c0; g.fillRect(0, 0, w / 3, h);
      g.fillStyle = c1; g.fillRect(w / 3, 0, w / 3, h);
      g.fillStyle = c2; g.fillRect((2 * w) / 3, 0, w / 3 + 1, h);
    } else if (layout === 'h3') {
      g.fillStyle = c0; g.fillRect(0, 0, w, h / 3);
      g.fillStyle = c1; g.fillRect(0, h / 3, w, h / 3);
      g.fillStyle = c2; g.fillRect(0, (2 * h) / 3, w, h / 3 + 1);
    } else if (layout === 'h2') {
      g.fillStyle = c0; g.fillRect(0, 0, w, h / 2);
      g.fillStyle = c1; g.fillRect(0, h / 2, w, h / 2 + 1);
    } else if (layout === 'cross') {
      g.fillStyle = c0; g.fillRect(0, 0, w, h);
      g.fillStyle = c1;
      g.fillRect(w * 0.38, 0, w * 0.24, h);
      g.fillRect(0, h * 0.38, w, h * 0.24);
      if (c2 !== c0 && c2 !== c1) {
        g.fillStyle = c2;
        g.fillRect(w * 0.44, 0, w * 0.12, h);
        g.fillRect(0, h * 0.44, w, h * 0.12);
      }
    } else if (layout === 'saltire') {
      g.fillStyle = c0; g.fillRect(0, 0, w, h);
      g.strokeStyle = c1; g.lineWidth = w * 0.18;
      g.beginPath(); g.moveTo(0, 0); g.lineTo(w, h); g.moveTo(w, 0); g.lineTo(0, h); g.stroke();
    } else if (layout === 'canton') {
      const stripes = 7;
      for (let i = 0; i < stripes; i++) {
        g.fillStyle = (i & 1) ? c1 : c0;
        g.fillRect(0, (i * h) / stripes, w, h / stripes + 1);
      }
      g.fillStyle = c2;
      g.fillRect(0, 0, w * 0.48, h * 0.52);
      g.fillStyle = c1;
      g.beginPath(); g.arc(w * 0.24, h * 0.26, w * 0.08, 0, Math.PI * 2); g.fill();
    } else if (layout === 'rom') {          // drapeau rom : bleu / vert, roue rouge à 16 rayons
      g.fillStyle = c0; g.fillRect(0, 0, w, h / 2);
      g.fillStyle = c1; g.fillRect(0, h / 2, w, h / 2 + 1);
      const r = Math.min(w, h) * 0.3, cx = w / 2, cy = h / 2;
      g.strokeStyle = c2; g.lineWidth = Math.max(1.5, r * 0.12);
      g.beginPath(); g.arc(cx, cy, r, 0, Math.PI * 2); g.stroke();
      g.lineWidth = Math.max(1, r * 0.06);
      g.beginPath();
      for (let i = 0; i < 16; i++) {
        const a = (i * Math.PI) / 8;
        g.moveTo(cx, cy); g.lineTo(cx + Math.cos(a) * r, cy + Math.sin(a) * r);
      }
      g.stroke();
      g.fillStyle = c2; g.beginPath(); g.arc(cx, cy, r * 0.16, 0, Math.PI * 2); g.fill();
    } else if (layout === 'circle') {
      g.fillStyle = c0; g.fillRect(0, 0, w, h);
      g.fillStyle = c1;
      g.beginPath(); g.arc(w * 0.5, h * 0.44, Math.min(w, h) * 0.26, 0, Math.PI * 2); g.fill();
      if (c2 !== c0 && c2 !== c1) {
        g.fillStyle = c2;
        g.beginPath(); g.arc(w * 0.5, h * 0.44, Math.min(w, h) * 0.14, 0, Math.PI * 2); g.fill();
      }
    }
    const shade = g.createLinearGradient(0, 0, 0, h);
    shade.addColorStop(0, 'rgba(0,0,0,0.18)');
    shade.addColorStop(0.55, 'rgba(0,0,0,0.10)');
    shade.addColorStop(1, 'rgba(0,0,0,0.68)');
    g.fillStyle = shade;
    g.fillRect(0, 0, w, h);
  }

  function drawPlayerSilhouette(g, cx, cy, scale, isFemale, primary, accent) {
    g.save();
    g.translate(cx, cy);
    g.scale(scale, scale);
    // Ombre douce
    g.shadowColor = 'rgba(0,0,0,0.55)';
    g.shadowBlur = 10;
    // Maillot national (épaules + torse)
    g.fillStyle = primary;
    g.strokeStyle = '#14141c';
    g.lineWidth = 4;
    g.beginPath();
    g.moveTo(-58, 72);
    g.quadraticCurveTo(-56, 12, -26, 4);
    g.lineTo(26, 4);
    g.quadraticCurveTo(56, 12, 58, 72);
    g.closePath();
    g.fill();
    g.stroke();
    // Col & bande nationale sur le maillot
    g.shadowBlur = 0;
    g.fillStyle = accent;
    g.fillRect(-52, 34, 104, 12);
    g.beginPath();
    g.moveTo(-18, 4); g.lineTo(0, 22); g.lineTo(18, 4); g.closePath();
    g.fill();
    // Cou + tête
    g.fillStyle = '#f2d3b3';
    g.fillRect(-10, -10, 20, 18);
    g.beginPath();
    g.arc(0, -34, 28, 0, Math.PI * 2);
    g.fill();
    g.stroke();
    // Coiffure distinctive F / H
    g.fillStyle = '#241a18';
    g.beginPath();
    if (isFemale) {
      g.arc(0, -40, 30, Math.PI * 0.92, Math.PI * 2.08);
      g.quadraticCurveTo(36, -12, 26, 6);
      g.lineTo(18, -10);
      g.arc(0, -38, 22, 0.1, Math.PI - 0.1, true);
      g.lineTo(-26, 6);
      g.quadraticCurveTo(-36, -12, -30, -40);
    } else {
      g.arc(0, -42, 29, Math.PI * 0.98, Math.PI * 2.02);
      g.lineTo(24, -44);
      g.quadraticCurveTo(0, -56, -24, -44);
    }
    g.closePath();
    g.fill();
    // Bandeau aux couleurs nationales pour la joueuse
    if (isFemale) {
      g.fillStyle = accent;
      g.fillRect(-26, -54, 52, 7);
    }
    // Petite boule chromée dans la main
    const bg = g.createRadialGradient(34, 46, 2, 38, 50, 14);
    bg.addColorStop(0, '#ffffff');
    bg.addColorStop(0.45, '#cfd6e2');
    bg.addColorStop(1, '#4c5464');
    g.fillStyle = bg;
    g.beginPath(); g.arc(38, 50, 13, 0, Math.PI * 2); g.fill();
    g.strokeStyle = '#14141c'; g.lineWidth = 2.5; g.stroke();
    g.restore();
  }

  function renderWtPortraitCard(c, advMode) {
    if (!wtPortraitCanvas) {
      wtPortraitCanvas = document.createElement('canvas');
      wtPortraitCanvas.width = 256;
      wtPortraitCanvas.height = 256;
    }
    const g = wtPortraitCanvas.getContext('2d');
    const S = 256;
    g.clearRect(0, 0, S, S);
    drawWtFlag(g, S, S, c.fl, c.fc);

    const pCol = c.fc[0] || '#1f4e8c';
    const aCol = c.fc[1] === '#ffffff' && c.fc[2] ? c.fc[2] : (c.fc[1] || '#ffd84a');
    if (advMode === 2) {
      drawPlayerSilhouette(g, 84, 154, 0.84, true, pCol, aCol);
      drawPlayerSilhouette(g, 174, 154, 0.84, false, aCol, pCol);
    } else {
      drawPlayerSilhouette(g, 128, 152, 1.05, advMode === 0, pCol, aCol);
    }

    // Pastille genre (haut gauche) + ISO3 (haut droite)
    const rbox = (x, y, w, h, r) => {
      g.beginPath();
      g.moveTo(x + r, y); g.arcTo(x + w, y, x + w, y + h, r);
      g.arcTo(x + w, y + h, x, y + h, r); g.arcTo(x, y + h, x, y, r);
      g.arcTo(x, y, x + w, y, r); g.closePath();
    };
    const badgeTxt = advMode === 0 ? 'F' : advMode === 1 ? 'H' : 'F+H';
    const badgeCol = advMode === 0 ? '#d9387a' : advMode === 1 ? '#1e78d6' : '#d69a1a';
    g.fillStyle = badgeCol;
    g.strokeStyle = '#ffffff';
    g.lineWidth = 3;
    rbox(10, 10, advMode === 2 ? 58 : 38, 30, 8); g.fill(); g.stroke();
    g.fillStyle = '#ffffff';
    g.font = '900 18px system-ui, sans-serif';
    g.textAlign = 'center'; g.textBaseline = 'middle';
    g.fillText(badgeTxt, advMode === 2 ? 39 : 29, 26);

    g.fillStyle = 'rgba(10, 16, 30, 0.82)';
    rbox(S - 72, 10, 62, 30, 8); g.fill(); g.stroke();
    g.fillStyle = '#ffd84a';
    g.font = '900 17px ui-monospace, monospace';
    g.fillText(c.iso, S - 41, 26);

    // Bandeau nom en bas
    const nom = advMode === 0 ? c.f[0] : advMode === 1 ? c.m[0] : `${c.f[0]} & ${c.m[0]}`;
    g.fillStyle = 'rgba(10, 14, 26, 0.88)';
    g.fillRect(0, S - 46, S, 46);
    g.fillStyle = '#ffd84a';
    g.fillRect(0, S - 48, S, 3);
    g.fillStyle = '#ffffff';
    g.font = advMode === 2 ? '800 18px system-ui, sans-serif' : '900 24px system-ui, sans-serif';
    g.fillText(nom.toUpperCase(), S / 2, S - 22, S - 16);

    glUpdateDynamicTex(glWtPortraitIdx, wtPortraitCanvas);
    wtState.portraitReady = true;
  }

  function stopWtAnthem() {
    wtAnthemReq++;
    if (wtAnthemSource) {
      try { wtAnthemSource.src.stop(); } catch {}
      try { wtAnthemSource.src.disconnect(); wtAnthemSource.gain.disconnect(); } catch {}
      wtAnthemSource = null;
    }
  }

  function compoSheetUrl(id) {
    if (id >= WT_ID_SPECIAL) {               // personnage spécial (assets/wt/speciaux.json)
      const j = speciaux && speciaux.joueurs.find((x) => x.wt === id);
      return j && j.pret ? `assets/wt/${j.f}?v=${MUSIC_VER}` : '';
    }
    if (!id || !wtManifest || !wtManifest.countries) return '';
    const pays = (id - 1) >> 1;
    const male = (id - 1) & 1;
    const c = wtManifest.countries[pays];
    if (!c || !((c.ps || 0) & (male ? 2 : 1))) return '';
    return `assets/wt/persos/${String(pays + 1).padStart(3, '0')}_${c.s}_${male ? 'm' : 'f'}.webp?v=${gesteVer(male ? c.gm : c.gf)}`;
  }

  function compoLoadSlots() {
    const req = compoState.req;
    for (let i = 0; i < COMPO_SLOTS; i++) {
      const id = compoState.ids[i];
      if (!id || compoState.ready[i]) continue;
      const url = compoSheetUrl(id);
      if (!url) continue;
      const key = `compo_${id}`;
      const apply = (img) => {
        if (req !== compoState.req || compoState.ids[i] !== id) return;
        compoState.imgs[i] = img;
        glUpdateDynamicTex(glCompoIdx[i], img);
        compoState.ready[i] = true;
      };
      if (wtImgCache.has(key)) apply(wtImgCache.get(key));
      else loadImage(url, 0).then((img) => { wtCachePut(key, img); apply(img); }).catch(() => {});
    }
  }

  // Texture GL de l'emplacement, envoyée au GPU à la demande (planche reçue avant l'init WebGL).
  function compoTex(sl) {
    if (!compoState.ready[sl] || glCompoIdx[sl] < 0) return -1;
    if (glTexW[glCompoIdx[sl]] <= 1 && compoState.imgs[sl]) glUpdateDynamicTex(glCompoIdx[sl], compoState.imgs[sl]);
    return glTexW[glCompoIdx[sl]] > 1 ? glCompoIdx[sl] : -1;
  }

  // Appelé par le moteur (web_compo_set) : ids[6] = joueur World Tour de chaque emplacement (0 = légende).
  window.__neoSetCompo = (ids) => {
    compoState.req++;
    if (!ids) {
      compoState.active = false;
      compoState.ids.fill(0);
      compoState.ready.fill(false);
      return;
    }
    for (let i = 0; i < COMPO_SLOTS; i++) {
      const id = (ids[i] | 0) > 0 && (ids[i] | 0) <= WT_ID_MAX ? ids[i] | 0 : 0;
      if (compoState.ids[i] !== id) {
        compoState.ids[i] = id;
        compoState.ready[i] = false;
      }
    }
    compoState.active = compoState.ids.some((x) => x > 0);
    compoLoadSlots();
  };

  window.__neoSetWorldTour = (pays, advMode, advArch) => {
    wtReqId++;
    const req = wtReqId;
    if (pays < 0 || !wtManifest || !wtManifest.countries || !wtManifest.countries[pays]) {
      wtState.pays = -1;
      wtState.decorReady = false;
      wtState.abordsReady = false;
      wtState.portraitReady = false;
      wtState.sheetFReady = false;
      wtState.sheetMReady = false;
      ambState.pays = -1;
      ambState.ready = false;
      return;
    }
    const c = wtManifest.countries[pays];
    const sameCountry = wtState.pays === pays;
    wtState.pays = pays;
    wtState.advMode = advMode;
    wtState.advArch = advArch;
    // advMode 3 : décor seul (terrain d'un pays en partie libre / en ligne) : ni portrait ni
    // planches de joueurs du pays, les équipes restent celles choisies.
    wtState.decorOnly = advMode === 3;
    if (!wtState.decorOnly) renderWtPortraitCard(c, advMode);
    else wtState.portraitReady = false;

    if (!sameCountry) {
      wtState.decorReady = false;
      wtState.abordsReady = false;
      wtState.sheetFReady = false;
      wtState.sheetMReady = false;
    }

    const num = String(pays + 1).padStart(3, '0');
    wtMusicPrepare(pays);
    ambCharger(pays);
    const decKey = `d_${num}_${c.s}`;
    const abKey = `a_${num}_${c.s}`;
    const decUrl = `assets/wt/decors/${num}_${c.s}.webp?v=${MUSIC_VER}`;
    const abUrl = `assets/wt/abords/${num}_${c.s}.webp?v=${MUSIC_VER}`;

    const applyDecor = (img) => {
      if (wtReqId !== req || wtState.pays !== pays) return;
      wtDecorImg = img;
      glUpdateDynamicTex(glWtDecorIdx, img);
      wtState.decorReady = true;
    };
    const applyAbords = (img) => {
      if (wtReqId !== req || wtState.pays !== pays) return;
      wtAbordsImg = img;
      glUpdateDynamicTex(glWtAbordsIdx, img);
      wtState.abordsReady = true;
    };
    const applySheetF = (img) => {
      if (wtReqId !== req || wtState.pays !== pays) return;
      wtSheetFImg = img;
      glUpdateDynamicTex(glWtSheetFIdx, img);
      wtState.sheetFReady = true;
    };
    const applySheetM = (img) => {
      if (wtReqId !== req || wtState.pays !== pays) return;
      wtSheetMImg = img;
      glUpdateDynamicTex(glWtSheetMIdx, img);
      wtState.sheetMReady = true;
    };

    if (!wtState.decorReady) {
      if (wtImgCache.has(decKey)) applyDecor(wtImgCache.get(decKey));
      else loadImage(decUrl, 0).then((img) => { wtCachePut(decKey, img); applyDecor(img); }).catch(() => {});
    }
    if (!wtState.abordsReady) {
      if (wtImgCache.has(abKey)) applyAbords(wtImgCache.get(abKey));
      else loadImage(abUrl, 0).then((img) => { wtCachePut(abKey, img); applyAbords(img); }).catch(() => {});
    }

    const psMask = wtState.decorOnly ? 0 : (c.ps || 0);
    if ((psMask & 1) && !wtState.sheetFReady) {
      const sfKey = `pf_${num}_${c.s}`;
      const sfUrl = `assets/wt/persos/${num}_${c.s}_f.webp?v=${gesteVer(c.gf)}`;
      if (wtImgCache.has(sfKey)) applySheetF(wtImgCache.get(sfKey));
      else loadImage(sfUrl, 0).then((img) => { wtCachePut(sfKey, img); applySheetF(img); }).catch(() => {});
    }
    if ((psMask & 2) && !wtState.sheetMReady && advMode >= 1) {
      const smKey = `pm_${num}_${c.s}`;
      const smUrl = `assets/wt/persos/${num}_${c.s}_m.webp?v=${gesteVer(c.gm)}`;
      if (wtImgCache.has(smKey)) applySheetM(wtImgCache.get(smKey));
      else loadImage(smUrl, 0).then((img) => { wtCachePut(smKey, img); applySheetM(img); }).catch(() => {});
    }
  };

  window.__neoPlayWtAnthem = (pays) => {
    stopMusic();
    stopWtAnthem();
    if (pays < 0 || !wtManifest || !wtManifest.countries || !wtManifest.countries[pays]) return;
    if (!audioCtx || audioCtx.state !== 'running' || audioMuted || !masterGain) return;
    const req = ++wtAnthemReq;
    const c = wtManifest.countries[pays];
    const num = String(pays + 1).padStart(3, '0');
    const key = `${num}_${c.s}`;
    const playBuf = (buf) => {
      if (wtAnthemReq !== req || audioMuted || !audioCtx || !masterGain) return;
      try {
        const src = audioCtx.createBufferSource();
        const gain = audioCtx.createGain();
        gain.gain.value = 0.78;
        src.buffer = buf;
        src.connect(gain);
        gain.connect(masterGain);
        const entry = { src, gain };
        wtAnthemSource = entry;
        src.onended = () => {
          try { src.disconnect(); gain.disconnect(); } catch {}
          if (wtAnthemSource === entry) wtAnthemSource = null;
        };
        src.start();
      } catch {}
    };
    if (wtAnthemCache.has(key)) {
      playBuf(wtAnthemCache.get(key));
      return;
    }
    fetch(`assets/wt/hymnes/${key}.mp3?v=${MUSIC_VER}`)
      .then((r) => (r.ok ? r.arrayBuffer() : null))
      .then((ab) => (ab && audioCtx ? audioCtx.decodeAudioData(ab) : null))
      .then((buf) => {
        if (!buf) return;
        wtAnthemCache.set(key, buf);
        while (wtAnthemCache.size > (useTvPack ? 2 : 5)) {
          wtAnthemCache.delete(wtAnthemCache.keys().next().value);
        }
        playBuf(buf);
      })
      .catch(() => {});
  };

  function buildHudFrameCanvas() {
    if (hudFrameCanvas) return hudFrameCanvas;
    const S = 128;
    const c = document.createElement('canvas');
    c.width = S * 4;
    c.height = S;
    const g = c.getContext('2d');
    const styles = [
      // 0: Bleu (repos)
      { bg0: 'rgba(12, 28, 64, 0.72)', bg1: 'rgba(24, 62, 134, 0.78)', border: '#4da3ff', outer: 'rgba(6, 12, 28, 0.85)', glow: null, bw: 4.5 },
      // 1: Bleu (ACTIF - tour en cours)
      { bg0: 'rgba(18, 48, 114, 0.86)', bg1: 'rgba(42, 112, 224, 0.88)', border: '#ffd84a', outer: 'rgba(255, 228, 120, 0.75)', glow: 'rgba(255, 216, 74, 0.42)', bw: 6.5 },
      // 2: Rouge (repos)
      { bg0: 'rgba(62, 14, 22, 0.72)', bg1: 'rgba(132, 28, 38, 0.78)', border: '#ff5c54', outer: 'rgba(28, 6, 10, 0.85)', glow: null, bw: 4.5 },
      // 3: Rouge (ACTIF - tour en cours)
      { bg0: 'rgba(116, 20, 30, 0.86)', bg1: 'rgba(218, 48, 52, 0.88)', border: '#ffd84a', outer: 'rgba(255, 228, 120, 0.75)', glow: 'rgba(255, 216, 74, 0.42)', bw: 6.5 },
    ];
    const rr = (x, y, w, h, r) => {
      g.beginPath();
      g.moveTo(x + r, y);
      g.arcTo(x + w, y, x + w, y + h, r);
      g.arcTo(x + w, y + h, x, y + h, r);
      g.arcTo(x, y + h, x, y, r);
      g.arcTo(x, y, x + w, y, r);
      g.closePath();
    };
    for (let i = 0; i < 4; i++) {
      const st = styles[i];
      const ox = i * S;
      const m = 8;
      const w = S - m * 2;
      const r = 18;
      g.save();
      if (st.glow) {
        g.shadowColor = st.glow;
        g.shadowBlur = 10;
      }
      const grad = g.createLinearGradient(ox, m, ox, m + w);
      grad.addColorStop(0, st.bg1);
      grad.addColorStop(1, st.bg0);
      rr(ox + m, m, w, w, r);
      g.fillStyle = grad;
      g.fill();
      g.shadowBlur = 0;
      // Reflet vitré discret en haut du cadre
      const shine = g.createLinearGradient(ox, m, ox, m + w * 0.45);
      shine.addColorStop(0, 'rgba(255,255,255,0.22)');
      shine.addColorStop(1, 'rgba(255,255,255,0.0)');
      rr(ox + m + 3, m + 3, w - 6, w * 0.45, r - 3);
      g.fillStyle = shine;
      g.fill();
      // Contour externe sombre + bordure principale
      rr(ox + m, m, w, w, r);
      g.lineWidth = st.bw + 3;
      g.strokeStyle = st.outer;
      g.stroke();
      rr(ox + m, m, w, w, r);
      g.lineWidth = st.bw;
      g.strokeStyle = st.border;
      g.stroke();
      g.restore();
    }
    hudFrameCanvas = c;
    return c;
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

  // Cadence 60 FPS natifs hors TV (PC, Xbox, Mobile) ; 30 FPS sur pack TV (2 pas 60 Hz par rendu)
  const FRAME_MS = 1000 / targetFps;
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
  // Rendus orchestrés YuE2 (assets/musiques_yue2/<nom>.ogg, mélodie identique au tracker).
  // Tant qu'un rendu n'est pas décodé (ou si le navigateur ne lit pas l'Ogg), le synthé tracker joue.
  // Pack TV / navigateurs sans Vorbis : <nom>.mp3 mono 22 kHz, boucle jouée sur la fenêtre
  // [debut, debut + duree] de boucles_mp3.json (voir tools/musiques_tv_mp3.py).
  // Sur TV, une seule boucle est décodée à la fois (à la demande) pour borner la mémoire.
  const musicRaw = {};
  const musicBuffers = {};
  const musicFmt = {};
  const musicDecoding = {};
  let musicLoopsMp3 = null;
  // Musiques originales des pays du World Tour (assets/wt/musiques/pNNN.mp3, tools/composer_musiques_pays.py) :
  // pendant un match sur un terrain de pays, elles remplacent la musique du terrain. Seuls les pays listés
  // dans boucles.json ont la leur ; les partitions (pistes.json) servent de repli au synthé.
  const TERRAIN_MUSICS = new Set(['sieste', 'parc', 'plage', 'dakar', 'bangkok']);
  const WT_MUSIC_RE = /^p\d{3}$/;
  let wtMusicData = null;   // promesse { pistes, boucles }
  function wtMusicName(pays) {
    return `p${String(pays + 1).padStart(3, '0')}`;
  }
  function wtMusicLoad() {
    if (!wtMusicData) {
      const j = (u) => fetch(`${u}?v=${MUSIC_VER}`).then((r) => (r.ok ? r.json() : {})).catch(() => ({}));
      wtMusicData = Promise.all([j('assets/wt/musiques/pistes.json'), j('assets/wt/musiques/boucles.json')])
        .then(([pistes, boucles]) => ({ pistes, boucles }));
    }
    return wtMusicData;
  }
  async function wtMusicPrepare(pays) {
    const name = wtMusicName(pays);
    const d = await wtMusicLoad();
    if (!d.boucles[name] || !d.pistes[name] || !musiquesData) return;
    if (!musiquesData[name]) musiquesData[name] = d.pistes[name];
    // une seule musique de pays gardée en mémoire (~13 Mo décodée)
    for (const k of Object.keys(musicBuffers)) if (WT_MUSIC_RE.test(k) && k !== name) delete musicBuffers[k];
    for (const k of Object.keys(musicRaw)) if (WT_MUSIC_RE.test(k) && k !== name) delete musicRaw[k];
    if (!musicBuffers[name] && !musicRaw[name] && !musicDecoding[name]) fetchMusic(name, 'mp3');
    // match déjà commencé sur la musique du terrain : bascule
    if (currentMusic && TERRAIN_MUSICS.has(currentMusic) && wtState.pays === pays) playMusic(currentMusic);
  }
  function musicFor(name) {
    if (!TERRAIN_MUSICS.has(name) || wtState.pays < 0 || !musiquesData) return name;
    const alt = wtMusicName(wtState.pays);
    return musiquesData[alt] ? alt : name;
  }
  const musicLazy = useTvPack;
  let musicSource = null;
  let voiceSource = null;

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
        if (running && helpModal.classList.contains('hidden') && !window.__neoOnlineModalOpen && !arcadeRoot.classList.contains('touch-enabled')) {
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

  function stopMusicSource() {
    const m = musicSource;
    if (!m) return;
    musicSource = null;
    try {
      const now = audioCtx.currentTime;
      m.gain.gain.cancelScheduledValues(now);
      m.gain.gain.setTargetAtTime(0.0001, now, 0.03);
      m.src.stop(now + 0.15);
    } catch {}
  }

  function musicPlaying() {
    return !!(musicTimer || musicSource);
  }

  function stopMusic(keepName = false) {
    stopMusicSource();
    if (musicTimer) {
      clearInterval(musicTimer);
      musicTimer = null;
    }
    for (let ch = 0; ch < 4; ch++) stopVoice(ch);
    stopWtAnthem();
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
    name = musicFor(name);
    stopMusic();
    if (!musiquesData || !musiquesData[name]) return;
    currentMusic = name;
    if (!audioCtx || audioCtx.state !== 'running' || audioMuted) return;

    const song = musiquesData[name];
    const buf = musicBuffers[name];
    if (buf && masterGain) {
      try {
        const src = audioCtx.createBufferSource();
        const gain = audioCtx.createGain();
        gain.gain.value = 0.8;
        src.buffer = buf;
        src.loop = !!song.boucle;
        const fen = buf.__fenetre;
        if (src.loop && fen) {
          src.loopStart = fen.debut;
          src.loopEnd = fen.debut + fen.duree;
        }
        src.connect(gain);
        gain.connect(masterGain);
        const m = { src, gain };
        src.onended = () => {
          try { src.disconnect(); gain.disconnect(); } catch {}
          if (musicSource === m) {
            musicSource = null;
            if (currentMusic === name && !song.boucle) currentMusic = null;
          }
        };
        if (src.loop && fen) src.start(0, fen.debut);
        else src.start();
        musicSource = m;
        return;
      } catch {}
    }
    decodeMusic(name);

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
    decodeAllMusic();
  }

  function isMusicLoop(name) {
    return !!(musiquesData && musiquesData[name] && musiquesData[name].boucle);
  }

  async function fetchMusic(name, fmt) {
    try {
      if (fmt === 'mp3') {
        if (!musicLoopsMp3) {
          musicLoopsMp3 = fetch(`assets/musiques_yue2/boucles_mp3.json?v=${MUSIC_VER}`)
            .then((rj) => (rj.ok ? rj.json() : {})).catch(() => ({}));
        }
        musicLoopsMp3 = await musicLoopsMp3;
      }
      if (WT_MUSIC_RE.test(name)) {
        const d = await wtMusicLoad();
        musicLoopsMp3 = Object.assign(musicLoopsMp3 || {}, { [name]: d.boucles[name] });
      }
      const dir = WT_MUSIC_RE.test(name) ? 'assets/wt/musiques' : 'assets/musiques_yue2';
      const r = await fetch(`${dir}/${name}.${fmt}?v=${MUSIC_VER}`);
      if (!r.ok) return;
      musicRaw[name] = await r.arrayBuffer();
      musicFmt[name] = fmt;
      // TV : seuls les jingles sont décodés d'avance ; les boucles le sont quand elles sont jouées.
      if (!musicLazy || !isMusicLoop(name) || currentMusic === name) decodeMusic(name);
    } catch {}
  }

  function decodeMusic(name) {
    const ab = musicRaw[name];
    if (!audioCtx || !ab || musicBuffers[name] || musicDecoding[name]) return;
    const lazy = musicLazy && isMusicLoop(name);
    if (lazy) {
      // Libère la boucle précédente avant d'en décoder une autre (~10 Mo chacune).
      for (const k of Object.keys(musicBuffers)) if (isMusicLoop(k)) delete musicBuffers[k];
    } else {
      musicRaw[name] = null; // décodée une fois pour toutes
    }
    const fmt = musicFmt[name];
    musicDecoding[name] = true;
    audioCtx.decodeAudioData(lazy ? ab.slice(0) : ab).then((buf) => {
      musicDecoding[name] = false;
      if (lazy && currentMusic !== name) return; // morceau déjà changé
      if (fmt === 'mp3' && musicLoopsMp3 && musicLoopsMp3[name]) buf.__fenetre = musicLoopsMp3[name];
      musicBuffers[name] = buf;
      // Boucle déjà lancée au synthé : bascule sur le rendu orchestré.
      if (currentMusic === name && musicTimer && isMusicLoop(name)) playMusic(name);
    }).catch(() => {
      musicDecoding[name] = false;
      musicRaw[name] = null; // en cas d'échec, le synthé tracker reste
      if (fmt === 'ogg') fetchMusic(name, 'mp3'); // navigateur sans Vorbis (TV, Safari…)
    });
  }

  function decodeAllMusic() {
    if (!audioCtx) return;
    for (const name of Object.keys(musicRaw)) {
      if (musicLazy && isMusicLoop(name) && currentMusic !== name) continue;
      decodeMusic(name);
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

  function playVoice(name) {
    if (!audioCtx || audioCtx.state !== 'running' || audioMuted || !masterGain) return;
    const buf = sfxBuffers[name];
    if (!buf) return;
    if (voiceSource) {
      try { voiceSource.stop(); } catch {}
      voiceSource = null;
    }
    try {
      const src = audioCtx.createBufferSource();
      const g = audioCtx.createGain();
      g.gain.value = 0.95;
      src.buffer = buf;
      src.connect(g);
      g.connect(masterGain);
      voiceSource = src;
      src.onended = () => {
        if (voiceSource === src) voiceSource = null;
        try { src.disconnect(); g.disconnect(); } catch {}
      };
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
        if (currentMusic && !musicPlaying()) playMusic(currentMusic);
      }).catch(() => {});
    } else {
      audioUnlockBanner.classList.add('hidden');
      if (currentMusic && !musicPlaying()) playMusic(currentMusic);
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
    if (VOICE_NAMES[cmd]) {
      playVoice(VOICE_NAMES[cmd]);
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
    const fadeAlpha = u32[base32 + (OFF_FADE_ALPHA >>> 2)];
    const sprBase = pktPtr + OFF_SPRITES;

    if (useWebGL) {
      // ---- CHEMIN WEBGL 1 (batching GPU natif, zéro Skia 2D, 1 seul upload VBO par image) ----
      gl.clearColor((bgRgba & 0xff) / 255, ((bgRgba >>> 8) & 0xff) / 255, ((bgRgba >>> 16) & 0xff) / 255, 1.0);
      gl.clear(gl.COLOR_BUFFER_BIT);

      glVertCount = 0;
      glRunLen = 0;
      glCurTex = -1;
      let shineBox = null;
      let wtPortSlot = 0;
      const compoPort = [0, 0];

      for (let i = 0; i < sprCount; i++) {
        const off = sprBase + i * SPR_CMD_BYTES;
        const o16 = off >>> 1;
        const def = u16[o16];
        const x = i16[o16 + 1];
        const y = i16[o16 + 2];
        const outW = u16[o16 + 3];
        const outH = u16[o16 + 4];
        const miroir = u8[off + 10];
        const angle = u8[off + 11];
        const animFrames = hdAnim[def];
        const ambTag = ambTagged(def, angle);
        const fr = ambTag ? ((angle & 7) % 6) : angle;
        const rect = animFrames ? animFrames[fr % animFrames.length] : hdSprites[def];
        if (!rect) continue;

        const isWide = wideSet.has(def);
        const isTileWide = tileWideSet.has(def);
        const dx = isWide ? 0 : ((OX + x * SCALE_U) | 0);
        const dy = (y * SCALE_U) | 0;
        const dw = isWide ? CANVAS_W : (isTileWide ? (((OX + (x + outW) * SCALE_U) | 0) - dx) : (((outW * SCALE_U) + 0.5) | 0));
        const dh = ((outH * SCALE_U) + 0.5) | 0;
        if (dx + dw <= 0 || dx >= CANVAS_W || dy + dh <= 0 || dy >= CANVAS_H) continue;

        if (ambTag) {      // case de la planche du pays ; rien tant qu'elle n'est pas chargée
          const cell = ambState.ready && ambState.tex >= 0 ? ambCell(angle) : null;
          if (cell) {
            const aw = glTexW[ambState.tex], ah = glTexH[ambState.tex];
            const r = ambDest(cell, dx, dy, dw, dh);
            let u0 = cell[0] / aw, u1 = (cell[0] + cell[2]) / aw;
            if (miroir) { const tmp = u0; u0 = u1; u1 = tmp; }
            glPushQuad(ambState.tex, r[0], r[1], r[0] + r[2], r[1] + r[3], u0, cell[1] / ah, u1, (cell[1] + cell[3]) / ah);
          }
          continue;
        }

        const rc = reacCase(def, angle);
        if (rc) {
          const rr = rc[0], aw = glTexW[rr[0]], ah = glTexH[rr[0]];
          if (!aw) continue;
          const p = reacDest(rc, dx, dw, dh, reacSeule(sprCount, (k) => u16[(sprBase + k * SPR_CMD_BYTES) >>> 1]));
          let u0 = rr[1] / aw, u1 = (rr[1] + rr[3]) / aw;
          if (miroir) { const tmp = u0; u0 = u1; u1 = tmp; }
          glPushQuad(rr[0], p[0], dy, p[0] + p[1], dy + dh, u0, rr[2] / ah, u1, (rr[2] + rr[4]) / ah);
          continue;
        }

        if (glHudFrameIdx >= 0 && angle >= 1 && angle <= 4 && portraitSet.has(def)) {
          const slot = angle - 1;
          const padF = Math.max(2, (dw * 0.06) | 0);
          glPushQuad(glHudFrameIdx, dx - padF, dy - padF, dx + dw + padF, dy + dh + padF,
                     slot * 0.25, 0, (slot + 1) * 0.25, 1);
        }

        // Équipes composées : portraits HUD (ordre de dessin = membre) et sprites taggés 128 + 16 * emplacement
        if (compoState.active) {
          if (portraitSet.has(def) && angle >= 1 && angle <= 4) {
            const team = angle >= 3 ? 1 : 0;
            const sl = team * 3 + Math.min(2, compoPort[team]++);
            const tx = compoTex(sl);
            if (tx >= 0) {
              glPushQuad(tx, dx, dy, dx + dw, dy + dh, 0, 0, 240 / WT_SHEET_W, 240 / WT_SHEET_H);
              continue;
            }
          } else if (angle >= 128) {
            const sl = (angle - 128) >> 4;
            const cell = sl < COMPO_SLOTS ? wtSheetCell(def, angle) : null;
            const tx = cell ? compoTex(sl) : -1;
            if (tx >= 0) {
              let u0 = cell[0] / WT_SHEET_W, u1 = (cell[0] + cell[2]) / WT_SHEET_W;
              const v0 = cell[1] / WT_SHEET_H, v1 = (cell[1] + cell[3]) / WT_SHEET_H;
              if (miroir) { const tmp = u0; u0 = u1; u1 = tmp; }
              glPushQuad(tx, dx, dy, dx + dw, dy + dh, u0, v0, u1, v1);
              continue;
            }
          }
        }

        // Surcharges dynamiques World Tour (décor 16:9, abords sans couture, spritesheet perso Wan 2.2 / avatar)
        if (wtState.pays >= 0) {
          if (WT_DECOR_SET.has(def) && wtState.decorReady && glWtDecorIdx >= 0) {
            glPushQuad(glWtDecorIdx, 0, dy, CANVAS_W, dy + dh, 0, 0, 1, 1);
            continue;
          }
          if (WT_ABORDS_SET.has(def) && wtState.abordsReady && glWtAbordsIdx >= 0) {
            glPushQuad(glWtAbordsIdx, 0, dy, CANVAS_W, dy + dh, 0, 0, 1, 1);
            continue;
          }
          if (!compoState.active && !wtState.decorOnly && portraitSet.has(def) && (angle === 3 || angle === 4)) {
            const slotIdx = wtPortSlot++;
            const useMale = (wtState.advMode === 1) || (wtState.advMode === 2 && slotIdx === 1);
            const shReady = useMale ? wtState.sheetMReady : wtState.sheetFReady;
            const shTex = useMale ? glWtSheetMIdx : glWtSheetFIdx;
            if (shReady && shTex >= 0) {
              glPushQuad(shTex, dx, dy, dx + dw, dy + dh, 0, 0, 240 / WT_SHEET_W, 240 / WT_SHEET_H);
              continue;
            }
            if (wtState.portraitReady && glWtPortraitIdx >= 0) {
              glPushQuad(glWtPortraitIdx, dx, dy, dx + dw, dy + dh, 0, 0, 1, 1);
              continue;
            }
          }
          if (!compoState.active && !wtState.decorOnly && angle >= 128) {
            const cell = wtSheetCell(def, angle);
            if (cell) {
              const useMale = (angle >= 144) || (angle === 128 && wtState.advMode === 1 && isIntroDef(def));
              const shReady = useMale ? wtState.sheetMReady : wtState.sheetFReady;
              const shTex = useMale ? glWtSheetMIdx : glWtSheetFIdx;
              if (shReady && shTex >= 0) {
                let u0 = cell[0] / WT_SHEET_W, u1 = (cell[0] + cell[2]) / WT_SHEET_W;
                const v0 = cell[1] / WT_SHEET_H, v1 = (cell[1] + cell[3]) / WT_SHEET_H;
                if (miroir) { const tmp = u0; u0 = u1; u1 = tmp; }
                glPushQuad(shTex, dx, dy, dx + dw, dy + dh, u0, v0, u1, v1);
                continue;
              }
            }
          }
        }

        if (angle === 7 && def >= WT_INTRO_BASES[0] && def < WT_INTRO_BASES[0] + 7) {
          // écran VS : buste de Fanny dans la tenue choisie (recadré au format du sprite)
          const ft = fannyImg.tenue;
          if (ft.ready) {
            const b = fannyBusteVs(dw, dh);
            glPushQuad(ft.tex, dx, dy, dx + dw, dy + dh, b[0], b[1], b[2], b[3]);
          }
          continue;
        }
        if (def === FANNY_PORTRAIT_DEF) {
          if (angle === 6) {                // quiz : Fanny en tenue, image entière
            const fq = fannyImg.quiz;
            if (fq.ready) glPushQuad(fq.tex, dx, dy, dx + dw, dy + ((dw * 704 / 512) | 0), 0, 0, 1, 1);
            continue;
          }
          const ft = fannyImg.tenue;
          if (ft.ready && (angle <= 4)) {
            glPushQuad(ft.tex, dx, dy, dx + dw, dy + dh, FANNY_BUSTE[0], FANNY_BUSTE[1], FANNY_BUSTE[2], FANNY_BUSTE[3]);
            continue;
          }
        }

        const cg = fannyGesteCell(def, angle);
        if (cg) {
          let u0 = cg[0] / 1960, u1 = (cg[0] + cg[2]) / 1960;
          if (miroir) { const tmp = u0; u0 = u1; u1 = tmp; }
          glPushQuad(fannyImg.gestes.tex, dx, dy, dx + dw, dy + dh, u0, cg[1] / 456, u1, (cg[1] + cg[3]) / 456);
          continue;
        }

        const rotInfo = hdRot[def];
        if (rotInfo) {
          const ti = rotInfo[0];
          const aw = glTexW[ti], ah = glTexH[ti];
          if (!aw) continue;
          const side = dh;
          const bx = (dx + ((dw - side) >> 1)) | 0;
          const rows = rotInfo[6] || 1;
          const mode = rows > 1 ? ((angle >>> 6) & 3) : 0;
          const frame = rows > 1 ? ((angle >>> 2) & 15) : ((angle >>> 4) & 15);
          const sz = rotInfo[3];
          const sx = rotInfo[1] + frame * rotInfo[4];
          const sy = rotInfo[2] + mode * rotInfo[4];
          glPushQuad(ti, bx, dy, bx + side, dy + side, sx / aw, sy / ah, (sx + sz) / aw, (sy + sz) / ah);
        } else {
          const ti = rect[0];
          const aw = glTexW[ti], ah = glTexH[ti];
          if (!aw) continue;
          const pad = isWide ? 0.5 : 0.0;
          let u0 = (rect[1] + pad) / aw;
          let u1 = (rect[1] + rect[3] - pad) / aw;
          const v0 = (rect[2] + pad) / ah;
          const v1 = (rect[2] + rect[4] - pad) / ah;
          if (miroir) { const tmp = u0; u0 = u1; u1 = tmp; }
          glPushQuad(ti, dx, dy, dx + dw, dy + dh, u0, v0, u1, v1);

          if (isTileWide && dw > 0) {
            if (x <= 0) {
              for (let tx = dx - dw; tx + dw > 0; tx -= dw) {
                glPushQuad(ti, tx, dy, tx + dw, dy + dh, u0, v0, u1, v1);
              }
            }
            if (x + outW >= VIRT_W) {
              for (let tx = dx + dw; tx < CANVAS_W; tx += dw) {
                glPushQuad(ti, tx, dy, tx + dw, dy + dh, u0, v0, u1, v1);
              }
            }
          }
        }

        if (def === logoDef && logoShine !== 0xffffffff && !is720p) {
          const t = logoShine / 900;
          const bandY = (dy + dh * t) | 0;
          const bandH = (dh * 0.16) | 0;
          shineBox = [dx, Math.max(dy, bandY - (bandH >> 1)), dx + dw, Math.max(dy, bandY - (bandH >> 1)) + bandH];
        }
      }

      if (glVertCount > 0) {
        gl.bufferSubData(gl.ARRAY_BUFFER, 0, glVerts.subarray(0, glVertCount * 4));
        for (let r = 0; r < glRunLen; r++) {
          gl.bindTexture(gl.TEXTURE_2D, glTextures[glRunTex[r]]);
          gl.drawArrays(gl.TRIANGLES, glRunStart[r], glRunCount[r]);
        }
      }

      if (shineBox && glWhiteTex) {
        glVertCount = 0; glRunLen = 0; glCurTex = -1;
        glPushQuad(0, shineBox[0], shineBox[1], shineBox[2], shineBox[3], 0, 0, 1, 1);
        gl.blendFunc(gl.ONE, gl.ONE);
        gl.bindTexture(gl.TEXTURE_2D, glWhiteTex);
        gl.bufferSubData(gl.ARRAY_BUFFER, 0, glVerts.subarray(0, 24));
        gl.drawArrays(gl.TRIANGLES, 0, 6);
        gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      }
    } else {
      // ---- CHEMIN CANVAS 2D (fallback) ----
      if (bgRgba !== lastBgRaw) {
        lastBgRaw = bgRgba;
        lastBgCss = u32ToCss(bgRgba);
      }
      ctx.fillStyle = lastBgCss;
      ctx.fillRect(0, 0, CANVAS_W, CANVAS_H);
      let wtPortSlot = 0;
      const compoPort = [0, 0];

      for (let i = 0; i < sprCount; i++) {
        const off = sprBase + i * SPR_CMD_BYTES;
        const o16 = off >>> 1;
        const def = u16[o16];
        const x = i16[o16 + 1];
        const y = i16[o16 + 2];
        const outW = u16[o16 + 3];
        const outH = u16[o16 + 4];
        const miroir = u8[off + 10];
        const angle = u8[off + 11];
        const animFrames = hdAnim[def];
        const ambTag = ambTagged(def, angle);
        const fr = ambTag ? ((angle & 7) % 6) : angle;
        const rect = animFrames ? animFrames[fr % animFrames.length] : hdSprites[def];
        if (!rect) continue;

        const atlas = hdAtlases[rect[0]];
        if (!atlas) continue;

        const isWide = wideSet.has(def);
        const isTileWide = tileWideSet.has(def);
        const dx = isWide ? 0 : ((OX + x * SCALE_U) | 0);
        const dy = (y * SCALE_U) | 0;
        const dw = isWide ? CANVAS_W : (isTileWide ? (((OX + (x + outW) * SCALE_U) | 0) - dx) : (((outW * SCALE_U) + 0.5) | 0));
        const dh = ((outH * SCALE_U) + 0.5) | 0;
        if (dx + dw <= 0 || dx >= CANVAS_W || dy + dh <= 0 || dy >= CANVAS_H) continue;

        if (ambTag) {      // case de la planche du pays ; rien tant qu'elle n'est pas chargée
          const cell = ambState.ready && ambState.img ? ambCell(angle) : null;
          if (cell) {
            const r = ambDest(cell, dx, dy, dw, dh);
            if (miroir) {
              ctx.setTransform(-1, 0, 0, 1, r[0] + r[2], r[1]);
              ctx.drawImage(ambState.img, cell[0], cell[1], cell[2], cell[3], 0, 0, r[2], r[3]);
              ctx.setTransform(1, 0, 0, 1, 0, 0);
            } else {
              ctx.drawImage(ambState.img, cell[0], cell[1], cell[2], cell[3], r[0], r[1], r[2], r[3]);
            }
          }
          continue;
        }

        const rc = reacCase(def, angle);
        if (rc) {
          const rr = rc[0], ra = rr[5] || hdAtlases[rr[0]];
          if (!ra) continue;
          const p = reacDest(rc, dx, dw, dh, reacSeule(sprCount, (k) => u16[(sprBase + k * SPR_CMD_BYTES) >>> 1]));
          ctx.setTransform(miroir ? -1 : 1, 0, 0, 1, miroir ? p[0] + p[1] : p[0], dy);
          ctx.drawImage(ra, rr[1], rr[2], rr[3], rr[4], 0, 0, p[1], dh);
          ctx.setTransform(1, 0, 0, 1, 0, 0);
          continue;
        }

        if (angle >= 1 && angle <= 4 && portraitSet.has(def)) {
          const fc = buildHudFrameCanvas();
          const slot = angle - 1;
          const padF = Math.max(2, (dw * 0.06) | 0);
          ctx.drawImage(fc, slot * 128, 0, 128, 128, dx - padF, dy - padF, dw + padF * 2, dh + padF * 2);
        }

        if (compoState.active) {
          if (portraitSet.has(def) && angle >= 1 && angle <= 4) {
            const team = angle >= 3 ? 1 : 0;
            const sl = team * 3 + Math.min(2, compoPort[team]++);
            if (compoState.ready[sl] && compoState.imgs[sl]) {
              ctx.drawImage(compoState.imgs[sl], 0, 0, 240, 240, dx, dy, dw, dh);
              continue;
            }
          } else if (angle >= 128) {
            const sl = (angle - 128) >> 4;
            const cell = sl < COMPO_SLOTS ? wtSheetCell(def, angle) : null;
            const shImg = cell && compoState.ready[sl] ? compoState.imgs[sl] : null;
            if (shImg) {
              if (miroir) {
                ctx.setTransform(-1, 0, 0, 1, dx + dw, dy);
                ctx.drawImage(shImg, cell[0], cell[1], cell[2], cell[3], 0, 0, dw, dh);
                ctx.setTransform(1, 0, 0, 1, 0, 0);
              } else {
                ctx.drawImage(shImg, cell[0], cell[1], cell[2], cell[3], dx, dy, dw, dh);
              }
              continue;
            }
          }
        }

        if (wtState.pays >= 0) {
          if (WT_DECOR_SET.has(def) && wtState.decorReady && wtDecorImg) {
            ctx.drawImage(wtDecorImg, 0, dy, CANVAS_W, dh);
            continue;
          }
          if (WT_ABORDS_SET.has(def) && wtState.abordsReady && wtAbordsImg) {
            ctx.drawImage(wtAbordsImg, 0, dy, CANVAS_W, dh);
            continue;
          }
          if (!compoState.active && !wtState.decorOnly && portraitSet.has(def) && (angle === 3 || angle === 4)) {
            const slotIdx = wtPortSlot++;
            const useMale = (wtState.advMode === 1) || (wtState.advMode === 2 && slotIdx === 1);
            const shImg = useMale ? (wtState.sheetMReady ? wtSheetMImg : null) : (wtState.sheetFReady ? wtSheetFImg : null);
            if (shImg) {
              ctx.drawImage(shImg, 0, 0, 240, 240, dx, dy, dw, dh);
              continue;
            }
            if (wtState.portraitReady && wtPortraitCanvas) {
              ctx.drawImage(wtPortraitCanvas, dx, dy, dw, dh);
              continue;
            }
          }
          if (!compoState.active && !wtState.decorOnly && angle >= 128) {
            const cell = wtSheetCell(def, angle);
            if (cell) {
              const useMale = (angle >= 144) || (angle === 128 && wtState.advMode === 1 && isIntroDef(def));
              const shImg = useMale ? (wtState.sheetMReady ? wtSheetMImg : null) : (wtState.sheetFReady ? wtSheetFImg : null);
              if (shImg) {
                if (miroir) {
                  ctx.setTransform(-1, 0, 0, 1, dx + dw, dy);
                  ctx.drawImage(shImg, cell[0], cell[1], cell[2], cell[3], 0, 0, dw, dh);
                  ctx.setTransform(1, 0, 0, 1, 0, 0);
                } else {
                  ctx.drawImage(shImg, cell[0], cell[1], cell[2], cell[3], dx, dy, dw, dh);
                }
                continue;
              }
            }
          }
        }

        if (angle === 7 && def >= WT_INTRO_BASES[0] && def < WT_INTRO_BASES[0] + 7) {
          const ft = fannyImg.tenue;
          if (ft.ready) {
            const b = fannyBusteVs(dw, dh), iw = ft.img.naturalWidth, ih = ft.img.naturalHeight;
            ctx.drawImage(ft.img, b[0] * iw, b[1] * ih, (b[2] - b[0]) * iw, (b[3] - b[1]) * ih, dx, dy, dw, dh);
          }
          continue;
        }
        if (def === FANNY_PORTRAIT_DEF) {
          if (angle === 6) {
            const fq = fannyImg.quiz;
            if (fq.ready) ctx.drawImage(fq.img, dx, dy, dw, (dw * 704 / 512) | 0);
            continue;
          }
          const ft = fannyImg.tenue;
          if (ft.ready && angle <= 4) {
            const iw = ft.img.naturalWidth, ih = ft.img.naturalHeight;
            ctx.drawImage(ft.img, FANNY_BUSTE[0] * iw, FANNY_BUSTE[1] * ih, (FANNY_BUSTE[2] - FANNY_BUSTE[0]) * iw,
                          (FANNY_BUSTE[3] - FANNY_BUSTE[1]) * ih, dx, dy, dw, dh);
            continue;
          }
        }

        const cg = fannyGesteCell(def, angle);
        if (cg) {
          if (miroir) {
            ctx.setTransform(-1, 0, 0, 1, dx + dw, dy);
            ctx.drawImage(fannyImg.gestes.img, cg[0], cg[1], cg[2], cg[3], 0, 0, dw, dh);
            ctx.setTransform(1, 0, 0, 1, 0, 0);
          } else {
            ctx.drawImage(fannyImg.gestes.img, cg[0], cg[1], cg[2], cg[3], dx, dy, dw, dh);
          }
          continue;
        }

        const rotInfo = hdRot[def];
        if (rotInfo) {
          const side = dh;
          const bx = (dx + ((dw - side) >> 1)) | 0;
          const rows = rotInfo[6] || 1;
          const mode = rows > 1 ? ((angle >>> 6) & 3) : 0;
          const frame = rows > 1 ? ((angle >>> 2) & 15) : ((angle >>> 4) & 15);
          const sz = rotInfo[3];
          const rotAtlas = hdAtlases[rotInfo[0]] || atlas;
          ctx.drawImage(rotAtlas, rotInfo[1] + frame * rotInfo[4], rotInfo[2] + mode * rotInfo[4], sz, sz, bx, dy, side, side);
        } else if (miroir) {
          ctx.setTransform(-1, 0, 0, 1, dx + dw, dy);
          ctx.drawImage(atlas, rect[1], rect[2], rect[3], rect[4], 0, 0, dw, dh);
          ctx.setTransform(1, 0, 0, 1, 0, 0);
        } else {
          ctx.drawImage(atlas, rect[1], rect[2], rect[3], rect[4], dx, dy, dw, dh);
        }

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
    }

    // 3. Calque fixe 40x28 mis en cache LIGNE PAR LIGNE (upload/blit uniquement des lignes modifiées/non vides)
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
      arcadeAtlas = {};               // couleurs changées : planches de la police arcade à refaire
      rowHasText.fill(0);
      fixCtx.clearRect(0, 0, fixCanvas.width, fixCanvas.height);
      if (useWebGL && glFixTex) {
        gl.bindTexture(gl.TEXTURE_2D, glFixTex);
        gl.texImage2D(gl.TEXTURE_2D, 0, gl.RGBA, gl.RGBA, gl.UNSIGNED_BYTE, fixCanvas);
      }
    }

    const fontPx = Math.round(CELL_H * 0.80);
    const shOff = is720p ? 2.5 : 3.5;
    const rowH = rowCanvas.height;
    let fontReady = false;
    let boundFixTex = false;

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

      let hasChars = false;
      for (let col = 0; col < FIX_COLS; col++) {
        const idx = rowOff + col;
        const ch = u8[chBase + idx];
        const pal = u8[palBase + idx] & 15;
        lastFixCh[idx] = ch;
        lastFixPal[idx] = pal;
        if (ch > 32 && ch < 128) hasChars = true;
      }

      const prevHas = rowHasText[row];
      rowHasText[row] = hasChars ? 1 : 0;
      if (palDirty && !hasChars) continue;
      if (!palDirty && !hasChars && !prevHas) continue;

      let ry = (row * CELL_H) | 0;
      if (ry + rowH > CANVAS_H) ry = CANVAS_H - rowH;

      const tCtx = useWebGL ? rowCtx : fixCtx;
      if (!fontReady) {
        tCtx.font = `800 ${fontPx}px "DejaVu Sans Mono", "JetBrains Mono", "Liberation Mono", ui-monospace, monospace`;
        tCtx.textAlign = 'center';
        tCtx.textBaseline = 'middle';
        fontReady = true;
      }
      if (useWebGL) {
        rowCtx.clearRect(0, 0, rowCanvas.width, rowH);
      } else if (!palDirty) {
        fixCtx.clearRect(0, ry, fixCanvas.width, rowH);
      }

      if (hasChars) {
        const cy = useWebGL ? (rowH * 0.54) : (ry + rowH * 0.54);
        for (let col = 0; col < FIX_COLS; col++) {
          const idx = rowOff + col;
          const ch = lastFixCh[idx];
          if (ch <= 32 || ch >= 128) continue;
          const pal = lastFixPal[idx];
          const cx = col * CELL_W + CELL_W * 0.5;
          if (arcadeGlyph(ch)) {
            const at = arcadeAtlasFor(pal);
            tCtx.drawImage(at.canvas, (ch - 32) * at.sw, 0, at.sw, at.sh,
                           Math.round(cx - at.ox), (useWebGL ? 0 : ry) + Math.max(0, (rowH - at.sh) >> 1),
                           at.sw, at.sh);
            continue;
          }
          const txt = String.fromCharCode(ch);
          tCtx.fillStyle = palShCss[pal];
          tCtx.fillText(txt, cx + shOff, cy + shOff);
          tCtx.fillText(txt, cx - 1, cy - 1);
          tCtx.fillStyle = palFgCss[pal];
          tCtx.fillText(txt, cx, cy);
        }
      }

      if (useWebGL && glFixTex) {
        if (!boundFixTex) {
          gl.bindTexture(gl.TEXTURE_2D, glFixTex);
          boundFixTex = true;
        }
        gl.texSubImage2D(gl.TEXTURE_2D, 0, 0, ry, gl.RGBA, gl.UNSIGNED_BYTE, rowCanvas);
      }
    }

    if (useWebGL) {
      let minR = FIX_ROWS, maxR = -1;
      for (let r = 0; r < FIX_ROWS; r++) {
        if (rowHasText[r]) { if (r < minR) minR = r; maxR = r; }
      }
      if (maxR >= minR && glFixTex) {
        const fy0 = (minR * CELL_H) | 0;
        const fy1 = Math.min(CANVAS_H, ((maxR + 1) * CELL_H + 1) | 0);
        const fx0 = OX | 0;
        glVertCount = 0; glRunLen = 0; glCurTex = -1;
        glPushQuad(0, fx0, fy0, fx0 + glFixW, fy1, 0, fy0 / glFixH, 1, fy1 / glFixH);
        gl.bindTexture(gl.TEXTURE_2D, glFixTex);
        gl.bufferSubData(gl.ARRAY_BUFFER, 0, glVerts.subarray(0, 24));
        gl.drawArrays(gl.TRIANGLES, 0, 6);
      }
    } else {
      const fx0 = OX | 0;
      const fw = fixCanvas.width;
      for (let r = 0; r < FIX_ROWS; r++) {
        if (!rowHasText[r]) continue;
        let ry = (r * CELL_H) | 0;
        if (ry + rowH > CANVAS_H) ry = CANVAS_H - rowH;
        ctx.drawImage(fixCanvas, 0, ry, fw, rowH, fx0, ry, fw, rowH);
      }
    }

    if (fadeAlpha > 0) {
      const a = Math.min(1, fadeAlpha / 255);
      if (useWebGL && glBlackTex) {
        glVertCount = 0; glRunLen = 0; glCurTex = -1;
        glPushQuad(0, 0, 0, CANVAS_W, CANVAS_H, 0, 0, 1, 1);
        gl.blendColor(0, 0, 0, a);
        gl.blendFunc(gl.CONSTANT_ALPHA, gl.ONE_MINUS_CONSTANT_ALPHA);
        gl.bindTexture(gl.TEXTURE_2D, glBlackTex);
        gl.bufferSubData(gl.ARRAY_BUFFER, 0, glVerts.subarray(0, 24));
        gl.drawArrays(gl.TRIANGLES, 0, 6);
        gl.blendFunc(gl.ONE, gl.ONE_MINUS_SRC_ALPHA);
      } else if (ctx) {
        ctx.fillStyle = `rgba(0,0,0,${a.toFixed(3)})`;
        ctx.fillRect(0, 0, CANVAS_W, CANVAS_H);
      }
    }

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

  let padLobbyLock = false;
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

    // Lobby en ligne ouvert : la manette pilote le lobby (pas le jeu derrière). À la fermeture,
    // le jeu ne reçoit rien tant que les boutons ne sont pas relâchés (pas de B fantôme).
    if (window.__neoOnlineModalOpen && typeof window.__neoOnlinePad === 'function') {
      window.__neoOnlinePad((gp1 | gp2) & 0xff, st & 0xff);
      padLobbyLock = true;
      return 0;
    }
    if (padLobbyLock) {
      if (gp1 | gp2 | st) return 0;
      padLobbyLock = false;
    }

    const p1 = keyP1 | touchStick | touchBtns | gp1;
    // Jeu au tour par tour : si moins de 2 manettes sont connectées, J2 partage la manette / clavier / tactile de J1.
    // (START2 n'est jamais copié depuis START1 pour éviter de déclencher « Nouveau Challenger » sur Pause J1.)
    const p2 = count >= 2 ? gp2 : p1;
    const statAll = keyStat | touchStat | st;
    return (p1 & 0xff) | ((p2 & 0xff) << 8) | ((statAll & 0xff) << 16);
  }

  // ---- Boucle 60 Hz (Asyncify sans ré-entrance WASM) ----

  function rafLoop(now) {
    requestAnimationFrame(rafLoop);
    if (!running) {
      lastTick = now;
      return;
    }
    const packedInput = updateGamepadState();

    // Cadence 60 FPS (hors TV) ou 30 FPS (pack TV) sans effet accordéon
    if (targetFps === 30) {
      if (now - lastTick >= FRAME_MS - 4.0 && window.__neoNextFrame) {
        lastTick = now;
        const wake = window.__neoNextFrame;
        window.__neoNextFrame = null;
        wake(packedInput);
      }
    } else {
      const dt = Math.min(Math.max(0, now - lastTick), 33.4);
      lastTick = now;
      accum += dt;
      if (accum >= FRAME_MS - 1.0 && window.__neoNextFrame) {
        accum = Math.max(0, accum - FRAME_MS);
        if (accum > FRAME_MS) accum = 0;
        const wake = window.__neoNextFrame;
        window.__neoNextFrame = null;
        wake(packedInput);
      }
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
      if (window.__neoOnlineModalOpen) return;
      const tag = (document.activeElement && document.activeElement.tagName) || '';
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      const { b, s } = mapKeyEvent(e);
      if (b || s) {
        e.preventDefault();
        ensureAudio();
        if (b) keyP1 |= b;
        if (s) keyStat |= s;
      }
    });
    window.addEventListener('keyup', (e) => {
      if (window.__neoOnlineModalOpen) { keyP1 = 0; keyStat = 0; return; }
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

  async function loadImage(url, retries = 3) {
    for (let attempt = 0; attempt <= retries; attempt++) {
      const target = attempt === 0 ? url : `${url}&r=${Date.now()}_${attempt}`;
      try {
        return await new Promise((resolve, reject) => {
          const img = new Image();
          img.decoding = 'async';
          img.onload = () => {
            if (typeof img.decode === 'function') {
              img.decode().then(() => resolve(img)).catch(() => resolve(img));
            } else {
              resolve(img);
            }
          };
          img.onerror = () => reject(new Error(`Impossible de charger ${url}`));
          img.src = target;
        });
      } catch (err) {
        if (attempt >= retries) throw err;
        await new Promise((r) => setTimeout(r, 350 * (attempt + 1)));
      }
    }
  }

  async function bootstrap() {
    setupUI();
    setupKeyboard();
    setupTouch();

    try {
      if (typeof window.createNeoPetanqueModule !== 'function') {
        throw new Error('core/neopetanque.js introuvable — exécutez ./tools/build_wasm.sh');
      }

      const assetDir = useTvPack ? 'assets/hd-tv' : 'assets/hd';
      setStatus(useTvPack ? 'Chargement pack TV léger…' : 'Chargement WASM & manifeste HD…', 'idle');
      const [mod, manifestRes, musRes, wtRes, ambRes, spRes] = await Promise.all([
        window.createNeoPetanqueModule(),
        fetch(`${assetDir}/manifest.json?t=${Date.now()}`, { cache: 'no-store' }),
        fetch('assets/musiques.json'),
        fetch(`assets/wt/manifest.json?v=${MUSIC_VER}`).catch(() => null),
        fetch(`assets/wt/ambiance/index.json?v=${MUSIC_VER}`).catch(() => null),
        fetch(`assets/wt/speciaux.json?v=${MUSIC_VER}`).catch(() => null),
      ]);
      if (!manifestRes.ok) throw new Error(`${assetDir}/manifest.json introuvable`);
      const manifest = await manifestRes.json();
      if (musRes.ok) musiquesData = await musRes.json();
      if (wtRes && wtRes.ok) wtManifest = await wtRes.json();
      if (fannyTenuePays >= 0) { fannyCharger('gestes', fannyTenuePays); fannyCharger('bustes', fannyTenuePays); }   // tenue annoncée avant le manifeste
      if (spRes && spRes.ok) {
        try { speciaux = await spRes.json(); } catch { speciaux = null; }
      }
      // terrains spéciaux (gens du voyage...) : à la suite des 115 pays, mêmes fichiers NNN_slug
      if (wtManifest && wtManifest.countries && speciaux && speciaux.terrains) {
        for (const t of speciaux.terrains) {
          wtManifest.countries[t.num - 1] = { s: t.s, n: t.n, iso: t.iso, sol: t.sol, fl: t.fl, fc: t.fc, ps: 0, special: true };
        }
      }
      if (ambRes && ambRes.ok) {
        try { ambIndex = await ambRes.json(); ambDefs = new Set(ambIndex.defs || []); } catch { ambIndex = null; }
      }
      if (compoState.active) compoLoadSlots();

      Module = mod;
      hdSprites = manifest.sprites;
      hdRot = [];
      if (manifest.rot) {
        for (const [k, v] of Object.entries(manifest.rot)) hdRot[Number(k)] = v;
      }
      hdAnim = [];
      hdReac = manifest.reac || {};
      if (manifest.anim) {
        for (const [k, v] of Object.entries(manifest.anim)) hdAnim[Number(k)] = v;
      }
      wideSet = new Set(manifest.wide || []);
      tileWideSet = new Set(manifest.tileWide || []);
      portraitSet = new Set(manifest.portraits || []);
      FANNY_PORTRAIT_DEF = (manifest.portraits || [])[0] ?? -1;   // même ordre que PORTRAITS_ARCH (Fanny d'abord)
      const assetVer = manifest.v || String(Date.now());

      // Charger les atlas WebP par lots de 3 max sur TV (évite la saturation de sockets webOS) + retry anti-cache
      const total = manifest.atlases.length;
      let loaded = 0;
      const packLbl = useTvPack ? 'TV HD' : 'HD 1080p';
      overlayDesc.textContent = `Chargement des sprites ${packLbl} (0/${total})…`;
      const imgs = new Array(total);
      const maxConc = useTvPack ? 3 : 6;
      let nextIdx = 0;
      const worker = async () => {
        while (nextIdx < total) {
          const idx = nextIdx++;
          const name = manifest.atlases[idx];
          imgs[idx] = await loadImage(`${assetDir}/${name}?v=${assetVer}`);
          loaded++;
          loadProgress.style.width = `${Math.round((loaded / total) * 100)}%`;
          overlayDesc.textContent = `Chargement des sprites ${packLbl} (${loaded}/${total})…`;
        }
      };
      await Promise.all(Array.from({ length: Math.min(maxConc, total) }, worker));

      if (useWebGL) {
        // Uploader une seule fois dans le GPU WebGL puis libérer les images CPU (mémoire divisée par 2)
        glTextures = imgs.map((img) => glUploadAtlas(img));
        glTexW = imgs.map((img) => img.naturalWidth || img.width);
        glTexH = imgs.map((img) => img.naturalHeight || img.height);
        const fc = buildHudFrameCanvas();
        glHudFrameIdx = glTextures.length;
        glTextures.push(glUploadAtlas(fc));
        glTexW.push(fc.width);
        glTexH.push(fc.height);
        glWtDecorIdx = glTextures.length;
        glTextures.push(glCreateDynamicTex()); glTexW.push(1); glTexH.push(1);
        glWtAbordsIdx = glTextures.length;
        glTextures.push(glCreateDynamicTex()); glTexW.push(1); glTexH.push(1);
        glWtPortraitIdx = glTextures.length;
        glTextures.push(glCreateDynamicTex()); glTexW.push(1); glTexH.push(1);
        glWtSheetFIdx = glTextures.length;
        glTextures.push(glCreateDynamicTex()); glTexW.push(1); glTexH.push(1);
        glWtSheetMIdx = glTextures.length;
        glTextures.push(glCreateDynamicTex()); glTexW.push(1); glTexH.push(1);
        ambState.tex = glTextures.length;
        glTextures.push(glCreateDynamicTex()); glTexW.push(1); glTexH.push(1);
        if (ambState.ready && ambState.img) glUpdateDynamicTex(ambState.tex, ambState.img);
        for (const st of [fannyImg.quiz, fannyImg.tenue, fannyImg.gestes, fannyImg.bustes]) {
          st.tex = glTextures.length;
          glTextures.push(glCreateDynamicTex()); glTexW.push(1); glTexH.push(1);
          if (st.ready && st.img) glUpdateDynamicTex(st.tex, st.img);
        }
        for (let ci = 0; ci < COMPO_SLOTS; ci++) {
          glCompoIdx[ci] = glTextures.length;
          glTextures.push(glCreateDynamicTex()); glTexW.push(1); glTexH.push(1);
        }
        hdAtlases = [];
      } else {
        buildHudFrameCanvas();
        hdAtlases = imgs;
      }

      // Précharger les 10 bruitages + 12 voix d'annonceur MP3 en arrière-plan
      Promise.all(
        [...Object.values(SFX_NAMES), ...Object.values(VOICE_NAMES)].map(async (name) => {
          try {
            const r = await fetch(`assets/sons/${name}.mp3?v=${MUSIC_VER}`);
            if (r.ok) sfxRaw[name] = await r.arrayBuffer();
          } catch {}
        })
      ).then(() => decodeAllSfx());

      // Musiques orchestrées YuE2 : Ogg stéréo en HD, MP3 mono léger sur le pack TV.
      for (const name of Object.values(MUSIC_NAMES)) fetchMusic(name, useTvPack ? 'mp3' : 'ogg');

      window.__neoModule = Module;
      if (window.__neoOnlineReady) window.__neoOnlineReady(Module);
      pktPtr = Module._web_get_frame_packet();
      logoDef = Module._web_get_logo_def();
      if (typeof Module._web_set_fps_mode === 'function') {
        Module._web_set_fps_mode(targetFps === 60 ? 1 : 0);
      }
      running = true;
      ensureKeepAwake();
      lastTick = performance.now();
      screenOverlay.classList.add('hidden');
      audioUnlockBanner.classList.remove('hidden');
      setStatus(statusLabel(), 'running');

      requestAnimationFrame(rafLoop);
      installerTricheLocale();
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
