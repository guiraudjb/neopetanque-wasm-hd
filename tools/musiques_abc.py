#!/usr/bin/env python3
"""Convertit les 5 musiques tracker (web/assets/musiques.json) en partitions ABC natives YuE2.

La mélodie (voix 0 du tracker) va dans la voix `Ins` de YuE2, note pour note : même hauteur MIDI,
même attaque, même durée (une note tient jusqu'à l'événement suivant de la voix, comme dans app.js).
La voix `Vocal` reste muette (mode instrumental) et porte seulement les symboles d'accords, tirés de
la basse et des accompagnements du tracker.

Vérification stricte (--verifier, toujours faite avant d'écrire) : la partition est relue avec le
lecteur ABC du dépôt YuE2 (abc_tools.parse_abc) et chaque note de `Ins` est comparée à la voix 0 du
tracker (hauteur, attaque, durée, en lignes). Le moindre écart fait échouer le script.

Usage :
    python3 tools/musiques_abc.py                    # écrit assets/musiques_abc/<nom>.abc
    python3 tools/musiques_abc.py --abc-tools DIR    # dossier contenant abc_tools.py (YuE2)
"""
import argparse
import json
import os
import sys
from fractions import Fraction

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
JSON_MUS = os.path.join(RACINE, "web", "assets", "musiques.json")
SORTIE = os.path.join(RACINE, "assets", "musiques_abc")
ABC_TOOLS_DEFAUT = "/home/adm1/aitools/YuE/skills/yue2-music/scripts"

# Lecture rythmique de chaque morceau.
#   unites : unités L:1/32 par ligne du tracker ; mesure : lignes par mesure ; q : noire/min
#   Le tempo réel du jeu est vitesse/60 s par ligne :
#     provence  6 -> 100 ms/ligne, 1 ligne = double-croche, noire = 400 ms  -> 150 BPM, 3/4
#     sieste   10 -> 167 ms/ligne, 1 ligne = double-croche, noire = 667 ms  ->  90 BPM, 4/4
#     fin       5 ->  83 ms/ligne, 1 ligne = triple-croche, noire = 667 ms  ->  90 BPM, 4/4
#     intro     4 ->  67 ms/ligne, 1 ligne = triple-croche, noire = 533 ms  -> 112,5 BPM (arrondi 112)
#     titre     4 ->  67 ms/ligne, idem                                     -> 112 BPM
#   Accords : (ligne de début, symbole natif YuE2), relevés sur basse + voix 2/3.
MORCEAUX = {
    "provence": {
        "metre": "3/4", "unites": 2, "mesure": 12, "q": 150, "cle": "G",
        "sections": [(0, "verse"), (96, "verse"), (192, "chorus"), (288, "outro")],
        "accords": [  # une par mesure (basse alternée fondamentale / quinte)
            "G", "G/D", "D7", "D7/A", "D7", "D7/A", "G", "G/D",
            "G", "G7/D", "C", "C/G", "G", "D7/A", "G", "G/D",
            "C", "C/G", "G", "G/D", "D7", "D7/A", "G", "G/D",
            "C", "Cm/G", "G", "E7/B", "Am", "D7/A", "G", "G/D",
        ],
    },
    "sieste": {
        "metre": "4/4", "unites": 2, "mesure": 16, "q": 90, "cle": "F",
        "sections": [(0, "verse"), (64, "verse"), (128, "chorus"), (192, "outro")],
        "accords": [
            "F", "Dm", "Bb", "C", "F", "Am", "Bb", "C7",
            "Dm", "Am", "Bb", "F", "Gm", "C", "F", "F",
        ],
    },
    "fin": {
        "metre": "4/4", "unites": 1, "mesure": 32, "q": 90, "cle": "G",
        "sections": [(0, "outro")],
        "accords_lignes": [(0, "G"), (8, "G/D"), (16, "C"), (24, "C/G"),
                           (32, "D7"), (40, "D7/A"), (48, "G")],
    },
    "intro": {
        "metre": "4/4", "unites": 1, "mesure": 32, "q": 112, "cle": "D",
        "sections": [(0, "intro")],
        "accords_lignes": [(0, "D"), (8, "D/A"), (16, "G"), (24, "G/D"),
                           (32, "A7"), (40, "A7/E"), (48, "D")],
    },
    "titre": {
        "metre": "4/4", "unites": 1, "mesure": 32, "q": 112, "cle": "D",
        "sections": [(0, "verse"), (128, "chorus")],
        "accords_demi": [  # un accord toutes les 16 lignes (demi-mesure)
            "D", "A", "Bm", "G", "D", "A", "G", "A",
            "Bm", "G", "D", "A", "G", "A", "D", "D",
        ],
    },
}

