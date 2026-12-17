#!/usr/bin/env python3
"""Musiques originales des 115 pays du World Tour, composées ici au format tracker du jeu.

Sans IA : chaque pays reçoit une mélodie construite par règles (forme A A' B A', motifs rythmiques
répétés, notes d'accord sur les temps forts, mouvement conjoint entre deux, cadences), une grille
d'accords, une basse et deux voix d'accompagnement. La couleur vient d'une « famille » musicale
(mesure, gamme, grilles, cellules rythmiques, motifs de basse et d'accompagnement) et du pays
(tonalité, tempo, graine de la mélodie). YuE2 orchestre ensuite la mélodie note pour note avec
les instruments décrits pour le pays (tools/gen_musiques_pays_yue2.py).

Sorties :
    web/assets/wt/musiques/pistes.json      tracker des 115 pays (chargé seulement en World Tour)
    assets/musiques_abc_pays/pNNN.abc       partitions YuE2, relues et comparées note pour note

    python3 tools/composer_musiques_pays.py [--only 75,1] [--abc-tools DIR]
"""
import argparse
import hashlib
import json
import os
import random
import sys

ICI = os.path.dirname(os.path.abspath(__file__))
RACINE = os.path.dirname(ICI)
sys.path.insert(0, ICI)
import musiques_abc as MA  # noqa: E402

DONNEES_WT = os.path.join(RACINE, "assets", "world_tour_115.json")
SORTIE_JSON = os.path.join(RACINE, "web", "assets", "wt", "musiques", "pistes.json")
SORTIE_ABC = os.path.join(RACINE, "assets", "musiques_abc_pays")
DUREE_VISEE_S = 36.0

NOTES_D = ["C", "C#", "D", "D#", "E", "F", "F#", "G", "G#", "A", "A#", "B"]
NOTES_B = ["C", "Db", "D", "Eb", "E", "F", "Gb", "G", "Ab", "A", "Bb", "B"]
TONIQUE = {"C": 0, "G": 7, "D": 2, "A": 9, "E": 4, "F": 5, "Bb": 10, "Eb": 3,
           "Am": 9, "Em": 4, "Bm": 11, "Dm": 2, "Gm": 7, "Cm": 0}
CLES_BEMOL = {"F", "Bb", "Eb", "Dm", "Gm", "Cm"}
# armures pour l'écrivain ABC (musiques_abc ne connaît que les clés de ses 9 morceaux)
MA.DIESES.update({"A": ["F", "C", "G"], "E": ["F", "C", "G", "D"], "Em": ["F"], "Bm": ["F", "C"],
                  "Dm": [], "Gm": [], "Cm": [], "Eb": []})
MA.BEMOLS.update({"A": [], "E": [], "Em": [], "Bm": [], "Dm": ["B"], "Gm": ["B", "E"],
                  "Cm": ["B", "E", "A"], "Eb": ["B", "E", "A"]})

MAJ = [0, 2, 4, 5, 7, 9, 11]
MIN = [0, 2, 3, 5, 7, 8, 10]           # mineur naturel
HARM = [0, 2, 3, 5, 7, 8, 11]          # mineur harmonique
DOR = [0, 2, 3, 5, 7, 9, 10]
MIXO = [0, 2, 4, 5, 7, 9, 10]
HIJAZ = [0, 1, 4, 5, 7, 8, 10]         # phrygien dominant
PENTA_MAJ = [0, 2, 4, 7, 9]
PENTA_MIN = [0, 3, 5, 7, 10]
IN_SEN = [0, 1, 5, 7, 10]              # gamme japonaise in
PELOG = [0, 1, 3, 7, 8]

# Accords : (décalage depuis la tonique, qualité)
I, IV, V, V7 = (0, ""), (5, ""), (7, ""), (7, "7")
i_, iv_, v_ = (0, "m"), (5, "m"), (7, "m")
ii, iii, vi = (2, "m"), (4, "m"), (9, "m")
bVI, bVII, bIII, bII = (8, ""), (10, ""), (3, ""), (1, "")
II7 = (2, "7")

