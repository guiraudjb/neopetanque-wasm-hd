/*
 * Neo Pétanque HD — Client Multijoueur en ligne (WebSocket wss://)
 * Compatible PC, Mobile, Xbox Edge et LG Smart TV webOS.
 * Se connecte soit au Cloudflare Worker déployé (server/cloudflare),
 * soit automatiquement au serveur local (server/dev_ws_server.py) en localhost.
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

  const STORAGE_NAME = 'neopetanque_online_name';
  const STORAGE_WS   = 'neopetanque_online_ws';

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

  // DOM
  const btnOnline       = document.getElementById('btn-online');
  const modal           = document.getElementById('online-modal');
  const btnClose        = document.getElementById('btn-online-close');
  const dotEl           = document.getElementById('online-dot');
  const connTextEl      = document.getElementById('online-conn-text');
  const pingTextEl      = document.getElementById('online-ping-text');
  const nameInput       = document.getElementById('online-name');
  const errorBox        = document.getElementById('online-error');
  const viewHome        = document.getElementById('online-view-home');
  const viewRoom        = document.getElementById('online-view-room');
  const btnQuick        = document.getElementById('btn-quick-match');
  const btnCancelQ      = document.getElementById('btn-cancel-queue');
  const btnCreatePriv   = document.getElementById('btn-create-private');
  const btnCreatePub    = document.getElementById('btn-create-public');
  const joinCodeInput   = document.getElementById('online-join-code');
  const btnJoinRoom     = document.getElementById('btn-join-room');
  const btnRefreshRooms = document.getElementById('btn-refresh-rooms');
  const roomsListEl     = document.getElementById('online-rooms-list');
  const roomCodeDisp    = document.getElementById('room-code-display');
  const btnCopyInvite   = document.getElementById('btn-copy-invite');
  const btnLeaveRoom    = document.getElementById('btn-leave-room');
  const roomP0El        = document.getElementById('room-p0');
  const roomP1El        = document.getElementById('room-p1');
  const roomTerrainSel  = document.getElementById('room-terrain');
  const roomFormSel     = document.getElementById('room-formation');
  const roomCibleSel    = document.getElementById('room-cible');
  const roomWaitHint    = document.getElementById('room-wait-hint');
  const btnStartMatch   = document.getElementById('btn-start-match');
  const wsUrlInput      = document.getElementById('online-ws-url');
  const btnWsSave       = document.getElementById('btn-ws-save');
  const onlineHud       = document.getElementById('online-hud');
  const onlineHudInfo   = document.getElementById('online-hud-info');
  const btnRematch      = document.getElementById('btn-online-rematch');
  const btnLeaveHud     = document.getElementById('btn-online-leave-hud');
  const toastEl         = document.getElementById('online-toast');

  if (!btnOnline || !modal) return;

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
    toastTimer: null,
    curTurnTeam: 0,
  };

  // Init pseudo + URL serveur
  const savedName = localStorage.getItem(STORAGE_NAME) || 'FANNY';
  nameInput.value = cleanAsciiName(savedName, 'FANNY');
  wsUrlInput.value = net.url;

  // Remplit la liste des terrains (5 Histoire + 115 pays World Tour)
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
  fetch('assets/wt/manifest.json').then((r) => (r.ok ? r.json() : null)).then((d) => {
    if (d && Array.isArray(d.countries)) {
      net.wtCountries = d.countries;
      populateTerrains();
      if (net.room) syncRoomUI();
    }
  }).catch(() => {});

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
      if (!net.connected && net.url) connectWS();
      else if (net.connected) wsSend({ type: 'list_rooms' });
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
        wsSend({ type: 'join_room', code: r.code, name: getMyName() });
      });
      roomsListEl.appendChild(div);
    }
  }

  function syncRoomUI() {
    const inRoom = !!net.room;
    viewHome.classList.toggle('hidden', inRoom);
    viewRoom.classList.toggle('hidden', !inRoom);
    btnQuick.classList.toggle('hidden', net.inQueue);
    btnCancelQ.classList.toggle('hidden', !net.inQueue);
    if (!net.inQueue && !net.pendingQuickMatch) btnQuick.textContent = '⚡ Trouver un adversaire';
    if (!inRoom) return;

    const r = net.room;
    const isHost = net.myTeam === 0;
    roomCodeDisp.textContent = r.code;
    roomP0El.textContent = r.players[0] ? r.players[0].name + (net.myTeam === 0 ? ' (Toi)' : '') : '---';
    roomP1El.textContent = r.players[1] ? r.players[1].name + (net.myTeam === 1 ? ' (Toi)' : '') : 'En attente…';

    const cfg = r.config || {};
    const val = `${cfg.terrain || 0}:${cfg.wtPays || 0}`;
    if ([...roomTerrainSel.options].some((o) => o.value === val)) roomTerrainSel.value = val;
    roomFormSel.value = String(cfg.formation || 0);
    roomCibleSel.value = String(cfg.cible || 13);

    roomTerrainSel.disabled = !isHost;
    roomFormSel.disabled = !isHost;
    roomCibleSel.disabled = !isHost;

    const bothHere = !!(r.players[0] && r.players[1]);
    btnStartMatch.disabled = !(isHost && bothHere);
    btnStartMatch.classList.toggle('hidden', !isHost);
    if (!bothHere) {
      roomWaitHint.textContent = 'Partage le code ou le lien à ton adversaire.';
    } else if (isHost) {
      roomWaitHint.textContent = 'Adversaire prêt ! Clique sur Lancer la partie.';
    } else {
      roomWaitHint.textContent = 'En attente que l’hôte lance la partie…';
    }

    // Bouton revanche en fin de match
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

    const p0 = (msg.players && msg.players[0] && msg.players[0].name) || 'BLEU';
    const p1 = (msg.players && msg.players[1] && msg.players[1].name) || 'ROUGE';
    const buf = Mod._web_online_get_name_buf();
    writeNameToWasm(Mod, buf, 0, p0);
    writeNameToWasm(Mod, buf, 1, p1);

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
    showToast(`🌐 Match lancé : ${p0} vs ${p1} !`, 2800);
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
  window.__neoNetNotifyTurn = (seq, equipe, lanceBut, s0, s1) => {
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
    const won = winner === net.myTeam;
    showToast(won ? `🏆 Victoire ${s0}–${s1} ! Clique sur Revanche !` : `Défaite ${s0}–${s1} — Revanche ?`, 4200);
  };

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
      showError('Renseigne l’URL de ton serveur WebSocket (Cloudflare Worker ou serveur local) dans « ⚙ Serveur WebSocket » ci-dessous.');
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
      wsSend({ type: 'set_name', name: getMyName() });
      wsSend({ type: 'ping', t: Date.now() });
      net.pingTimer = setInterval(() => wsSend({ type: 'ping', t: Date.now() }), 4000);
      updateStatusUI();
      if (net.pendingInvite) {
        const code = net.pendingInvite;
        net.pendingInvite = '';
        wsSend({ type: 'join_room', code, name: getMyName() });
      } else if (net.pendingQuickMatch) {
        net.pendingQuickMatch = false;
        wsSend({ type: 'quick_match', name: getMyName(), config: { terrain: Math.floor(Math.random() * 5), cible: 13 } });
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
    if (e.code === 'Escape' && !modal.classList.contains('hidden')) setModalOpen(false);
  });

  nameInput.addEventListener('change', () => {
    wsSend({ type: 'set_name', name: getMyName() });
  });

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
    wsSend({ type: 'quick_match', name: getMyName(), config: { terrain: Math.floor(Math.random() * 5), cible: 13 } });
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
    wsSend({ type: 'create_room', isPublic: false, name: getMyName(), config: readRoomConfigFromUI() });
  });
  btnCreatePub.addEventListener('click', () => {
    if (!net.connected) { connectWS(); return; }
    showError('');
    wsSend({ type: 'create_room', isPublic: true, name: getMyName(), config: readRoomConfigFromUI() });
  });

  btnJoinRoom.addEventListener('click', () => {
    const code = (joinCodeInput.value || '').toUpperCase().replace(/[^A-Z0-9]/g, '');
    if (!code) { showError('Entre un code salon (ex: ABCD).'); return; }
    if (!net.connected) { net.pendingInvite = code; connectWS(); return; }
    showError('');
    wsSend({ type: 'join_room', code, name: getMyName() });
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
      setTimeout(() => { btnCopyInvite.textContent = '📋 Copier lien d’invitation'; }, 1800);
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
  btnLeaveHud.addEventListener('click', () => {
    wsSend({ type: 'leave_room' });
    abortWasmMatch('Match en ligne quitté.');
  });

  // Si un lien d'invitation ?room=XXXX ou le raccourci PWA ?online=1 est ouvert, ouvre le lobby
  if (inviteRoomParam || urlParams.get('online') === '1') {
    setModalOpen(true);
  } else if (net.url) {
    // Connexion discrète en arrière-plan pour afficher le compteur de joueurs en ligne
    connectWS();
  }
})();
