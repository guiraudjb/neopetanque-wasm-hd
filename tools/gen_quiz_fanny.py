#!/usr/bin/env python3
"""Niveau bonus « Le quiz de Fanny » : reprise des données du jeu Arducible
Fanny Pétanque World Tour (mêmes 115 pays, même ordre).

Sources (dépôt story/Arducible_Fanny_Petanque_World_Tour) :
  Scripts/quiz_questions.py       5 questions par pays (question, 3 choix, bonne, explication)
  Scripts/dialogues.py            réplique de Fanny par pays
  assets/Images/FannyWorldTour/   Fanny en tenue traditionnelle (1024x1408)
  assets/Sounds/QuizzTTS_Fanny/   voix de Fanny (XTTS), un WAV par texte, nommé sha1(texte)[:20]

Sorties :
  src/gen/quiz_fanny.c / .h       textes (ASCII sans accents, police arcade) + clés des voix
  web/assets/wt/fanny/NNN.webp    tenues 512x704, fond détouré (transparent)
  web/assets/wt/quiz/voix/<clé>.mp3   voix mono 40 kb/s (seulement celles qui manquent)

Usage : python3 tools/gen_quiz_fanny.py [--source DIR] [--sans-voix] [--sans-images]
"""
import argparse, hashlib, json, os, subprocess, sys, unicodedata
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

RACINE = Path(__file__).resolve().parent.parent
SOURCE = Path.home() / "Projets/story/Arducible_Fanny_Petanque_World_Tour"
LARGEUR_QUESTION = 27      # colonnes du calque texte à gauche de Fanny (voir world_tour.c)
LIGNES_QUESTION = 11

REMPL = {"œ": "oe", "Œ": "OE", "æ": "ae", "Æ": "AE", "«": '"', "»": '"', "—": "-", "–": "-",
         "’": "'", "‘": "'", "“": '"', "”": '"', "…": "...", "ł": "l", "Ł": "L", "ø": "o",
         "Ø": "O", "ß": "ss", " ": " ", " ": " ", "°": "o", "€": "E", "$": "S", "@": "A"}


def ascii_arcade(t):
    t = "".join(REMPL.get(c, c) for c in t)
    t = unicodedata.normalize("NFKD", t)
    t = "".join(c for c in t if not unicodedata.combining(c))
    bad = {c for c in t if not (32 <= ord(c) < 127)}
    if bad:
        raise SystemExit(f"caractères non gérés : {bad!r} dans {t!r}")
    return t


def couper(t, largeur):
    lignes, cur = [], ""
    for mot in t.split():
        while len(mot) > largeur:
            if cur:
                lignes.append(cur); cur = ""
            lignes.append(mot[:largeur]); mot = mot[largeur:]
        if not cur:
            cur = mot
        elif len(cur) + 1 + len(mot) <= largeur:
            cur += " " + mot
        else:
            lignes.append(cur); cur = mot
    if cur:
        lignes.append(cur)
    return lignes


