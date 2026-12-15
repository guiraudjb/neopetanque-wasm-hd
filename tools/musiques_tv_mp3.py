#!/usr/bin/env python3
"""Versions MP3 légères des musiques YuE2 pour le pack TV (et les navigateurs sans Ogg Vorbis).

Les navigateurs des TV (webOS, Tizen…) ne décodent pas toujours l'Ogg Vorbis ; le MP3, lui, est lu
partout (les bruitages sont déjà en MP3). Mono 22,05 kHz, 64 kb/s : ~1,9 Mo pour les 9 morceaux, et
~10 Mo décodés pour le plus long à 48 kHz (un seul morceau décodé à la fois sur TV).

Le MP3 ajoute un silence de début (délai d'encodeur) et de fin, que certains décodeurs retirent et
d'autres non : une boucle « buffer entier » claquerait. Les boucles sont donc écrites
[fin de boucle (PRE_S)] + [boucle] + [début de boucle (PRE_S)] ; app.js joue loopStart = PRE_S,
loopEnd = PRE_S + durée (durée exacte dans boucles_mp3.json). Toute fenêtre de cette longueur dans
ce signal est la boucle elle-même décalée circulairement : le raccord reste exact que le décodeur retire le délai ou non.

    python3 tools/musiques_tv_mp3.py   (ffmpeg requis)
"""
import json
import os
import subprocess

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
DOSSIER = os.path.join(RACINE, "web", "assets", "musiques_yue2")
PRE_S = 0.25
SR = 22050


def main():
    with open(os.path.join(DOSSIER, "rapport.json"), encoding="utf-8") as f:
        rapport = json.load(f)
    boucles = {}
    for nom, info in rapport.items():
        ogg = os.path.join(DOSSIER, f"{nom}.ogg")
        if info.get("boucle"):
            # durée exacte de la boucle (en échantillons) : la fenêtre de lecture doit tomber juste
            ts = subprocess.run(["ffprobe", "-v", "error", "-select_streams", "a:0", "-show_entries",
                                 "stream=duration_ts,sample_rate", "-of", "json", ogg],
                                check=True, capture_output=True, text=True).stdout
            st = json.loads(ts)["streams"][0]
            boucles[nom] = {"debut": PRE_S, "duree": int(st["duration_ts"]) / int(st["sample_rate"])}
        mp3 = os.path.join(DOSSIER, f"{nom}.mp3")
        if info.get("boucle"):
            # [queue PRE_S][boucle][tête PRE_S], le tout en mono 22,05 kHz
            filtre = (f"[0:a]aresample={SR},pan=mono|c0=0.5*c0+0.5*c1,asplit=3[a][b][c];"
                      f"[a]areverse,atrim=0:{PRE_S},areverse,asetpts=N/SR/TB[pre];"
                      f"[c]atrim=0:{PRE_S},asetpts=N/SR/TB[post];"
                      f"[pre][b][post]concat=n=3:v=0:a=1[out]")
        else:
            filtre = f"[0:a]aresample={SR},pan=mono|c0=0.5*c0+0.5*c1[out]"
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", ogg, "-filter_complex", filtre,
                        "-map", "[out]", "-c:a", "libmp3lame", "-b:a", "64k", mp3], check=True)
        print(f"{nom:9s} -> {os.path.relpath(mp3, RACINE)} ({os.path.getsize(mp3) // 1024} Ko)")
    with open(os.path.join(DOSSIER, "boucles_mp3.json"), "w", encoding="utf-8") as f:
        json.dump(boucles, f, indent=1)


if __name__ == "__main__":
    main()
