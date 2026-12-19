#!/usr/bin/env python3
"""Aperçu du placement des passants et animaux d'ambiance sur le décor de chaque pays.

Reproduit le calcul du moteur (src/neogeo/ambiance.c) et du rendu web (ambDest dans web/app.js)
sur l'image du décor web/assets/wt/decors/NNN_slug.webp : homme, femme et animal de fond posés
sur leur bande de marche (pieds au plus près et au plus loin), oiseau en vol au milieu de sa bande.
Sert à régler assets/ambiance_placement.json pays par pays.

    python3 tools/apercu_ambiance_pays.py --pays armenie,estonie      -> build/apercu_ambiance/NNN_slug.png
    python3 tools/apercu_ambiance_pays.py --planche 1-12              -> planche contact (2 colonnes)
    python3 tools/apercu_ambiance_pays.py --actuel ...                -> ancien placement (avant réglage)
"""
import argparse
import json
import os

from PIL import Image, ImageDraw

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
WT = os.path.join(REPO, "web/assets/wt")
OUT = os.path.join(REPO, "build/apercu_ambiance")
PLACEMENT = os.path.join(REPO, "assets/ambiance_placement.json")

HORIZON = 96
X0 = -39                        # bord gauche de l'écran virtuel 16:9
LARG_V = 398                    # largeur virtuelle couverte par le décor
DECOR_TOP = HORIZON - 112       # le décor occupe y = -16 .. 96


def charger():
    idx = json.load(open(os.path.join(WT, "ambiance/index.json")))
    man = json.load(open(os.path.join(WT, "manifest.json")))
    pays = {c["id"] + 1: (c["s"], c["n"]) for c in man["countries"]}
    pays[116] = ("voyageurs", "Gens du voyage")
    return idx, pays


