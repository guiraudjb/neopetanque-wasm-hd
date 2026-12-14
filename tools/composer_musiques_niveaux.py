#!/usr/bin/env python3
"""Musiques originales des niveaux (une par terrain), écrites ici au format tracker du jeu.

Terre battue (village) garde « Sieste sous les platanes ». Les 4 autres terrains ont leur thème :
    parc     Gravier, Lucien  « Allée des marronniers »  Si bémol, swing de kiosque, 100 BPM
    plage    Sable, Kader     « Brise de mer »           la mineur, cadence andalouse, 90 BPM
    dakar    Latérite, Amina  « Terre rouge »            do pentatonique, highlife, 112,5 BPM
    bangkok  Temple, Mei      « Temple d'or »            ré pentatonique, 75 BPM

Chaque thème : mélodie (voix 0, triangle), grille d'accords (une par mesure de 16 lignes), d'où sont
tirées la basse (voix 1) et deux voix d'accompagnement (voix 2 et 3, notes caractéristiques des
accords) selon un motif rythmique propre au style. Le script vérifie que chaque mesure fait 16 lignes
puis écrit/remplace ces entrées dans web/assets/musiques.json (les 5 musiques d'origine ne bougent pas).

    python3 tools/composer_musiques_niveaux.py
"""
import json
import os
import re

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
JSON_MUS = os.path.join(RACINE, "web", "assets", "musiques.json")
MESURE = 16  # lignes par mesure (4/4, une ligne = double-croche)

PC = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}
QUALITES = {"": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10), "m7": (0, 3, 7, 10),
            "maj7": (0, 4, 7, 11), "dim": (0, 3, 6)}


def midi(nom):
    """« Bb4 » -> 70, « F#5 » -> 78."""
    m = re.fullmatch(r"([A-G])(#|b)?(-?\d)", nom)
    alt = {"#": 1, "b": -1, None: 0}[m.group(2)]
    return 12 * (int(m.group(3)) + 1) + PC[m.group(1)] + alt


def accord(sym):
    m = re.fullmatch(r"([A-G])(#|b)?(.*)", sym)
    racine = (PC[m.group(1)] + {"#": 1, "b": -1, None: 0}[m.group(2)]) % 12
    return racine, QUALITES[m.group(3)]


def proche(pc, cible):
    """Hauteur MIDI de classe pc la plus proche de cible."""
    return min((pc + 12 * o for o in range(11)), key=lambda x: abs(x - cible))


