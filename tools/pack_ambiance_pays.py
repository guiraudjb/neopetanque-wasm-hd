#!/usr/bin/env python3
"""Assemble l'ambiance de chaque pays du World Tour en une planche WebP, lue par le jeu web.

Entrées : build/wan_ambiance_pays/NNN_slug/<sujet>/{base.png, i2v/*.png} (tools/gen_ambiance_pays_wan.py)
          + pour le Sénégal et la Thaïlande, les passants déjà produits (assets/hd_brut/<nom>_anim_1..6.png).
Sorties : web/assets/wt/ambiance/NNN_slug.webp   planche 6 colonnes x 7 rangées de cases CASE x CASE
          web/assets/wt/ambiance/index.json      taille utile de chaque emplacement, par pays
          src/gen/ambiance_pays.c/.h             AMB_PAYS_DISPO[115] : 1 si le pays a sa planche

Emplacements (rangées) — les mêmes indices que AMB_* dans src/neogeo/ambiance.c :
  0 homme (6 images de marche)    1 femme (6)    2 animal de fond (6)
  3 oiseau au sol (6 de marche ; la 7e image, « picore », est en rangée 6 colonne 1)
  4 oiseau en vol (6)             5 animal du bord (6 de marche)    6 col 0 : animal du bord au repos
Chaque sujet est détouré (fond magenta), recadré sur l'union de ses images et posé en bas de la
case (au centre pour le vol), même échelle pour toutes ses images.

Le cycle : Wan rend 25 images ; on cherche la période P du mouvement (écart minimal entre l'image i
et i+P), puis on prend 6 images régulières sur une période, ce qui boucle proprement.

Usage :
    python3 tools/pack_ambiance_pays.py            # tous les pays complets
    python3 tools/pack_ambiance_pays.py --essai japon   # planche d'essai faite des passants existants
"""
import argparse
import json
import os
import re
import sys

import numpy as np
from scipy import ndimage
from PIL import Image

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
from pack_hd_assets import chroma_key_hd, resize_premult  # noqa: E402

PROMPTS = os.path.join(REPO, "assets/ambiance_pays_prompts.json")
WORK = os.path.join(REPO, "build/wan_ambiance_pays")
HD_BRUT = os.path.join(REPO, "assets/hd_brut")
OUT = os.path.join(REPO, "web/assets/wt/ambiance")
GEN_C = os.path.join(REPO, "src/gen/ambiance_pays.c")
GEN_H = os.path.join(REPO, "src/gen/ambiance_pays.h")

CASE = 160
COLS, ROWS = 6, 7
SLOTS = ["homme", "femme", "animal", "oiseau", "oiseau_vol", "bord"]   # rangées 0..5, 6 images
# (rangée, colonne) des images seules
FIXES = {"bord_repos": (6, 0), "oiseau_2": (6, 1)}
# Pour l'essai : passants déjà en jeu
ESSAI = {"homme": "moine_bangkok", "femme": "marchande_bangkok", "animal": "singe_bangkok",
         "oiseau": "pigeon", "oiseau_vol": "oiseau_vol", "bord": "chat",
         "oiseau_2": "pigeon_2", "bord_repos": "chat_assis"}


def periode(frames):
    """Période du cycle (en images) d'après les silhouettes : écart moyen minimal entre i et i+P."""
    a = [np.asarray(f.convert("L").resize((96, 96)), dtype=np.float32) for f in frames]
    n = len(a)
    meilleur, pm = None, 12
    for p in range(6, n - 2):
        e = np.mean([np.abs(a[i] - a[i + p]).mean() for i in range(1, n - p)])
        if meilleur is None or e < meilleur:
            meilleur, pm = e, p
    return pm


def images_cycle(dossier_i2v):
    noms = sorted(f for f in os.listdir(dossier_i2v) if f.endswith(".png"))
    frames = [Image.open(os.path.join(dossier_i2v, f)).convert("RGB") for f in noms]
    if len(frames) < 12:
        raise RuntimeError(f"{dossier_i2v} : {len(frames)} images seulement")
    p = periode(frames)
    debut = 1                                    # l'image 0 est la base, encore figée
    return [frames[min(len(frames) - 1, debut + round(k * p / 6))] for k in range(6)]