def detourer(im):
    """Fond uni (mur et sol beiges) rendu transparent, sans IA : composantes connexes des bords,
    arrêtées par les traits noirs du dessin (style comics)."""
    import numpy as np
    from PIL import Image, ImageFilter
    from scipy import ndimage as ndi
    im = im.convert("RGB")
    g = np.asarray(im.convert("L")).astype(np.int16)
    gx = np.abs(np.diff(g, axis=1, prepend=g[:, :1]))
    gy = np.abs(np.diff(g, axis=0, prepend=g[:1]))
    fonce = g < 120
    libre = ~(((gx + gy) > 26) | fonce)
    lab, _ = ndi.label(libre)
    ids = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]]))) - {0}
    fond = ndi.binary_dilation(np.isin(lab, list(ids)), iterations=1) & ~fonce
    # Ligne de sol (plinthe brune, assez foncée pour être gardée) : depuis les bords gauche et
    # droit, effacer la rangée jusqu'au trait noir de la silhouette.
    h, w = g.shape
    for y in range(h):
        for xs, pas in ((0, 1), (w - 1, -1)):
            if fond[y, xs]:
                continue
            x = xs
            while 0 <= x < w and not fond[y, x] and g[y, x] >= 50:
                fond[y, x] = True
                x += pas
    alpha = Image.fromarray(np.where(fond, 0, 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(0.8))
    out = im.convert("RGBA")
    out.putalpha(alpha)
    return out


def cle(t):
    return hashlib.sha1(t.encode("utf-8")).hexdigest()[:20]


def c_str(t):
    return '"' + t.replace("\\", "\\\\").replace('"', '\\"') + '"'


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, default=SOURCE)
    ap.add_argument("--sans-voix", action="store_true")
    ap.add_argument("--sans-images", action="store_true")
    a = ap.parse_args()

    sys.path.insert(0, str(a.source))
    from Scripts.quiz_questions import QUIZ_QUESTIONS
    from Scripts.dialogues import WORLD_TOUR_COUNTRIES

    manif = json.loads((RACINE / "web/assets/wt/manifest.json").read_text())["countries"]
    assert len(QUIZ_QUESTIONS) == len(WORLD_TOUR_COUNTRIES) == len(manif) == 115
    for i, (nom, slug, _) in enumerate(WORLD_TOUR_COUNTRIES):
        if slug != manif[i]["s"]:
            raise SystemExit(f"pays {i + 1} : {slug} (Arducible) != {manif[i]['s']} (World Tour)")

    voix, pire = {}, (0, "")
    c = ["/* Généré par tools/gen_quiz_fanny.py depuis Arducible Fanny Pétanque World Tour :",
         "   ne pas éditer. */", '#include "quiz_fanny.h"', "",
         "const QuizQuestion QUIZ_FANNY[QUIZ_NB_PAYS][QUIZ_PAR_PAYS] = {"]
    for i, qs in enumerate(QUIZ_QUESTIONS):
        assert len(qs) == 5, i
        c.append(f"  {{ /* {i + 1:03d} {WORLD_TOUR_COUNTRIES[i][0]} */")
        for (q, choix, bonne, expl) in qs:
            assert len(choix) == 3 and bonne in (0, 1, 2)
            textes = [q] + list(choix) + [expl]
            for t in textes:
                voix[cle(t)] = t
            n = len(couper(ascii_arcade(q), LARGEUR_QUESTION))
            pire = max(pire, (n, q))
            n2 = len(couper(ascii_arcade(expl), LARGEUR_QUESTION))
            pire = max(pire, (n2, expl))
            c.append("    { " + c_str(ascii_arcade(q)) + ",\n      { " +
                     ", ".join(c_str(ascii_arcade(x)) for x in choix) + " }, " + str(bonne) +
                     ",\n      " + c_str(ascii_arcade(expl)) + ",\n      { " +
                     ", ".join(c_str(cle(t)) for t in textes) + " } },")
        c.append("  },")
    c.append("};")
    c.append("")
    c.append("const char *const QUIZ_REPLIQUE[QUIZ_NB_PAYS] = {")
    for nom, slug, rep in WORLD_TOUR_COUNTRIES:
        pire = max(pire, (len(couper(ascii_arcade(rep), LARGEUR_QUESTION)), rep))
        c.append("  " + c_str(ascii_arcade(rep)) + ",")
    c.append("};")
    if pire[0] > LIGNES_QUESTION:
        print(f"ATTENTION : {pire[0]} lignes > {LIGNES_QUESTION} : {pire[1][:80]}…")
    (RACINE / "src/gen/quiz_fanny.c").write_text("\n".join(c) + "\n")
    (RACINE / "src/gen/quiz_fanny.h").write_text(
        "/* Généré par tools/gen_quiz_fanny.py : ne pas éditer. */\n"
        "#ifndef QUIZ_FANNY_H\n#define QUIZ_FANNY_H\n\n"
        "#define QUIZ_NB_PAYS 115\n#define QUIZ_PAR_PAYS 5\n\n"
        "/* Textes en ASCII (police arcade, sans accents). voix : clés des fichiers\n"
        "   assets/wt/quiz/voix/<clé>.mp3 (question, choix 1-3, explication). */\n"
        "typedef struct {\n    const char *question;\n    const char *choix[3];\n"
        "    unsigned char bonne;\n    const char *explication;\n    const char *voix[5];\n"
        "} QuizQuestion;\n\n"
        "extern const QuizQuestion QUIZ_FANNY[QUIZ_NB_PAYS][QUIZ_PAR_PAYS];\n"
        "extern const char *const QUIZ_REPLIQUE[QUIZ_NB_PAYS];\n\n#endif\n")
    print(f"src/gen/quiz_fanny.c : 575 questions, au plus {pire[0]} lignes de {LARGEUR_QUESTION}")

    if not a.sans_images:
        from PIL import Image
        dst = RACINE / "web/assets/wt/fanny"
        dst.mkdir(parents=True, exist_ok=True)
        tot = 0
        for i, (nom, slug, _) in enumerate(WORLD_TOUR_COUNTRIES):
            src = a.source / f"assets/Images/FannyWorldTour/{i + 1:03d}_{slug}.png"
            out = dst / f"{i + 1:03d}.webp"
            if not out.exists() or out.stat().st_mtime < src.stat().st_mtime:
                detourer(Image.open(src)).resize((512, 704), Image.LANCZOS).save(
                    out, "WEBP", quality=82, alpha_quality=90, method=6)
            tot += out.stat().st_size
        print(f"web/assets/wt/fanny : 115 tenues, {tot // 1024} Ko")

    if not a.sans_voix:
        dst = RACINE / "web/assets/wt/quiz/voix"
        dst.mkdir(parents=True, exist_ok=True)
        wavs = a.source / "assets/Sounds/QuizzTTS_Fanny"
        manque = [k for k in voix if not (wavs / f"{k}.wav").exists()]
        if manque:
            raise SystemExit(f"{len(manque)} voix manquantes, ex. {voix[manque[0]][:60]}")
        afaire = [k for k in voix if not (dst / f"{k}.mp3").exists()]

        def conv(k):
            subprocess.run(["ffmpeg", "-v", "error", "-y", "-i", str(wavs / f"{k}.wav"), "-ac", "1",
                            "-ar", "24000", "-b:a", "40k", str(dst / f"{k}.mp3")], check=True)
        with ThreadPoolExecutor(os.cpu_count() or 4) as ex:
            list(ex.map(conv, afaire))
        tot = sum(f.stat().st_size for f in dst.glob("*.mp3"))
        print(f"web/assets/wt/quiz/voix : {len(voix)} voix ({len(afaire)} converties), {tot // (1 << 20)} Mo")


if __name__ == "__main__":
    main()