def cellule(sheet, idx, t, slot, img=0):
    """Image détourée d'une case (même calcul que ambCell)."""
    C = idx["case"]
    if slot == "bord_repos":
        row, col = idx["fixes"]["bord_repos"]
    else:
        row, col = idx["slots"].index(slot), img
    w, h = t[slot]
    centre = slot == "oiseau_vol"
    x = col * C + (C - w) // 2
    y = row * C + ((C - h) // 2 if centre else C - h)
    return sheet.crop((x, y, x + w, y + h))


def poser(fond, cel, cx, pied_y, haut_px, F, centre=False):
    """Pose une case à la hauteur haut_px (pixels virtuels), centrée en x, pieds à pied_y."""
    k = haut_px * F / cel.height
    w, h = max(1, round(cel.width * k)), max(1, round(cel.height * k))
    im = cel.resize((w, h), Image.LANCZOS)
    x = round((cx - X0) * F - w / 2)
    y = round((pied_y - DECOR_TOP) * F - (h / 2 if centre else h))
    fond.alpha_composite(im, (x, y)) if 0 <= x and x + w <= fond.width and y >= 0 else fond.paste(im, (x, y), im)


def boite_actuelle(larg, haut, zoom, cel):
    """Ancien rendu : la case tient dans la boîte du sprite générique (largeur ET hauteur)."""
    bw = larg * ((zoom >> 4) + 1) / 16
    bh = haut * (zoom + 1) / 256
    k = min(bw / cel.width, bh / cel.height)
    return cel.height * k


def apercu(num, idx, pays, reglages, actuel=False):
    slug, nom = pays[num]
    dec = Image.open(os.path.join(WT, f"decors/{num:03d}_{slug}.webp")).convert("RGBA")
    F = dec.width / LARG_V
    # sous l'horizon : les abords (19 px virtuels, vue type du contrôle), pour juger où posent les pieds
    ab = Image.open(os.path.join(WT, f"abords/{num:03d}_{slug}.webp")).convert("RGBA")
    hab = round(19 * F)
    decor = Image.new("RGBA", (dec.width, dec.height + hab), (0, 0, 0, 255))
    decor.paste(dec, (0, 0))
    decor.paste(ab.resize((dec.width, hab), Image.LANCZOS), (0, dec.height))
    e = idx["pays"].get(str(num - 1))
    if not e:
        return decor
    sheet = Image.open(os.path.join(WT, "ambiance", e["f"])).convert("RGBA")
    t = e["t"]
    r = reglages.get(slug, reglages["_defaut"])
    d = ImageDraw.Draw(decor)
    if actuel:
        ymin, yamp = 88, 7
    else:
        ymin, yamp = r["pied"]
    for yy in (ymin, ymin + yamp):
        py = (yy - DECOR_TOP) * F
        d.line((0, py, decor.width, py), fill=(255, 40, 40, 160), width=2)
    # deux rangées : au loin (ymin) et au plus près (ymin + amp) ; aucune si le décor n'a pas de sol libre
    for rang, dy in enumerate(() if (not actuel and r.get("passants") is False) else (0, yamp)):
        y = ymin + dy
        if actuel:
            hh = boite_actuelle(32, 48, 150 + dy * 4, cellule(sheet, idx, t, "homme"))
            hf = boite_actuelle(32, 48, 150 + dy * 4, cellule(sheet, idx, t, "femme"))
            ha = boite_actuelle(32, 32, 110 + dy * 4, cellule(sheet, idx, t, "animal"))
        else:
            k = 1 + (y - 88) * 4 / 150
            hh = r["humain"] * k
            hf = r["humain"] * 0.95 * k
            ha = r["humain"] * r["animal"] / 1.70 * k
        x = 40 + rang * 170
        poser(decor, cellule(sheet, idx, t, "homme", 1), x, y, hh, F)
        poser(decor, cellule(sheet, idx, t, "femme", 2), x + 40, y, hf, F)
        poser(decor, cellule(sheet, idx, t, "animal", 3), x + 95, y, ha, F)
    # oiseau en vol au milieu de sa bande
    if actuel:
        oy, oamp, ov = 8, 38, 16
    else:
        oy, oamp = r["vol"]
        ov = r["vol_px"]
    cel = cellule(sheet, idx, t, "oiseau_vol", 0)
    poser(decor, cel, 300, oy + oamp / 2, ov * cel.height / max(cel.width, cel.height), F, centre=True)
    d.text((8, 6), f"{num:03d} {nom}" + ("  (ACTUEL)" if actuel else ""), fill=(255, 255, 0, 255))
    return decor


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--pays", default="")
    ap.add_argument("--planche", default="", help="intervalle de numéros, ex. 1-12")
    ap.add_argument("--actuel", action="store_true")
    a = ap.parse_args()
    idx, pays = charger()
    reglages = json.load(open(PLACEMENT)) if os.path.exists(PLACEMENT) else {"_defaut": {}}
    os.makedirs(OUT, exist_ok=True)
    if a.planche:
        lo, hi = (int(v) for v in a.planche.split("-"))
        nums = [n for n in range(lo, hi + 1) if n in pays]
        W, H = 800, 225
        M = Image.new("RGB", (2 * W, ((len(nums) + 1) // 2) * H), (0, 0, 0))
        for i, n in enumerate(nums):
            M.paste(apercu(n, idx, pays, reglages, a.actuel).convert("RGB").resize((W, H), Image.LANCZOS),
                    ((i % 2) * W, (i // 2) * H))
        f = os.path.join(OUT, f"planche_{lo:03d}_{hi:03d}{'_actuel' if a.actuel else ''}.png")
        M.save(f)
        print(f)
        return
    slugs = {s for s in a.pays.split(",") if s}
    for n, (s, _) in sorted(pays.items()):
        if slugs and s not in slugs:
            continue
        f = os.path.join(OUT, f"{n:03d}_{s}{'_actuel' if a.actuel else ''}.png")
        apercu(n, idx, pays, reglages, a.actuel).convert("RGB").save(f)
        print(f)


if __name__ == "__main__":
    main()