# Familles : mesure (lignes de double-croche), gamme, grilles de 4 mesures (A1 : demi-cadence,
# A2 : cadence parfaite, B : pont), cellules rythmiques (durées en lignes), basse (ligne, degré :
# 0 fondamentale, 1 quinte, 2 octave ; durée), accompagnement (ligne, durée), ambitus.
F44 = 16
FAMILLES = {
    "oompah": dict(metre="4/4", mesure=16, gamme=MAJ, A1=[I, IV, I, V7], A2=[I, IV, V7, I], B=[IV, I, II7, V7],
                   cellules=[[4, 2, 2, 4, 4], [2, 2, 2, 2, 4, 4], [4, 4, 4, 4], [6, 2, 4, 4]],
                   basse=[(0, 0, 4), (8, 1, 4)], accomp=[(4, 2), (12, 2)]),
    "valse": dict(metre="3/4", mesure=12, gamme=MAJ, A1=[I, I, V7, V7], A2=[I, IV, V7, I], B=[IV, I, II7, V7],
                  cellules=[[4, 4, 4], [8, 4], [2, 2, 4, 4], [4, 2, 2, 4]],
                  basse=[(0, 0, 4)], accomp=[(4, 2), (8, 2)]),
    "musette": dict(metre="3/4", mesure=12, gamme=HARM, A1=[i_, i_, V7, V7], A2=[i_, iv_, V7, i_], B=[iv_, i_, V7, V7],
                    cellules=[[2, 2, 2, 2, 4], [4, 4, 4], [6, 2, 4], [2, 2, 4, 4]],
                    basse=[(0, 0, 4)], accomp=[(4, 2), (8, 2)]),
    "mazurka": dict(metre="3/4", mesure=12, gamme=MIN, A1=[i_, iv_, V7, i_], A2=[i_, iv_, V7, i_], B=[bIII, bVII, iv_, V7],
                    cellules=[[3, 1, 4, 4], [2, 2, 8], [4, 6, 2], [3, 1, 2, 2, 4]],
                    basse=[(0, 0, 4)], accomp=[(4, 2), (8, 2)]),
    "jig": dict(metre="6/8", mesure=12, gamme=MAJ, A1=[I, IV, I, V], A2=[I, IV, V, I], B=[vi, IV, I, V],
                cellules=[[2, 2, 2, 2, 2, 2], [4, 2, 4, 2], [2, 2, 2, 6], [4, 2, 2, 2, 2]],
                basse=[(0, 0, 6), (6, 1, 6)], accomp=[(2, 2), (8, 2)]),
    "jig_dor": dict(metre="6/8", mesure=12, gamme=DOR, A1=[i_, bVII, i_, bVII], A2=[i_, bVII, IV, i_], B=[bIII, bVII, IV, bVII],
                    cellules=[[2, 2, 2, 2, 2, 2], [4, 2, 4, 2], [2, 2, 2, 6], [4, 2, 2, 2, 2]],
                    basse=[(0, 0, 6), (6, 1, 6)], accomp=[(2, 2), (8, 2)]),
    "ballade": dict(metre="4/4", mesure=16, gamme=MAJ, A1=[I, vi, IV, V], A2=[I, vi, V, I], B=[IV, I, ii, V],
                    cellules=[[4, 4, 8], [6, 2, 4, 4], [4, 4, 4, 4], [8, 4, 4]],
                    basse=[(0, 0, 8), (8, 1, 8)], accomp=[(0, 8), (8, 8)]),
    "nordique": dict(metre="3/4", mesure=12, gamme=MIN, A1=[i_, iv_, i_, v_], A2=[i_, bVI, v_, i_], B=[bIII, bVII, iv_, v_],
                     cellules=[[4, 4, 4], [6, 2, 4], [8, 4], [2, 2, 4, 4]],
                     basse=[(0, 0, 12)], accomp=[(4, 2), (8, 2)]),
    "slave": dict(metre="4/4", mesure=16, gamme=HARM, A1=[i_, iv_, V7, i_], A2=[i_, iv_, V7, i_], B=[bIII, bVII, iv_, V7],
                  cellules=[[2, 2, 2, 2, 4, 4], [4, 4, 4, 4], [2, 2, 4, 2, 2, 4], [8, 4, 4]],
                  basse=[(0, 0, 4), (8, 1, 4)], accomp=[(4, 2), (12, 2)]),
    "balkan": dict(metre="4/4", mesure=16, gamme=HIJAZ, A1=[I, iv_, I, bVII], A2=[I, iv_, bII, I], B=[iv_, bVII, bIII, bII],
                   cellules=[[3, 3, 2, 4, 4], [2, 2, 2, 2, 2, 2, 4], [3, 3, 2, 8], [4, 2, 2, 4, 4]],
                   basse=[(0, 0, 3), (6, 1, 2), (8, 0, 4), (12, 1, 4)], accomp=[(3, 1), (6, 2), (11, 1), (14, 2)]),
    "flamenco": dict(metre="4/4", mesure=16, gamme=HIJAZ, A1=[iv_, bIII, bII, I], A2=[iv_, bIII, bII, I], B=[bVI, bIII, iv_, I],
                     cellules=[[3, 3, 2, 4, 4], [2, 2, 2, 2, 8], [4, 4, 4, 4], [6, 2, 8]],
                     basse=[(0, 0, 6), (6, 1, 6), (12, 0, 4)], accomp=[(2, 2), (6, 2), (10, 2), (14, 2)]),
    "tarentelle": dict(metre="6/8", mesure=12, gamme=HARM, A1=[i_, iv_, V7, i_], A2=[i_, iv_, V7, i_], B=[bIII, bVI, iv_, V7],
                       cellules=[[2, 2, 2, 2, 2, 2], [4, 2, 4, 2], [2, 2, 2, 6], [6, 6]],
                       basse=[(0, 0, 6), (6, 1, 6)], accomp=[(2, 2), (4, 2), (8, 2), (10, 2)]),
    "fado": dict(metre="4/4", mesure=16, gamme=HARM, A1=[i_, iv_, V7, i_], A2=[i_, iv_, V7, i_], B=[bVI, bIII, iv_, V7],
                 cellules=[[4, 4, 8], [6, 2, 4, 4], [2, 2, 4, 8], [8, 8]],
                 basse=[(0, 0, 8), (8, 1, 8)], accomp=[(2, 2), (6, 2), (10, 2), (14, 2)]),
    "maghreb": dict(metre="4/4", mesure=16, gamme=HIJAZ, A1=[I, iv_, I, bVII], A2=[I, bVII, bII, I], B=[iv_, I, bVII, I],
                    cellules=[[3, 1, 2, 2, 4, 4], [4, 2, 2, 8], [2, 2, 2, 2, 4, 4], [6, 2, 4, 4]],
                    basse=[(0, 0, 3), (3, 0, 3), (8, 1, 4)], accomp=[(6, 2), (12, 2)]),
    "levant": dict(metre="4/4", mesure=16, gamme=HARM, A1=[i_, iv_, V7, i_], A2=[i_, bVI, V7, i_], B=[iv_, i_, bVII, V7],
                   cellules=[[4, 2, 2, 4, 4], [2, 2, 4, 8], [3, 1, 4, 4, 4], [8, 4, 4]],
                   basse=[(0, 0, 3), (3, 0, 3), (8, 1, 4)], accomp=[(6, 2), (12, 2)]),
    "highlife": dict(metre="4/4", mesure=16, gamme=MAJ, A1=[I, IV, V, IV], A2=[I, IV, V, I], B=[vi, IV, V, I],
                     cellules=[[3, 3, 2, 4, 4], [2, 2, 2, 2, 8], [3, 3, 2, 8], [4, 4, 2, 2, 4]],
                     basse=[(0, 0, 4), (6, 1, 3), (10, 0, 2), (12, 2, 3)], accomp=[(3, 1), (7, 1), (11, 1), (15, 1)]),
    "soukous": dict(metre="4/4", mesure=16, gamme=MAJ, A1=[I, IV, I, V], A2=[I, IV, V, I], B=[IV, V, IV, V],
                    cellules=[[2, 2, 2, 2, 2, 2, 4], [3, 3, 2, 4, 4], [2, 2, 4, 2, 2, 4], [4, 4, 8]],
                    basse=[(0, 0, 3), (3, 0, 3), (8, 1, 3), (11, 2, 3)], accomp=[(2, 1), (6, 1), (10, 1), (14, 1)]),
    "sahel": dict(metre="4/4", mesure=16, gamme=PENTA_MIN, A1=[i_, i_, iv_, i_], A2=[i_, bVII, iv_, i_], B=[iv_, iv_, bVII, i_],
                  cellules=[[3, 3, 2, 4, 4], [2, 2, 4, 8], [4, 2, 2, 4, 4], [6, 2, 8]],
                  basse=[(0, 0, 3), (3, 0, 3), (6, 0, 2), (8, 1, 4)], accomp=[(4, 2), (12, 2)]),
    "sega": dict(metre="6/8", mesure=12, gamme=MAJ, A1=[I, IV, V, I], A2=[I, IV, V, I], B=[IV, I, V, I],
                 cellules=[[2, 2, 2, 2, 2, 2], [4, 2, 4, 2], [2, 2, 2, 6], [3, 3, 6]],
                 basse=[(0, 0, 4), (6, 1, 4)], accomp=[(2, 2), (4, 2), (8, 2), (10, 2)]),
    "penta_est": dict(metre="4/4", mesure=16, gamme=PENTA_MAJ, A1=[I, vi, I, V], A2=[I, vi, V, I], B=[vi, IV, I, V],
                      cellules=[[4, 4, 8], [2, 2, 4, 8], [4, 2, 2, 4, 4], [8, 4, 4]],
                      basse=[(0, 0, 8), (8, 1, 8)], accomp=[(0, 8), (8, 8)]),
    "japon": dict(metre="4/4", mesure=16, gamme=IN_SEN, A1=[i_, i_, iv_, i_], A2=[i_, bVI, iv_, i_], B=[iv_, iv_, bVI, i_],
                  cellules=[[4, 4, 8], [8, 4, 4], [2, 2, 4, 8], [12, 4]],
                  basse=[(0, 0, 16)], accomp=[(0, 8), (8, 8)]),
    "steppe": dict(metre="6/8", mesure=12, gamme=PENTA_MIN, A1=[i_, i_, bVII, i_], A2=[i_, iv_, bVII, i_], B=[bIII, bVII, iv_, i_],
                   cellules=[[2, 2, 2, 2, 2, 2], [3, 1, 2, 3, 1, 2], [4, 2, 6], [2, 2, 2, 6]],
                   basse=[(0, 0, 6), (6, 1, 6)], accomp=[(2, 2), (8, 2)]),
    "gamelan": dict(metre="4/4", mesure=16, gamme=PELOG, A1=[i_, i_, i_, i_], A2=[i_, bVI, i_, i_], B=[bVI, bVI, i_, i_],
                    cellules=[[2, 2, 2, 2, 2, 2, 4], [4, 4, 4, 4], [2, 2, 4, 4, 4], [4, 4, 8]],
                    basse=[(0, 0, 8), (8, 1, 8)], accomp=[(4, 2), (12, 2)]),
    "raga": dict(metre="4/4", mesure=16, gamme=MIXO, A1=[I, I, bVII, I], A2=[I, IV, bVII, I], B=[IV, IV, bVII, I],
                 cellules=[[2, 2, 2, 2, 4, 4], [4, 2, 2, 8], [3, 3, 2, 4, 4], [8, 8]],
                 basse=[(0, 0, 8), (8, 1, 8)], accomp=[(0, 16)]),
    "son": dict(metre="4/4", mesure=16, gamme=MAJ, A1=[I, IV, V7, IV], A2=[I, IV, V7, I], B=[ii, V7, I, V7],
                cellules=[[3, 3, 4, 2, 4], [2, 2, 2, 2, 8], [3, 3, 2, 4, 4], [4, 4, 4, 4]],
                basse=[(3, 0, 5), (8, 1, 4), (12, 0, 4)], accomp=[(2, 1), (6, 1), (10, 1), (14, 1)]),
    "son_min": dict(metre="4/4", mesure=16, gamme=HARM, A1=[i_, iv_, V7, i_], A2=[i_, iv_, V7, i_], B=[bVI, bIII, iv_, V7],
                    cellules=[[3, 3, 4, 2, 4], [2, 2, 2, 2, 8], [3, 3, 2, 4, 4], [4, 4, 4, 4]],
                    basse=[(3, 0, 5), (8, 1, 4), (12, 0, 4)], accomp=[(2, 1), (6, 1), (10, 1), (14, 1)]),
    "ranchera": dict(metre="3/4", mesure=12, gamme=MAJ, A1=[I, I, V7, V7], A2=[I, IV, V7, I], B=[IV, I, V7, I],
                     cellules=[[4, 4, 4], [6, 2, 4], [8, 4], [2, 2, 4, 4]],
                     basse=[(0, 0, 4)], accomp=[(4, 2), (8, 2)]),
    "andes": dict(metre="4/4", mesure=16, gamme=PENTA_MIN, A1=[i_, bIII, bVII, i_], A2=[i_, bIII, v_, i_], B=[bIII, bVII, bIII, v_],
                  cellules=[[2, 2, 4, 4, 4], [3, 1, 4, 8], [2, 2, 2, 2, 8], [4, 4, 8]],
                  basse=[(0, 0, 4), (8, 1, 4)], accomp=[(4, 2), (12, 2)]),
    "tango": dict(metre="4/4", mesure=16, gamme=HARM, A1=[i_, iv_, V7, i_], A2=[i_, iv_, V7, i_], B=[bVI, iv_, II7, V7],
                  cellules=[[3, 3, 2, 8], [2, 2, 2, 2, 4, 4], [4, 4, 4, 4], [6, 2, 8]],
                  basse=[(0, 0, 3), (3, 1, 3), (8, 0, 4), (12, 1, 4)], accomp=[(0, 2), (4, 2), (8, 2), (12, 2)]),
    "samba": dict(metre="4/4", mesure=16, gamme=MAJ, A1=[I, vi, ii, V7], A2=[I, vi, V7, I], B=[IV, iii, ii, V7],
                  cellules=[[3, 3, 2, 3, 3, 2], [2, 2, 2, 2, 8], [3, 3, 4, 2, 4], [4, 4, 8]],
                  basse=[(0, 0, 6), (6, 1, 2), (8, 0, 6), (14, 1, 2)], accomp=[(3, 1), (6, 2), (10, 1), (14, 2)]),
    "bluegrass": dict(metre="4/4", mesure=16, gamme=MAJ, A1=[I, IV, I, V], A2=[I, IV, V, I], B=[IV, I, II7, V],
                      cellules=[[2, 2, 2, 2, 2, 2, 4], [4, 4, 4, 4], [2, 2, 4, 8], [2, 2, 2, 2, 8]],
                      basse=[(0, 0, 4), (8, 1, 4)], accomp=[(4, 2), (12, 2)]),
    "polynesie": dict(metre="4/4", mesure=16, gamme=MAJ, A1=[I, IV, V7, I], A2=[I, IV, V7, I], B=[IV, I, II7, V7],
                      cellules=[[4, 4, 8], [2, 2, 4, 4, 4], [6, 2, 8], [4, 4, 4, 4]],
                      basse=[(0, 0, 6), (6, 1, 2), (8, 0, 8)], accomp=[(2, 2), (6, 2), (10, 2), (14, 2)]),
    "brass": dict(metre="4/4", mesure=16, gamme=MAJ, A1=[I, IV, V, I], A2=[I, IV, V7, I], B=[vi, ii, V7, I],
                  cellules=[[4, 4, 4, 4], [6, 2, 8], [2, 2, 4, 4, 4], [8, 4, 4]],
                  basse=[(0, 0, 8), (8, 1, 8)], accomp=[(4, 2), (12, 2)]),
}

