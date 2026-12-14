#!/usr/bin/env python3
"""Rend les 5 musiques du jeu avec YuE2 (pipeline local gpu-a / gpu-b), en mode instrumental, la
mélodie étant IMPOSÉE par la partition ABC produite par tools/musiques_abc.py (voix `Ins`, note pour
note identique au tracker) : `cot="full"` + `abc=` externe, donc YuE2 ne compose pas sa propre ligne,
il l'orchestre. La voix `Vocal` est muette et porte les accords ; les « paroles » ne sont que des
balises de section, sans un mot à chanter.

Lancement depuis Pilote2 (sans carte) : le script se relance lui-même sur le nœud « chanson » choisi
par noeuds.py, avec le venv YuE2, et prend la garde GPU du labo (un seul outil lourd à la fois).

    python3 tools/gen_musiques_yue2.py                         # les 5, 2 candidats chacun
    python3 tools/gen_musiques_yue2.py --only intro,fin --candidats 1
    python3 tools/gen_musiques_yue2.py --noeud gpu-b --force

Sorties (build/ est ignoré par git) :
    build/yue2_musiques/<nom>/s<graine>/   artefacts YuE2 complets (audio.flac, score.abc, result.json…)
    build/yue2_musiques/<nom>/s<graine>.ogg écoute rapide
"""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import time

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
ABC_DIR = os.path.join(RACINE, "assets", "musiques_abc")
SORTIE = os.path.join(RACINE, "build", "yue2_musiques")
OUTILS_LABO = "/home/adm1/Projets/Dépots_Privés/RefonteRévisions/scripts/outils"
YUE = "/home/adm1/aitools/YuE"
VRAM_YUE2_MO = 11000
JETONS_PAR_S = 25          # codec YuE2 : 25 trames sémantiques par seconde (mesuré : 1101 jetons = 44,0 s)
MARGE_S = 2.5              # après la fin de la partition : résonance des jingles, raccord des boucles

NEG = "instrumental, no vocals, no singing, no voice, no choir"
MORCEAUX = {
    "titre": {
        "style": f"{NEG}, cheerful Provençal arcade game title theme, accordion lead playing the melody, "
                 "plucked mandolin and acoustic guitar offbeat stabs, bouncy octave bass, light brushed drums, "
                 "sunny and playful, D major, 112 BPM",
        "lyrics": "[Verse]\n[accordion melody]\n\n[Chorus]\n[accordion melody]",
    },
    "intro": {
        "style": f"{NEG}, short bright brass fanfare jingle, trumpet lead playing the melody, snare roll, "
                 "timpani, orchestral hits, game kick-off, D major, 112 BPM",
        "lyrics": "[Intro]\n[trumpet fanfare]",
    },
    "fin": {
        "style": f"{NEG}, short triumphant brass fanfare ending, trumpet lead playing the melody, "
                 "cymbal crash, timpani, final cadence, victory jingle, G major, 90 BPM",
        "lyrics": "[Outro]\n[trumpet fanfare]",
    },
    "sieste": {
        "style": f"{NEG}, lazy Provençal summer afternoon, soft wooden flute lead playing the melody, "
                 "fingerpicked nylon guitar, gentle upright bass, warm and calm, relaxed siesta mood, "
                 "F major, 90 BPM",
        "lyrics": "[Verse]\n[flute melody]\n\n[Verse]\n[flute melody]\n\n[Chorus]\n[flute melody]\n\n"
                  "[Outro]\n[flute melody]",
    },
    "provence": {
        "style": f"{NEG}, French bal musette waltz in 3/4, accordion lead playing the melody, "
                 "manouche guitar oom-pah-pah, upright bass on the downbeat, festive village dance, "
                 "G major, 150 BPM",
        "lyrics": "[Verse]\n[accordion melody]\n\n[Verse]\n[accordion melody]\n\n[Chorus]\n[accordion melody]\n\n"
                  "[Outro]\n[accordion melody]",
    },
}


