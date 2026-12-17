#!/usr/bin/env python3
"""Choisit et prépare les rendus YuE2 des musiques de pays (après tools/gen_musiques_pays_yue2.py).

Pour chaque pays : chaque candidat build/yue2_musiques/pNNN/s*/audio.flac est mesuré avec
verif_melodie_audio (part des notes du tracker effectivement jouées, décalage, tempo réel) ; le meilleur
est retenu s'il dépasse SEUIL, puis découpé en boucle exacte comme les musiques du jeu
(tools/finaliser_musiques_yue2.py). Un seul format, lu partout (TV comprises) : MP3 stéréo 44,1 kHz
96 kb/s, écrit [queue PRE_S][boucle][tête PRE_S] pour un raccord exact que le décodeur retire ou non
son délai (voir tools/musiques_tv_mp3.py).

Sorties : web/assets/wt/musiques/pNNN.mp3, boucles.json (fenêtres de boucle : seuls les pays listés
ont leur musique en jeu), rapport.json (score, candidat).

Lancer avec le venv YuE2 (numpy, soundfile) sur un nœud où ~/Projets est monté :
    /home/adm1/aitools/YuE/.venv/bin/python tools/finaliser_musiques_pays.py [--only 75,16]
"""
import argparse
import glob
import json
import os
import subprocess
import sys

import soundfile as sf

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
sys.path.insert(0, ICI)
import finaliser_musiques_yue2 as FM  # noqa: E402
import verif_melodie_audio as V  # noqa: E402

PISTES = os.path.join(RACINE, "web", "assets", "wt", "musiques", "pistes.json")
DOSSIER = os.path.join(RACINE, "web", "assets", "wt", "musiques")
BUILD = os.path.join(RACINE, "build", "yue2_musiques")
PRE_S = 0.25
SR = 44100
SEUIL = 0.70

with open(PISTES, encoding="utf-8") as _f:
    _PISTES = json.load(_f)


def notes_tracker(nom):
    """Comme V.notes_tracker, mais lit les pistes des pays."""
    song = _PISTES[nom]
    ligne = song["vitesse"] / 60.0
    evs = song["voices"][0]
    out = []
    for i, e in enumerate(evs):
        if e[1] < 0:
            continue
        fin = evs[i + 1][0] if i + 1 < len(evs) else song["rows"]
        out.append((e[0] * ligne, (fin - e[0]) * ligne, e[1]))
    return out, song["rows"] * ligne


V.notes_tracker = notes_tracker
FM.V = V


def lire_json(chemin):
    if os.path.exists(chemin):
        with open(chemin, encoding="utf-8") as f:
            return json.load(f)
    return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="", help="numéros de pays 1..115")
    args = ap.parse_args()
    noms = [f"p{int(x):03d}" for x in args.only.split(",") if x] or sorted(_PISTES)
    rapport = lire_json(os.path.join(DOSSIER, "rapport.json"))
    boucles = lire_json(os.path.join(DOSSIER, "boucles.json"))
    for nom in noms:
        cands = sorted(glob.glob(os.path.join(BUILD, nom, "s*", "audio.flac")))
        if not cands:
            continue
        mes = []
        for c in cands:
            m = FM.mesurer(nom, c)
            print(f"{nom} {os.path.basename(os.path.dirname(c)):12s} {m['score'] * 100:5.1f} % "
                  f"({m['notes'] - m['manquees']}/{m['notes']}) tempo x{1 / m['echelle']:.3f} "
                  f"début {m['decalage']:+.2f}s", flush=True)
            mes.append((m["score"], -abs(m["echelle"] - 1), c, m))
        mes.sort(key=lambda x: x[:2], reverse=True)
        score, _, c, m = mes[0]
        if score < SEUIL:
            print(f"  -> {nom} écarté : meilleur score {score * 100:.0f} % < {SEUIL * 100:.0f} %", flush=True)
            boucles.pop(nom, None)
            rapport[nom] = {"candidat": None, "score": round(score, 3)}
            continue
        clip = FM.decouper("titre", m)          # « titre » : découpe en boucle
        wav = os.path.join(DOSSIER, f".{nom}.wav")
        sf.write(wav, clip, m["sr"])
        mp3 = os.path.join(DOSSIER, f"{nom}.mp3")
        filtre = (f"[0:a]aresample={SR},asplit=3[a][b][c];"
                  f"[a]areverse,atrim=0:{PRE_S},areverse,asetpts=N/SR/TB[pre];"
                  f"[c]atrim=0:{PRE_S},asetpts=N/SR/TB[post];"
                  f"[pre][b][post]concat=n=3:v=0:a=1[out]")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-filter_complex", filtre,
                        "-map", "[out]", "-c:a", "libmp3lame", "-b:a", "96k", mp3], check=True)
        os.remove(wav)
        duree = len(clip) / m["sr"]
        boucles[nom] = {"debut": PRE_S, "duree": round(duree, 6)}
        rapport[nom] = {"candidat": os.path.relpath(os.path.dirname(c), RACINE),
                        "notes_trouvees": f"{m['notes'] - m['manquees']}/{m['notes']}",
                        "score": round(score, 3), "tempo_reel": round(1 / m["echelle"], 4),
                        "decalage_s": round(m["decalage"], 3), "duree_s": round(duree, 2)}
        print(f"  -> {os.path.relpath(mp3, RACINE)} ({os.path.getsize(mp3) // 1024} Ko, {duree:.1f} s)", flush=True)
    with open(os.path.join(DOSSIER, "boucles.json"), "w", encoding="utf-8") as f:
        json.dump(dict(sorted(boucles.items())), f, indent=1)
    with open(os.path.join(DOSSIER, "rapport.json"), "w", encoding="utf-8") as f:
        json.dump(dict(sorted(rapport.items())), f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