# Musiques des niveaux, composées dans tools/composer_musiques_niveaux.py (4/4, ligne = double-croche).
sys.path.insert(0, ICI)
from composer_musiques_niveaux import COMPOSITIONS  # noqa: E402
for _nom, _c in COMPOSITIONS.items():
    MORCEAUX[_nom] = {"metre": "4/4", "unites": 2, "mesure": 16, "q": _c["q"], "cle": _c["cle"],
                      "sections": [(0, "verse"), (8 * 16, "chorus")], "accords": _c["accords"]}

# Variantes d'écriture (même musique, notation différente) pour aider YuE2 sur les passages rapides :
# « intro-225 » écrit les triples-croches à 112 BPM en doubles-croches à 225 BPM (rythme entendu identique).
VARIANTES = {
    "intro-225": ("intro", {"unites": 2, "mesure": 16, "q": 225}),
}
VARIANTES_DIR = os.path.join(RACINE, "build", "musiques_abc_variantes")

DUREES_NATIVES = (48, 32, 24, 16, 12, 8, 6, 4, 3, 2, 1)
DIESES = {"G": ["F"], "D": ["F", "C"], "F": [], "Bb": [], "C": [], "Am": []}
BEMOLS = {"G": [], "D": [], "F": ["B"], "Bb": ["B", "E"], "C": [], "Am": []}
# Orthographe des 12 demi-tons : (lettre, altération absolue -1/0/+1)
ORTHO_DIESE = [("C", 0), ("C", 1), ("D", 0), ("E", -1), ("E", 0), ("F", 0),
               ("F", 1), ("G", 0), ("G", 1), ("A", 0), ("B", -1), ("B", 0)]
ORTHO_BEMOL = [("C", 0), ("D", -1), ("D", 0), ("E", -1), ("E", 0), ("F", 0),
               ("G", -1), ("G", 0), ("A", -1), ("A", 0), ("B", -1), ("B", 0)]


def decouper(n):
    """Durée n (unités) -> liste de durées natives dont la somme vaut n."""
    out = []
    while n > 0:
        d = next(x for x in DUREES_NATIVES if x <= n)
        out.append(d)
        n -= d
    return out


def accords_par_ligne(nom, conf, rows):
    if "accords" in conf:
        return {i * conf["mesure"]: a for i, a in enumerate(conf["accords"])}
    if "accords_demi" in conf:
        return {i * 16: a for i, a in enumerate(conf["accords_demi"])}
    return dict(conf["accords_lignes"])


def evenements(song):
    """Voix 0 -> [(ligne, durée en lignes, midi ou None pour silence)] couvrant 0..rows."""
    evs = song["voices"][0]
    out = []
    t = 0
    for i, e in enumerate(evs):
        if e[0] > t:
            out.append((t, e[0] - t, None))
        fin = evs[i + 1][0] if i + 1 < len(evs) else song["rows"]
        out.append((e[0], fin - e[0], e[1] if e[1] >= 0 else None))
        t = fin
    if t < song["rows"]:
        out.append((t, song["rows"] - t, None))
    return [x for x in out if x[1] > 0]


class Ecrivain:
    """Écrit une voix ABC mesure par mesure, en gérant les altérations (valables par lettre, toutes
    octaves confondues, jusqu'à la barre : convention native YuE2)."""

    def __init__(self, cle):
        self.armure = {l: (1 if l in DIESES[cle] else -1 if l in BEMOLS[cle] else 0) for l in "CDEFGAB"}
        self.ortho = ORTHO_BEMOL if BEMOLS[cle] else ORTHO_DIESE
        self.etat = {}

    def barre(self):
        self.etat = {}

    def note(self, midi):
        lettre, alt = self.ortho[midi % 12]
        octave = (midi - (alt)) // 12 - 1  # octave de la lettre écrite
        courant = self.etat.get(lettre, self.armure[lettre])
        prefixe = ""
        if alt != courant:
            prefixe = {1: "^", -1: "_", 0: "="}[alt]
            self.etat[lettre] = alt
        if octave >= 5:
            txt = lettre.lower() + "'" * (octave - 5)
        else:
            txt = lettre + "," * (4 - octave)
        return prefixe + txt


