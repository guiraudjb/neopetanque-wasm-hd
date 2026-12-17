/*
 * Neo Pétanque HD — Cloudflare Worker + Durable Object WebSocket Server
 * Gère : Matchmaking Rapide, Salons Privés (code 4 lettres / lien ?room=XXXX),
 * Salons Publics, Relais visée/lancer déterministe, Réactions & Revanche.
 * Zéro dépendance externe — 100 % compatible offre gratuite Cloudflare Workers.
 */

const ROOM_ALPHABET = 'ABCDEFGHJKLMNPQRSTUVWXYZ23456789';

function cleanName(raw, fallback = 'JOUEUR') {
  const s = String(raw || '')
    .normalize('NFD').replace(/[\u0300-\u036f]/g, '')
    .toUpperCase()
    .replace(/[^A-Z0-9 _-]/g, '')
    .trim()
    .slice(0, 12);
  return s || fallback;
}

function cleanMember(m) {
  return {
    canon: Math.max(0, Math.min(5, Number(m && m.canon) | 0)),
    wt: Math.max(0, Math.min(230, Number(m && m.wt) | 0)),
  };
}

// Joueur choisi : capitaine (canon, wt) + équipe complète (membres, 3 au plus : doublette, triplette).
function cleanPlayer(p = {}) {
  const cap = cleanMember(p);
  const src = p && Array.isArray(p.membres) ? p.membres.slice(0, 3) : [];
  const membres = src.length ? src.map(cleanMember) : [cap];
  return { canon: membres[0].canon, wt: membres[0].wt, membres };
}

function cleanConfig(cfg = {}) {
  const wtPays = Math.max(0, Math.min(115, Number(cfg.wtPays) | 0));
  const terrain = Math.max(0, Math.min(4, Number(cfg.terrain) | 0));
  const formation = Math.max(0, Math.min(2, Number(cfg.formation) | 0));
  const distribution = Math.max(0, Math.min(3, Number(cfg.distribution) | 0));
  const cible = Number(cfg.cible) === 11 ? 11 : 13;
  const wtAdvMode = Math.max(0, Math.min(2, Number(cfg.wtAdvMode) | 0));
  return { terrain, wtPays, wtAdvMode, formation, distribution, cible };
}

function randomSeed() {
  const arr = new Uint32Array(1);
  crypto.getRandomValues(arr);
  return (arr[0] || 1) >>> 0;
}

export class OnlineHub {
  constructor(state, env) {
    this.state = state;
    this.env = env;
    this.clients = new Map(); // ws -> { id, name, roomCode, team, inQueue }
    this.rooms = new Map();   // code -> { code, isPublic, state, config, players:[ws0,ws1], rematch:[bool,bool], shots:[] }
    this.queue = [];          // [ws, ...]
    this.nextClientId = 1;
  }

  async fetch(request) {
    const url = new URL(request.url);
    if (request.headers.get('Upgrade') === 'websocket') {
      const pair = new WebSocketPair();
      const [client, server] = Object.values(pair);
      server.accept();
      this.onConnect(server);
      return new Response(null, { status: 101, webSocket: client });
    }
    if (url.pathname === '/health') {
      return new Response(JSON.stringify({
        ok: true,
        online: this.clients.size,
        rooms: this.rooms.size,
        queue: this.queue.length,
      }), {
        headers: {
          'content-type': 'application/json',
          'access-control-allow-origin': '*',
        },
      });
    }
    return new Response('Neo Petanque Online WebSocket Hub (/ws)', { status: 200 });
  }

  send(ws, obj) {
    try {
      if (ws && ws.readyState === 1) ws.send(JSON.stringify(obj));
    } catch {}
  }

  genRoomCode() {
    for (let tries = 0; tries < 40; tries++) {
      let code = '';
      for (let i = 0; i < 4; i++) {
        code += ROOM_ALPHABET[Math.floor(Math.random() * ROOM_ALPHABET.length)];
      }
      if (!this.rooms.has(code)) return code;
    }
    return String(Date.now()).slice(-4);
  }

  publicRoomsSummary() {
    const out = [];
    for (const r of this.rooms.values()) {
      if (r.isPublic && r.state === 'lobby' && !r.players[1] && r.players[0]) {
        const host = this.clients.get(r.players[0]);
        out.push({
          code: r.code,
          host: host ? host.name : 'JOUEUR',
          config: r.config,
        });
      }
    }
    return out.slice(0, 20);
  }

