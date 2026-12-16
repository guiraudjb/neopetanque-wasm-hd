#!/usr/bin/env python3
"""Extrait 115 hymnes nationaux courts (10 s, fondu entrant/sortant, mono 22 kHz 48 kbps MP3)
depuis Arducible_Fanny_Petanque_World_Tour/assets/Sounds/AnthemsWorldTour/
vers web/assets/wt/hymnes/{001..115}_{slug}.mp3 pour l'écran VS du mode World Tour.
"""
import concurrent.futures
import json
import os
import subprocess

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_JSON = os.path.join(REPO, "assets/world_tour_115.json")
SRC_DIR = "/home/adm1/Projets/story/Arducible_Fanny_Petanque_World_Tour/assets/Sounds/AnthemsWorldTour"
OUT_DIR = os.path.join(REPO, "web/assets/wt/hymnes")


def convert_one(c):
    num = c["num"]
    slug = c["slug"]
    src = os.path.join(SRC_DIR, f"{num:03d}_{slug}.mp3")
    dst = os.path.join(OUT_DIR, f"{num:03d}_{slug}.mp3")
    if not os.path.isfile(src):
        return (num, slug, False, f"missing {src}")
    if os.path.isfile(dst) and os.path.getsize(dst) > 10000:
        return (num, slug, True, "cached")
    cmd = [
        "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
        "-i", src,
        "-t", "10",
        "-af", "afade=t=in:st=0:d=0.25,afade=t=out:st=8.2:d=1.8,dynaudnorm=f=150:g=15",
        "-ac", "1", "-ar", "22050", "-b:a", "48k",
        dst,
    ]
    r = subprocess.run(cmd, capture_output=True, text=True)
    if r.returncode != 0:
        return (num, slug, False, r.stderr.strip()[:200])
    return (num, slug, True, f"{os.path.getsize(dst)//1024} Ko")


def main():
    os.makedirs(OUT_DIR, exist_ok=True)
    data = json.load(open(DATA_JSON, encoding="utf-8"))
    countries = data["countries"]
    ok = fail = 0
    total_bytes = 0
    with concurrent.futures.ThreadPoolExecutor(max_workers=8) as ex:
        for num, slug, success, msg in ex.map(convert_one, countries):
            if success:
                ok += 1
                total_bytes += os.path.getsize(os.path.join(OUT_DIR, f"{num:03d}_{slug}.mp3"))
            else:
                fail += 1
                print(f"FAIL {num:03d}_{slug}: {msg}")
    print(f"Hymnes courts : {ok}/{len(countries)} OK, {fail} échecs, taille totale {total_bytes / (1024*1024):.2f} Mo")
    if fail:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