def nettoyer_parasites(im, part_min=0.01):
    """Efface les îlots détachés de moins de part_min de la plus grande silhouette (pixels
    parasites que Qwen laisse parfois sur les bords du fond magenta : sans cela le cadrage les
    englobe et l'animal sort minuscule, entouré de points)."""
    a = np.array(im.getchannel("A"))
    lab, n = ndimage.label(a > 40, structure=np.ones((3, 3)))
    if n <= 1:
        return im
    aires = ndimage.sum(np.ones_like(lab), lab, index=range(1, n + 1))
    garder = np.zeros(n + 1, bool)
    garder[1:] = aires >= part_min * aires.max()
    # garder aussi le halo semi-transparent autour des îlots conservés
    masque = ndimage.binary_dilation(garder[lab], iterations=2)
    arr = np.array(im)
    arr[~masque, 3] = 0
    return Image.fromarray(arr)


def poser(rgbas, centre=False):
    """Recadre sur l'union des silhouettes, ramène dans la case ; renvoie (cases, (w, h))."""
    boites = [im.getbbox() for im in rgbas if im.getbbox()]
    if not boites:
        raise RuntimeError("silhouette vide")
    x0 = min(b[0] for b in boites); y0 = min(b[1] for b in boites)
    x1 = max(b[2] for b in boites); y1 = max(b[3] for b in boites)
    k = min((CASE - 4) / (x1 - x0), (CASE - 4) / (y1 - y0))
    w, h = max(1, round((x1 - x0) * k)), max(1, round((y1 - y0) * k))
    ox = (CASE - w) // 2
    oy = (CASE - h) // 2 if centre else CASE - h
    cases = []
    for im in rgbas:
        c = Image.new("RGBA", (CASE, CASE), (0, 0, 0, 0))
        p = resize_premult(im.crop((x0, y0, x1, y1)), w, h, sharpen=True)
        c.paste(p, (ox, oy), p)
        cases.append(c)
    return cases, (w, h)


def sources_pays(p):
    """{sujet: [images RGB]} pour un pays, ou None s'il manque quelque chose."""
    d = os.path.join(WORK, f"{p['num']:03d}_{p['slug']}")
    out = {}
    for k, s in p["sujets"].items():
        if "existant" in s:
            fs = [os.path.join(HD_BRUT, f"{s['existant']}_anim_{i}.png") for i in range(1, 7)]
            if not all(os.path.exists(f) for f in fs):
                return None
            out[k] = [Image.open(f).convert("RGB") for f in fs]
        elif k in FIXES:
            b = os.path.join(d, k, "base.png")
            if not os.path.exists(b):
                return None
            out[k] = [Image.open(b).convert("RGB")]
        else:
            i2v = os.path.join(d, k, "i2v")
            if not os.path.isdir(i2v) or not any(f.endswith(".png") for f in os.listdir(i2v)):
                return None
            out[k] = images_cycle(i2v)
    return out


def sources_essai():
    out = {}
    for k, nom in ESSAI.items():
        if k in FIXES:
            out[k] = [Image.open(os.path.join(HD_BRUT, f"{nom}.png")).convert("RGB")]
        else:
            out[k] = [Image.open(os.path.join(HD_BRUT, f"{nom}_anim_{i}.png")).convert("RGB") for i in range(1, 7)]
    return out


def planche(src):
    """Planche RGBA + tailles utiles {emplacement: [w, h]}."""
    feuille = Image.new("RGBA", (COLS * CASE, ROWS * CASE), (0, 0, 0, 0))
    tailles = {}
    detoure = {k: [nettoyer_parasites(chroma_key_hd(im)) for im in v] for k, v in src.items()}
    # Chaque sujet a sa propre échelle (comme les sprites du jeu, ajustés à leur boîte) ; les
    # variantes fixes (picore, repos) n'ont pas forcément le cadrage de la marche.
    for r, k in enumerate(SLOTS):
        cases, wh = poser(detoure[k], centre=(k == "oiseau_vol"))
        for c in range(6):
            feuille.paste(cases[c], (c * CASE, r * CASE))
        tailles[k] = list(wh)
    for k, (rr, cc) in FIXES.items():
        cases, wh = poser(detoure[k])
        feuille.paste(cases[0], (cc * CASE, rr * CASE))
        tailles[k] = list(wh)
    return feuille, tailles


