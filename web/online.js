/*
 * Neo Pétanque HD — Client Multijoueur en ligne (WebSocket wss://)
 * Inclut le sélecteur de joueur (6 Légendes + joueurs World Tour) avec photo HD,
 * fiche détaillée et graphique radar 5 axes (individuel + comparatif Bleu vs Rouge).
 */
(() => {
  'use strict';

  // Worker Cloudflare déployé depuis server/cloudflare/
  const DEFAULT_PROD_WS_URL = 'wss://neopetanque-online.guiraudjb.workers.dev/ws';

  const EMOTE_LABELS = {
    bien_joue:  '👏 Bien joué !',
    carreau:    '💥 Carreau !',
    joli_point: '🎯 Joli point !',
    aie:        '😅 Aïe !',
  };

  const STORY_TERRAINS = [
    { label: '🏞️ Village Provençal (Terre)', terrain: 0, wtPays: 0 },
    { label: '🌳 Parc Urbain (Gravier)',     terrain: 1, wtPays: 0 },
    { label: '🏖️ Plage Méditerranée (Sable)',terrain: 2, wtPays: 0 },
    { label: '🌍 Dakar — Afrique (Latérite)',terrain: 3, wtPays: 0 },
    { label: '⛩️ Bangkok — Asie (Temple)',   terrain: 4, wtPays: 0 },
  ];

  const SOL_NAMES = ['Terre ocre', 'Gravier', 'Sable', 'Latérite', 'Temple'];
  const WT_STYLE_NAMES = ['Pointeur', 'Tireur', 'Polyvalent'];
  // Personnages spéciaux (assets/wt/speciaux.json) : identifiants 231..232, débloqués quand les
  // 115 pays du World Tour sont battus.
  const WT_ID_SPECIAL = 231;
  const WT_ID_MAX = 232;
  const WT_STYLE_NAMES_F = ['Pointeuse', 'Tireuse', 'Polyvalente'];
  const RADAR_AXES = ['Point', 'Tir', 'Précision', 'Effet', 'Sang-froid'];

  // Note affichée (sur 100) à partir du multiplicateur d'erreur du moteur (×100, 68..132,
  // plus bas = plus précis) : 0,70 -> 98, 1,00 -> 80, 1,30 -> 62.
  function noteDepuisMult(m100) {
    return Math.max(40, Math.min(99, Math.round(140 - 0.6 * m100)));
  }

  // 6 Légendes Canon : Point et Tir viennent de CARAC[] (src/neogeo/jeu.c) via noteDepuisMult ;
  // Précision, Effet et Sang-froid sont des repères de fiche sans effet sur le moteur.
  const CANON_PLAYERS = [
    {
      canon: 0, wt: 0, name: 'Fanny', country: 'France', iso: 'FRA',
      fl: 'v3', fc: ['#002395', '#ffffff', '#ed2939'],
      role: 'Tireuse polyvalente', sol: 0,
      bio: 'Équilibrée, à l’aise au tir au fer comme au point d’appoint.',
      stats: [74, 86, 83, 84, 86],
      photoUrl: 'assets/portraits/canon_0.webp', isSheet: false,
    },
    {
      canon: 1, wt: 0, name: 'Marius', country: 'France', iso: 'FRA',
      fl: 'v3', fc: ['#002395', '#ffffff', '#ed2939'],
      role: 'Pointeur de précision', sol: 0,
      bio: 'Redoutable au point près du but, maître du rétro sur terre battue.',
      stats: [98, 62, 92, 91, 88],
      photoUrl: 'assets/portraits/canon_1.webp', isSheet: false,
    },
    {
      canon: 2, wt: 0, name: 'Kader', country: 'France', iso: 'FRA',
      fl: 'v3', fc: ['#002395', '#ffffff', '#ed2939'],
      role: 'Tireur d’élite', sol: 1,
      bio: 'Frappe sèche et puissante pour enchaîner les carreaux et doublés.',
      stats: [62, 98, 86, 74, 82],
      photoUrl: 'assets/portraits/canon_2.webp', isSheet: false,
    },
    {
      canon: 3, wt: 0, name: 'Lucien', country: 'France', iso: 'FRA',
      fl: 'v3', fc: ['#002395', '#ffffff', '#ed2939'],
      role: 'Pointeur régulier', sol: 2,
      bio: 'Méthodique et imperturbable sur gravier comme sur sable mou.',
      stats: [92, 68, 86, 88, 95],
      photoUrl: 'assets/portraits/canon_3.webp', isSheet: false,
    },
    {
      canon: 4, wt: 0, name: 'Amina', country: 'Sénégal', iso: 'SEN',
      fl: 'v3', fc: ['#00853f', '#fdef42', '#e31b23'],
      role: 'Championne de Dakar', sol: 3,
      bio: 'Tir puissant et audacieux sur la latérite rapide de Dakar.',
      stats: [71, 95, 86, 82, 89],
      photoUrl: 'assets/portraits/canon_4.webp', isSheet: false,
    },
    {
      canon: 5, wt: 0, name: 'Mei', country: 'Thaïlande', iso: 'THA',
      fl: 'h3', fc: ['#a51931', '#f4f5f8', '#2d2a4a'],
      role: 'Maîtresse de Bangkok', sol: 4,
      bio: 'Précision chirurgicale au point et au tir au temple de Bangkok.',
      stats: [95, 92, 95, 92, 93],
      photoUrl: 'assets/portraits/canon_5.webp', isSheet: false,
    },
  ];

  const STORAGE_NAME   = 'neopetanque_online_name';
  const STORAGE_WS     = 'neopetanque_online_ws';
  const STORAGE_PLAYER = 'neopetanque_online_player';
  // Classement en ligne : jeton secret de l'appareil (jamais affiché ; le serveur n'en garde
  // qu'une empreinte). Le perdre (données du navigateur effacées) repart d'un nouveau joueur.
  const STORAGE_TOKEN = 'neopetanque_online_token';
  function getToken() {
    let t = '';
    try { t = localStorage.getItem(STORAGE_TOKEN) || ''; } catch {}
    if (!/^[0-9a-f]{32}$/.test(t)) {
      const a = new Uint8Array(16);
      crypto.getRandomValues(a);
      t = Array.from(a, (b) => b.toString(16).padStart(2, '0')).join('');
      try { localStorage.setItem(STORAGE_TOKEN, t); } catch {}
    }
    return t;
  }

  const urlParams = new URLSearchParams(window.location.search || '');
  const inviteRoomParam = (urlParams.get('room') || '').toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 6);
  const wsParam = (urlParams.get('ws') || '').trim();

  function detectDefaultWsUrl() {
    if (wsParam) return wsParam;
    const saved = (localStorage.getItem(STORAGE_WS) || '').trim();
    if (saved) return saved;
    const host = window.location.hostname || '';
    if (host === 'localhost' || host === '127.0.0.1' || host.startsWith('192.168.') || host.startsWith('10.')) {
      const proto = window.location.protocol === 'https:' ? 'wss:' : 'ws:';
      return `${proto}//${host}:8787/ws`;
    }
    return DEFAULT_PROD_WS_URL;
  }

  function cleanAsciiName(raw, fallback = 'JOUEUR') {
    const s = String(raw || '')
      .normalize('NFD').replace(/[\u0300-\u036f]/g, '')
      .toUpperCase()
      .replace(/[^A-Z0-9 _-]/g, '')
      .trim()
      .slice(0, 12);
    return s || fallback;
  }

  function flagCss(fl, fc) {
    const [a, b, d] = fc || ['#334155', '#ffffff', '#ef4444'];
    if (fl === 'v3') return `background:linear-gradient(90deg,${a} 33.3%,${b} 33.3% 66.6%,${d} 66.6%);`;
    if (fl === 'rom') return `background:radial-gradient(circle at 50% 50%,${d} 0 7%,transparent 7% 24%,${d} 24% 31%,transparent 31%),linear-gradient(180deg,${a} 50%,${b} 50%);`;
    if (fl === 'h2') return `background:linear-gradient(180deg,${a} 50%,${b} 50%);`;
    if (fl === 'cross') return `background:linear-gradient(90deg,transparent 38%,${b} 38% 54%,transparent 54%),linear-gradient(180deg,transparent 40%,${b} 40% 60%,transparent 60%),${a};`;
    if (fl === 'saltire') return `background:linear-gradient(33deg,transparent 43%,${b} 43% 57%,transparent 57%),linear-gradient(-33deg,transparent 43%,${b} 43% 57%,transparent 57%),${a};`;
    if (fl === 'circle') return `background:radial-gradient(circle at 50% 50%,${b} 28%,${a} 30%);`;
    if (fl === 'canton') return `background:linear-gradient(90deg,${d} 42%,transparent 42%),repeating-linear-gradient(180deg,${a} 0 25%,${b} 25% 50%);`;
    return `background:linear-gradient(180deg,${a} 33.3%,${b} 33.3% 66.6%,${d} 66.6%);`;
  }

  function avgOvr(stats) {
    return Math.round(stats.reduce((a, b) => a + b, 0) / stats.length);
  }

  // ---- Graphique Radar SVG 5 axes (net à toute résolution + mode comparatif 2 joueurs) ----
  function renderRadarSVG(statsA, opts = {}) {
    const compact = !!opts.compact;
    const statsB = opts.statsB || null;
    const size = compact ? 100 : 220;
    const cx = size / 2;
    const cy = size / 2 + (compact ? 2 : 4);
    const R = compact ? 38 : 66;
    const n = 5;

    const ptAt = (idx, frac) => {
      const ang = -Math.PI / 2 + (idx * 2 * Math.PI) / n;
      return [cx + Math.cos(ang) * R * frac, cy + Math.sin(ang) * R * frac];
    };
    const polyPts = (vals) =>
      vals.map((v, i) => {
        const [x, y] = ptAt(i, Math.max(0.12, Math.min(1, v / 100)));
        return `${x.toFixed(1)},${y.toFixed(1)}`;
      }).join(' ');

    let svg = `<svg viewBox="0 0 ${size} ${size}" xmlns="http://www.w3.org/2000/svg" role="img" aria-label="Graphique radar des statistiques">`;
    // Grilles concentriques
    const rings = compact ? [0.5, 1.0] : [0.25, 0.5, 0.75, 1.0];
    for (const r of rings) {
      const pts = Array.from({ length: n }, (_, i) => ptAt(i, r).map((v) => v.toFixed(1)).join(',')).join(' ');
      svg += `<polygon points="${pts}" fill="none" stroke="rgba(255,255,255,${r === 1 ? 0.24 : 0.12})" stroke-width="${r === 1 ? 1.2 : 0.8}"/>`;
    }
    // Axes radiaux
    for (let i = 0; i < n; i++) {
      const [x, y] = ptAt(i, 1);
      svg += `<line x1="${cx}" y1="${cy}" x2="${x.toFixed(1)}" y2="${y.toFixed(1)}" stroke="rgba(255,255,255,0.14)" stroke-width="0.8"/>`;
    }

    // Polygone Joueur A (Or en fiche solo, Bleu en comparatif VS)
    const colorA = statsB ? '#38bdf8' : '#f5c352';
    const fillA  = statsB ? 'rgba(56,189,248,0.28)' : 'rgba(245,195,82,0.32)';
    svg += `<polygon points="${polyPts(statsA)}" fill="${fillA}" stroke="${colorA}" stroke-width="${compact ? 1.8 : 2.2}" stroke-linejoin="round"/>`;
    if (!compact) {
      statsA.forEach((v, i) => {
        const [x, y] = ptAt(i, Math.max(0.12, Math.min(1, v / 100)));
        svg += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="3.2" fill="${colorA}" stroke="#090d16" stroke-width="1"/>`;
      });
    }

    // Polygone Joueur B (Rouge en comparatif VS)
    if (statsB) {
      svg += `<polygon points="${polyPts(statsB)}" fill="rgba(248,113,113,0.25)" stroke="#f87171" stroke-width="2" stroke-linejoin="round"/>`;
      if (!compact) {
        statsB.forEach((v, i) => {
          const [x, y] = ptAt(i, Math.max(0.12, Math.min(1, v / 100)));
          svg += `<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="2.8" fill="#f87171" stroke="#090d16" stroke-width="1"/>`;
        });
      }
    }

    // Libellés des 5 axes
    if (!compact) {
      for (let i = 0; i < n; i++) {
        const [lx, ly] = ptAt(i, 1.24);
        const anchor = lx < cx - 10 ? 'end' : (lx > cx + 10 ? 'start' : 'middle');
        const dy = i === 0 ? -2 : (ly > cy + 20 ? 10 : 4);
        const shortLbl = statsB ? RADAR_AXES[i].slice(0, 5).toUpperCase() : RADAR_AXES[i].toUpperCase();
        svg += `<text x="${lx.toFixed(1)}" y="${(ly + dy).toFixed(1)}" text-anchor="${anchor}" fill="#cbd5e1" font-size="${statsB ? 9.5 : 10}" font-weight="800" font-family="system-ui,sans-serif">${shortLbl}</text>`;
        if (!statsB) {
          svg += `<text x="${lx.toFixed(1)}" y="${(ly + dy + 11).toFixed(1)}" text-anchor="${anchor}" fill="#f5c352" font-size="10" font-weight="900" font-family="ui-monospace,monospace">${statsA[i]}</text>`;
        }
      }
    }
    svg += '</svg>';
    return svg;
  }

  // ---- Cache d'images portrait ----
  const avatarImgCache = new Map();
  function loadAvatarImg(url) {
    if (avatarImgCache.has(url)) return avatarImgCache.get(url);
    const entry = { img: new Image(), ready: false };
    entry.promise = new Promise((resolve) => {
      entry.img.onload = () => { entry.ready = true; resolve(entry); };
      entry.img.onerror = () => resolve(entry);
    });
    entry.img.src = url;
    avatarImgCache.set(url, entry);
    return entry;
  }

  // version = nombre de personnages générés : la planche change quand de nouveaux sprites arrivent
  let VIGNETTES_URL = 'assets/wt/vignettes.webp';
  const VIG_TAILLE = 96, VIG_COLS = 16;

  function drawPlayerAvatar(canvas, profile) {
    if (!canvas || !profile) return;
    const ctx = canvas.getContext('2d');
    const W = canvas.width;
    const H = canvas.height;
    const drawPlaceholder = () => {
      const g = ctx.createLinearGradient(0, 0, 0, H);
      g.addColorStop(0, '#1e3a5f');
      g.addColorStop(1, '#0d1629');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, W, H);
      ctx.fillStyle = '#f5c352';
      ctx.font = `900 ${Math.round(H * 0.42)}px system-ui,sans-serif`;
      ctx.textAlign = 'center';
      ctx.textBaseline = 'middle';
      ctx.fillText((profile.name || '?')[0].toUpperCase(), W / 2, H / 2 + 2);
    };
    const renderLoaded = (img) => {
      ctx.clearRect(0, 0, W, H);
      const g = ctx.createLinearGradient(0, 0, 0, H);
      g.addColorStop(0, '#325a8c');
      g.addColorStop(1, '#12213c');
      ctx.fillStyle = g;
      ctx.fillRect(0, 0, W, H);
      if (useSheet) {
        ctx.drawImage(img, 0, 0, 240, 240, 0, 0, W, H);
      } else if (profile.vigIdx >= 0) {
        const i = profile.vigIdx;
        ctx.drawImage(img, (i % VIG_COLS) * VIG_TAILLE, Math.floor(i / VIG_COLS) * VIG_TAILLE,
                      VIG_TAILLE, VIG_TAILLE, 0, 0, W, H);
      } else {
        ctx.drawImage(img, 0, 0, W, H);
      }
    };
    drawPlaceholder();
    // grande fiche (> 2 x vignette) : portrait HD de la planche d'animation, une seule à la fois
    const useSheet = !!profile.sheetUrl && W > VIG_TAILLE * 1.5;
    const url = useSheet ? profile.sheetUrl : profile.photoUrl;
    if (!url) return;
    const entry = loadAvatarImg(url);
    if (entry.ready) renderLoaded(entry.img);
    else entry.promise.then((e) => { if (e.ready) renderLoaded(e.img); });
  }

  // DOM
  const btnOnline         = document.getElementById('btn-online');
  const modal             = document.getElementById('online-modal');
  const btnClose          = document.getElementById('btn-online-close');
  const dotEl             = document.getElementById('online-dot');
  const connTextEl        = document.getElementById('online-conn-text');
  const pingTextEl        = document.getElementById('online-ping-text');
  const nameInput         = document.getElementById('online-name');
  const errorBox          = document.getElementById('online-error');
  const viewHome          = document.getElementById('online-view-home');
  const viewPicker        = document.getElementById('online-view-picker');
  const viewRoom          = document.getElementById('online-view-room');
  const myPlayerPhoto     = document.getElementById('my-player-photo');
  const myPlayerName      = document.getElementById('my-player-name');
  const myPlayerOvr       = document.getElementById('my-player-ovr');
  const myPlayerSub       = document.getElementById('my-player-sub');
  const myPlayerBio       = document.getElementById('my-player-bio');
  const myPlayerMiniRadar = document.getElementById('my-player-mini-radar');
  const btnOpenPicker     = document.getElementById('btn-open-picker');
  const btnPickerCanon    = document.getElementById('btn-picker-canon');
  const btnPickerWt       = document.getElementById('btn-picker-wt');
  const pickerWtFilters   = document.getElementById('picker-wt-filters');
  const pickerSearch      = document.getElementById('picker-search');
  const pickerSex         = document.getElementById('picker-sex');
  const btnPickerBack     = document.getElementById('btn-picker-back');
  const pickerList        = document.getElementById('picker-list');
  const sheetPhoto        = document.getElementById('sheet-photo');
  const sheetFlag         = document.getElementById('sheet-flag');
  const sheetName         = document.getElementById('sheet-name');
  const sheetOvr          = document.getElementById('sheet-ovr');
  const sheetRole         = document.getElementById('sheet-role');
  const sheetMeta         = document.getElementById('sheet-meta');
  const sheetBio          = document.getElementById('sheet-bio');
  const sheetRadar        = document.getElementById('sheet-radar');
  const sheetStatPills    = document.getElementById('sheet-stat-pills');
  const btnPickerConfirm  = document.getElementById('btn-picker-confirm');
  const btnQuick          = document.getElementById('btn-quick-match');
  const btnCancelQ        = document.getElementById('btn-cancel-queue');
  const btnCreatePriv     = document.getElementById('btn-create-private');
  const btnCreatePub      = document.getElementById('btn-create-public');
  const joinCodeInput     = document.getElementById('online-join-code');
  const btnJoinRoom       = document.getElementById('btn-join-room');
  const btnRefreshRooms   = document.getElementById('btn-refresh-rooms');
  const roomsListEl       = document.getElementById('online-rooms-list');
  const roomCodeDisp      = document.getElementById('room-code-display');
  const btnRoomChangePl   = document.getElementById('btn-room-change-player');
  const btnCopyInvite     = document.getElementById('btn-copy-invite');
  const btnLeaveRoom      = document.getElementById('btn-leave-room');
  const roomP0El          = document.getElementById('room-p0');
  const roomP1El          = document.getElementById('room-p1');
  const roomP0Sub         = document.getElementById('room-p0-sub');
  const roomP1Sub         = document.getElementById('room-p1-sub');
  const roomP0Photo       = document.getElementById('room-p0-photo');
  const roomP1Photo       = document.getElementById('room-p1-photo');
  const roomVsRadar       = document.getElementById('room-vs-radar');
  const roomTerrainSel    = document.getElementById('room-terrain');
  const roomFormSel       = document.getElementById('room-formation');
  const roomCibleSel      = document.getElementById('room-cible');
  const roomWaitHint      = document.getElementById('room-wait-hint');
  const btnStartMatch     = document.getElementById('btn-start-match');
  const wsUrlInput        = document.getElementById('online-ws-url');
  const btnWsSave         = document.getElementById('btn-ws-save');
  const onlineHud         = document.getElementById('online-hud');
  const onlineHudInfo     = document.getElementById('online-hud-info');
  const btnRematch        = document.getElementById('btn-online-rematch');
  const btnLeaveHud       = document.getElementById('btn-online-leave-hud');
  const toastEl           = document.getElementById('online-toast');
  const myTeamStrip       = document.getElementById('my-team-strip');
  const pickerSlotsEl     = document.getElementById('picker-slots');
  const pickerSlotsHint   = document.getElementById('picker-slots-hint');
  const roomP0Team        = document.getElementById('room-p0-team');
  const roomP1Team        = document.getElementById('room-p1-team');
  const btnRoomRematch    = document.getElementById('btn-room-rematch');

  if (!btnOnline || !modal) return;

  // Équipe du joueur : 3 membres (tête-à-tête : le 1er ; doublette : 2 ; triplette : 3).
  const DEFAULT_TEAM = [{ canon: 0, wt: 0 }, { canon: 1, wt: 0 }, { canon: 2, wt: 0 }];
  const WT_SAVE_KEY = 'neopetanque_hd_world_tour';

  function cleanMember(m, i) {
    const d = DEFAULT_TEAM[i % 3];
    if (!m || typeof m !== 'object') return { ...d };
    return {
      canon: Math.max(0, Math.min(5, Number(m.canon) | 0)),
      wt: Math.max(0, Math.min(WT_ID_MAX, Number(m.wt) | 0)),
    };
  }

  function normTeam(p) {
    const arr = p && Array.isArray(p.membres) ? p.membres : (p && typeof p.canon === 'number' ? [p] : []);
    return [0, 1, 2].map((i) => cleanMember(arr[i] || DEFAULT_TEAM[i], i));
  }

  function playerMsg(team) {
    const t = normTeam({ membres: team });
    return { canon: t[0].canon, wt: t[0].wt, membres: t };
  }

  // Pays battus au World Tour, lus dans la sauvegarde du moteur (localStorage, hexadécimal) :
  // signature « NPWT » (0x4E505754, petit-boutiste) puis 115 octets de victoires par pays.
  function readWtUnlocked() {
    const set = new Set();
    try {
      const hex = localStorage.getItem(WT_SAVE_KEY) || '';
      if (hex.length >= 8 + 230 && hex.slice(0, 8).toLowerCase() === '5457504e') {
        for (let i = 0; i < 115; i++) {
          if (parseInt(hex.substr(8 + i * 2, 2), 16)) set.add(i);
        }
      }
    } catch {}
    return set;
  }

  function isWtUnlocked(wt) {
    if (wt >= WT_ID_SPECIAL) return net.unlocked.size >= 115;
    return !wt || net.unlocked.has((wt - 1) >> 1);
  }

  // Profils des personnages spéciaux, en tête de l'onglet World Tour.
  function buildSpeciaux(d) {
    if (!d || !Array.isArray(d.joueurs)) return [];
    return d.joueurs.map((j) => ({
      canon: j.arch % 6,
      wt: j.wt,
      sex: j.sexe ? 'm' : 'f',
      name: j.n,
      country: j.g,
      iso: j.iso,
      fl: j.fl || 'h3',
      fc: j.fc || ['#f472b6', '#2dd4bf', '#f59e0b'],
      role: `${j.role} · ${j.g}`,
      sol: 0,
      bio: j.bio,
      stats: [noteDepuisMult(j.pt), noteDepuisMult(j.tr), 90, 88, 90],
      photoUrl: j.pret ? VIGNETTES_URL : CANON_PLAYERS[j.arch % 6].photoUrl,
      vigIdx: j.pret ? j.wt - 1 : -1,
      sheetUrl: j.pret ? `assets/wt/${j.f}` : '',
      isSheet: false,
      special: true,
      fallbackCanon: CANON_PLAYERS[j.arch % 6],
    }));
  }

  // Un joueur World Tour plus débloqué (progression effacée) redevient sa légende d'archétype.
  function sanitizeTeam(team) {
    return team.map((m) => (isWtUnlocked(m.wt) ? m : { canon: m.canon, wt: 0 }));
  }

  function loadSavedPlayer() {
    try {
      const p = JSON.parse(localStorage.getItem(STORAGE_PLAYER) || 'null');
      if (p) return playerMsg(normTeam(p));
    } catch {}
    return playerMsg(DEFAULT_TEAM);
  }

  const net = {
    ws: null,
    url: detectDefaultWsUrl(),
    connected: false,
    onlineCount: 0,
    pingMs: null,
    pingTimer: null,
    reconnectTimer: null,
    inQueue: false,
    room: null,
    myTeam: -1,
    inMatch: false,
    matchEnded: false,
    pendingInvite: inviteRoomParam,
    pendingQuickMatch: false,
    pendingStartMsg: null,
    wtCountries: [],
    wtPlayers: [],
    wtStats: [],
    myPlayer: loadSavedPlayer(),
    unlocked: new Set(),
    pickerOpen: false,
    pickerTab: 'canon', // 'canon' | 'wt'
    pickerSlot: 0,
    draft: normTeam(null),
    toastTimer: null,
    curTurnTeam: 0,
  };

  // Construit les profils World Tour prêts (avec spritesheet généré dans assets/wt/persos/)
  function buildWtProfiles(countries) {
    const out = [];
    const nbPlanches = countries.reduce((n, c) => n + ((c.ps || 0) & 1) + (((c.ps || 0) >> 1) & 1), 0);
    VIGNETTES_URL = `assets/wt/vignettes.webp?v=${nbPlanches}`;
    for (const c of countries) {
      const ps = c.ps || 0;
      const num = String(c.id + 1).padStart(3, '0');
      const pair = [
        { bit: 1, sex: 0, sexTag: 'f', info: c.f },
        { bit: 2, sex: 1, sexTag: 'm', info: c.m },
      ];
      for (const it of pair) {
        const hasSheet = !!(ps & it.bit);
        const [pName, style, arch] = it.info;
        const wtId = c.id * 2 + it.sex + 1;
        const baseCanon = CANON_PLAYERS[arch % CANON_PLAYERS.length];
        // Stats cohérentes avec style (0=Pointeur, 1=Tireur, 2=Polyvalent) + pays
        const seed = (c.id * 17 + it.sex * 31) % 13;
        let pt, tr, prec, eff, calm;
        const vrai = net.wtStats[c.id];
        if (style === 0) {
          pt = 86 + (seed % 10); tr = 66 + (seed % 12); prec = 84 + (seed % 10); eff = 85 + (seed % 9); calm = 82 + (seed % 11);
        } else if (style === 1) {
          pt = 68 + (seed % 12); tr = 87 + (seed % 10); prec = 82 + (seed % 10); eff = 76 + (seed % 11); calm = 80 + (seed % 12);
        } else {
          pt = 79 + (seed % 10); tr = 80 + (seed % 10); prec = 83 + (seed % 10); eff = 82 + (seed % 10); calm = 83 + (seed % 10);
        }
        // Point et Tir : multiplicateurs réels de world_tour_data.c (web/assets/wt/stats.json)
        if (vrai) {
          pt = noteDepuisMult(vrai[it.sex * 2]);
          tr = noteDepuisMult(vrai[it.sex * 2 + 1]);
        }
        const role = it.sex === 0 ? WT_STYLE_NAMES_F[style % 3] : WT_STYLE_NAMES[style % 3];
        out.push({
          canon: arch % 6,
          wt: wtId,
          sex: it.sexTag,
          name: pName,
          country: c.n,
          iso: c.iso,
          fl: c.fl,
          fc: c.fc,
          role: `${role} · ${c.n}`,
          sol: c.sol,
          bio: `Représentant${it.sex === 0 ? 'e' : ''} de ${c.n} (World Tour), spécialiste sur ${(SOL_NAMES[c.sol] || 'terre').toLowerCase()}.`,
          stats: [pt, tr, prec, eff, calm],
          // vignette : planche commune (tools/gen_vignettes_wt.py) ; portrait HD : planche d'animation
          photoUrl: hasSheet ? VIGNETTES_URL : CANON_PLAYERS[arch % 6].photoUrl,
          vigIdx: hasSheet ? wtId - 1 : -1,
          sheetUrl: hasSheet ? `assets/wt/persos/${num}_${c.s}_${it.sexTag}.webp${c['g' + it.sexTag] ? `?v=g${c['g' + it.sexTag]}` : ''}` : '',
          isSheet: false,
          fallbackCanon: baseCanon,
        });
      }
    }
    return out;
  }

  function resolveProfile(sel) {
    const s = sel || { canon: 0, wt: 0 };
    if (s.wt > 0) {
      const found = net.wtPlayers.find((p) => p.wt === s.wt);
      if (found) return found;
    }
    return CANON_PLAYERS[(s.canon || 0) % CANON_PLAYERS.length];
  }


  // Init pseudo + URL serveur
  const savedName = localStorage.getItem(STORAGE_NAME) || 'FANNY';
  nameInput.value = cleanAsciiName(savedName, 'FANNY');
  wsUrlInput.value = net.url;

  function populateTerrains() {
    roomTerrainSel.innerHTML = '';
    const gStory = document.createElement('optgroup');
    gStory.label = 'Mode Histoire (5 terrains)';
    STORY_TERRAINS.forEach((t) => {
      const opt = document.createElement('option');
      opt.value = `${t.terrain}:0`;
      opt.textContent = t.label;
      gStory.appendChild(opt);
    });
    roomTerrainSel.appendChild(gStory);

    if (net.wtCountries.length) {
      const gWt = document.createElement('optgroup');
      gWt.label = `World Tour (${net.wtCountries.length} pays)`;
      net.wtCountries.forEach((c) => {
        const opt = document.createElement('option');
        opt.value = `${c.sol}:${c.id + 1}`;
        opt.textContent = `🌍 #${String(c.id + 1).padStart(3, '0')} ${c.n}`;
        gWt.appendChild(opt);
      });
      roomTerrainSel.appendChild(gWt);
    }
  }
  populateTerrains();

  const fetchJson = (url) => fetch(url).then((r) => (r.ok ? r.json() : null)).catch(() => null);
  Promise.all([fetchJson('assets/wt/manifest.json'), fetchJson('assets/wt/stats.json'),
    fetchJson('assets/wt/speciaux.json')]).then(([d, st, sp]) => {
    if (st && Array.isArray(st.pttr)) net.wtStats = st.pttr;
    if (d && Array.isArray(d.countries)) {
      net.wtCountries = d.countries;
      const wtProfils = buildWtProfiles(d.countries);
      net.wtPlayers = buildSpeciaux(sp).concat(wtProfils);
      btnPickerWt.textContent = `🌍 World Tour (${net.wtPlayers.length})`;
      populateTerrains();
      renderMyPlayerBanner();
      if (net.pickerOpen) renderPicker();
      if (net.room) syncRoomUI();
    }
  }).catch(() => {});

  // ---- Rendu Fiche Joueur + Radar ----
  function teamSize() {
    const f = net.room && net.room.config ? (net.room.config.formation | 0) : -1;
    return f >= 0 ? f + 1 : 3;
  }

  function teamStats(team, n) {
    const profs = team.slice(0, n).map(resolveProfile);
    return [0, 1, 2, 3, 4].map((i) => Math.round(profs.reduce((a, p) => a + p.stats[i], 0) / profs.length));
  }

  function renderMyPlayerBanner() {
    const team = normTeam(net.myPlayer);
    const prof = resolveProfile(team[0]);
    const n = teamSize();
    drawPlayerAvatar(myPlayerPhoto, prof);
    myPlayerName.textContent = prof.name;
    myPlayerOvr.textContent = `OVR ${avgOvr(prof.stats)}`;
    myPlayerSub.textContent = `${prof.country} · ${prof.role}`;
    myPlayerBio.textContent = prof.bio;
    myPlayerMiniRadar.innerHTML = renderRadarSVG(teamStats(team, n), { compact: true });
    if (myTeamStrip) {
      myTeamStrip.innerHTML = '';
      team.forEach((m, i) => {
        const sp = document.createElement('span');
        sp.className = 'mt-member' + (i >= n ? ' off' : '');
        const pr = resolveProfile(m);
        sp.textContent = `${i + 1}. ${pr.name}${m.wt ? ' (' + pr.iso + ')' : ''}`;
        sp.title = i === 0 ? 'Capitaine (tête-à-tête)' : (i === 1 ? 'Doublette et triplette' : 'Triplette');
        myTeamStrip.appendChild(sp);
      });
    }
  }

  function renderPlayerSheet(sel) {
    const prof = resolveProfile(sel);
    drawPlayerAvatar(sheetPhoto, prof);
    sheetFlag.style.cssText = flagCss(prof.fl, prof.fc);
    sheetName.textContent = prof.name;
    sheetOvr.textContent = `OVR ${avgOvr(prof.stats)}`;
    sheetRole.textContent = prof.role;
    sheetMeta.textContent = `${prof.country} (${prof.iso}) · Terrain favori : ${SOL_NAMES[prof.sol] || 'Terre'}`;
    sheetBio.textContent = prof.bio;
    sheetRadar.innerHTML = renderRadarSVG(prof.stats, { compact: false });

    sheetStatPills.innerHTML = RADAR_AXES.map((lbl, i) => `
      <div class="stat-bar-row">
        <span class="stat-bar-lbl">${lbl}</span>
        <div class="stat-bar-track"><div class="stat-bar-fill" style="width:${prof.stats[i]}%"></div></div>
        <span class="stat-bar-val">${prof.stats[i]}</span>
      </div>
    `).join('');

    btnPickerConfirm.textContent = '✓ Valider l’équipe';
  }

  function renderPickerSlots() {
    const n = teamSize();
    pickerSlotsHint.textContent = net.room
      ? `Ton équipe (${['tête-à-tête', 'doublette', 'triplette'][n - 1]}) :`
      : 'Ton équipe (1 en tête-à-tête, 2 en doublette, 3 en triplette) :';
    pickerSlotsEl.innerHTML = '';
    net.draft.forEach((m, i) => {
      const b = document.createElement('button');
      b.type = 'button';
      b.className = 'online-btn picker-slot' + (i === net.pickerSlot ? ' primary' : '') + (i >= n ? ' unused' : '');
      b.textContent = `${i + 1} · ${resolveProfile(m).name}`;
      b.addEventListener('click', () => {
        net.pickerSlot = i;
        renderPicker();
      });
      pickerSlotsEl.appendChild(b);
    });
  }

  function renderPicker() {
    const nbUnlocked = net.wtPlayers.filter((p) => isWtUnlocked(p.wt)).length;
    btnPickerWt.textContent = `🌍 World Tour (${nbUnlocked}/${net.wtPlayers.length || 230})`;
    btnPickerCanon.classList.toggle('primary', net.pickerTab === 'canon');
    btnPickerWt.classList.toggle('primary', net.pickerTab === 'wt');
    pickerWtFilters.style.display = net.pickerTab === 'wt' ? 'flex' : 'none';
    renderPickerSlots();

    const cur = net.draft[net.pickerSlot];
    let items = CANON_PLAYERS;
    if (net.pickerTab === 'wt') {
      const q = (pickerSearch.value || '').trim().toLowerCase();
      const sx = pickerSex.value || 'all';
      items = net.wtPlayers.filter((p) => {
        if (sx !== 'all' && p.sex !== sx) return false;
        if (q) {
          const hay = `${p.name} ${p.country} ${p.iso}`.toLowerCase();
          if (!hay.includes(q)) return false;
        }
        return true;
      });
      // Débloqués d'abord, puis verrouillés (grisés).
      items = items.filter((p) => isWtUnlocked(p.wt)).concat(items.filter((p) => !isWtUnlocked(p.wt)));
    }

    pickerList.innerHTML = '';
    if (!items.length) {
      pickerList.innerHTML = '<div style="grid-column:1/-1;padding:16px;text-align:center;color:var(--muted);font-size:12px;">Aucun joueur trouvé.</div>';
    } else {
      const frag = document.createDocumentFragment();
      for (const p of items) {
        const locked = !isWtUnlocked(p.wt);
        const btn = document.createElement('button');
        btn.type = 'button';
        const isSel = cur.canon === p.canon && cur.wt === p.wt;
        btn.className = 'picker-item' + (isSel ? ' selected' : '') + (locked ? ' locked' : '');
        // vignette en image de fond (planche commune) : pas de canevas à dessiner pour ~240 joueurs
        const cv = document.createElement('span');
        cv.className = 'pi-av';
        if (p.vigIdx >= 0) {
          const k = 56 / VIG_TAILLE;
          cv.style.backgroundImage = `url(${VIGNETTES_URL})`;
          cv.style.backgroundSize = `${VIG_COLS * 56}px auto`;
          cv.style.backgroundPosition = `${-(p.vigIdx % VIG_COLS) * VIG_TAILLE * k}px ${-Math.floor(p.vigIdx / VIG_COLS) * VIG_TAILLE * k}px`;
        } else if (p.photoUrl) {
          cv.style.backgroundImage = `url(${p.photoUrl})`;
          cv.style.backgroundSize = 'cover';
        }
        const nm = document.createElement('span');
        nm.className = 'pi-name';
        nm.textContent = p.name;
        const sb = document.createElement('span');
        sb.className = locked ? 'pi-sub pi-lock' : 'pi-sub';
        sb.textContent = locked ? `🔒 ${p.iso}` : `${p.iso} · ${avgOvr(p.stats)}`;
        btn.appendChild(cv);
        btn.appendChild(nm);
        btn.appendChild(sb);
        btn.addEventListener('click', () => {
          if (locked) {
            showToast(p.special
              ? `🔒 ${p.name} : personnage spécial, débloqué quand tu as battu les 115 pays du World Tour.`
              : `🔒 ${p.name} : bats ${p.country} au World Tour pour débloquer ses deux joueurs.`, 3200);
            renderPlayerSheet({ canon: p.canon, wt: p.wt });
            return;
          }
          net.draft[net.pickerSlot] = { canon: p.canon, wt: p.wt };
          pickerList.querySelectorAll('.picker-item').forEach((x) => x.classList.remove('selected'));
          btn.classList.add('selected');
          renderPickerSlots();
          renderPlayerSheet(net.draft[net.pickerSlot]);
        });
        frag.appendChild(btn);
      }
      pickerList.appendChild(frag);
    }
    renderPlayerSheet(cur);
  }

  function openPicker() {
    refreshUnlocked();
    net.pickerOpen = true;
    net.draft = normTeam(net.myPlayer);
    net.pickerSlot = 0;
    net.pickerTab = net.draft[0].wt > 0 && net.wtPlayers.length ? 'wt' : 'canon';
    syncViewVisibility();
    renderPicker();
    padFocusDefault();
  }

  function closePicker() {
    net.pickerOpen = false;
    syncViewVisibility();
  }

  function confirmPickedPlayer() {
    net.myPlayer = playerMsg(sanitizeTeam(net.draft));
    try { localStorage.setItem(STORAGE_PLAYER, JSON.stringify(net.myPlayer)); } catch {}
    renderMyPlayerBanner();
    wsSend({ type: 'set_player', player: net.myPlayer });
    closePicker();
    if (net.room) syncRoomUI();
  }

  // Relit la progression World Tour ; retire de l'équipe les joueurs qui ne seraient plus débloqués.
  function refreshUnlocked() {
    net.unlocked = readWtUnlocked();
    const before = JSON.stringify(net.myPlayer);
    net.myPlayer = playerMsg(sanitizeTeam(normTeam(net.myPlayer)));
    if (JSON.stringify(net.myPlayer) !== before) {
      try { localStorage.setItem(STORAGE_PLAYER, JSON.stringify(net.myPlayer)); } catch {}
      wsSend({ type: 'set_player', player: net.myPlayer });
    }
  }

  function syncViewVisibility() {
    if (net.pickerOpen) {
      viewHome.classList.add('hidden');
      viewRoom.classList.add('hidden');
      viewPicker.classList.remove('hidden');
    } else {
      viewPicker.classList.add('hidden');
      const inRoom = !!net.room;
      viewHome.classList.toggle('hidden', inRoom);
      viewRoom.classList.toggle('hidden', !inRoom);
    }
  }

  function showError(msg) {
    if (!msg) {
      errorBox.classList.add('hidden');
      errorBox.textContent = '';
    } else {
      errorBox.textContent = msg;
      errorBox.classList.remove('hidden');
    }
  }

  function showToast(msg, durationMs = 2600) {
    toastEl.textContent = msg;
    toastEl.classList.remove('hidden');
    if (net.toastTimer) clearTimeout(net.toastTimer);
    net.toastTimer = setTimeout(() => toastEl.classList.add('hidden'), durationMs);
  }

  function setModalOpen(open) {
    modal.classList.toggle('hidden', !open);
    window.__neoOnlineModalOpen = !!open;
    if (open) {
      showError('');
      refreshUnlocked();
      renderMyPlayerBanner();
      syncViewVisibility();
      padFocusDefault();
      if (!net.connected && net.url) connectWS();
      else if (net.connected) wsSend({ type: 'list_rooms' });
    } else {
      net.pickerOpen = false;
    }
  }

  function updateStatusUI() {
    dotEl.className = 'online-dot' + (net.connected ? ' ok' : (net.url ? ' err' : ''));
    if (net.connected) {
      connTextEl.textContent = `Connecté (${net.onlineCount} en ligne)`;
      pingTextEl.textContent = net.pingMs != null ? `· ${net.pingMs} ms` : '';
    } else if (!net.url) {
      connTextEl.textContent = 'Serveur WebSocket non configuré';
      pingTextEl.textContent = '';
    } else {
      connTextEl.textContent = 'Connexion au serveur…';
      pingTextEl.textContent = '';
    }
    btnOnline.classList.toggle('connected', net.connected && !net.inMatch);
    btnOnline.classList.toggle('in-match', net.inMatch);
    btnOnline.textContent = net.inMatch
      ? `🌐 ${net.room ? net.room.code : 'Match'}`
      : (net.connected ? `🌐 En ligne (${net.onlineCount})` : '🌐 En ligne');
    updateHudInfo();
  }

  function updateHudInfo() {
    if (!net.inMatch || !net.room) return;
    const p = net.room.players || [];
    const active = p[net.curTurnTeam];
    const isMe = net.curTurnTeam === net.myTeam;
    const turnStr = net.matchEnded
      ? 'Match terminé'
      : (isMe ? 'À toi de jouer !' : `Tour de ${active ? active.name : 'Adversaire'}`);
    const pingStr = net.pingMs != null ? ` · ${net.pingMs} ms` : '';
    onlineHudInfo.textContent = `🌐 ${net.room.code}${pingStr} · ${turnStr}`;
  }

  function renderPublicRooms(rooms) {
    roomsListEl.innerHTML = '';
    if (!rooms || !rooms.length) {
      roomsListEl.innerHTML = '<div style="font-size:12px;color:var(--muted);padding:4px 2px;">Aucun salon public ouvert pour le moment. Crée le tien ou lance un Matchmaking Rapide !</div>';
      return;
    }
    for (const r of rooms) {
      const div = document.createElement('div');
      div.className = 'online-room-item';
      const wt = r.config && r.config.wtPays > 0 ? net.wtCountries[r.config.wtPays - 1] : null;
      const tLabel = wt ? `🌍 ${wt.n}` : (STORY_TERRAINS[(r.config && r.config.terrain) || 0]?.label || 'Terrain');
      div.innerHTML = `
        <span><strong>${r.code}</strong> · ${r.host} · ${tLabel} · ${(r.config && r.config.cible) || 13} pts</span>
        <button class="online-btn" type="button" style="padding:4px 10px;font-size:12px;">Rejoindre</button>
      `;
      div.querySelector('button').addEventListener('click', () => {
        wsSend({ type: 'join_room', code: r.code, name: getMyName(), player: net.myPlayer });
      });
      roomsListEl.appendChild(div);
    }
  }

  function syncRoomUI() {
    syncViewVisibility();
    btnQuick.classList.toggle('hidden', net.inQueue);
    btnCancelQ.classList.toggle('hidden', !net.inQueue);
    if (!net.inQueue && !net.pendingQuickMatch) btnQuick.textContent = '⚡ Trouver un adversaire';
    if (!net.room) return;

    const r = net.room;
    const isHost = net.myTeam === 0;
    roomCodeDisp.textContent = r.code;

    const p0 = r.players[0];
    const p1 = r.players[1];
    const n = teamSize();
    const team0 = normTeam(p0 && p0.player);
    const team1 = p1 ? normTeam(p1.player) : null;
    const prof0 = resolveProfile(team0[0]);
    const prof1 = team1 ? resolveProfile(team1[0]) : null;
    const teamLine = (team) => team.slice(0, n).map((m) => resolveProfile(m).name).join(' + ');
    roomP0Team.textContent = n > 1 ? teamLine(team0) : '';
    roomP1Team.textContent = n > 1 && team1 ? teamLine(team1) : '';

    roomP0El.textContent = p0 ? p0.name + (net.myTeam === 0 ? ' (Toi)' : '') : '---';
    roomP0Sub.textContent = p0 ? `${prof0.name} · ${prof0.iso} (OVR ${avgOvr(prof0.stats)})` : '---';
    drawPlayerAvatar(roomP0Photo, prof0);

    roomP1El.textContent = p1 ? p1.name + (net.myTeam === 1 ? ' (Toi)' : '') : 'En attente…';
    roomP1Sub.textContent = prof1 ? `${prof1.name} · ${prof1.iso} (OVR ${avgOvr(prof1.stats)})` : '---';
    if (prof1) {
      drawPlayerAvatar(roomP1Photo, prof1);
    } else {
      drawPlayerAvatar(roomP1Photo, { name: '?' });
    }

    // Graphique radar comparatif Bleu vs Rouge !
    roomVsRadar.innerHTML = renderRadarSVG(teamStats(team0, n), {
      compact: false,
      statsB: team1 ? teamStats(team1, n) : null,
    });
    btnRoomRematch.classList.toggle('hidden', !(net.matchEnded && r.rematch));
    if (net.matchEnded && r.rematch) btnRoomRematch.textContent = btnRematch.textContent;

    const cfg = r.config || {};
    const val = `${cfg.terrain || 0}:${cfg.wtPays || 0}`;
    if ([...roomTerrainSel.options].some((o) => o.value === val)) roomTerrainSel.value = val;
    roomFormSel.value = String(cfg.formation || 0);
    roomCibleSel.value = String(cfg.cible || 13);

    roomTerrainSel.disabled = !isHost;
    roomFormSel.disabled = !isHost;
    roomCibleSel.disabled = !isHost;

    const bothHere = !!(p0 && p1);
    btnStartMatch.disabled = !(isHost && bothHere);
    btnStartMatch.classList.toggle('hidden', !isHost);
    if (!bothHere) {
      roomWaitHint.textContent = 'Partage le code ou le lien à ton adversaire.';
    } else if (isHost) {
      roomWaitHint.textContent = 'Adversaire prêt ! Clique sur Lancer la partie.';
    } else {
      roomWaitHint.textContent = 'En attente que l’hôte lance la partie…';
    }

    if (net.matchEnded && r.rematch) {
      const readyCount = (r.rematch[0] ? 1 : 0) + (r.rematch[1] ? 1 : 0);
      btnRematch.textContent = readyCount > 0 ? `🔄 Revanche (${readyCount}/2)` : '🔄 Revanche';
    }
  }

  function getMyName() {
    const n = cleanAsciiName(nameInput.value, 'FANNY');
    nameInput.value = n;
    localStorage.setItem(STORAGE_NAME, n);
    return n;
  }

  function readRoomConfigFromUI() {
    const [tStr, wtStr] = (roomTerrainSel.value || '0:0').split(':');
    return {
      terrain: parseInt(tStr, 10) || 0,
      wtPays: parseInt(wtStr, 10) || 0,
      wtAdvMode: 0,
      formation: parseInt(roomFormSel.value, 10) || 0,
      distribution: 0,
      cible: parseInt(roomCibleSel.value, 10) === 11 ? 11 : 13,
    };
  }

  // ---- Pont WASM ----
  function writeNameToWasm(Mod, bufPtr, slot, str) {
    const clean = cleanAsciiName(str, slot === 0 ? 'BLEU' : 'ROUGE');
    const off = bufPtr + slot * 16;
    for (let i = 0; i < 15; i++) {
      Mod.HEAPU8[off + i] = i < clean.length ? (clean.charCodeAt(i) & 0x7f) : 0;
    }
    Mod.HEAPU8[off + 15] = 0;
  }

  function launchWasmMatch(msg) {
    const Mod = window.__neoModule;
    if (!Mod || typeof Mod._web_online_launch !== 'function') {
      net.pendingStartMsg = msg;
      return;
    }
    net.pendingStartMsg = null;
    net.inMatch = true;
    net.matchEnded = false;
    net.myTeam = msg.myTeam;
    net.curTurnTeam = 0;

    const p0Info = (msg.players && msg.players[0]) || { name: 'BLEU', player: null };
    const p1Info = (msg.players && msg.players[1]) || { name: 'ROUGE', player: null };
    const team0 = normTeam(p0Info.player);
    const team1 = p1Info.player ? normTeam(p1Info.player) : normTeam({ membres: [{ canon: 3 }, { canon: 4 }, { canon: 5 }] });

    const buf = Mod._web_online_get_name_buf();
    writeNameToWasm(Mod, buf, 0, p0Info.name || 'BLEU');
    writeNameToWasm(Mod, buf, 1, p1Info.name || 'ROUGE');

    // Composition des deux équipes : [0..5] archétypes (équipe*3 + membre), [6..11] joueurs World Tour.
    if (typeof Mod._web_online_get_team_buf === 'function') {
      const tb = Mod._web_online_get_team_buf();
      [team0, team1].forEach((team, e) => team.forEach((m, k) => {
        Mod.HEAPU8[tb + e * 3 + k] = m.canon;
        Mod.HEAPU8[tb + 6 + e * 3 + k] = m.wt;
      }));
    }

    const cfg = msg.config || {};
    Mod._web_online_launch(
      (msg.graine >>> 0) || 1,
      cfg.terrain | 0,
      cfg.formation | 0,
      cfg.distribution | 0,
      cfg.cible === 11 ? 11 : 13,
      msg.myTeam ? 1 : 0,
      cfg.wtPays | 0,
      cfg.wtAdvMode | 0
    );

    setModalOpen(false);
    onlineHud.classList.remove('hidden');
    btnRematch.classList.add('hidden');
    updateStatusUI();
    showToast(`🌐 Match lancé : ${p0Info.name} vs ${p1Info.name} !`, 2800);
  }

  function abortWasmMatch(reason) {
    const Mod = window.__neoModule;
    if (Mod && typeof Mod._web_online_abort === 'function') {
      Mod._web_online_abort();
    }
    net.inMatch = false;
    net.matchEnded = false;
    onlineHud.classList.add('hidden');
    btnRematch.classList.add('hidden');
    updateStatusUI();
    if (reason) showToast(reason, 3500);
  }

  // Callbacks appelés depuis C/WASM (src/web/hal_web.c)
  window.__neoOnlineReady = () => {
    if (net.pendingStartMsg) launchWasmMatch(net.pendingStartMsg);
  };
  window.__neoNetOpenLobby = () => {
    setModalOpen(true);
  };
  window.__neoNetSendAim = (vx, vy, lancer, effet, jauge) => {
    if (!net.inMatch) return;
    wsSend({ type: 'aim', vx, vy, lancer, effet, jauge });
  };
  window.__neoNetSendShot = (seq, vx, vy, wx, wy, lancer, effet, jauge, puissance, ecart, alea) => {
    if (!net.inMatch) return;
    wsSend({ type: 'shot', seq, vx, vy, wx, wy, lancer, effet, jauge, puissance, ecart, alea });
  };
  window.__neoNetNotifyTurn = (seq, equipe, lanceBut) => {
    net.curTurnTeam = equipe;
    updateHudInfo();
    if (equipe === net.myTeam) {
      showToast(lanceBut ? '🎯 À toi de lancer le cochonnet !' : '🎯 À toi de jouer !', 1600);
    }
  };
  window.__neoNetNotifyEnd = (winner, s0, s1) => {
    net.matchEnded = true;
    wsSend({ type: 'match_end', winner, score0: s0, score1: s1 });
    btnRematch.classList.remove('hidden');
    btnRematch.textContent = '🔄 Revanche';
    updateHudInfo();
    if (padConnected()) setTimeout(() => { if (net.matchEnded && net.room) setModalOpen(true); }, 4500);
    const won = winner === net.myTeam;
    showToast(won ? `🏆 Victoire ${s0}–${s1} ! Clique sur Revanche !` : `Défaite ${s0}–${s1} — Revanche ?`, 4200);
  };

  // ---- Classement ----
  const boardList = document.getElementById('online-board-list');
  const boardMe = document.getElementById('online-board-me');
  const escHtml = (t) => String(t).replace(/[&<>"]/g, (c) => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;' }[c]));
  function renderLeaderboard(msg) {
    if (!boardList) return;
    const top = Array.isArray(msg.top) ? msg.top : [];
    const moi = msg.moi;
    if (!top.length) {
      boardList.innerHTML = '<p class="board-vide">Aucune partie classée pour l’instant : gagne la première !</p>';
    } else {
      boardList.innerHTML = '<table class="board-table"><thead><tr><th>#</th><th>Joueur</th><th>Points</th><th>V</th><th>D</th></tr></thead><tbody>' +
        top.map((r) => {
          const mien = moi && moi.rang === r.rang && moi.nom === r.nom && moi.elo === r.elo;
          const medaille = r.rang === 1 ? '🥇' : r.rang === 2 ? '🥈' : r.rang === 3 ? '🥉' : r.rang;
          return `<tr${mien ? ' class="board-moi"' : ''}><td>${medaille}</td><td>${escHtml(r.nom)}</td><td>${r.elo | 0}</td><td>${r.v | 0}</td><td>${r.d | 0}</td></tr>`;
        }).join('') + '</tbody></table>';
    }
    if (boardMe) {
      boardMe.textContent = moi
        ? `Toi : ${moi.rang}${moi.rang === 1 ? 'er' : 'e'} sur ${msg.joueurs | 0} · ${moi.elo} pts · ${moi.v} V / ${moi.d} D`
        : `Pas encore classé : joue une partie en ligne pour entrer au classement (${msg.joueurs | 0} joueurs classés).`;
    }
  }
  const btnBoardRefresh = document.getElementById('btn-board-refresh');
  if (btnBoardRefresh) btnBoardRefresh.addEventListener('click', () => wsSend({ type: 'leaderboard' }));

  // ---- WebSocket ----
  function wsSend(obj) {
    if (net.ws && net.ws.readyState === WebSocket.OPEN) {
      net.ws.send(JSON.stringify(obj));
    }
  }

  function disconnectWS() {
    if (net.pingTimer) { clearInterval(net.pingTimer); net.pingTimer = null; }
    if (net.reconnectTimer) { clearTimeout(net.reconnectTimer); net.reconnectTimer = null; }
    if (net.ws) {
      try { net.ws.close(); } catch {}
      net.ws = null;
    }
    net.connected = false;
    net.pingMs = null;
  }

  function connectWS() {
    disconnectWS();
    if (!net.url) {
      updateStatusUI();
      showError('Renseigne l’URL de ton serveur WebSocket dans « ⚙ Serveur WebSocket » ci-dessous.');
      return;
    }
    showError('');
    updateStatusUI();
    let ws;
    try {
      ws = new WebSocket(net.url);
    } catch (err) {
      showError(`URL WebSocket invalide : ${err.message}`);
      return;
    }
    net.ws = ws;

    ws.onopen = () => {
      net.connected = true;
      showError('');
      wsSend({ type: 'set_name', name: getMyName(), player: net.myPlayer, token: getToken() });
      wsSend({ type: 'leaderboard' });
      wsSend({ type: 'ping', t: Date.now() });
      net.pingTimer = setInterval(() => wsSend({ type: 'ping', t: Date.now() }), 4000);
      updateStatusUI();
      if (net.pendingInvite) {
        const code = net.pendingInvite;
        net.pendingInvite = '';
        wsSend({ type: 'join_room', code, name: getMyName(), player: net.myPlayer });
      } else if (net.pendingQuickMatch) {
        net.pendingQuickMatch = false;
        wsSend({ type: 'quick_match', name: getMyName(), player: net.myPlayer, config: { terrain: Math.floor(Math.random() * 5), cible: 13 } });
      }
    };

    ws.onmessage = (ev) => {
      let msg;
      try { msg = JSON.parse(ev.data); } catch { return; }
      handleServerMsg(msg);
    };

    ws.onerror = () => {
      if (!net.connected) {
        showError(`Impossible de joindre ${net.url}. Vérifie que le serveur WebSocket est démarré.`);
      }
    };

    ws.onclose = () => {
      const wasConnected = net.connected;
      net.connected = false;
      net.inQueue = false;
      if (net.pingTimer) { clearInterval(net.pingTimer); net.pingTimer = null; }
      if (net.inMatch) {
        abortWasmMatch('⚠ Connexion au serveur perdue.');
      }
      net.room = null;
      syncRoomUI();
      updateStatusUI();
      if (wasConnected && !modal.classList.contains('hidden')) {
        net.reconnectTimer = setTimeout(connectWS, 3000);
      }
    };
  }

  function handleServerMsg(msg) {
    const Mod = window.__neoModule;
    switch (msg.type) {
      case 'welcome':
      case 'lobby_stats':
        net.onlineCount = msg.online || 0;
        renderPublicRooms(msg.rooms || []);
        updateStatusUI();
        break;

      case 'leaderboard':
        renderLeaderboard(msg);
        break;

      case 'rating': {
        const m = msg.moi;
        if (m) {
          const d = msg.delta | 0;
          setTimeout(() => showToast(`🏆 Classement : ${m.elo} pts (${d >= 0 ? '+' : ''}${d}) · ${m.rang}${m.rang === 1 ? 'er' : 'e'}`, 4200), 4600);
        }
        wsSend({ type: 'leaderboard' });
        break;
      }

      case 'pong':
        net.onlineCount = msg.online || net.onlineCount;
        if (msg.t) net.pingMs = Math.max(1, Math.round((Date.now() - msg.t) / 2));
        updateStatusUI();
        break;

      case 'error':
        showError(msg.message || 'Erreur réseau.');
        break;

      case 'queue_status':
        net.inQueue = !!msg.waiting;
        syncRoomUI();
        break;

      case 'room_joined':
        net.inQueue = false;
        net.room = msg.room;
        net.myTeam = msg.team;
        showError('');
        syncRoomUI();
        break;

      case 'room_update':
        net.room = msg.room;
        syncRoomUI();
        break;

      case 'promoted_host':
        net.myTeam = 0;
        syncRoomUI();
        break;

      case 'left_room':
        net.room = null;
        net.myTeam = -1;
        syncRoomUI();
        break;

      case 'match_start':
        if (net.room) {
          net.room.config = msg.config;
          net.room.players = msg.players;
          net.room.state = 'playing';
          net.room.rematch = [false, false];
        } else {
          net.room = { code: msg.code, config: msg.config, players: msg.players, state: 'playing', rematch: [false, false] };
        }
        launchWasmMatch(msg);
        break;

      case 'aim':
        if (net.inMatch && Mod && typeof Mod._web_online_push_aim === 'function') {
          Mod._web_online_push_aim(msg.vx | 0, msg.vy | 0, msg.lancer | 0, msg.effet | 0, msg.jauge ? 1 : 0);
        }
        break;

      case 'shot':
        if (net.inMatch && Mod && typeof Mod._web_online_push_shot === 'function') {
          Mod._web_online_push_shot(
            msg.seq | 0, msg.vx | 0, msg.vy | 0, msg.wx | 0, msg.wy | 0,
            msg.lancer | 0, msg.effet | 0, msg.jauge | 0, msg.puissance | 0, msg.ecart | 0, msg.alea >>> 0
          );
        }
        break;

      case 'emote': {
        const txt = EMOTE_LABELS[msg.id] || msg.id;
        showToast(`${msg.from} : ${txt}`, 2400);
        break;
      }

      case 'opponent_left':
        abortWasmMatch(`👋 ${msg.name || 'Ton adversaire'} a quitté la partie.`);
        setModalOpen(true);
        syncRoomUI();
        break;
    }
  }

  // ---- Événements UI ----
  btnOnline.addEventListener('click', () => setModalOpen(modal.classList.contains('hidden')));
  btnClose.addEventListener('click', () => setModalOpen(false));
  modal.addEventListener('click', (e) => { if (e.target === modal) setModalOpen(false); });
  window.addEventListener('keydown', (e) => {
    if (e.code === 'Escape' && !modal.classList.contains('hidden')) {
      if (net.pickerOpen) closePicker();
      else setModalOpen(false);
    }
  });

  nameInput.addEventListener('change', () => {
    wsSend({ type: 'set_name', name: getMyName(), player: net.myPlayer });
  });

  btnOpenPicker.addEventListener('click', openPicker);
  btnRoomChangePl.addEventListener('click', openPicker);
  btnPickerBack.addEventListener('click', closePicker);
  btnPickerConfirm.addEventListener('click', confirmPickedPlayer);
  btnPickerCanon.addEventListener('click', () => { net.pickerTab = 'canon'; renderPicker(); });
  btnPickerWt.addEventListener('click', () => { net.pickerTab = 'wt'; renderPicker(); });
  pickerSearch.addEventListener('input', () => renderPicker());
  pickerSex.addEventListener('change', () => renderPicker());

  btnQuick.addEventListener('click', () => {
    showError('');
    if (!net.connected) {
      net.pendingQuickMatch = true;
      btnQuick.textContent = '⏳ Connexion au serveur…';
      connectWS();
      return;
    }
    net.inQueue = true;
    syncRoomUI();
    wsSend({ type: 'quick_match', name: getMyName(), player: net.myPlayer, config: { terrain: Math.floor(Math.random() * 5), cible: 13 } });
  });
  btnCancelQ.addEventListener('click', () => {
    net.pendingQuickMatch = false;
    net.inQueue = false;
    btnQuick.textContent = '⚡ Trouver un adversaire';
    syncRoomUI();
    wsSend({ type: 'cancel_queue' });
  });

  btnCreatePriv.addEventListener('click', () => {
    if (!net.connected) { connectWS(); return; }
    showError('');
    wsSend({ type: 'create_room', isPublic: false, name: getMyName(), player: net.myPlayer, config: readRoomConfigFromUI() });
  });
  btnCreatePub.addEventListener('click', () => {
    if (!net.connected) { connectWS(); return; }
    showError('');
    wsSend({ type: 'create_room', isPublic: true, name: getMyName(), player: net.myPlayer, config: readRoomConfigFromUI() });
  });

  btnJoinRoom.addEventListener('click', () => {
    const code = (joinCodeInput.value || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
    if (!code) { showError('Entre un code salon (ex: ABCD).'); return; }
    if (!net.connected) { net.pendingInvite = code; connectWS(); return; }
    showError('');
    wsSend({ type: 'join_room', code, name: getMyName(), player: net.myPlayer });
  });
  joinCodeInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter') btnJoinRoom.click();
  });
  btnRefreshRooms.addEventListener('click', () => wsSend({ type: 'list_rooms' }));

  const onHostConfigChange = () => {
    if (net.room && net.myTeam === 0) {
      wsSend({ type: 'update_config', config: readRoomConfigFromUI() });
    }
  };
  roomTerrainSel.addEventListener('change', onHostConfigChange);
  roomFormSel.addEventListener('change', onHostConfigChange);
  roomCibleSel.addEventListener('change', onHostConfigChange);

  btnCopyInvite.addEventListener('click', async () => {
    if (!net.room) return;
    const u = new URL(window.location.href);
    u.searchParams.set('room', net.room.code);
    if (wsParam) u.searchParams.set('ws', wsParam);
    try {
      await navigator.clipboard.writeText(u.toString());
      btnCopyInvite.textContent = '✓ Lien copié !';
      setTimeout(() => { btnCopyInvite.textContent = '📋 Copier lien'; }, 1800);
    } catch {
      prompt('Copie ce lien d’invitation :', u.toString());
    }
  });

  btnStartMatch.addEventListener('click', () => wsSend({ type: 'start_match' }));
  btnLeaveRoom.addEventListener('click', () => wsSend({ type: 'leave_room' }));

  btnWsSave.addEventListener('click', () => {
    const val = (wsUrlInput.value || '').trim();
    net.url = val;
    if (val) localStorage.setItem(STORAGE_WS, val);
    else localStorage.removeItem(STORAGE_WS);
    connectWS();
  });

  onlineHud.querySelectorAll('.emote-btn[data-emote]').forEach((b) => {
    b.addEventListener('click', () => wsSend({ type: 'emote', id: b.dataset.emote }));
  });
  btnRematch.addEventListener('click', () => {
    wsSend({ type: 'rematch' });
    btnRematch.textContent = '⏳ En attente…';
  });
  btnRoomRematch.addEventListener('click', () => btnRematch.click());
  btnLeaveHud.addEventListener('click', () => {
    wsSend({ type: 'leave_room' });
    abortWasmMatch('Match en ligne quitté.');
  });

  // ---- Navigation à la manette dans le lobby (app.js transmet le pad quand le lobby est ouvert) ----
  const PAD = { UP: 0x01, DOWN: 0x02, LEFT: 0x04, RIGHT: 0x08, A: 0x10, B: 0x20, C: 0x40, D: 0x80 };
  const pad = { prev: 0, prevSt: 0, held: 0, holdFrames: 0, focus: null, lastCall: 0 };

  function padConnected() {
    try {
      const pads = navigator.getGamepads ? navigator.getGamepads() : [];
      for (const g of pads) if (g && g.connected) return true;
    } catch {}
    return false;
  }

  function isVisible(el) {
    if (!el || el.disabled) return false;
    if (el.closest('.hidden')) return false;
    if (el.tagName !== 'SUMMARY' && el.closest('details:not([open])')) return false;
    const r = el.getBoundingClientRect();
    return r.width > 0 && r.height > 0;
  }

  function padFocusables() {
    return Array.from(modal.querySelectorAll('button, select, input, summary')).filter(isVisible);
  }

  function padSetFocus(el) {
    if (pad.focus) pad.focus.classList.remove('pad-focus');
    pad.focus = el || null;
    if (!el) return;
    el.classList.add('pad-focus');
    try { el.focus({ preventScroll: true }); } catch {}
    el.scrollIntoView({ block: 'nearest', inline: 'nearest' });
  }

  // Élément par défaut de chaque vue : joueur sélectionné (sélecteur), Lancer/Revanche (salon), Composer (accueil).
  function padFocusDefault() {
    if (!padConnected() && !pad.focus) return;
    setTimeout(() => {
      let el = null;
      if (net.pickerOpen) el = pickerList.querySelector('.picker-item.selected') || pickerList.querySelector('.picker-item');
      else if (net.room) el = [btnRoomRematch, btnStartMatch, btnRoomChangePl].find(isVisible);
      else el = btnOpenPicker;
      padSetFocus(isVisible(el) ? el : padFocusables()[0]);
    }, 0);
  }

  function padMove(dir) {
    const items = padFocusables();
    if (!items.length) return;
    if (!pad.focus || !isVisible(pad.focus)) { padSetFocus(items[0]); return; }
    const a = pad.focus.getBoundingClientRect();
    const ax = a.left + a.width / 2, ay = a.top + a.height / 2;
    let best = null, bestScore = Infinity;
    for (const el of items) {
      if (el === pad.focus) continue;
      const b = el.getBoundingClientRect();
      const bx = b.left + b.width / 2, by = b.top + b.height / 2;
      const dx = bx - ax, dy = by - ay;
      let main, cross;
      if (dir === PAD.RIGHT) { main = dx; cross = Math.abs(dy); }
      else if (dir === PAD.LEFT) { main = -dx; cross = Math.abs(dy); }
      else if (dir === PAD.DOWN) { main = dy; cross = Math.abs(dx); }
      else { main = -dy; cross = Math.abs(dx); }
      if (main <= 4) continue;
      const score = main + cross * 2.2;
      if (score < bestScore) { bestScore = score; best = el; }
    }
    if (best) padSetFocus(best);
  }

  function padCycleSelect(sel, d) {
    const n = sel.options.length;
    if (!n) return;
    sel.selectedIndex = (sel.selectedIndex + d + n) % n;
    sel.dispatchEvent(new Event('change', { bubbles: true }));
  }

  function padActivate() {
    const el = pad.focus;
    if (!el || !isVisible(el)) { padFocusDefault(); return; }
    if (el.tagName === 'SELECT') { padCycleSelect(el, 1); return; }
    if (el.tagName === 'INPUT') { el.focus(); if (el.select) el.select(); return; }
    el.click();
    padFocusAfterClick();
  }

  // Après un clic, la vue a pu changer : si l'élément a disparu, retrouver un point d'appui.
  function padFocusAfterClick() {
    setTimeout(() => { if (!isVisible(pad.focus)) padFocusDefault(); }, 50);
  }

  window.__neoOnlinePad = (bits, st) => {
    // Premier appel après l'ouverture du lobby : les boutons déjà enfoncés (celui qui a ouvert
    // le lobby depuis le menu du jeu) ne comptent pas comme de nouveaux appuis.
    const now = performance.now();
    if (now - pad.lastCall > 250) { pad.prev = bits; pad.prevSt = st; }
    pad.lastCall = now;
    const edge = bits & ~pad.prev;
    const stEdge = st & ~pad.prevSt;
    pad.prev = bits;
    pad.prevSt = st;
    const dirs = bits & (PAD.UP | PAD.DOWN | PAD.LEFT | PAD.RIGHT);
    let dirFire = edge & dirs;
    if (dirs && dirs === pad.held) {
      pad.holdFrames++;
      if (pad.holdFrames > 20 && pad.holdFrames % 6 === 0) dirFire = dirs;
    } else {
      pad.held = dirs;
      pad.holdFrames = 0;
    }
    const el = pad.focus;
    for (const d of [PAD.UP, PAD.DOWN, PAD.LEFT, PAD.RIGHT]) if (dirFire & d) padMove(d);
    if (edge & PAD.A) padActivate();
    if (edge & PAD.B) {
      if (net.pickerOpen) { closePicker(); padFocusDefault(); }
      else setModalOpen(false);
    }
    if (edge & (PAD.C | PAD.D)) {
      const d = (edge & PAD.D) ? 1 : -1;
      if (el && el.tagName === 'SELECT' && isVisible(el)) padCycleSelect(el, d);
      else if (net.pickerOpen) {
        net.pickerTab = d > 0 ? 'wt' : 'canon';
        renderPicker();
        padFocusDefault();
      }
    }
    if (stEdge & 0x05) {                       // START : lancer / revanche / valider l'équipe
      if (net.pickerOpen) btnPickerConfirm.click();
      else if (isVisible(btnRoomRematch)) btnRoomRematch.click();
      else if (isVisible(btnStartMatch)) btnStartMatch.click();
      padFocusAfterClick();
    }
  };

  // Un clic à la souris ou au toucher reprend la main : le cadre de la manette suit.
  modal.addEventListener('pointerdown', () => padSetFocus(null));

  renderMyPlayerBanner();

  // Si un lien d'invitation ?room=XXXX ou le raccourci PWA ?online=1 est ouvert, ouvre le lobby
  if (inviteRoomParam || urlParams.get('online') === '1') {
    setModalOpen(true);
  } else if (net.url) {
    connectWS();
  }
})();
