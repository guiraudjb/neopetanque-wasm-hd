#!/usr/bin/env python3
"""Génère les passants et animaux d'ambiance des 115 pays du World Tour (gpu-a + gpu-b).

Lit assets/ambiance_pays_prompts.json (écrit par tools/prompts_ambiance_pays.py) et reprend la
chaîne de tools/gen_ambiance_wan_hd.py (mêmes graphes ComfyUI, même style) :

  phase « base »  : images de base Qwen-Image-Edit 2511, d'abord les sujets tirés d'une
                    référence de pose (homme, femme, animal, oiseau, bord), puis ceux tirés de la
                    base d'un autre sujet du pays (oiseau_2 picore, oiseau_vol, bord_repos), pour
                    garder la même bête d'une image à l'autre.
  phase « video » : cycles Wan 2.2 I2V 14B (480x480, 25 images) depuis chaque base.

Une seule file partagée par les deux GPU ; tout ce qui existe déjà est sauté (reprise après arrêt).
Sorties : build/wan_ambiance_pays/NNN_slug/<sujet>/{base.png, i2v/*.png, i2v/*.mp4}
Journal des échecs : build/wan_ambiance_pays/echecs.json

Usage :
    python3 tools/gen_ambiance_pays_wan.py                    # base puis video, tous les pays
    python3 tools/gen_ambiance_pays_wan.py --phase base       # images de base seulement
    python3 tools/gen_ambiance_pays_wan.py --pays japon,mexique
    python3 tools/gen_ambiance_pays_wan.py --attendre-pid 420797   # démarre quand ce processus a fini
"""
import argparse
import json
import os
import queue
import shutil
import sys
import threading
import time

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "tools"))
import gen_ambiance_wan_hd as amb  # noqa: E402

PROMPTS = os.path.join(REPO, "assets/ambiance_pays_prompts.json")
WORK = os.path.join(REPO, "build/wan_ambiance_pays")
NOEUDS = ["gpu-a", "gpu-b"]
# Sujets tirés de la base d'un autre sujet du même pays
SOURCE_INTERNE = {"oiseau_2": "oiseau", "oiseau_vol": "oiseau", "bord_repos": "bord"}

journal_lock = threading.Lock()
echecs = []


def log(msg):
    print(time.strftime("%H:%M:%S"), msg, flush=True)


def dossier(p, sujet):
    return os.path.join(WORK, f"{p['num']:03d}_{p['slug']}", sujet)


def tache_base(p, sujet, s, graine):
    def run(noeud):
        d = dossier(p, sujet)
        cible = os.path.join(d, "base.png")
        if os.path.exists(cible):
            return
        if sujet in SOURCE_INTERNE:
            src = os.path.join(dossier(p, SOURCE_INTERNE[sujet]), "base.png")
            if not os.path.exists(src):
                raise RuntimeError(f"base de {SOURCE_INTERNE[sujet]} absente")
        else:
            src = amb.preparer_carre(os.path.join(amb.HD_BRUT, s["ref"]), os.path.join(d, "src_512.png"))
        rem = amb.televerser(src, noeud)
        nom = f"{p['num']:03d}_{p['slug']}_{sujet}"
        pid = amb.envoyer(amb.graphe_edit(rem, s["base"], [graine], f"neopetanque_hd/ambpays-base", nom),
                          noeud, f"Ambiance {p['slug']} base {sujet}")
        faits = amb.attendre(pid, noeud, os.path.join(d, "base"))
        png = [f for f in faits if f.endswith(".png")]
        if not png:
            raise RuntimeError("aucune image produite")
        shutil.copyfile(png[0], cible)
    return run