NEG = "instrumental, no vocals, no singing, no voice, no choir"

# Pays : n° (1..115) -> (famille, tonalité, vitesse en 1/60 s par double-croche, genre, instrument
# principal, accompagnement, ambiance). BPM noire = 900 / vitesse.
PAYS = {
    1: ("oompah", "Bb", 7, "Bavarian beer-garden oompah polka", "accordion", "tuba oom-pah bass, brass band, snare", "jolly and bouncy"),
    2: ("valse", "G", 5, "Pyrenean mountain folk waltz", "accordion", "acoustic guitar, double bass, cowbells", "fresh alpine air"),
    3: ("brass", "D", 8, "English village brass band march", "cornet", "tuba, euphonium, snare drum", "proud and cheerful"),
    4: ("levant", "Dm", 10, "Armenian folk melody", "duduk", "dhol drum, kanun, drone", "warm and nostalgic"),
    5: ("valse", "D", 5, "elegant Viennese waltz", "violin", "string orchestra, harp, light timpani", "graceful ballroom"),
    6: ("brass", "F", 7, "Belgian kermesse fanfare", "trumpet", "accordion, tuba, snare", "festive street fair"),
    7: ("balkan", "Am", 7, "Bulgarian folk dance horo", "kaval flute", "gadulka fiddle, tapan drum, tambura", "lively village dance"),
    8: ("ballade", "D", 10, "Danish hygge folk song", "nyckelharpa", "acoustic guitar, upright bass, soft piano", "cosy and bright"),
    9: ("jig", "D", 6, "Scottish Highland jig", "bagpipes", "snare drums, fiddle, bodhran", "proud highland spirit"),
    10: ("flamenco", "Am", 8, "Spanish flamenco rumba", "flamenco guitar", "palmas hand claps, cajon, castanets", "fiery and sunny"),
    11: ("nordique", "Em", 6, "Estonian runic folk song", "kannel zither", "bagpipe drone, frame drum", "misty forest"),
    12: ("nordique", "Am", 6, "Finnish humppa folk dance", "accordion", "kantele, upright bass, brushed drums", "brisk and merry"),
    13: ("musette", "Am", 6, "Parisian bal musette waltz", "accordion", "manouche guitar, upright bass", "romantic guinguette"),
    14: ("jig", "G", 6, "Channel island sea shanty", "concertina", "fiddle, bodhran, acoustic guitar", "salty sea breeze"),
    15: ("son_min", "Am", 7, "Hungarian csardas", "violin", "cimbalom, upright bass, gypsy band", "passionate and fiery"),
    16: ("jig_dor", "Em", 6, "Irish pub reel", "tin whistle", "fiddle, bodhran, bouzouki", "joyful pub session"),
    17: ("tarentelle", "Dm", 6, "Southern Italian tarantella", "mandolin", "tambourine, accordion, guitar", "spinning festive dance"),
    18: ("jig", "A", 6, "Jersey folk dance", "fiddle", "accordion, acoustic guitar, bodhran", "seaside village fete"),
    19: ("nordique", "Dm", 7, "Latvian folk song", "kokle zither", "bagpipe drone, frame drum", "midsummer bonfire"),
    20: ("mazurka", "Gm", 6, "Lithuanian folk dance", "kankles zither", "birbyne reed pipe, drum", "lively harvest dance"),
    21: ("oompah", "F", 7, "Luxembourg village fanfare", "clarinet", "tuba, accordion, snare", "friendly and lively"),
    22: ("valse", "C", 5, "Riviera casino waltz", "piano", "strings, harp, mandolin", "glamorous seaside"),
    23: ("ballade", "Dm", 10, "Norwegian folk tune", "hardanger fiddle", "acoustic guitar, langeleik, soft drums", "fjords and mountains"),
    24: ("valse", "F", 5, "Dutch street organ waltz", "barrel organ", "glockenspiel, tuba, snare", "cheerful canal town"),
    25: ("ballade", "G", 9, "Welsh folk tune", "Welsh triple harp", "strings, acoustic guitar, soft drums", "green valleys"),
    26: ("mazurka", "Dm", 6, "Polish mazurka", "violin", "accordion, double bass, drum", "spirited village dance"),
    27: ("fado", "Am", 10, "Portuguese fado", "Portuguese guitar", "classical guitar, acoustic bass", "saudade, warm evening"),
    28: ("son_min", "Am", 7, "Romanian lautari folk dance", "pan flute", "cimbalom, violin, accordion", "festive wedding"),
    29: ("slave", "Am", 6, "Russian folk dance kalinka style", "balalaika", "bayan accordion, domra, drum", "accelerating and joyful"),
    30: ("tarentelle", "Gm", 7, "Italian hill-town saltarello", "mandolin", "accordion, tambourine, guitar", "medieval town square"),
    31: ("balkan", "Dm", 7, "Serbian brass band kolo", "trumpet", "tuba, snare, tapan drum", "wild festive brass"),
    32: ("oompah", "G", 7, "Slovak polka", "fujara flute", "accordion, double bass, violin", "mountain village dance"),
    33: ("oompah", "C", 7, "Slovenian alpine polka", "accordion", "clarinet, trumpet, tuba", "sunny alpine festival"),
    34: ("nordique", "Gm", 6, "Swedish polska", "nyckelharpa", "fiddle, acoustic guitar, drum", "midsummer dance"),
    35: ("valse", "A", 5, "Swiss alpine landler", "accordion", "alphorn, clarinet, double bass", "pastoral alpine meadows"),
    36: ("oompah", "Eb", 7, "Czech polka", "clarinet", "brass band, tuba, snare", "lively beer hall"),
    37: ("maghreb", "Dm", 8, "Turkish folk dance", "baglama saz", "darbuka, ney, kanun", "Bosphorus bazaar"),
    38: ("slave", "Gm", 7, "Ukrainian hopak folk dance", "bandura", "violin, tsymbaly, drum", "energetic and proud"),
    39: ("maghreb", "Am", 8, "Algerian chaabi", "mandole", "darbuka, banjo, violin", "joyful Algiers street"),
    40: ("highlife", "C", 8, "Beninese agbadja groove", "brass section", "gankogui bell, talking drum, guitar", "sunny celebration"),
    41: ("sahel", "Em", 8, "Burkinabe balafon groove", "balafon", "djembe, ngoni, shakers", "warm savanna"),
    42: ("soukous", "D", 7, "Cameroonian makossa", "electric guitar", "bass guitar, horns, drums", "danceable city groove"),
    43: ("sega", "G", 7, "Comorian twarab", "gabusi lute", "violin, darbuka, hand claps", "island breeze"),
    44: ("soukous", "A", 7, "Congolese rumba", "sebene electric guitar", "bass guitar, congas, horns", "graceful dance"),
    45: ("highlife", "D", 7, "Ivorian coupe-decale", "balafon", "talking drums, synth bass, guitar", "festive Abidjan night"),
    46: ("maghreb", "Em", 9, "Djiboutian Somali folk", "oud", "kaban, frame drum, hand claps", "hot Red Sea coast"),
    47: ("levant", "Dm", 9, "Egyptian baladi", "ney flute", "darbuka, riq, oud", "Nile golden sunset"),
    48: ("soukous", "C", 7, "Gabonese folk dance", "mvet harp", "guitar, drums, shakers", "equatorial forest"),
    49: ("sahel", "Am", 8, "Guinean mandingue", "kora", "balafon, djembe, dundun", "griot storytelling"),
    50: ("maghreb", "Gm", 9, "Libyan malouf", "oud", "darbuka, violin, qanun", "desert oasis"),
    51: ("sega", "D", 6, "Malagasy salegy", "valiha tube zither", "accordion, guitar, hand drums", "joyful island dance"),
    52: ("sahel", "Dm", 9, "Malian desert blues", "ngoni", "calabash percussion, electric guitar", "hypnotic Sahara"),
    53: ("sega", "A", 7, "Mauritian sega", "ravanne frame drum and guitar", "triangle, maravanne shaker, bass", "tropical beach party"),
    54: ("sahel", "Gm", 9, "Mauritanian Moorish music", "tidinit lute", "ardin harp, tbal drum", "vast dunes"),
    55: ("maghreb", "Am", 9, "Moroccan gnawa groove", "guembri", "qraqeb castanets, oud, frame drum", "Marrakech medina"),
    56: ("sahel", "Em", 9, "Nigerien Tuareg guitar", "electric desert guitar", "tende drum, hand claps", "Saharan caravan"),
    57: ("highlife", "G", 8, "Ugandan kadongo kamu", "adungu harp", "acoustic guitar, drums, shakers", "lush green hills"),
    58: ("soukous", "F", 7, "Central African folk dance", "sanza thumb piano", "guitar, drums, shakers", "rainforest village"),
    59: ("soukous", "D", 6, "Congolese soukous", "electric guitar", "bass guitar, drums, horns", "Kinshasa dance floor"),
    60: ("highlife", "C", 8, "Senegalese mbalax", "kora", "sabar drums, guitar, bass", "Dakar street festival"),
    61: ("sega", "E", 7, "Seychellois moutya", "acoustic guitar", "goatskin drums, bass, shakers", "turquoise lagoon"),
    62: ("sahel", "Am", 8, "Chadian Sahelian folk", "kinde harp", "calabash, drums", "sunset over lake Chad"),
    63: ("highlife", "F", 8, "Togolese highlife", "guitar", "horns, bells, drums", "warm and friendly"),
    64: ("maghreb", "Dm", 8, "Tunisian mezoued", "mezoued bagpipe", "darbuka, bendir, oud", "festive Mediterranean"),
    65: ("highlife", "G", 7, "Zambian kalindula", "electric guitar", "kalindula bass, drums", "bright copperbelt"),
    66: ("levant", "Am", 9, "Afghan folk", "rubab lute", "tabla, harmonium", "mountain caravan"),
    67: ("raga", "D", 9, "Bangladeshi baul folk", "ektara and bansuri flute", "dotara, tabla, harmonium", "river delta"),
    68: ("gamelan", "Dm", 9, "Bruneian Malay folk", "gambus lute", "gongs, hand drums", "golden mosque calm"),
    69: ("penta_est", "C", 10, "Cambodian pinpeat", "roneat xylophone", "skor drums, small cymbals", "Angkor temples"),
    70: ("penta_est", "D", 11, "Chinese traditional", "guzheng zither", "erhu, dizi flute, woodblock", "serene and elegant"),
    71: ("penta_est", "G", 10, "Korean folk", "gayageum zither", "daegeum flute, janggu drum", "graceful and calm"),
    72: ("raga", "C", 8, "Indian folk dance", "sitar", "tabla, tanpura drone, bansuri", "vibrant festival"),
    73: ("gamelan", "Am", 9, "Indonesian Balinese gamelan", "gender metallophone", "gongs, kendang drums, reyong", "tropical temple"),
    74: ("levant", "Em", 10, "Persian classical folk", "santur", "tombak drum, ney, kamancheh", "Isfahan gardens"),
    75: ("japon", "Am", 11, "Japanese traditional", "shamisen", "koto, shakuhachi, taiko", "cherry blossoms"),
    76: ("steppe", "Dm", 7, "Kazakh dombra kui", "dombra", "kobyz fiddle, frame drum", "galloping steppe"),
    77: ("steppe", "Em", 7, "Kyrgyz komuz melody", "komuz", "kyl-kyyak fiddle, temir komuz", "Tian Shan mountains"),
    78: ("penta_est", "A", 10, "Lao lam folk", "khaen mouth organ", "phin lute, small drums", "Mekong evening"),
    79: ("gamelan", "Gm", 9, "Malaysian joget", "violin", "rebana drums, gongs, accordion", "spice market"),
    80: ("steppe", "Am", 8, "Mongolian folk", "morin khuur horsehead fiddle", "throat-sing-like drone instrument, frame drum", "endless steppe"),
    81: ("penta_est", "F", 10, "Burmese hsaing waing", "pattala xylophone", "pat waing drum circle, oboe", "golden pagodas"),
    82: ("raga", "G", 10, "Nepali folk", "sarangi", "madal drum, bansuri flute", "Himalayan village"),
    83: ("levant", "Gm", 9, "Pakistani qawwali-inspired", "harmonium", "tabla, dholak, hand claps", "spiritual and uplifting"),
    84: ("polynesie", "G", 9, "Filipino rondalla", "bandurria", "octavina, guitar, bass", "warm fiesta"),
    85: ("penta_est", "E", 9, "Singapore Peranakan fusion", "erhu", "guzheng, gamelan bells, light drums", "modern harbour city"),
    86: ("penta_est", "Bb", 10, "Taiwanese aboriginal folk", "bamboo flute", "guzheng, hand drums", "mountain mist"),
    87: ("penta_est", "D", 12, "Thai classical", "ranat xylophone", "khim dulcimer, ching cymbals, gong", "golden temple"),
    88: ("steppe", "Gm", 8, "Turkmen bagshy music", "dutar lute", "gyjak fiddle, frame drum", "Karakum desert"),
    89: ("penta_est", "C", 11, "Vietnamese folk", "dan bau monochord", "dan tranh zither, bamboo flute", "rice paddies at dawn"),
    90: ("tango", "Dm", 9, "Argentine tango", "bandoneon", "violin, piano, double bass", "passionate Buenos Aires"),
    91: ("andes", "Em", 8, "Bolivian huayno", "charango", "quena flute, bombo drum, zampona", "high Andes festival"),
    92: ("bluegrass", "D", 6, "Quebecois fiddle reel", "fiddle", "podorythmie foot tapping, accordion, guitar", "sugar shack party"),
    93: ("andes", "Am", 8, "Chilean cueca", "acoustic guitar", "harp, tambourine, hand claps", "spirited fiesta"),
    94: ("son", "G", 8, "Colombian cumbia", "gaita flute", "tambora, guacharaca, accordion", "Caribbean coast party"),
    95: ("ranchera", "C", 6, "Costa Rican tambito", "marimba", "guitar, guitarron, light percussion", "pura vida"),
    96: ("son", "F", 8, "Cuban son", "tres guitar", "bongos, claves, trumpet, piano montuno", "Havana nights"),
    97: ("andes", "Gm", 8, "Ecuadorian sanjuanito", "rondador pan flute", "charango, bombo drum, guitar", "Andean celebration"),
    98: ("bluegrass", "G", 6, "American bluegrass", "banjo", "fiddle, mandolin, upright bass", "sunny Appalachian picnic"),
    99: ("ranchera", "F", 6, "Guatemalan marimba son", "marimba", "double bass, drums", "colourful market"),
    100: ("son", "D", 7, "Haitian kompa", "electric guitar", "tanbou drum, keyboard, horns", "Caribbean groove"),
    101: ("ranchera", "G", 5, "Mexican mariachi", "trumpet", "vihuela, guitarron, violins", "festive plaza"),
    102: ("jig", "E", 6, "Paraguayan polca", "Paraguayan harp", "guitar, light percussion", "warm and lilting"),
    103: ("andes", "Dm", 8, "Peruvian huayno", "quena flute", "charango, cajon, harp", "Machu Picchu morning"),
    104: ("son", "C", 6, "Dominican merengue", "accordion", "tambora, guira, bass", "Caribbean fiesta"),
    105: ("tango", "Am", 8, "Uruguayan candombe", "guitar and bandoneon", "candombe drums chico repique piano", "Montevideo carnival"),
    106: ("jig", "D", 6, "Venezuelan joropo", "bandola", "cuatro, maracas, harp", "llanos plains"),
    107: ("bluegrass", "A", 7, "Australian bush band", "fiddle", "lagerphone, banjo, didgeridoo drone", "sunny outback"),
    108: ("polynesie", "F", 8, "New Caledonian kaneka", "ukulele", "bamboo stamping tubes, guitar, bass", "Pacific lagoon"),
    109: ("polynesie", "D", 9, "New Zealand folk", "acoustic guitar", "poi rhythm percussion, ukulele, bass", "green islands"),
    110: ("polynesie", "C", 7, "Tahitian ote'a", "ukulele", "to'ere log drums, pahu drum", "festive Polynesian dance"),
    111: ("polynesie", "G", 8, "Vanuatu string band", "acoustic guitar", "ukulele, bush bass, shakers", "carefree island"),
    112: ("polynesie", "E", 9, "Wallisian folk", "ukulele", "slit drums, guitar, hand claps", "peaceful lagoon"),
    113: ("samba", "C", 7, "Brazilian samba", "cavaquinho", "surdo, pandeiro, tamborim, guitar", "Rio carnival"),
    114: ("levant", "Am", 8, "Israeli hora", "clarinet", "accordion, darbuka, violin", "joyful circle dance"),
    115: ("levant", "Dm", 9, "Lebanese dabke", "mijwiz double flute", "tabl drum, oud, buzuq", "festive mountain village"),
}


