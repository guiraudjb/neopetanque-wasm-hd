#!/usr/bin/env python3
"""Planches d'animation des personnages spéciaux (tools/gen_speciaux.py), avec la chaîne des
joueurs World Tour (tools/gen_wt115_persos_wan.py : portrait, intro VS, joie, déception, pointe
et tir de dos), mais leur propre description au lieu de celle tirée d'un pays.

Sortie : web/assets/wt/speciaux/<slug>.webp (même format 1960x1176 que les joueurs World Tour),
puis tools/gen_speciaux.py est relancé pour marquer les planches prêtes.

    python3 tools/gen_speciaux_persos.py            # les 2, sur gpu-a et gpu-b
    python3 tools/gen_speciaux_persos.py --only voyageurs_f
"""
import argparse
import glob
import os
import queue
import subprocess
import sys
import threading

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
import gen_speciaux as sp  # noqa: E402
import gen_wt115_persos_wan as wt  # noqa: E402

OUT = os.path.join(REPO, "web/assets/wt/speciaux")


def pseudo_pays(i, s):
    """Le générateur World Tour lit num, slug, id ; le reste passe par build_adn remplacé."""
    return {"num": 900 + i, "slug": s["slug"].rsplit("_", 1)[0], "id": -1, "special": s}


def build_adn_special(c, gender):
    s = c["special"]
    adn = f"{s['adn_buste']}, confident friendly smile, {s['bas']}"
    return adn, s["adn_buste"], s["dos"]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", nargs="*", default=None)
    ap.add_argument("--nodes", nargs="+", default=["gpu-a", "gpu-b"])
    a = ap.parse_args()

    os.makedirs(OUT, exist_ok=True)
    wt.OUT_PERSOS = OUT                       # planches écrites dans speciaux/
    wt.build_adn = build_adn_special
    wt.update_web_manifest_bit = lambda *_: None   # le manifeste des pays n'est pas touché

    todo = []
    for i, s in enumerate(sp.SPECIAUX):
        if a.only and s["slug"] not in a.only:
            continue
        c = pseudo_pays(i, s)
        g = "m" if s["slug"].endswith("_m") else "f"
        # le générateur nomme la planche NNN_slug_g.webp : on la renomme ensuite
        if os.path.exists(os.path.join(OUT, f"{s['slug']}.webp")):
            continue
        todo.append((c, g, s["slug"]))
    print(f"{len(todo)} personnage(s) spécial(aux) à générer", flush=True)
    if not todo:
        return

    pt_files = sorted(glob.glob(os.path.join(wt.SKEL_DIR, "pointe", "*.png")))
    tr_files = sorted(glob.glob(os.path.join(wt.SKEL_DIR, "tir", "*.png")))
    shared = {}
    for nd in a.nodes:
        shared[nd] = {
            "base_f": wt.televerser(wt.REF_BASE_F, nd), "base_m": wt.televerser(wt.REF_BASE_M, nd),
            "port_f": wt.televerser(wt.REF_PORT_F, nd), "port_m": wt.televerser(wt.REF_PORT_M, nd),
            "ref_dos_f": wt.televerser(wt.REF_DOS_F, nd), "ref_dos_m": wt.televerser(wt.REF_DOS_M, nd),
            "skel_att": wt.televerser(os.path.join(wt.SKEL_DIR, "attente.png"), nd),
            "skel_pointe": [wt.televerser(f, nd) for f in pt_files],
            "skel_tir": [wt.televerser(f, nd) for f in tr_files],
        }
        print(f"[{nd}] prêt", flush=True)

    q = queue.Queue()
    for t in todo:
        q.put(t)

    def ouvrier(nd):
        while True:
            try:
                c, g, slug = q.get_nowait()
            except queue.Empty:
                return
            for essai in range(1, 4):
                try:
                    wt.generate_one_character(nd, shared[nd], c, g)
                    src = os.path.join(OUT, f"{c['num']:03d}_{c['slug']}_{g}.webp")
                    os.replace(src, os.path.join(OUT, f"{slug}.webp"))
                    print(f"[{nd}] OK {slug}", flush=True)
                    break
                except Exception as e:  # noqa: BLE001
                    print(f"[{nd}] échec {slug} (essai {essai}) : {e}", flush=True)

    th = [threading.Thread(target=ouvrier, args=(nd,)) for nd in a.nodes]
    for t in th:
        t.start()
    for t in th:
        t.join()
    subprocess.run([sys.executable, os.path.join(REPO, "tools/gen_speciaux.py")], check=False)


if __name__ == "__main__":
    main()