  roomSnapshot(room) {
    const p0 = room.players[0] ? this.clients.get(room.players[0]) : null;
    const p1 = room.players[1] ? this.clients.get(room.players[1]) : null;
    return {
      code: room.code,
      isPublic: room.isPublic,
      state: room.state,
      config: room.config,
      players: [
        p0 ? { name: p0.name, team: 0, player: p0.player } : null,
        p1 ? { name: p1.name, team: 1, player: p1.player } : null,
      ],
      rematch: room.rematch,
    };
  }

  broadcastLobbyStats() {
    const msg = {
      type: 'lobby_stats',
      online: this.clients.size,
      queue: this.queue.length,
      rooms: this.publicRoomsSummary(),
    };
    for (const [ws, c] of this.clients.entries()) {
      if (!c.roomCode) this.send(ws, msg);
    }
  }

  onConnect(ws) {
    const info = {
      id: this.nextClientId++,
      name: 'JOUEUR',
      player: { canon: 0, wt: 0 },
      roomCode: null,
      team: -1,
      inQueue: false,
    };
    this.clients.set(ws, info);

    ws.addEventListener('message', (ev) => {
      let msg;
      try { msg = JSON.parse(ev.data); } catch { return; }
      if (!msg || typeof msg.type !== 'string') return;
      this.onMessage(ws, info, msg);
    });

    ws.addEventListener('close', () => this.onDisconnect(ws));
    ws.addEventListener('error', () => this.onDisconnect(ws));

    this.send(ws, {
      type: 'welcome',
      id: info.id,
      online: this.clients.size,
      queue: this.queue.length,
      rooms: this.publicRoomsSummary(),
    });
    this.broadcastLobbyStats();
  }

  removeFromQueue(ws, info) {
    if (!info.inQueue) return;
    info.inQueue = false;
    const idx = this.queue.indexOf(ws);
    if (idx >= 0) this.queue.splice(idx, 1);
  }

  leaveRoom(ws, info, silent = false) {
    if (!info.roomCode) return;
    const room = this.rooms.get(info.roomCode);
    const oldTeam = info.team;
    info.roomCode = null;
    info.team = -1;
    if (!room) return;

    if (room.players[0] === ws) room.players[0] = null;
    if (room.players[1] === ws) room.players[1] = null;

    const other = room.players[0] || room.players[1];
    if (!other) {
      this.rooms.delete(room.code);
    } else {
      const otherInfo = this.clients.get(other);
      if (room.state === 'playing' || room.state === 'ended') {
        room.state = 'lobby';
        room.rematch = [false, false];
        if (!silent) {
          this.send(other, {
            type: 'opponent_left',
            name: info.name,
            team: oldTeam,
          });
        }
      }
      // Si l'hôte part en lobby, l'invité devient hôte
      if (!room.players[0] && room.players[1]) {
        room.players[0] = room.players[1];
        room.players[1] = null;
        if (otherInfo) otherInfo.team = 0;
        this.send(other, { type: 'promoted_host', team: 0 });
      }
      this.send(other, { type: 'room_update', room: this.roomSnapshot(room) });
    }
    this.broadcastLobbyStats();
  }

  onDisconnect(ws) {
    const info = this.clients.get(ws);
    if (!info) return;
    this.removeFromQueue(ws, info);
    this.leaveRoom(ws, info, false);
    this.clients.delete(ws);
    this.broadcastLobbyStats();
  }

  startMatch(room) {
    if (!room.players[0] || !room.players[1]) return;
    const p0 = this.clients.get(room.players[0]);
    const p1 = this.clients.get(room.players[1]);
    room.state = 'playing';
    room.graine = randomSeed();
    room.shots = [];
    room.rematch = [false, false];
    const payload = {
      type: 'match_start',
      code: room.code,
      graine: room.graine,
      config: room.config,
      players: [
        { name: p0 ? p0.name : 'BLEU', team: 0, player: p0 ? p0.player : { canon: 0, wt: 0 } },
        { name: p1 ? p1.name : 'ROUGE', team: 1, player: p1 ? p1.player : { canon: 1, wt: 0 } },
      ],
    };
    this.send(room.players[0], { ...payload, myTeam: 0 });
    this.send(room.players[1], { ...payload, myTeam: 1 });
    this.broadcastLobbyStats();
  }

