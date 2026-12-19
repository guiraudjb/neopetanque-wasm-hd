#!/usr/bin/env python3
"""Tables du placement de l'ambiance de chaque pays pour le moteur.

Lit assets/ambiance_placement.json (réglé pays par pays d'après son décor, voir
tools/apercu_ambiance_pays.py) et écrit src/gen/ambiance_placement.{c,h} (et la clé « placement » de
web/assets/wt/ambiance/index.json, pour la page de contrôle) : bande de marche des
passants, zooms (taille) de l'homme, de la femme et de l'animal de fond, bande et taille des
oiseaux en vol, hauteurs réelles de l'animal du bord du terrain et de l'oiseau au sol.

Les cases des planches d'ambiance sont posées par leur hauteur (web/app.js, ambDest) dans la
boîte d'un sprite générique : 48 px de haut pour les passants et les animaux, 32 px pour l'oiseau
en vol. Un zoom z donne une hauteur de boîte de haut * (z + 1) / 256 pixels virtuels.

    python3 tools/gen_ambiance_placement.py
"""
import json
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SRC = os.path.join(REPO, "assets/ambiance_placement.json")
MANIFEST = os.path.join(REPO, "web/assets/wt/manifest.json")
OUT_C = os.path.join(REPO, "src/gen/ambiance_placement.c")
OUT_H = os.path.join(REPO, "src/gen/ambiance_placement.h")
INDEX = os.path.join(REPO, "web/assets/wt/ambiance/index.json")   # + « placement » pour controle.html

HUMAIN_M = 1.70
BOITE_PASSANT = 48      # hauteur de SPR_VIEUX_BAGUETTE_1 (boîte des passants et animaux)
BOITE_VOL = 32          # hauteur de SPR_PIGEON_1 (boîte de l'oiseau en vol)


def zoom(px, boite):
    return max(6, min(255, round(px * 256 / boite) - 1))


def ligne(r):
    h = r["humain"]
    ha = h * r["animal"] / HUMAIN_M
    pied_min, pied_amp = r["pied"]
    vol_min, vol_amp = r["vol"]
    assert pied_min + pied_amp <= 95 and pied_amp >= 1, r
    if r.get("passants") is False:
        pied_amp = 0                                    # aucun passant dans ce décor
    assert vol_amp >= 1, r
    # pas (pixels entre deux images du cycle de marche) et vitesse (1/8 px par image) à l'échelle
    pas = max(3, min(9, round(ha * 0.16) + 2))
    vitesse = max(3, min(9, round(ha * 0.2)))
    return (pied_min, pied_amp, zoom(h, BOITE_PASSANT), zoom(h * 0.95, BOITE_PASSANT),
            zoom(ha, BOITE_PASSANT), pas, vitesse, vol_min, vol_amp, zoom(r["vol_px"], BOITE_VOL),
            min(255, round(r["bord"] * 100)), min(255, round(r["oiseau"] * 100)))


def main():
    reg = json.load(open(SRC, encoding="utf-8"))
    man = json.load(open(MANIFEST, encoding="utf-8"))
    slugs = [None] * (len(man["countries"]) + 1)
    for c in man["countries"]:
        slugs[c["id"]] = c["s"]
    slugs[len(man["countries"])] = "voyageurs"          # terrain spécial, à la suite des pays
    defaut = reg["_defaut"]
    lignes = []
    for s in slugs:
        r = dict(defaut)
        r.update(reg.get(s, {}))
        lignes.append((s, ligne(r)))
    n = len(lignes)
    with open(OUT_H, "w") as f:
        f.write(f"""/* Placement de l'ambiance de chaque pays (indice 0..{n - 1} = pays ou terrain spécial - 1).
   Généré par tools/gen_ambiance_placement.py depuis assets/ambiance_placement.json : ne pas modifier. */
#ifndef AMBIANCE_PLACEMENT_H
#define AMBIANCE_PLACEMENT_H

#include <ngdevkit/types.h>

typedef struct {{
    u8 pied_min, pied_amp;          /* ligne des pieds des passants (pixels virtuels) ; amp 0 : aucun passant */
    u8 z_homme, z_femme, z_animal;  /* zooms quand les pieds sont à y = 88 (boîte de 48 px) */
    u8 pas_animal, vit_animal;      /* cycle de marche et vitesse de l'animal de fond */
    u8 vol_min, vol_amp, z_vol;     /* bande et zoom des oiseaux en vol (boîte de 32 px) */
    u8 bord_cm, oiseau_cm;          /* hauteur réelle de l'animal du bord et de l'oiseau au sol */
}} AmbPlacement;

#define AMB_NB_PLACEMENTS {n}
extern const AmbPlacement AMB_PLACEMENT[AMB_NB_PLACEMENTS];

#endif
""")
    with open(OUT_C, "w") as f:
        f.write("/* Généré par tools/gen_ambiance_placement.py : ne pas modifier. */\n"
                "#include \"ambiance_placement.h\"\n\nconst AmbPlacement AMB_PLACEMENT[AMB_NB_PLACEMENTS] = {\n")
        for s, v in lignes:
            f.write("    { " + ", ".join(str(x) for x in v) + " },  /* " + s + " */\n")
        f.write("};\n")
    # mêmes valeurs dans l'index des planches (clé = indice du pays), lues par la page de contrôle
    index = json.load(open(INDEX, encoding="utf-8"))
    index["placement_champs"] = ["pied_min", "pied_amp", "z_homme", "z_femme", "z_animal", "pas_animal",
                                 "vit_animal", "vol_min", "vol_amp", "z_vol", "bord_cm", "oiseau_cm"]
    index["placement"] = {str(i): list(v) for i, (s, v) in enumerate(lignes)}
    with open(INDEX, "w", encoding="utf-8") as f:
        json.dump(index, f, ensure_ascii=False, separators=(",", ":"))
    print(f"{n} placements -> {os.path.relpath(OUT_C, REPO)} et {os.path.relpath(INDEX, REPO)}")


if __name__ == "__main__":
    main()
