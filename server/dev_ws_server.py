#!/usr/bin/env python3
"""
Serveur WebSocket local de développement pour Neo Pétanque HD Online.
Zéro dépendance externe (Python 3 stdlib asyncio + RFC 6455) — protocole 100 % identique
au Cloudflare Worker (`server/cloudflare/src/index.js`).

Usage :
    python3 server/dev_ws_server.py [--host 0.0.0.0] [--port 8787]
"""

import argparse
import asyncio
import base64
import hashlib
import json
import os
import random
import re
import sqlite3
import struct
import unicodedata

WS_MAGIC = "258EAFA5-E914-47DA-95CA-C5AB0DC85B11"
ROOM_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def clean_name(raw, fallback="JOUEUR"):
    s = unicodedata.normalize("NFD", str(raw or ""))
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn").upper()
    s = "".join(ch for ch in s if ch in "ABCDEFGHIJKLMNOPQRSTUVWXYZ0123456789 _-").strip()[:12]
    return s or fallback


def clean_member(m):
    m = m if isinstance(m, dict) else {}
    try:
        canon = int(m.get("canon", 0) or 0)
        wt = int(m.get("wt", 0) or 0)
    except (TypeError, ValueError):
        canon, wt = 0, 0
    return {"canon": max(0, min(5, canon)), "wt": max(0, min(234, wt))}  # 231..234 : spéciaux


def clean_player(p):
    """Capitaine (canon, wt) + équipe complète (membres, 3 au plus)."""
    p = p if isinstance(p, dict) else {}
    src = p.get("membres") if isinstance(p.get("membres"), list) else []
    membres = [clean_member(m) for m in src[:3]] or [clean_member(p)]
    return {"canon": membres[0]["canon"], "wt": membres[0]["wt"], "membres": membres}


def clean_config(cfg):
    cfg = cfg if isinstance(cfg, dict) else {}
    return {
        "terrain": max(0, min(4, int(cfg.get("terrain", 0) or 0))),
        "wtPays": max(0, min(115, int(cfg.get("wtPays", 0) or 0))),
        "wtAdvMode": max(0, min(2, int(cfg.get("wtAdvMode", 0) or 0))),
        "formation": max(0, min(2, int(cfg.get("formation", 0) or 0))),
        "distribution": max(0, min(3, int(cfg.get("distribution", 0) or 0))),
        "cible": 11 if int(cfg.get("cible", 13) or 13) == 11 else 13,
    }