  onMessage(ws, info, msg) {
    switch (msg.type) {
      case 'ping':
        this.send(ws, { type: 'pong', t: msg.t || 0, online: this.clients.size });
        return;

      case 'set_name':
        info.name = cleanName(msg.name);
        if (msg.player) info.player = cleanPlayer(msg.player);
        if (info.roomCode) {
          const room = this.rooms.get(info.roomCode);
          if (room) {
            const snap = this.roomSnapshot(room);
            this.send(room.players[0], { type: 'room_update', room: snap });
            this.send(room.players[1], { type: 'room_update', room: snap });
          }
        }
        return;

      case 'set_player':
        info.player = cleanPlayer(msg.player);
        if (info.roomCode) {
          const room = this.rooms.get(info.roomCode);
          if (room) {
            const snap = this.roomSnapshot(room);
            this.send(room.players[0], { type: 'room_update', room: snap });
            this.send(room.players[1], { type: 'room_update', room: snap });
          }
        }
        return;

      case 'list_rooms':
        this.send(ws, {
          type: 'lobby_stats',
          online: this.clients.size,
          queue: this.queue.length,
          rooms: this.publicRoomsSummary(),
        });
        return;

      case 'create_room': {
        this.removeFromQueue(ws, info);
        this.leaveRoom(ws, info, true);
        if (msg.name) info.name = cleanName(msg.name);
        if (msg.player) info.player = cleanPlayer(msg.player);
        const code = this.genRoomCode();
        const room = {
          code,
          isPublic: msg.isPublic !== false,
          state: 'lobby',
          config: cleanConfig(msg.config),
          players: [ws, null],
          rematch: [false, false],
          shots: [],
          graine: 1,
        };
        this.rooms.set(code, room);
        info.roomCode = code;
        info.team = 0;
        this.send(ws, { type: 'room_joined', code, team: 0, room: this.roomSnapshot(room) });
        this.broadcastLobbyStats();
        return;
      }

      case 'join_room': {
        this.removeFromQueue(ws, info);
        const code = String(msg.code || '').toUpperCase().replace(/[^A-Z0-9]/g, '').slice(0, 6);
        const room = this.rooms.get(code);
        if (!room) {
          this.send(ws, { type: 'error', message: `Salon « ${code} » introuvable.` });
          return;
        }
        if (room.players[0] === ws || room.players[1] === ws) {
          this.send(ws, { type: 'room_joined', code, team: info.team, room: this.roomSnapshot(room) });
          return;
        }
        if (room.players[1] || room.state !== 'lobby') {
          this.send(ws, { type: 'error', message: `Le salon « ${code} » est déjà complet.` });
          return;
        }
        this.leaveRoom(ws, info, true);
        if (msg.name) info.name = cleanName(msg.name);
        if (msg.player) info.player = cleanPlayer(msg.player);
        room.players[1] = ws;
        info.roomCode = code;
        info.team = 1;
        const snap = this.roomSnapshot(room);
        this.send(ws, { type: 'room_joined', code, team: 1, room: snap });
        this.send(room.players[0], { type: 'room_update', room: snap });
        this.broadcastLobbyStats();
        return;
      }

      case 'update_config': {
        if (!info.roomCode || info.team !== 0) return;
        const room = this.rooms.get(info.roomCode);
        if (!room || room.state !== 'lobby') return;
        room.config = cleanConfig(msg.config);
        if (typeof msg.isPublic === 'boolean') room.isPublic = msg.isPublic;
        const snap = this.roomSnapshot(room);
        this.send(room.players[0], { type: 'room_update', room: snap });
        this.send(room.players[1], { type: 'room_update', room: snap });
        this.broadcastLobbyStats();
        return;
      }

      case 'start_match': {
        if (!info.roomCode || info.team !== 0) return;
        const room = this.rooms.get(info.roomCode);
        if (!room || !room.players[1]) {
          this.send(ws, { type: 'error', message: 'En attente d’un second joueur.' });
          return;
        }
        this.startMatch(room);
        return;
      }

      case 'quick_match': {
        this.leaveRoom(ws, info, true);
        if (msg.name) info.name = cleanName(msg.name);
        if (msg.player) info.player = cleanPlayer(msg.player);
        // Nettoie d'éventuelles sockets fermées dans la file
        this.queue = this.queue.filter((s) => s !== ws && s.readyState === 1 && this.clients.has(s));
        if (this.queue.length > 0) {
          const oppWs = this.queue.shift();
          const oppInfo = this.clients.get(oppWs);
          oppInfo.inQueue = false;
          const code = this.genRoomCode();
          const room = {
            code,
            isPublic: false,
            state: 'lobby',
            config: cleanConfig(msg.config || { terrain: Math.floor(Math.random() * 5), cible: 13 }),
            players: [oppWs, ws],
            rematch: [false, false],
            shots: [],
            graine: 1,
          };
          this.rooms.set(code, room);
          oppInfo.roomCode = code; oppInfo.team = 0;
          info.roomCode = code; info.team = 1;
          const snap = this.roomSnapshot(room);
          this.send(oppWs, { type: 'room_joined', code, team: 0, room: snap });
          this.send(ws, { type: 'room_joined', code, team: 1, room: snap });
          this.startMatch(room);
        } else {
          info.inQueue = true;
          this.queue.push(ws);
          this.send(ws, { type: 'queue_status', waiting: true, queue: this.queue.length });
          this.broadcastLobbyStats();
        }
        return;
      }

      case 'cancel_queue':
        this.removeFromQueue(ws, info);
        this.send(ws, { type: 'queue_status', waiting: false, queue: this.queue.length });
        this.broadcastLobbyStats();
        return;

      case 'leave_room':
        this.removeFromQueue(ws, info);
        this.leaveRoom(ws, info, false);
        this.send(ws, { type: 'left_room' });
        return;

      case 'aim': {
        if (!info.roomCode) return;
        const room = this.rooms.get(info.roomCode);
        if (!room || room.state !== 'playing') return;
        const other = room.players[1 - info.team];
        this.send(other, {
          type: 'aim',
          vx: msg.vx | 0,
          vy: msg.vy | 0,
          lancer: msg.lancer | 0,
          effet: msg.effet | 0,
          jauge: msg.jauge ? 1 : 0,
        });
        return;
      }

      case 'shot': {
        if (!info.roomCode) return;
        const room = this.rooms.get(info.roomCode);
        if (!room || room.state !== 'playing') return;
        const shotMsg = {
          type: 'shot',
          seq: msg.seq | 0,
          vx: msg.vx | 0,
          vy: msg.vy | 0,
          wx: msg.wx | 0,
          wy: msg.wy | 0,
          lancer: msg.lancer | 0,
          effet: msg.effet | 0,
          jauge: msg.jauge | 0,
          puissance: msg.puissance | 0,
          ecart: msg.ecart | 0,
          alea: (msg.alea >>> 0),
        };
        if (!room.shots.some((s) => s.seq === shotMsg.seq)) {
          room.shots.push(shotMsg);
        }
        const other = room.players[1 - info.team];
        this.send(other, shotMsg);
        return;
      }

      case 'emote': {
        if (!info.roomCode) return;
        const room = this.rooms.get(info.roomCode);
        if (!room) return;
        const payload = {
          type: 'emote',
          from: info.name,
          team: info.team,
          id: String(msg.id || '').slice(0, 24),
        };
        this.send(room.players[0], payload);
        this.send(room.players[1], payload);
        return;
      }

      case 'match_end': {
        if (!info.roomCode) return;
        const room = this.rooms.get(info.roomCode);
        if (!room) return;
        room.state = 'ended';
        return;
      }

      case 'rematch': {
        if (!info.roomCode) return;
        const room = this.rooms.get(info.roomCode);
        if (!room || !room.players[0] || !room.players[1]) return;
        room.rematch[info.team] = true;
        const snap = this.roomSnapshot(room);
        this.send(room.players[0], { type: 'room_update', room: snap });
        this.send(room.players[1], { type: 'room_update', room: snap });
        if (room.rematch[0] && room.rematch[1]) {
          this.startMatch(room);
        }
        return;
      }
    }
  }
}

export default {
  async fetch(request, env) {
    const url = new URL(request.url);
    if (request.method === 'OPTIONS') {
      return new Response(null, {
        headers: {
          'access-control-allow-origin': '*',
          'access-control-allow-methods': 'GET, OPTIONS',
          'access-control-allow-headers': '*',
        },
      });
    }
    if (url.pathname === '/ws' || url.pathname === '/health' || url.pathname === '/') {
      const id = env.ONLINE_HUB.idFromName('global-v1');
      const stub = env.ONLINE_HUB.get(id);
      return stub.fetch(request);
    }
    return new Response('Not found', { status: 404 });
  },
};