def ecrire_c(dispo):
    n = len(dispo)
    os.makedirs(os.path.dirname(GEN_C), exist_ok=True)
    with open(GEN_H, "w") as f:
        f.write("/* Généré par tools/pack_ambiance_pays.py : ne pas modifier. */\n#ifndef AMBIANCE_PAYS_H\n#define AMBIANCE_PAYS_H\n\n"
                f"/* 1 si le pays ou terrain spécial (indice 0..{n - 1}) a sa planche d'ambiance web/assets/wt/ambiance/. */\n"
                f"#define AMB_NB_PAYS {n}\nextern const unsigned char AMB_PAYS_DISPO[AMB_NB_PAYS];\n\n#endif\n")
    with open(GEN_C, "w") as f:
        f.write("/* Généré par tools/pack_ambiance_pays.py : ne pas modifier. */\n#include \"ambiance_pays.h\"\n\n"
                "const unsigned char AMB_PAYS_DISPO[AMB_NB_PAYS] = {\n")
        for i in range(0, n, 23):
            f.write("    " + ", ".join(str(x) for x in dispo[i:i + 23]) + ",\n")
        f.write("};\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--essai", default="", help="slug d'un pays : planche d'essai faite des passants existants")
    ap.add_argument("--pays", default="")
    a = ap.parse_args()
    data = json.load(open(PROMPTS, encoding="utf-8"))["pays"]
    os.makedirs(OUT, exist_ok=True)
    idx_path = os.path.join(OUT, "index.json")
    index = json.load(open(idx_path)) if os.path.exists(idx_path) else {}
    index.update({"case": CASE, "cols": COLS, "rows": ROWS, "slots": SLOTS, "fixes": FIXES})
    index.setdefault("pays", {})
    if not a.essai:      # une vraie passe efface les planches d'essai
        for k in [k for k, v in index["pays"].items() if v.get("essai")]:
            os.remove(os.path.join(OUT, index["pays"][k]["f"])) if os.path.exists(os.path.join(OUT, index["pays"][k]["f"])) else None
            del index["pays"][k]
    # numéros des sprites génériques porteurs des tags d'ambiance (src/neogeo/ambiance.c)
    sh = open(os.path.join(REPO, "src/gen/sprites.h")).read()
    index["defs"] = [int(re.search(rf"#define {n} (\d+)", sh).group(1)) for n in
                     ("SPR_VIEUX_BAGUETTE_1", "SPR_DAME_PANIER_1", "SPR_CHIEN_1", "SPR_PIGEON_1",
                      "SPR_OISEAU_VOL_1", "SPR_CHAT_1", "SPR_CHAT_ASSIS")]
    filtre = {s for s in a.pays.split(",") if s}
    faits, manquants = 0, []
    for p in data:
        if a.essai and p["slug"] != a.essai:
            continue
        if filtre and p["slug"] not in filtre:
            continue
        if not p["sujets"]:
            continue                                   # France : village canon
        src = sources_essai() if a.essai else sources_pays(p)
        if src is None:
            manquants.append(p["slug"])
            continue
        feuille, tailles = planche(src)
        nom = f"{p['num']:03d}_{p['slug']}.webp"
        feuille.save(os.path.join(OUT, nom), "WEBP", quality=86, method=6)
        index["pays"][str(p["num"] - 1)] = {"f": nom, "t": tailles, **({"essai": 1} if a.essai else {})}
        faits += 1
        print(f"{nom} : {os.path.getsize(os.path.join(OUT, nom)) // 1024} Ko", flush=True)
    json.dump(index, open(idx_path, "w"), ensure_ascii=False, separators=(",", ":"))
    dispo = [1 if str(i) in index["pays"] else 0 for i in range(max(p["num"] for p in data))]
    ecrire_c(dispo)
    print(f"{faits} planche(s) ; {sum(dispo)} pays disponibles ; {len(manquants)} incomplets")


if __name__ == "__main__":
    main()