def nom_note(pc, cle):
    return (NOTES_B if cle in CLES_BEMOL else NOTES_D)[pc % 12]


def symbole(cle, acc):
    off, q = acc
    return nom_note(TONIQUE[cle] + off, cle) + q


def notes_accord(cle, acc):
    off, q = acc
    r = (TONIQUE[cle] + off) % 12
    iv = {"": (0, 4, 7), "m": (0, 3, 7), "7": (0, 4, 7, 10)}[q]
    return [(r + x) % 12 for x in iv]


def proche(pc, cible):
    return min((pc + 12 * o for o in range(11)), key=lambda x: abs(x - cible))


def graine(num):
    return int(hashlib.sha256(f"neopetanque-pays-{num}".encode()).hexdigest()[:8], 16)


def composer(num, nom_pays):
    fam_nom, cle, vitesse, genre, lead, accomp, ambiance = PAYS[num]
    F = FAMILLES[fam_nom]
    M = F["mesure"]
    rng = random.Random(graine(num))
    ton = TONIQUE[cle]
    # mesures : 16 ou 32 pour viser ~36 s (phrases de 4 ou 8 mesures)
    duree_mesure = M * vitesse / 60.0
    nmes = 32 if 16 * duree_mesure < 26 else 16
    P = nmes // 4
    etire = lambda g: [a for a in g for _ in range(P // 4)]
    grille = etire(F["A1"]) + etire(F["A2"]) + etire(F["B"]) + etire(F["A2"])

    # hauteurs autorisées : gamme sur ~1,5 octave autour de la tonique (G4..C6 environ)
    base = proche(ton, 67)
    gamme = sorted({base + o * 12 + x for o in (-1, 0, 1) for x in F["gamme"]})
    gamme = [h for h in gamme if base - 5 <= h <= base + 14]
    temps = 6 if F["metre"] == "6/8" else 4

    def plus_proche_gamme(h):
        return min(gamme, key=lambda x: (abs(x - h), x))

    def mesure_melodie(b, cellule, cadence, prec):
        """Notes [(ligne dans la mesure, durée, midi)] d'une mesure."""
        acc = notes_accord(cle, grille[b])
        tons_accord = [h for h in gamme if h % 12 in acc] or gamme
        out, t = [], 0
        pos_phrase = (b % P) / max(1, P - 1)
        direction = 1 if pos_phrase < 0.5 else -1
        for k, d in enumerate(cellule):
            dernier = k == len(cellule) - 1
            if cadence and dernier:
                cible = base if cadence == "parfaite" else plus_proche_gamme(base + 7)
                cands = [h for h in gamme if h % 12 == cible % 12]
                h = min(cands, key=lambda x: abs(x - prec))
            elif t % temps == 0:
                cands = [h for h in tons_accord if abs(h - prec) <= 7 and h != prec] or tons_accord
                poids = [3 if (h - prec) * direction > 0 else 1 for h in cands]
                h = rng.choices(cands, poids)[0]
            else:
                i = gamme.index(plus_proche_gamme(prec))
                pas = rng.choice([1, 1, 1, 2]) * (direction if rng.random() < 0.7 else -direction)
                h = gamme[max(0, min(len(gamme) - 1, i + pas))]
            out.append((t, d, h))
            prec = h
            t += d
        assert t == M, (num, cellule)
        return out, prec

    cel = F["cellules"]
    cad_cell = [M // 4 * 3, M // 4] if M == 16 else [M // 2, M // 2]
    cad_fin = [M // 2, M // 2] if M == 16 else [M // 3 * 2, M // 3] if M % 3 == 0 else [M]
    if fam_nom in ("japon", "ballade", "fado", "penta_est", "nordique"):
        cad_fin = [M // 4, M // 4 * 3] if M == 16 else [M // 3, M // 3 * 2]
    motif = [rng.choice(cel) for _ in range(3)]
    mel = {}
    prec = base + 4
    # A1
    for j in range(P):
        b = j
        if j == P - 1:
            mel[b], prec = mesure_melodie(b, cad_cell, "demi", prec)
        else:
            mel[b], prec = mesure_melodie(b, motif[j % 2] if j < P - 2 else motif[2], None, prec)
    # A2 : reprend A1 (mêmes accords au début), finit sur la tonique
    for j in range(P):
        b = P + j
        if j < P - 2 and grille[b] == grille[j]:
            mel[b] = list(mel[j])
            prec = mel[b][-1][2]
        elif j == P - 1:
            mel[b], prec = mesure_melodie(b, cad_fin, "parfaite", prec)
        else:
            mel[b], prec = mesure_melodie(b, motif[2], None, prec)
    # B : nouveau motif, demi-cadence
    motif_b = [rng.choice(cel) for _ in range(2)]
    for j in range(P):
        b = 2 * P + j
        if j == P - 1:
            mel[b], prec = mesure_melodie(b, cad_cell, "demi", prec)
        else:
            mel[b], prec = mesure_melodie(b, motif_b[j % 2], None, prec)
    # A3 = A2
    for j in range(P):
        mel[3 * P + j] = list(mel[P + j])

    v0, v1, v2, v3 = [], [], [], []
    for b in range(nmes):
        t0 = b * M
        for (t, d, h) in mel[b]:
            v0.append([t0 + t, h, 0, 116])
        racine = (ton + grille[b][0]) % 12
        iv = notes_accord(cle, grille[b])
        fond = proche(racine, 45)
        quinte = proche(iv[2], fond + 7)
        for (l, deg, d) in F["basse"]:
            h = quinte if deg == 1 else fond + 12 if deg == 2 else fond
            v1.append([t0 + l, h, 1, 112])
            if l + d < M and not any(x[0] == l + d for x in F["basse"]):
                v1.append([t0 + l + d, -1, -1, 0])
        hautes = [iv[1], iv[3] if len(iv) > 3 else iv[2]]
        h2, h3 = sorted(proche(x, 60) for x in hautes)
        for (l, d) in F["accomp"]:
            v2.append([t0 + l, h2, 2, 80])
            v3.append([t0 + l, h3, 2, 80])
            if l + d < M and not any(x[0] == l + d for x in F["accomp"]):
                v2.append([t0 + l + d, -1, -1, 0])
                v3.append([t0 + l + d, -1, -1, 0])
    rows = nmes * M
    song = {"titre": nom_pays, "vitesse": vitesse, "rows": rows, "boucle": True, "voices": [v0, v1, v2, v3]}
    q = round(900 / vitesse)
    conf = {"metre": F["metre"], "unites": 2, "mesure": M, "q": q, "cle": cle,
            "sections": [(0, "verse"), (rows // 2, "chorus")],
            "accords": [symbole(cle, a) for a in grille]}
    lead_court = lead.split()[-1]
    style = (f"{NEG}, {genre}, {lead} lead playing the melody, {accomp}, {ambiance}, "
             f"{nom_note(ton, cle)} {'minor' if cle.endswith('m') else 'major'}, {q} BPM")
    if F["metre"] != "4/4":
        style += f", {F['metre']} time"
    lyrics = f"[Verse]\n[{lead_court} melody]\n\n[Chorus]\n[{lead_court} melody]"
    return song, conf, {"style": style, "lyrics": lyrics, "famille": fam_nom}


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", default="", help="numéros de pays 1..115 séparés par des virgules")
    ap.add_argument("--abc-tools", default=os.environ.get("YUE2_ABC_TOOLS", MA.ABC_TOOLS_DEFAUT))
    args = ap.parse_args()
    with open(DONNEES_WT, encoding="utf-8") as f:
        pays = {p["num"]: p for p in json.load(f)["countries"]}
    assert set(PAYS) == set(pays), "un profil musical par pays"
    nums = [int(x) for x in args.only.split(",") if x] or sorted(PAYS)
    os.makedirs(SORTIE_ABC, exist_ok=True)
    os.makedirs(os.path.dirname(SORTIE_JSON), exist_ok=True)
    data = {}
    if os.path.exists(SORTIE_JSON):
        with open(SORTIE_JSON, encoding="utf-8") as f:
            data = json.load(f)
    meta = {}
    for num in nums:
        nom = f"p{num:03d}"
        song, conf, m = composer(num, pays[num]["nom"])
        texte = MA.partition(nom, song, conf)
        n, duree = MA.verifier(nom, song, texte, args.abc_tools, conf)
        with open(os.path.join(SORTIE_ABC, f"{nom}.abc"), "w", encoding="utf-8") as f:
            f.write(texte)
        data[nom] = song
        meta[nom] = {**m, "q": conf["q"], "duree_s": round(song["rows"] * song["vitesse"] / 60, 2)}
        print(f"{nom} {pays[num]['nom']:28s} {m['famille']:10s} {conf['cle']:3s} {conf['q']:3d} BPM "
              f"{song['rows'] // conf['mesure']:2d} mes. {meta[nom]['duree_s']:5.1f} s  {n} notes")
    with open(SORTIE_JSON, "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, separators=(",", ":"))
    chemin_meta = os.path.join(SORTIE_ABC, "styles.json")
    tout = {}
    if os.path.exists(chemin_meta):
        with open(chemin_meta, encoding="utf-8") as f:
            tout = json.load(f)
    tout.update(meta)
    with open(chemin_meta, "w", encoding="utf-8") as f:
        json.dump(tout, f, ensure_ascii=False, indent=1)


if __name__ == "__main__":
    main()
