#!/usr/bin/env python3
"""Planche des vignettes des joueurs World Tour pour le lobby en ligne (web/assets/wt/vignettes.webp).

Une case de TAILLE px par joueur, rangée par identifiant World Tour (wt - 1 = pays * 2 + sexe, sexe 1 = H),
COLS cases par ligne : le portrait 240x240 en haut à gauche de chaque planche d'animation
web/assets/wt/persos/NNN_slug_{f|m}.webp, réduit. Les joueurs sans planche (bit `ps` absent du
manifeste) ont une case vide : le lobby dessine alors la légende de même archétype.

Avant, le sélecteur chargeait et décodait chaque planche complète (1960x1176) pour une vignette de 96 px :
~150 planches décodées d'un coup = plus d'un gigaoctet, fenêtre figée.

    python3 tools/gen_vignettes_wt.py      (à relancer quand de nouveaux personnages sont générés)
"""
import json
import os

from PIL import Image

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
WT = os.path.join(RACINE, "web", "assets", "wt")
TAILLE = 96
COLS = 16


def main():
    with open(os.path.join(WT, "manifest.json"), encoding="utf-8") as f:
        pays = json.load(f)["countries"]
    sp_path = os.path.join(WT, "speciaux.json")
    speciaux = json.load(open(sp_path, encoding="utf-8"))["joueurs"] if os.path.exists(sp_path) else []
    lignes = (len(pays) * 2 + len(speciaux) + COLS - 1) // COLS
    planche = Image.new("RGBA", (COLS * TAILLE, lignes * TAILLE), (0, 0, 0, 0))
    n = 0
    for c in pays:
        for sexe, tag in ((0, "f"), (1, "m")):
            if not (c.get("ps", 0) & (1 << sexe)):
                continue
            src = os.path.join(WT, "persos", f"{c['id'] + 1:03d}_{c['s']}_{tag}.webp")
            if not os.path.exists(src):
                continue
            with Image.open(src) as im:
                v = im.convert("RGBA").crop((0, 0, 240, 240)).resize((TAILLE, TAILLE), Image.LANCZOS)
            i = c["id"] * 2 + sexe
            planche.paste(v, ((i % COLS) * TAILLE, (i // COLS) * TAILLE))
            n += 1
    for j in speciaux:                      # personnages spéciaux : case wt - 1 (230, 231…)
        src = os.path.join(WT, j["f"])
        if not os.path.exists(src):
            continue
        with Image.open(src) as im:
            v = im.convert("RGBA").crop((0, 0, 240, 240)).resize((TAILLE, TAILLE), Image.LANCZOS)
        i = j["wt"] - 1
        planche.paste(v, ((i % COLS) * TAILLE, (i // COLS) * TAILLE))
        n += 1
    sortie = os.path.join(WT, "vignettes.webp")
    planche.save(sortie, "WEBP", quality=82, method=6)
    print(f"{n} vignettes -> {os.path.relpath(sortie, RACINE)} ({os.path.getsize(sortie) // 1024} Ko)")


if __name__ == "__main__":
    main()
