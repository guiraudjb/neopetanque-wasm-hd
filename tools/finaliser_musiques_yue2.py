#!/usr/bin/env python3
"""Choisit et prépare les rendus YuE2 des musiques du jeu (après tools/gen_musiques_yue2.py).

Pour chaque morceau : chaque candidat de build/yue2_musiques/<nom>/s*/audio.flac est mesuré avec
verif_melodie_audio (part des notes du tracker effectivement jouées, décalage, tempo réel) ; le meilleur
est retenu (à égalité : tempo le plus proche de la partition). Il est ensuite découpé :
  - boucle (titre, sieste, provence) : de l'attaque mesurée à attaque + durée de la boucle (tempo réel),
    la queue au-delà de la boucle est fondue (puissance constante) dans le début -> raccord sans clic ;
  - jingle (intro, fin) : de l'attaque à la fin de la partition + 1,2 s, fondu de sortie de 0,8 s.
Sortie : web/assets/musiques_yue2/<nom>.ogg + rapport.json (score, candidat, découpe).

Lancer avec le venv YuE2 (numpy, soundfile) sur un nœud ou n'importe où ~/Projets est monté :
    /home/adm1/aitools/YuE/.venv/bin/python tools/finaliser_musiques_yue2.py
"""
import glob
import json
import os
import subprocess
import sys

import numpy as np
import soundfile as sf

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
sys.path.insert(0, ICI)
import verif_melodie_audio as V  # noqa: E402

BUILD = os.path.join(RACINE, "build", "yue2_musiques")
SORTIE = os.path.join(RACINE, "web", "assets", "musiques_yue2")
BOUCLES = {"titre", "sieste", "provence", "parc", "plage", "dakar", "bangkok"}
FONDU_BOUCLE_S = 0.25


def mesurer(nom, chemin):
    notes, duree = V.notes_tracker(nom)
    audio, sr = sf.read(chemin, dtype="float32")
    S, dt, df = V.spectre(audio, sr)
    cache, best = {}, (-1, 0.0, 1.0, [])
    for ech in np.arange(0.80, 1.2001, 0.005):
        for dec in np.arange(-0.3, 1.5001, 0.02):
            sc, rates = V.evaluer(notes, S, dt, df, dec, ech, cache)
            if (sc, -abs(ech - 1)) > (best[0], -abs(best[2] - 1)):
                best = (sc, float(dec), float(ech), rates)
    return {"score": best[0], "decalage": best[1], "echelle": best[2], "manquees": len(best[3]),
            "notes": len(notes), "duree_partition": duree, "audio": audio, "sr": sr}


def decouper(nom, m):
    audio, sr = m["audio"], m["sr"]
    if audio.ndim == 1:
        audio = audio[:, None]
    debut = max(0, int(round(m["decalage"] * sr)))
    longueur = int(round(m["duree_partition"] * m["echelle"] * sr))
    if nom in BOUCLES:
        corps = audio[debut:debut + longueur].copy()
        queue = audio[debut + longueur:debut + longueur + int(FONDU_BOUCLE_S * sr)]
        n = len(queue)
        if n:
            t = np.linspace(0, np.pi / 2, n)[:, None]
            corps[:n] = corps[:n] * np.sin(t) + queue * np.cos(t)
        return corps
    fin = min(len(audio), debut + longueur + int(1.2 * sr))
    out = audio[debut:fin].copy()
    nf = min(len(out), int(0.8 * sr))
    out[-nf:] *= np.linspace(1, 0, nf)[:, None]
    return out


def main():
    os.makedirs(SORTIE, exist_ok=True)
    rapport = {}
    import argparse
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", default="titre,intro,sieste,fin,provence,parc,plage,dakar,bangkok")
    noms = ap.parse_args().only.split(",")
    # rapport existant conservé pour les morceaux non retraités
    chemin_rapport = os.path.join(SORTIE, "rapport.json")
    if os.path.exists(chemin_rapport):
        with open(chemin_rapport, encoding="utf-8") as f:
            rapport.update(json.load(f))
    for nom in noms:
        cands = sorted(glob.glob(os.path.join(BUILD, nom, "s*", "audio.flac")))
        if not cands:
            print(f"{nom}: aucun candidat")
            continue
        mes = []
        for c in cands:
            m = mesurer(nom, c)
            print(f"{nom:9s} {os.path.basename(os.path.dirname(c)):12s} {m['score'] * 100:5.1f} % "
                  f"({m['notes'] - m['manquees']}/{m['notes']}) tempo x{1 / m['echelle']:.3f} "
                  f"début {m['decalage']:+.2f}s", flush=True)
            mes.append((m["score"], -abs(m["echelle"] - 1), c, m))
        mes.sort(key=lambda x: x[:2], reverse=True)
        _, _, c, m = mes[0]
        clip = decouper(nom, m)
        wav = os.path.join(SORTIE, f".{nom}.wav")
        sf.write(wav, clip, m["sr"])
        ogg = os.path.join(SORTIE, f"{nom}.ogg")
        subprocess.run(["ffmpeg", "-y", "-loglevel", "error", "-i", wav, "-c:a", "libvorbis", "-q:a", "5", ogg],
                       check=True)
        os.remove(wav)
        rapport[nom] = {"candidat": os.path.relpath(os.path.dirname(c), RACINE),
                        "notes_trouvees": f"{m['notes'] - m['manquees']}/{m['notes']}",
                        "score": round(m["score"], 3), "tempo_reel": round(1 / m["echelle"], 4),
                        "decalage_s": round(m["decalage"], 3), "boucle": nom in BOUCLES,
                        "duree_s": round(len(clip) / m["sr"], 2)}
        print(f"  -> {os.path.relpath(ogg, RACINE)} ({rapport[nom]['duree_s']} s)", flush=True)
    with open(os.path.join(SORTIE, "rapport.json"), "w", encoding="utf-8") as f:
        json.dump(rapport, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
