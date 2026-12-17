#!/usr/bin/env python3
"""Rend les musiques des 115 pays du World Tour avec YuE2 (instrumental, mélodie imposée).

Même principe que tools/gen_musiques_yue2.py : la partition ABC de tools/composer_musiques_pays.py
(voix `Ins`, note pour note identique au tracker) est donnée à YuE2 avec `cot="full"` ; YuE2
l'orchestre avec les instruments et le style décrits pour le pays (assets/musiques_abc_pays/styles.json).

Lancement depuis Pilote2 : le script se relance sur le nœud choisi (ou --noeud), avec le venv YuE2,
et prend la garde GPU du labo. Reprise automatique : un candidat déjà rendu est sauté.

    python3 tools/gen_musiques_pays_yue2.py --only 75,16,113
    python3 tools/gen_musiques_pays_yue2.py --noeud gpu-a --pairs     # pays pairs sur gpu-a
    python3 tools/gen_musiques_pays_yue2.py --noeud gpu-b --impairs   # pays impairs sur gpu-b

Sorties (build/ est ignoré par git) : build/yue2_musiques/pNNN/s<graine>/ (+ .ogg d'écoute).
"""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import time

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
ABC_DIR = os.path.join(RACINE, "assets", "musiques_abc_pays")
PISTES = os.path.join(RACINE, "web", "assets", "wt", "musiques", "pistes.json")
SORTIE = os.path.join(RACINE, "build", "yue2_musiques")
OUTILS_LABO = "/home/adm1/Projets/Dépots_Privés/RefonteRévisions/scripts/outils"
YUE = "/home/adm1/aitools/YuE"
VRAM_YUE2_MO = 11000
JETONS_PAR_S = 25
MARGE_S = 2.5


def graine(nom, k):
    return int(hashlib.sha256(f"neopetanque-{nom}-{k}".encode()).hexdigest()[:8], 16) % (2**31)


def liste(args):
    with open(os.path.join(ABC_DIR, "styles.json"), encoding="utf-8") as f:
        styles = json.load(f)
    noms = sorted(styles)
    if args.only:
        noms = [f"p{int(x):03d}" for x in args.only.split(",") if x]
    if args.pairs:
        noms = [n for n in noms if int(n[1:]) % 2 == 0]
    if args.impairs:
        noms = [n for n in noms if int(n[1:]) % 2 == 1]
    return noms, styles


def relancer_sur_noeud(args):
    sys.path.insert(0, OUTILS_LABO)
    import noeuds
    n = args.noeud or noeuds.choisir("chanson", VRAM_YUE2_MO)
    print(f"[lanceur] nœud choisi : {n}", flush=True)
    py = noeuds.CONF.get("yue_python", YUE + "/.venv/bin/python")
    argv = [py, os.path.abspath(__file__), "--sur-noeud", "--only", args.only,
            "--candidats", str(args.candidats)] \
        + (["--pairs"] if args.pairs else []) + (["--impairs"] if args.impairs else []) \
        + (["--force"] if args.force else [])
    env = {"PYTHONUNBUFFERED": "1", **noeuds.env_pour(n)}
    return subprocess.run(noeuds.commande(n, argv, RACINE, env)).returncode


def generer(args):
    sys.path.insert(0, OUTILS_LABO)
    from gpu import reserver_pour_le_script
    noms, styles = liste(args)
    with open(PISTES, encoding="utf-8") as f:
        pistes = json.load(f)
    a_faire = [n for n in noms if args.force or any(
        not os.path.exists(os.path.join(SORTIE, n, f"s{graine(n, k)}.ogg")) for k in range(args.candidats))]
    print(f"{len(a_faire)}/{len(noms)} morceaux à rendre", flush=True)
    if not a_faire:
        return 0
    reserver_pour_le_script(f"musiques pays néopétanque YuE2 ({len(a_faire)})", "yue2")
    from yue2 import YuE2Pipeline
    print("Chargement du pipeline YuE2…", flush=True)
    echecs = 0
    with YuE2Pipeline.from_pretrained("m-a-p/YuE2-3B", vae="m-a-p/YuE2-Vae", device="cuda") as pipe:
        for nom in a_faire:
            abc_file = os.path.join(ABC_DIR, f"{nom}.abc")
            abc = open(abc_file, encoding="utf-8").read()
            conf = styles[nom]
            song = pistes[nom]
            d = song["rows"] * song["vitesse"] / 60.0
            semantique = {"min_tokens": int(d * JETONS_PAR_S), "max_tokens": int((d + MARGE_S) * JETONS_PAR_S)}
            for k in range(args.candidats):
                s = graine(nom, k)
                dossier = os.path.join(SORTIE, nom, f"s{s}")
                ogg = dossier + ".ogg"
                if os.path.exists(ogg) and not args.force:
                    print(f"[skip] {nom} s{s}", flush=True)
                    continue
                print(f"[start] {nom} candidat {k} (graine {s})", flush=True)
                t0 = time.time()
                try:
                    res = pipe(style=conf["style"], lyrics=conf["lyrics"], abc=abc, cot="full",
                               seed=s, id=f"{nom}-s{s}", semantic_sampling=semantique)
                except Exception as exc:  # noqa: BLE001
                    print(f"[FAIL] {nom} s{s}: {exc}", flush=True)
                    echecs += 1
                    continue
                if os.path.isdir(dossier):
                    shutil.rmtree(dossier)
                res.save_artifacts(dossier)
                with open(os.path.join(dossier, "prompt.json"), "w", encoding="utf-8") as f:
                    json.dump({"style": conf["style"], "lyrics": conf["lyrics"], "cot": "full", "seed": s,
                               "semantic_sampling": semantique,
                               "abc_file": os.path.relpath(abc_file, RACINE)}, f, ensure_ascii=False, indent=1)
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(dossier, "audio.flac"),
                                "-c:a", "libvorbis", "-q:a", "6", ogg], check=True)
                print(f"[done] {nom} s{s} audio={len(res.audio) / res.sample_rate:.1f}s "
                      f"elapsed={time.time() - t0:.0f}s", flush=True)
    return 1 if echecs else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default="", help="numéros de pays 1..115")
    ap.add_argument("--candidats", type=int, default=2)
    ap.add_argument("--noeud", default="")
    ap.add_argument("--pairs", action="store_true")
    ap.add_argument("--impairs", action="store_true")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--sur-noeud", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    sys.exit(generer(args) if args.sur_noeud else relancer_sur_noeud(args))


if __name__ == "__main__":
    main()