def voix_ins(song, conf):
    """Lignes ABC (une chaîne par mesure) de la mélodie."""
    u, M = conf["unites"], conf["mesure"]
    ecr = Ecrivain(conf["cle"])
    mesures = [[] for _ in range(song["rows"] // M)]
    for (t, d, midi) in evenements(song):
        # découpe aux barres de mesure (liaisons pour une note tenue)
        while d > 0:
            m = t // M
            reste = (m + 1) * M - t
            part = min(d, reste)
            morceaux = decouper(part * u)
            for k, dd in enumerate(morceaux):
                if midi is None:
                    mesures[m].append(f"z{dd if dd > 1 else ''}")
                else:
                    tok = ecr.note(midi) + (str(dd) if dd > 1 else "")
                    lie = (k < len(morceaux) - 1) or (d - part > 0)
                    mesures[m].append(tok + ("-" if lie else ""))
            t += part
            d -= part
            if t % M == 0:
                ecr.barre()
    return ["".join(x) for x in mesures]


def voix_vocal(song, conf):
    """Voix muette portant les accords : silences coupés à chaque changement d'accord."""
    u, M = conf["unites"], conf["mesure"]
    acc = accords_par_ligne(None, conf, song["rows"])
    debuts = sorted(acc)
    mesures = []
    for m in range(song["rows"] // M):
        a, b = m * M, (m + 1) * M
        coupes = sorted({a, b} | {x for x in debuts if a < x < b})
        s = ""
        for x, y in zip(coupes, coupes[1:]):
            if x in acc:
                s += f'"{acc[x]}"'
            s += "".join(f"z{dd if dd > 1 else ''}" for dd in decouper((y - x) * u))
        mesures.append(s)
    return mesures


def partition(nom, song, conf=None):
    conf = conf or MORCEAUX[nom]
    ins, voc = voix_ins(song, conf), voix_vocal(song, conf)
    M = conf["mesure"]
    tete = [
        "X:1", "T:", f"M:{conf['metre']}", "L:1/32", f"Q:1/4={conf['q']}",
        'V: Vocal clef=treble name="Vocal Melody" snm="Vocal"',
        'V: Ins clef=treble name="Ins Melody" snm="Inst."',
        f"K:{conf['cle']}",
    ]
    corps = []
    bornes = [s // M for s, _ in conf["sections"]] + [len(ins)]
    for (deb, sec), m0, m1 in zip(conf["sections"], bornes, bornes[1:]):
        corps.append(f"% {sec}")
        for g in range(m0, m1, 4):  # groupes de 4 mesures max, comme l'exporteur natif
            h = min(g + 4, m1)
            corps.append("V: Vocal")
            corps.append("|".join(voc[g:h]) + "|")
            corps.append("V: Ins")
            corps.append("|".join(ins[g:h]) + "|")
    return "\n".join(tete + corps) + "\n"


def verifier(nom, song, texte, abc_tools_dir, conf=None):
    """Relit l'ABC avec le lecteur YuE2 et compare chaque note à la voix 0 du tracker."""
    sys.path.insert(0, abc_tools_dir)
    from abc_tools import parse_abc  # noqa: E402  (bibliothèque standard seule)
    conf = conf or MORCEAUX[nom]
    sc = parse_abc(texte)
    ligne = Fraction(conf["unites"], 8)  # durée d'une ligne en noires (L:1/32 -> 1/8 de noire)
    attendu = [(Fraction(t) * ligne, Fraction(d) * ligne, m) for t, d, m in evenements(song) if m is not None]
    # notes fusionnées (liaisons résolues) : [attaque, midi, durée], en noires
    obtenu = [(Fraction(o), Fraction(d), p) for o, p, d in sc.voices["Ins"].notes]
    if obtenu != attendu:
        for i, (a, b) in enumerate(zip(attendu, obtenu)):
            if a != b:
                raise SystemExit(f"[{nom}] écart note {i}: tracker {a} / ABC {b}")
        raise SystemExit(f"[{nom}] nombre de notes : tracker {len(attendu)} / ABC {len(obtenu)}")
    if sc.voices["Vocal"].notes:
        raise SystemExit(f"[{nom}] la voix Vocal contient des notes (mode instrumental)")
    if sc.bpm != conf["q"]:
        raise SystemExit(f"[{nom}] tempo lu {sc.bpm}")
    duree = Fraction(song["rows"]) * ligne
    return len(obtenu), duree


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--abc-tools", default=os.environ.get("YUE2_ABC_TOOLS", ABC_TOOLS_DEFAUT))
    ap.add_argument("--sortie", default=SORTIE)
    args = ap.parse_args()
    with open(JSON_MUS, encoding="utf-8") as f:
        data = json.load(f)
    os.makedirs(args.sortie, exist_ok=True)
    for nom, song in data.items():
        texte = partition(nom, song)
        n, duree = verifier(nom, song, texte, args.abc_tools)
        chemin = os.path.join(args.sortie, f"{nom}.abc")
        with open(chemin, "w", encoding="utf-8") as f:
            f.write(texte)
        sec = float(duree) * 60 / MORCEAUX[nom]["q"]
        print(f"{nom:9s} {n:3d} notes identiques au tracker, {float(duree):.0f} noires, {sec:.1f} s -> {chemin}")
    os.makedirs(VARIANTES_DIR, exist_ok=True)
    for var, (nom, change) in VARIANTES.items():
        conf = {**MORCEAUX[nom], **change}
        texte = partition(nom, data[nom], conf)
        n, duree = verifier(nom, data[nom], texte, args.abc_tools, conf)
        chemin = os.path.join(VARIANTES_DIR, f"{var}.abc")
        with open(chemin, "w", encoding="utf-8") as f:
            f.write(texte)
        print(f"{var:9s} {n:3d} notes identiques au tracker, {float(duree) * 60 / conf['q']:.1f} s -> {chemin}")


if __name__ == "__main__":
    main()