# Mélodies : une chaîne par mesure, « note:durée » en lignes, « r » = silence.
COMPOSITIONS = {
    "parc": {
        "titre": "Allée des marronniers", "vitesse": 9, "q": 100, "cle": "Bb",
        "accords": ["Bb", "Gm7", "Cm7", "F7", "Dm7", "G7", "Cm7", "F7",
                    "Ebmaj7", "Ebm", "Dm7", "G7", "Cm7", "F7", "Bb", "F7"],
        "melodie": [
            "D5:4 F5:2 D5:2 Bb4:4 C5:4", "D5:6 Bb4:2 G4:8", "Eb5:4 G5:2 Eb5:2 C5:4 D5:4",
            "Eb5:6 C5:2 A4:4 r:4", "F5:4 A5:4 G5:2 F5:2 D5:4", "F5:4 D5:2 B4:2 D5:4 r:4",
            "Eb5:2 G5:2 Bb5:4 A5:2 G5:2 Eb5:4", "F5:8 Eb5:2 D5:2 C5:4",
            "Bb4:4 Eb5:4 G5:4 D5:4", "Gb5:8 F5:4 Eb5:4", "D5:4 F5:2 A5:2 C6:4 A5:4",
            "G5:6 F5:2 D5:4 B4:4", "C5:4 Eb5:2 G5:2 Bb5:4 G5:4", "A5:4 F5:2 Eb5:2 C5:4 A4:4",
            "Bb4:12 r:4", "C5:4 Eb5:4 D5:4 C5:4",
        ],
        # basse : (ligne, degré : 0 fondamentale / 1 quinte, durée) ; accompagnement : (ligne, durée)
        "basse": [(0, 0, 6), (8, 1, 6)],
        "accomp": [(4, 2), (12, 2)],
        "vol": (116, 112, 82),
    },
    "plage": {
        "titre": "Brise de mer", "vitesse": 10, "q": 90, "cle": "Am",
        "accords": ["Am", "G", "F", "E", "Am", "G", "F", "E",
                    "Dm", "Am", "Dm", "E", "F", "G", "F", "E"],
        "melodie": [
            "E5:6 C5:6 A4:4", "B4:6 D5:6 G5:4", "A5:6 G5:2 F5:4 E5:4",
            "F5:2 E5:2 D5:2 C5:2 B4:4 G#4:4", "A4:6 C5:6 E5:4", "D5:6 B4:6 G5:4",
            "F5:4 A5:4 G5:2 F5:2 E5:4", "E5:12 r:4", "D5:4 F5:4 A5:6 G5:2", "E5:6 C5:2 A4:8",
            "F5:4 E5:2 D5:2 A5:4 F5:4", "G#5:6 F5:2 E5:8", "A5:4 C6:4 A5:2 G5:2 F5:4",
            "G5:4 B5:4 G5:2 F5:2 D5:4", "F5:6 E5:2 D5:2 C5:2 A4:4", "B4:4 G#4:4 E4:8",
        ],
        "basse": [(0, 0, 5), (6, 1, 5), (12, 0, 4)],
        "accomp": [(2, 2), (6, 2), (10, 2), (14, 2)],
        "vol": (114, 110, 80),
    },
    "dakar": {
        "titre": "Terre rouge", "vitesse": 8, "q": 112, "cle": "C",
        "accords": ["C", "F", "G", "F", "C", "F", "G", "C",
                    "Am", "F", "G", "C", "Am", "F", "G", "C"],
        "melodie": [
            "G5:3 E5:3 G5:2 A5:4 G5:4", "C6:3 A5:3 G5:2 A5:8", "G5:3 D5:3 E5:2 G5:4 D5:4",
            "C5:6 A4:2 C5:8", "E5:2 G5:2 A5:2 G5:2 E5:4 D5:4", "C5:2 D5:2 F5:4 A5:4 F5:4",
            "G5:6 A5:2 G5:4 D5:4", "C5:12 r:4", "A5:3 A5:3 G5:2 E5:4 G5:4",
            "A5:3 C6:3 A5:2 G5:8", "G5:3 G5:3 E5:2 D5:4 G5:4", "E5:8 D5:4 C5:4",
            "A4:4 C5:4 E5:4 A5:4", "C6:6 A5:2 F5:8", "G5:4 A5:2 G5:2 D5:4 E5:4", "C5:8 r:8",
        ],
        "basse": [(0, 0, 4), (6, 1, 3), (10, 0, 2), (12, 2, 3)],   # 2 : fondamentale à l'octave
        "accomp": [(3, 1), (7, 1), (11, 1), (15, 1)],
        "vol": (118, 114, 84),
    },
    "bangkok": {
        "titre": "Temple d'or", "vitesse": 12, "q": 75, "cle": "D",
        "accords": ["D", "D", "Bm", "Bm", "G", "G", "A", "A",
                    "D", "D", "Bm", "Bm", "G", "A", "D", "D"],
        "melodie": [
            "A4:4 D5:4 E5:4 F#5:4", "A5:8 F#5:4 E5:4", "D5:4 B4:4 D5:2 E5:2 F#5:4", "B4:12 r:4",
            "D5:4 E5:4 B5:4 A5:4", "B5:2 A5:2 F#5:2 E5:2 D5:8", "E5:4 A5:4 E5:4 F#5:4", "E5:12 r:4",
            "F#5:2 A5:2 B5:2 A5:2 F#5:4 E5:4", "D5:4 E5:2 F#5:2 A5:8", "B5:4 D6:4 B5:4 A5:4",
            "F#5:8 E5:4 D5:4", "B4:4 D5:4 E5:2 D5:2 B4:4", "A4:4 E5:4 F#5:2 E5:2 A4:4",
            "D5:8 F#5:4 E5:4", "D5:12 r:4",
        ],
        "basse": [(0, 0, 8), (8, 1, 8)],
        "accomp": [(0, 8), (8, 8)],
        "vol": (112, 104, 76),
    },
}


def composer(c):
    n = len(c["accords"])
    assert len(c["melodie"]) == n, "une mélodie par mesure"
    v0, v1, v2, v3 = [], [], [], []
    vm, vb, va = c["vol"]
    for b, (txt, sym) in enumerate(zip(c["melodie"], c["accords"])):
        t = b * MESURE
        total = 0
        for tok in txt.split():
            nom, d = tok.split(":")
            d = int(d)
            if nom == "r":
                v0.append([t + total, -1, -1, 0])
            else:
                v0.append([t + total, midi(nom), 0, vm])
            total += d
        assert total == MESURE, f"{c['titre']} mesure {b + 1} : {total} lignes"
        racine, iv = accord(sym)
        fond = proche(racine, 45)                       # basse autour de A2
        for (l, deg, d) in c["basse"]:
            h = fond + (iv[2] if deg == 1 else 12 if deg == 2 else 0)
            v1.append([t + l, h, 1, vb])
            if l + d < MESURE and not any(x[0] == l + d for x in c["basse"]):
                v1.append([t + l + d, -1, -1, 0])
        # accompagnement : tierce et septième (ou quinte) autour de G3-D4
        hautes = [iv[1], iv[3] if len(iv) > 3 else iv[2]]
        h2, h3 = sorted(proche((racine + x) % 12, 60) for x in hautes)
        for (l, d) in c["accomp"]:
            v2.append([t + l, h2, 2, va])
            v3.append([t + l, h3, 2, va])
            if d < MESURE // len(c["accomp"]):
                v2.append([t + l + d, -1, -1, 0])
                v3.append([t + l + d, -1, -1, 0])
    rows = n * MESURE
    # fin de la dernière note de la mélodie : silence explicite pour que la boucle reparte nette
    return {"titre": c["titre"], "vitesse": c["vitesse"], "rows": rows, "boucle": True,
            "voices": [v0, v1, v2, v3]}


def main():
    with open(JSON_MUS, encoding="utf-8") as f:
        data = json.load(f)
    for nom, c in COMPOSITIONS.items():
        data[nom] = composer(c)
        s = data[nom]
        print(f"{nom:8s} « {c['titre']} » {s['rows'] // MESURE} mesures, "
              f"{s['rows'] * s['vitesse'] / 60:.1f} s, {sum(1 for e in s['voices'][0] if e[1] >= 0)} notes")
    with open(JSON_MUS, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))


if __name__ == "__main__":
    main()