def tache_video(p, sujet, s, graine):
    def run(noeud):
        d = dossier(p, sujet)
        base = os.path.join(d, "base.png")
        i2v = os.path.join(d, "i2v")
        if os.path.isdir(i2v) and any(f.endswith(".png") for f in os.listdir(i2v)):
            return
        if not os.path.exists(base):
            raise RuntimeError("base.png absente")
        rem = amb.televerser(base, noeud)
        nom = f"{p['num']:03d}_{p['slug']}_{sujet}"
        pid = amb.envoyer(amb.graphe_i2v(rem, s["wan"], "neopetanque_hd/ambpays-i2v", nom, w=480, h=480, images=25, graine=graine),
                          noeud, f"Ambiance {p['slug']} Wan {sujet}")
        amb.attendre(pid, noeud, i2v)
    return run


def executer(taches, etiquette):
    q = queue.Queue()
    for t in taches:
        q.put(t)
    total, fait = len(taches), [0]
    t0 = time.time()

    def ouvrier(noeud):
        while True:
            try:
                nom, fn = q.get_nowait()
            except queue.Empty:
                return
            debut = time.time()
            try:
                fn(noeud)
                etat = "OK"
            except Exception as e:  # noqa: BLE001
                etat = f"ÉCHEC {e}"[:300]
                with journal_lock:
                    echecs.append({"phase": etiquette, "tache": nom, "noeud": noeud, "erreur": str(e)[:1000]})
                    os.makedirs(WORK, exist_ok=True)
                    json.dump(echecs, open(os.path.join(WORK, "echecs.json"), "w"), ensure_ascii=False, indent=1)
            with journal_lock:
                fait[0] += 1
                ecoule = time.time() - t0
                reste = ecoule / fait[0] * (total - fait[0]) / 3600
                log(f"[{noeud}] {etiquette} {nom} {etat} ({time.time() - debut:.0f}s) [{fait[0]}/{total}, reste ~{reste:.1f}h]")

    th = [threading.Thread(target=ouvrier, args=(n,)) for n in NOEUDS]
    for t in th:
        t.start()
    for t in th:
        t.join()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--phase", choices=["tout", "base", "video"], default="tout")
    ap.add_argument("--pays", default="", help="slugs séparés par des virgules (défaut : tous)")
    ap.add_argument("--attendre-pid", type=int, default=0)
    ap.add_argument("--graine", type=int, default=21)
    a = ap.parse_args()

    if a.attendre_pid:
        log(f"attente de la fin du processus {a.attendre_pid}…")
        while os.path.exists(f"/proc/{a.attendre_pid}"):
            time.sleep(60)
        log("processus terminé, départ")

    data = json.load(open(PROMPTS, encoding="utf-8"))["pays"]
    filtre = {s.strip() for s in a.pays.split(",") if s.strip()}
    pays = [p for p in data if (not filtre or p["slug"] in filtre)]

    def a_generer(p):
        return [(k, s) for k, s in p["sujets"].items() if "existant" not in s]

    if a.phase in ("tout", "base"):
        directs = [(f"{p['slug']}/{k}", tache_base(p, k, s, 1000 + p["num"] * 7))
                   for p in pays for k, s in a_generer(p) if k not in SOURCE_INTERNE]
        log(f"phase base 1/2 : {len(directs)} images depuis les références")
        executer(directs, "base")
        derives = [(f"{p['slug']}/{k}", tache_base(p, k, s, 1000 + p["num"] * 7))
                   for p in pays for k, s in a_generer(p) if k in SOURCE_INTERNE]
        log(f"phase base 2/2 : {len(derives)} images dérivées")
        executer(derives, "base")

    if a.phase in ("tout", "video"):
        vids = [(f"{p['slug']}/{k}", tache_video(p, k, s, a.graine))
                for p in pays for k, s in a_generer(p) if "wan" in s]
        log(f"phase video : {len(vids)} cycles Wan")
        executer(vids, "video")

    log(f"terminé, {len(echecs)} échec(s)" + (f" -> {os.path.relpath(WORK, REPO)}/echecs.json" if echecs else ""))


if __name__ == "__main__":
    main()