def duree_partition(nom):
    """Durée en jeu (s) : lignes x vitesse/60, comme dans app.js."""
    with open(os.path.join(RACINE, "web", "assets", "musiques.json"), encoding="utf-8") as f:
        song = json.load(f)[nom]
    return song["rows"] * song["vitesse"] / 60.0


def graine(nom, k):
    return int(hashlib.sha256(f"neopetanque-{nom}-{k}".encode()).hexdigest()[:8], 16) % (2**31)


def relancer_sur_noeud(args):
    sys.path.insert(0, OUTILS_LABO)
    import noeuds
    n = args.noeud or noeuds.choisir("chanson", VRAM_YUE2_MO)
    print(f"[lanceur] nœud choisi : {n}", flush=True)
    py = noeuds.CONF.get("yue_python", YUE + "/.venv/bin/python")
    argv = [py, os.path.abspath(__file__), "--sur-noeud", "--only", args.only,
            "--candidats", str(args.candidats)] + (["--force"] if args.force else [])
    env = {"PYTHONUNBUFFERED": "1", **noeuds.env_pour(n)}
    return subprocess.run(noeuds.commande(n, argv, RACINE, env)).returncode


def generer(args):
    sys.path.insert(0, OUTILS_LABO)
    from gpu import reserver_pour_le_script
    noms = [x for x in args.only.split(",") if x]
    reserver_pour_le_script(f"musiques néopétanque YuE2 ({len(noms)})", "yue2")
    from yue2 import YuE2Pipeline
    print("Chargement du pipeline YuE2…", flush=True)
    echecs = 0
    with YuE2Pipeline.from_pretrained("m-a-p/YuE2-3B", vae="m-a-p/YuE2-Vae", device="cuda") as pipe:
        for nom in noms:
            abc = open(os.path.join(ABC_DIR, f"{nom}.abc"), encoding="utf-8").read()
            conf = MORCEAUX[nom]
            # Sans borne, YuE2 continue librement après la partition (44 s pour un jingle de 4 s).
            d = duree_partition(nom)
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
                except Exception as exc:  # noqa: BLE001 — on note et on passe au suivant
                    print(f"[FAIL] {nom} s{s}: {exc}", flush=True)
                    echecs += 1
                    continue
                if os.path.isdir(dossier):
                    import shutil
                    shutil.rmtree(dossier)
                res.save_artifacts(dossier)
                with open(os.path.join(dossier, "prompt.json"), "w", encoding="utf-8") as f:
                    json.dump({"style": conf["style"], "lyrics": conf["lyrics"], "cot": "full",
                               "seed": s, "semantic_sampling": semantique, "abc_file": f"assets/musiques_abc/{nom}.abc"}, f,
                              ensure_ascii=False, indent=1)
                subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", os.path.join(dossier, "audio.flac"),
                                "-c:a", "libvorbis", "-q:a", "6", ogg], check=True)
                # « semantic » tronqué = borne max_tokens atteinte : voulu ici (coupe après la partition)
                tronque = {k2: v for k2, v in res.truncated.items() if v and k2 != "semantic"}
                print(f"[done] {nom} s{s} audio={len(res.audio) / res.sample_rate:.1f}s "
                      f"elapsed={time.time() - t0:.0f}s{' TRONQUÉ ' + str(tronque) if tronque else ''}", flush=True)
    return 1 if echecs else 0


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default=",".join(MORCEAUX))
    ap.add_argument("--candidats", type=int, default=2)
    ap.add_argument("--noeud", default="")
    ap.add_argument("--force", action="store_true")
    ap.add_argument("--sur-noeud", action="store_true", help=argparse.SUPPRESS)
    args = ap.parse_args()
    inconnus = set(args.only.split(",")) - set(MORCEAUX)
    if inconnus:
        sys.exit(f"morceaux inconnus : {', '.join(sorted(inconnus))}")
    sys.exit(generer(args) if args.sur_noeud else relancer_sur_noeud(args))


if __name__ == "__main__":
    main()
