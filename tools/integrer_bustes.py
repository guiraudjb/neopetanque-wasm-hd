#!/usr/bin/env python3
"""Prépare les bustes joie / déception de l'atelier de sprites pour pack_hd_assets.py (sans IA).

Les bras sont plus écartés que dans l'ancienne case de 458 px : chaque image devient un calque RGBA large, centré sur le
buste, posé en bas, dont la hauteur fixe l'échelle (la case fait 192 unités de haut). Le visage garde la taille des
anciens bustes, sauf si la pose finale dépasserait DEMI_MAX.

  integrer_bustes.py --source DOSSIER --anciens DOSSIER      (choix.json du comparatif : geste -> personnage -> travail)
"""
import argparse, json, os
import numpy as np
from PIL import Image
from pack_hd_assets import HD_BRUT, chroma_key_hd

L, H = 458, 499                 # case d'origine (176 x 192 unités)
DEMI_MAX = 600 / 1.85           # demi-largeur de la pose finale : 600 px sur un écran de 1920


def boite(im):
    return im.getchannel("A").point(lambda v: 255 * (v > 60)).getbbox()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", required=True)
    ap.add_argument("--anciens", required=True)
    a = ap.parse_args()
    choix = json.load(open(os.path.join(a.source, "comparatif-sprites-2026-12-21/choix.json")))
    for g in ("joie", "deception"):
        for p, travail in choix[g].items():
            o = [chroma_key_hd(Image.open(os.path.join(a.anciens, f"{p}_{g}_{k}.png"))).getbbox() for k in range(1, 7)]
            u = [f(b[i] for b in o) for i, f in enumerate((min, min, max, max))]
            k = min(L / (u[2] - u[0]), H / (u[3] - u[1]))
            ims = [Image.open(os.path.join(a.source, "travaux", travail, f"sprite_{i:02d}.png")).convert("RGBA") for i in range(1, 7)]
            b = [boite(im) for im in ims]
            cx, bas = (b[0][0] + b[0][2]) / 2, max(x[3] for x in b)
            demi = [max(cx - x[0], x[2] - cx) for x in b]
            q = k * (o[0][3] - o[0][1]) / (b[0][3] - b[0][1])            # la 1re image est le même portrait qu'avant
            e = min(q, DEMI_MAX / max(demi[3:]), H / (bas - min(x[1] for x in b)))
            w, h = 2 * int(np.ceil(max(demi))) + 4, round(H / e)
            for i, im in enumerate(ims, 1):
                t = Image.new("RGBA", (w, h))
                t.paste(im, (round(w / 2 - cx), h - bas))
                t.save(os.path.join(HD_BRUT, f"{p}_{g}_{i}.png"))
            print(f"{p}_{g} : case {round(w * H / h)} x {H}, taille {e / q:.0%} de l'ancienne")


if __name__ == "__main__":
    main()
