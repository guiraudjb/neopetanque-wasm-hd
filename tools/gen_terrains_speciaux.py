#!/usr/bin/env python3
"""Décors des terrains spéciaux (gens du voyage...), même chaîne que les 115 pays
(tools/gen_wt115_decors_hd.py : Qwen-Image-Edit depuis decor_village.png, puis décor 1600x450 + abords).

Données : TERRAINS de tools/gen_speciaux.py. Sorties : web/assets/wt/decors|abords/NNN_slug.webp,
puis relance gen_speciaux.py (drapeau « pret » de speciaux.json).

    python3 tools/gen_terrains_speciaux.py                 # ce qui manque
    python3 tools/gen_terrains_speciaux.py --refaire --graine 7   # nouvelle tentative
"""
import argparse
import os
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gen_wt115_decors_hd as D  # noqa: E402
from gen_speciaux import TERRAINS  # noqa: E402


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--noeud", default="gpu-b")
    ap.add_argument("--refaire", action="store_true")
    ap.add_argument("--graine", type=int, default=0, help="décalage de graine pour une autre tentative")
    a = ap.parse_args()
    os.makedirs(D.RAW_DIR, exist_ok=True)
    ref = None
    for t in TERRAINS:
        c = {"num": t["num"], "slug": t["slug"], "nom": t["nom"], "sol": t["sol"], "decor_prompt": t["decor_prompt"]}
        brut = os.path.join(D.RAW_DIR, f"{c['num']:03d}_{c['slug']}.png")
        if os.path.isfile(brut) and not a.refaire:
            D.pack_one(c)
            continue
        if ref is None:
            ref = D.televerser(D.DECOR_REF, a.noeud)
        c["num_graine"] = c["num"] + a.graine * 1000
        num = c["num"]
        c["num"] = c["num_graine"]                       # la graine dépend du numéro
        try:
            chemin, dt = D.envoyer_et_telecharger(a.noeud, ref, c)
        finally:
            c["num"] = num
        os.replace(chemin, brut)
        D.pack_one(c, force=True)
        print(f"{num:03d}_{c['slug']} : {dt:.0f} s", flush=True)
    subprocess.run([sys.executable, os.path.join(D.REPO, "tools/gen_speciaux.py")], check=True)


if __name__ == "__main__":
    main()
