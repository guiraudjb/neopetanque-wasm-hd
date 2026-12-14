#!/usr/bin/env python3
"""Contrôle objectif : la mélodie du tracker est-elle bien jouée dans un rendu audio ?

Pour chaque note de la voix 0 du tracker (hauteur, attaque, durée), on mesure dans l'audio la saillance
harmonique de cette hauteur (somme pondérée des harmoniques 1..5 sur un spectre à haute résolution — fenêtre de
170 ms, ou 85 ms pour les notes de moins de 200 ms —
moyennée sur la durée de la note) et on la compare aux demi-tons voisins (±1, ±2). Une note est
« trouvée » si sa hauteur l'emporte sur ses 4 voisines. Un décalage global (début du rendu) et un
facteur de tempo sont recherchés pour maximiser le score, puis rapportés.

Repère : un rendu sans rapport avec la mélodie tourne autour de 20-30 % ; une mélodie suivie fidèlement
dépasse nettement 70 %. Les notes manquées sont listées (temps, note attendue, note dominante).

Dépendances : numpy, soundfile (présents dans le venv YuE2).
    python tools/verif_melodie_audio.py intro build/yue2_musiques/intro/s754066351/audio.flac
"""
import json
import os
import sys

import numpy as np
import soundfile as sf

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
NOMS = ["C", "C#", "D", "Eb", "E", "F", "F#", "G", "Ab", "A", "Bb", "B"]


def nn(m):
    return f"{NOMS[m % 12]}{m // 12 - 1}"


def notes_tracker(nom):
    with open(os.path.join(RACINE, "web", "assets", "musiques.json"), encoding="utf-8") as f:
        song = json.load(f)[nom]
    ligne = song["vitesse"] / 60.0
    evs = song["voices"][0]
    out = []
    for i, e in enumerate(evs):
        if e[1] < 0:
            continue
        fin = evs[i + 1][0] if i + 1 < len(evs) else song["rows"]
        out.append((e[0] * ligne, (fin - e[0]) * ligne, e[1]))
    return out, song["rows"] * ligne


COURTE_S = 0.20   # notes plus brèves : fenêtre courte (85 ms) au lieu de 170 ms


def spectre(audio, sr, hop=480):
    """Deux résolutions, mêmes trames : {"long": 8192 points, "court": 4096 points}."""
    S, df = {}, {}
    for cle, nfft in (("long", 8192), ("court", 4096)):
        S[cle], dt, df[cle] = _spectre(audio, sr, hop, nfft)
    return S, dt, df


def _spectre(audio, sr, hop, nfft):
    x = audio.mean(axis=1) if audio.ndim == 2 else audio
    x = np.pad(x, (nfft // 2, nfft // 2))
    win = np.hanning(nfft).astype(np.float32)
    n = 1 + (len(x) - nfft) // hop
    S = np.empty((n, nfft // 2 + 1), dtype=np.float32)
    for i in range(n):
        S[i] = np.abs(np.fft.rfft(x[i * hop:i * hop + nfft] * win))
    S = np.log1p(S / (S.max() + 1e-9) * 1000)
    return S, hop / sr, sr / nfft


def saillance(S, df, midi):
    f0 = 440.0 * 2 ** ((midi - 69) / 12)
    tot = 0.0
    for h in range(1, 6):
        b = int(round(h * f0 / df))
        if b + 1 >= S.shape[1]:
            break
        tot = tot + S[:, b - 1:b + 2].max(axis=1) / h
    return tot


def evaluer(notes, S, dt, df, decal, echelle, cache):
    trouvees, rates = 0, []
    for (t, d, m) in notes:
        a = int(round((decal + t * echelle) / dt))
        b = int(round((decal + (t + d) * echelle) / dt))
        a, b = a + max(1, (b - a) // 6), max(a + 1, b)   # on saute l'attaque (transitoire)
        res = "court" if d * echelle < COURTE_S else "long"
        if b > S[res].shape[0] or a < 0:
            rates.append((t, m, None))
            continue
        sal = {}
        for k in (-2, -1, 0, 1, 2):
            if (res, m + k) not in cache:
                cache[res, m + k] = saillance(S[res], df[res], m + k)
            sal[k] = float(cache[res, m + k][a:b].mean())
        if sal[0] > max(sal[k] for k in (-2, -1, 1, 2)):
            trouvees += 1
        else:
            rates.append((t, m, m + max(sal, key=sal.get)))
    return trouvees / len(notes), rates


def main():
    nom, chemin = sys.argv[1], sys.argv[2]
    notes, duree = notes_tracker(nom)
    audio, sr = sf.read(chemin, dtype="float32")
    S, dt, df = spectre(audio, sr)
    cache = {}
    meilleur = (-1, 0, 1, [])
    for echelle in np.arange(0.80, 1.2001, 0.005):
        for decal in np.arange(-0.3, 1.5001, 0.02):
            sc, rates = evaluer(notes, S, dt, df, decal, echelle, cache)
            # à score égal, le tempo le plus proche de celui de la partition
            if (sc, -abs(echelle - 1)) > (meilleur[0], -abs(meilleur[2] - 1)):
                meilleur = (sc, decal, echelle, rates)
    sc, decal, echelle, rates = meilleur
    # référence « hasard » : même mesure avec la mélodie décalée d'un ton entier
    hasard = np.mean([evaluer([(t, d, m + k) for t, d, m in notes], S, dt, df, decal, echelle, cache)[0]
                      for k in (-5, 3, 6)])
    print(f"{nom}: {sc * 100:.0f} % des {len(notes)} notes trouvées "
          f"(témoin transposé : {hasard * 100:.0f} %) | début {decal:+.2f} s, tempo x{1 / echelle:.3f} "
          f"| audio {len(audio) / sr:.1f} s pour {duree * echelle:.1f} s de partition")
    for t, m, vu in rates[:12]:
        print(f"   manquée t={t:5.2f}s attendu {nn(m):4s} entendu {nn(vu) if vu is not None else 'hors audio'}")
    print(json.dumps({"nom": nom, "score": round(sc, 3), "temoin": round(float(hasard), 3),
                      "decalage_s": round(float(decal), 3), "tempo": round(float(1 / echelle), 4),
                      "manquees": len(rates), "notes": len(notes)}))


if __name__ == "__main__":
    main()