class WsConn:
    def __init__(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        self.reader = reader
        self.writer = writer
        self.closed = False

    async def send_frame(self, opcode: int, payload: bytes):
        if self.closed:
            return
        n = len(payload)
        header = bytearray([0x80 | opcode])
        if n < 126:
            header.append(n)
        elif n < 65536:
            header.append(126)
            header.extend(struct.pack("!H", n))
        else:
            header.append(127)
            header.extend(struct.pack("!Q", n))
        try:
            self.writer.write(bytes(header) + payload)
            await self.writer.drain()
        except Exception:
            self.closed = True

    def send_json(self, obj: dict):
        if self.closed:
            return
        data = json.dumps(obj, separators=(",", ":")).encode("utf-8")
        asyncio.create_task(self.send_frame(0x1, data))

    async def read_text(self):
        while True:
            head = await self.reader.readexactly(2)
            opcode = head[0] & 0x0F
            masked = (head[1] & 0x80) != 0
            length = head[1] & 0x7F
            if length == 126:
                length = struct.unpack("!H", await self.reader.readexactly(2))[0]
            elif length == 127:
                length = struct.unpack("!Q", await self.reader.readexactly(8))[0]
            mask = await self.reader.readexactly(4) if masked else b""
            payload = await self.reader.readexactly(length) if length else b""
            if masked:
                payload = bytes(b ^ mask[i & 3] for i, b in enumerate(payload))
            if opcode == 0x8:  # close
                self.closed = True
                return None
            if opcode == 0x9:  # ping -> pong
                await self.send_frame(0xA, payload)
                continue
            if opcode == 0xA:  # pong
                continue
            if opcode == 0x1:  # text
                return payload.decode("utf-8", errors="replace")


ELO_DEPART = 1000
ELO_K = 32


def player_id(token):
    """Comme playerId() du Worker : empreinte SHA-256 (16 hex) du jeton secret de l'appareil."""
    t = str(token or "")
    if not re.fullmatch(r"[0-9a-f]{32,64}", t):
        return None
    return hashlib.sha256(("npt:" + t).encode()).hexdigest()[:16]


class OnlineHub:
    def __init__(self, db_path=":memory:"):
        self.clients = {}  # WsConn -> info dict
        self.rooms = {}    # code -> room dict
        self.queue = []    # [WsConn, ...]
        self.next_id = 1
        self.db = sqlite3.connect(db_path)
        self.db.row_factory = sqlite3.Row
        self.db.execute("""CREATE TABLE IF NOT EXISTS joueurs (
            id TEXT PRIMARY KEY, nom TEXT NOT NULL, elo INTEGER NOT NULL, victoires INTEGER NOT NULL,
            defaites INTEGER NOT NULL, pts_pour INTEGER NOT NULL, pts_contre INTEGER NOT NULL, maj INTEGER NOT NULL)""")

    # ---- Classement (identique au Worker) ----
    def fiche(self, pid):
        if not pid:
            return None
        r = self.db.execute("SELECT * FROM joueurs WHERE id = ?", (pid,)).fetchone()
        if not r:
            return None
        rang = self.db.execute("SELECT COUNT(*) FROM joueurs WHERE elo > ?", (r["elo"],)).fetchone()[0] + 1
        return {"rang": rang, "nom": r["nom"], "elo": r["elo"], "v": r["victoires"], "d": r["defaites"],
                "pp": r["pts_pour"], "pc": r["pts_contre"]}

    def classement(self, limite=50):
        rows = self.db.execute("SELECT * FROM joueurs ORDER BY elo DESC, victoires DESC, maj ASC LIMIT ?", (limite,)).fetchall()
        out, rang, prev = [], 0, None
        for i, r in enumerate(rows):
            if r["elo"] != prev:
                rang, prev = i + 1, r["elo"]
            out.append({"rang": rang, "nom": r["nom"], "elo": r["elo"], "v": r["victoires"], "d": r["defaites"]})
        return out

    def nb_classes(self):
        return self.db.execute("SELECT COUNT(*) FROM joueurs").fetchone()[0]

    def enregistrer_match(self, m, gagnant, s0, s1):
        import time
        now = int(time.time() * 1000)
        e = []
        for k in range(2):
            r = self.db.execute("SELECT elo FROM joueurs WHERE id = ?", (m["pids"][k],)).fetchone()
            if not r:
                self.db.execute("INSERT INTO joueurs VALUES (?, ?, ?, 0, 0, 0, 0, ?)", (m["pids"][k], m["noms"][k], ELO_DEPART, now))
                e.append(ELO_DEPART)
            else:
                e.append(r["elo"])
        att0 = 1 / (1 + 10 ** ((e[1] - e[0]) / 400))
        d0 = round(ELO_K * ((1 if gagnant == 0 else 0) - att0))
        deltas, sc = [d0, -d0], [s0, s1]
        for k in range(2):
            self.db.execute("""UPDATE joueurs SET nom = ?, elo = elo + ?, victoires = victoires + ?, defaites = defaites + ?,
                               pts_pour = pts_pour + ?, pts_contre = pts_contre + ?, maj = ? WHERE id = ?""",
                            (m["noms"][k], deltas[k], 1 if gagnant == k else 0, 0 if gagnant == k else 1, sc[k], sc[1 - k], now, m["pids"][k]))
        self.db.commit()
        return deltas

    def gen_code(self):
        for _ in range(40):
            code = "".join(random.choice(ROOM_ALPHABET) for _ in range(4))
            if code not in self.rooms:
                return code
        return str(random.randint(1000, 9999))

    def public_rooms(self):
        out = []
        for r in self.rooms.values():
            if r["isPublic"] and r["state"] == "lobby" and r["players"][0] and not r["players"][1]:
                h = self.clients.get(r["players"][0])
                out.append({
                    "code": r["code"],
                    "host": h["name"] if h else "JOUEUR",
                    "config": r["config"],
                })
        return out[:20]

    def room_snap(self, room):
        p0 = self.clients.get(room["players"][0]) if room["players"][0] else None
        p1 = self.clients.get(room["players"][1]) if room["players"][1] else None
        return {
            "code": room["code"],
            "isPublic": room["isPublic"],
            "state": room["state"],
            "config": room["config"],
            "players": [
                {"name": p0["name"], "team": 0, "player": p0["player"]} if p0 else None,
                {"name": p1["name"], "team": 1, "player": p1["player"]} if p1 else None,
            ],
            "rematch": list(room["rematch"]),
        }

    def broadcast_lobby_stats(self):
        msg = {
            "type": "lobby_stats",
            "online": len(self.clients),
            "queue": len(self.queue),
            "rooms": self.public_rooms(),
        }
        for ws, info in list(self.clients.items()):
            if not info["roomCode"]:
                ws.send_json(msg)

    def remove_queue(self, ws, info):
        if info["inQueue"]:
            info["inQueue"] = False
            if ws in self.queue:
                self.queue.remove(ws)

    def leave_room(self, ws, info, silent=False):
        code = info["roomCode"]
        if not code:
            return
        old_team = info["team"]
        info["roomCode"] = None
        info["team"] = -1
        room = self.rooms.get(code)
        if not room:
            return
        if room["players"][0] is ws:
            room["players"][0] = None
        if room["players"][1] is ws:
            room["players"][1] = None
        other = room["players"][0] or room["players"][1]
        if not other:
            self.rooms.pop(code, None)
        else:
            other_info = self.clients.get(other)
            if room["state"] in ("playing", "ended"):
                room["state"] = "lobby"
                room["rematch"] = [False, False]
                if not silent:
                    other.send_json({"type": "opponent_left", "name": info["name"], "team": old_team})
            if not room["players"][0] and room["players"][1]:
                room["players"][0] = room["players"][1]
                room["players"][1] = None
                if other_info:
                    other_info["team"] = 0
                other.send_json({"type": "promoted_host", "team": 0})
            other.send_json({"type": "room_update", "room": self.room_snap(room)})
        self.broadcast_lobby_stats()

    def start_match(self, room):
        if not room["players"][0] or not room["players"][1]:
            return
        p0 = self.clients.get(room["players"][0])
        p1 = self.clients.get(room["players"][1])
        room["state"] = "playing"
        room["graine"] = random.randint(1, 0xFFFFFFFF)
        room["shots"] = []
        room["rematch"] = [False, False]
        room["match"] = ({"pids": [p0["pid"], p1["pid"]], "noms": [p0["name"], p1["name"]], "rapports": [None, None], "fait": False}
                         if p0 and p1 and p0.get("pid") and p1.get("pid") and p0["pid"] != p1["pid"] else None)
        base = {
            "type": "match_start",
            "classe": bool(room["match"]),
            "code": room["code"],
            "graine": room["graine"],
            "config": room["config"],
            "players": [
                {"name": p0["name"] if p0 else "BLEU", "team": 0, "player": p0["player"] if p0 else {"canon": 0, "wt": 0}},
                {"name": p1["name"] if p1 else "ROUGE", "team": 1, "player": p1["player"] if p1 else {"canon": 1, "wt": 0}},
            ],
        }
        room["players"][0].send_json({**base, "myTeam": 0})
        room["players"][1].send_json({**base, "myTeam": 1})
        self.broadcast_lobby_stats()

    def on_message(self, ws, info, msg):
        t = msg.get("type")
        if "token" in msg:
            info["pid"] = player_id(msg.get("token"))
        if t == "leaderboard":
            ws.send_json({"type": "leaderboard", "joueurs": self.nb_classes(), "top": self.classement(50),
                          "moi": self.fiche(info.get("pid"))})
        elif t == "ping":
            ws.send_json({"type": "pong", "t": msg.get("t", 0), "online": len(self.clients)})
        elif t == "set_name":
            info["name"] = clean_name(msg.get("name"))
            if "player" in msg:
                info["player"] = clean_player(msg.get("player"))
            if info["roomCode"] and info["roomCode"] in self.rooms:
                room = self.rooms[info["roomCode"]]
                snap = self.room_snap(room)
                for p in room["players"]:
                    if p:
                        p.send_json({"type": "room_update", "room": snap})
        elif t == "set_player":
            info["player"] = clean_player(msg.get("player"))
            if info["roomCode"] and info["roomCode"] in self.rooms:
                room = self.rooms[info["roomCode"]]
                snap = self.room_snap(room)
                for p in room["players"]:
                    if p:
                        p.send_json({"type": "room_update", "room": snap})
        elif t == "list_rooms":
            ws.send_json({
                "type": "lobby_stats",
                "online": len(self.clients),
                "queue": len(self.queue),
                "rooms": self.public_rooms(),
            })
        elif t == "create_room":
            self.remove_queue(ws, info)
            self.leave_room(ws, info, silent=True)
            if msg.get("name"):
                info["name"] = clean_name(msg.get("name"))
            if "player" in msg:
                info["player"] = clean_player(msg.get("player"))
            code = self.gen_code()
            room = {
                "code": code,
                "isPublic": msg.get("isPublic", True) is not False,
                "state": "lobby",
                "config": clean_config(msg.get("config")),
                "players": [ws, None],
                "rematch": [False, False],
                "shots": [],
                "graine": 1,
            }
            self.rooms[code] = room
            info["roomCode"] = code
            info["team"] = 0
            ws.send_json({"type": "room_joined", "code": code, "team": 0, "room": self.room_snap(room)})
            self.broadcast_lobby_stats()
        elif t == "join_room":
            self.remove_queue(ws, info)
            code = "".join(ch for ch in str(msg.get("code", "")).upper() if ch.isalnum())[:6]
            room = self.rooms.get(code)
            if not room:
                ws.send_json({"type": "error", "message": f"Salon « {code} » introuvable."})
                return
            if ws in room["players"]:
                ws.send_json({"type": "room_joined", "code": code, "team": info["team"], "room": self.room_snap(room)})
                return
            if room["players"][1] is not None or room["state"] != "lobby":
                ws.send_json({"type": "error", "message": f"Le salon « {code} » est déjà complet."})
                return
            self.leave_room(ws, info, silent=True)
            if msg.get("name"):
                info["name"] = clean_name(msg.get("name"))
            if "player" in msg:
                info["player"] = clean_player(msg.get("player"))
            room["players"][1] = ws
            info["roomCode"] = code
            info["team"] = 1
            snap = self.room_snap(room)
            ws.send_json({"type": "room_joined", "code": code, "team": 1, "room": snap})
            if room["players"][0]:
                room["players"][0].send_json({"type": "room_update", "room": snap})
            self.broadcast_lobby_stats()
        elif t == "update_config":
            if not info["roomCode"] or info["team"] != 0:
                return
            room = self.rooms.get(info["roomCode"])
            if not room or room["state"] != "lobby":
                return
            room["config"] = clean_config(msg.get("config"))
            if isinstance(msg.get("isPublic"), bool):
                room["isPublic"] = msg["isPublic"]
            snap = self.room_snap(room)
            for p in room["players"]:
                if p:
                    p.send_json({"type": "room_update", "room": snap})
            self.broadcast_lobby_stats()
        elif t == "start_match":
            if not info["roomCode"] or info["team"] != 0:
                return
            room = self.rooms.get(info["roomCode"])
            if not room or not room["players"][1]:
                ws.send_json({"type": "error", "message": "En attente d’un second joueur."})
                return
            self.start_match(room)
        elif t == "quick_match":
            self.leave_room(ws, info, silent=True)
            if msg.get("name"):
                info["name"] = clean_name(msg.get("name"))
            if "player" in msg:
                info["player"] = clean_player(msg.get("player"))
            self.queue = [s for s in self.queue if s is not ws and not s.closed and s in self.clients]
            if self.queue:
                opp = self.queue.pop(0)
                opp_info = self.clients[opp]
                opp_info["inQueue"] = False
                code = self.gen_code()
                room = {
                    "code": code,
                    "isPublic": False,
                    "state": "lobby",
                    "config": clean_config(msg.get("config") or {"terrain": random.randint(0, 4), "cible": 13}),
                    "players": [opp, ws],
                    "rematch": [False, False],
                    "shots": [],
                    "graine": 1,
                }
                self.rooms[code] = room
                opp_info["roomCode"] = code
                opp_info["team"] = 0
                info["roomCode"] = code
                info["team"] = 1
                snap = self.room_snap(room)
                opp.send_json({"type": "room_joined", "code": code, "team": 0, "room": snap})
                ws.send_json({"type": "room_joined", "code": code, "team": 1, "room": snap})
                self.start_match(room)
            else:
                info["inQueue"] = True
                self.queue.append(ws)
                ws.send_json({"type": "queue_status", "waiting": True, "queue": len(self.queue)})
                self.broadcast_lobby_stats()
        elif t == "cancel_queue":
            self.remove_queue(ws, info)
            ws.send_json({"type": "queue_status", "waiting": False, "queue": len(self.queue)})
            self.broadcast_lobby_stats()
        elif t == "leave_room":
            self.remove_queue(ws, info)
            self.leave_room(ws, info, silent=False)
            ws.send_json({"type": "left_room"})
        elif t == "aim":
            room = self.rooms.get(info["roomCode"]) if info["roomCode"] else None
            if not room or room["state"] != "playing":
                return
            other = room["players"][1 - info["team"]]
            if other:
                other.send_json({
                    "type": "aim",
                    "vx": int(msg.get("vx", 0)),
                    "vy": int(msg.get("vy", 0)),
                    "lancer": int(msg.get("lancer", 0)),
                    "effet": int(msg.get("effet", 0)),
                    "jauge": 1 if msg.get("jauge") else 0,
                })
        elif t == "shot":
            room = self.rooms.get(info["roomCode"]) if info["roomCode"] else None
            if not room or room["state"] != "playing":
                return
            shot = {
                "type": "shot",
                "seq": int(msg.get("seq", 0)),
                "vx": int(msg.get("vx", 0)),
                "vy": int(msg.get("vy", 0)),
                "wx": int(msg.get("wx", 0)),
                "wy": int(msg.get("wy", 0)),
                "lancer": int(msg.get("lancer", 0)),
                "effet": int(msg.get("effet", 0)),
                "jauge": int(msg.get("jauge", 0)),
                "puissance": int(msg.get("puissance", 0)),
                "ecart": int(msg.get("ecart", 0)),
                "alea": int(msg.get("alea", 1)) & 0xFFFFFFFF,
            }
            if not any(s["seq"] == shot["seq"] for s in room["shots"]):
                room["shots"].append(shot)
            other = room["players"][1 - info["team"]]
            if other:
                other.send_json(shot)
        elif t == "emote":
            room = self.rooms.get(info["roomCode"]) if info["roomCode"] else None
            if not room:
                return
            payload = {
                "type": "emote",
                "from": info["name"],
                "team": info["team"],
                "id": str(msg.get("id", ""))[:24],
            }
            for p in room["players"]:
                if p:
                    p.send_json(payload)
        elif t == "match_end":
            room = self.rooms.get(info["roomCode"]) if info["roomCode"] else None
            if room:
                room["state"] = "ended"
                m = room.get("match")
                if not m or m["fait"] or info["team"] not in (0, 1):
                    return
                try:
                    w = int(msg.get("winner")); s0 = max(0, min(99, int(msg.get("score0") or 0))); s1 = max(0, min(99, int(msg.get("score1") or 0)))
                except (TypeError, ValueError):
                    return
                if w not in (0, 1):
                    return
                m["rapports"][info["team"]] = f"{w}:{s0}:{s1}"
                if not m["rapports"][0] or m["rapports"][0] != m["rapports"][1]:
                    return
                m["fait"] = True
                deltas = self.enregistrer_match(m, w, s0, s1)
                for k in range(2):
                    if room["players"][k]:
                        room["players"][k].send_json({"type": "rating", "delta": deltas[k], "moi": self.fiche(m["pids"][k])})
        elif t == "rematch":
            room = self.rooms.get(info["roomCode"]) if info["roomCode"] else None
            if not room or not room["players"][0] or not room["players"][1]:
                return
            room["rematch"][info["team"]] = True
            snap = self.room_snap(room)
            for p in room["players"]:
                if p:
                    p.send_json({"type": "room_update", "room": snap})
            if room["rematch"][0] and room["rematch"][1]:
                self.start_match(room)

    async def handle_client(self, reader: asyncio.StreamReader, writer: asyncio.StreamWriter):
        try:
            req = await asyncio.wait_for(reader.readuntil(b"\r\n\r\n"), timeout=5.0)
        except Exception:
            writer.close()
            return

        lines = req.decode("latin1", errors="ignore").split("\r\n")
        req_line = lines[0] if lines else ""
        headers = {}
        for line in lines[1:]:
            if ":" in line:
                k, v = line.split(":", 1)
                headers[k.strip().lower()] = v.strip()

        if headers.get("upgrade", "").lower() != "websocket" and " /classement" in req_line:
            body = json.dumps({"joueurs": self.nb_classes(), "top": self.classement(100)}).encode("utf-8")
        elif headers.get("upgrade", "").lower() != "websocket":
            body = json.dumps({
                "ok": True,
                "online": len(self.clients),
                "rooms": len(self.rooms),
                "queue": len(self.queue),
            }).encode("utf-8")
        if headers.get("upgrade", "").lower() != "websocket":
            resp = (
                "HTTP/1.1 200 OK\r\n"
                "Content-Type: application/json\r\n"
                "Access-Control-Allow-Origin: *\r\n"
                f"Content-Length: {len(body)}\r\n"
                "Connection: close\r\n\r\n"
            ).encode("latin1") + body
            writer.write(resp)
            await writer.drain()
            writer.close()
            return

        key = headers.get("sec-websocket-key", "")
        accept = base64.b64encode(hashlib.sha1((key + WS_MAGIC).encode("latin1")).digest()).decode("latin1")
        handshake = (
            "HTTP/1.1 101 Switching Protocols\r\n"
            "Upgrade: websocket\r\n"
            "Connection: Upgrade\r\n"
            f"Sec-WebSocket-Accept: {accept}\r\n\r\n"
        ).encode("latin1")
        writer.write(handshake)
        await writer.drain()

        ws = WsConn(reader, writer)
        info = {"id": self.next_id, "name": "JOUEUR", "player": {"canon": 0, "wt": 0}, "roomCode": None, "team": -1, "inQueue": False}
        self.next_id += 1
        self.clients[ws] = info
        ws.send_json({
            "type": "welcome",
            "id": info["id"],
            "online": len(self.clients),
            "queue": len(self.queue),
            "rooms": self.public_rooms(),
        })
        self.broadcast_lobby_stats()

        try:
            while not ws.closed:
                raw = await ws.read_text()
                if raw is None:
                    break
                try:
                    msg = json.loads(raw)
                except Exception:
                    continue
                if isinstance(msg, dict):
                    self.on_message(ws, info, msg)
        except Exception:
            pass
        finally:
            ws.closed = True
            self.remove_queue(ws, info)
            self.leave_room(ws, info, silent=False)
            self.clients.pop(ws, None)
            self.broadcast_lobby_stats()
            try:
                writer.close()
            except Exception:
                pass


async def main():
    ap = argparse.ArgumentParser(description="Serveur WebSocket local Neo Pétanque HD Online")
    ap.add_argument("--host", default="0.0.0.0")
    ap.add_argument("--port", type=int, default=8787)
    ap.add_argument("--db", default=None, help="fichier SQLite du classement (défaut : en mémoire)")
    args = ap.parse_args()
    hub = OnlineHub(args.db) if getattr(args, "db", None) else OnlineHub()
    srv = await asyncio.start_server(hub.handle_client, args.host, args.port)
    print(f"Neo Pétanque HD Online Dev WebSocket prêt sur ws://{args.host}:{args.port}/ws", flush=True)
    async with srv:
        await srv.serve_forever()


if __name__ == "__main__":
    asyncio.run(main())
