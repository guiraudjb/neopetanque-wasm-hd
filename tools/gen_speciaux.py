#!/usr/bin/env python3
"""Personnages spéciaux (hors des 115 pays) : données, débloqués en fin de World Tour.

Identifiants à la suite des 230 joueurs World Tour : 231, 232, 233, 234 (ordre femme, homme,
femme, homme, comme les pays : (id - 1) & 1 donne le sexe). Tous sont des personnages originaux.

Écrit :
  src/gen/speciaux_data.c/.h       WT_SPECIAUX[] pour le moteur
  web/assets/wt/speciaux.json      pour le jeu web et le lobby en ligne
Les planches d'animation : tools/gen_speciaux_persos.py (même chaîne que les joueurs World Tour).

    python3 tools/gen_speciaux.py
"""
import json
import os

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_C = os.path.join(REPO, "src/gen/speciaux_data.c")
OUT_H = os.path.join(REPO, "src/gen/speciaux_data.h")
OUT_JSON = os.path.join(REPO, "web/assets/wt/speciaux.json")
PREMIER_ID = 231

NO_TEXT = "(strictly NO text, NO logos, NO numbers)"

# archetype : légende dont le sprite joue sur le terrain (0 Fanny, 1 Marius, 2 Kader, 3 Lucien, 4 Amina, 5 Mei)
# style : 0 pointe, 1 tir, 2 polyvalent ; pt / tr : précision * 100 (70..130, plus bas = meilleur)
SPECIAUX = [
    {
        "slug": "voyageurs_f", "nom": "Rosalie", "groupe": "Gens du voyage", "groupe_ascii": "VOYAGEURS", "iso": "VOY",
        "style": 0, "archetype": 5, "pt": 72, "tr": 92,
        "bio": "Championne de pointe issue de la communauté des gens du voyage, rodée aux grands concours de toute la France.",
        "adn_buste": ("Rosalie, a charismatic French petanque champion woman in her thirties from the French Traveller "
                      "community (gens du voyage), warm sun-tanned skin, warm dark eyes, long dark wavy hair tied back with "
                      "a burgundy ribbon, small gold stud earrings, wearing a clean fitted burgundy short-sleeved athletic "
                      f"polo shirt with a neat gold collar and gold sleeve cuffs {NO_TEXT}"),
        "bas": "tailored black athletic trousers, and clean white athletic sneakers",
        "dos": ("the back of her long dark wavy hair tied with a burgundy ribbon, clean burgundy athletic polo shirt with "
                "gold collar and cuffs, tailored black athletic trousers, and white sneakers"),
    },
    {
        "slug": "voyageurs_m", "nom": "Tony", "groupe": "Gens du voyage", "groupe_ascii": "VOYAGEURS", "iso": "VOY",
        "style": 1, "archetype": 2, "pt": 94, "tr": 70,
        "bio": "Tireur redouté des concours, issu de la communauté des gens du voyage : un carreau sur place à chaque mène.",
        "adn_buste": ("Tony, a charismatic French petanque champion man in his forties from the French Traveller community "
                      "(gens du voyage), warm sun-tanned skin, dark confident eyes, short neat black hair combed back and a "
                      "trimmed moustache, a thin gold chain bracelet, wearing a clean fitted burgundy short-sleeved athletic "
                      f"polo shirt with a neat gold collar and gold sleeve cuffs {NO_TEXT}"),
        "bas": "tailored charcoal athletic trousers, and clean white athletic sneakers",
        "dos": ("the back of his short neat black hair, clean burgundy athletic polo shirt with gold collar and cuffs, "
                "tailored charcoal athletic trousers, and white sneakers"),
    },
    {
        "slug": "floride_f", "nom": "Coco", "groupe": "Floride", "groupe_ascii": "FLORIDE", "iso": "FLA",
        "style": 2, "archetype": 0, "pt": 82, "tr": 82,
        "bio": "En cavale sous le soleil de Floride, elle a troqué les coups montés contre les coups de boule. Imprévisible.",
        "adn_buste": ("Coco, a bold charismatic young woman on the run in sunny Florida, sun-kissed tan skin, mischievous "
                      "green eyes, wavy copper-red shoulder-length hair under a hot-pink bandana, aviator sunglasses pushed "
                      "up on her head, wearing a fitted pastel-pink sleeveless athletic top with turquoise trim "
                      f"{NO_TEXT}"),
        "bas": "light-blue denim capri trousers, and clean white athletic sneakers",
        "dos": ("the back of her wavy copper-red hair under a hot-pink bandana, pastel-pink sleeveless top with turquoise "
                "trim, light-blue denim capri trousers, and white sneakers"),
    },
    {
        "slug": "floride_m", "nom": "Ray", "groupe": "Floride", "groupe_ascii": "FLORIDE", "iso": "FLA",
        "style": 1, "archetype": 3, "pt": 96, "tr": 76,
        "bio": "Son complice de cavale : beau parleur, tireur à l'instinct, toujours un œil sur la sortie.",
        "adn_buste": ("Ray, a cocky charismatic young man on the run in sunny Florida, tanned skin, light stubble, "
                      "slicked-back sandy-blond hair, a gold wristwatch, wearing an open turquoise palm-leaf print "
                      f"short-sleeved shirt over a plain white tank top {NO_TEXT}"),
        "bas": "light cream linen trousers, and clean white athletic sneakers",
        "dos": ("the back of his slicked-back sandy-blond hair, turquoise palm-leaf print short-sleeved shirt, light cream "
                "linen trousers, and white sneakers"),
    },
]

# Drapeaux des groupes : fl = disposition (comme les pays), fc = couleurs.
# « rom » : drapeau rom (gens du voyage) : bleu en haut, vert en bas, roue rouge à 16 rayons.
DRAPEAUX = {
    "VOY": ("rom", ["#1f5fb0", "#2e9a3e", "#d2232a"]),
    "FLA": ("h3", ["#f472b6", "#2dd4bf", "#f59e0b"]),
}

# Terrains spéciaux : numérotés à la suite des 115 pays (wt_pays 116...), mêmes fichiers que les pays
# (decors/, abords/, ambiance/ NNN_slug.webp), débloqués avec les personnages spéciaux.
TERRAINS = [
    {
        "num": 116, "slug": "voyageurs", "nom": "Gens du voyage", "nom_ascii": "GENS DU VOYAGE", "iso": "VOY",
        "sol": 1,
        "decor_prompt": (
            "Redraw Picture 1 in the EXACT same lush hand-painted 2D arcade game illustration style, horizon height, "
            "and sunlit warm composition, transforming the scenery into a joyful sunny gathering place of the French "
            "Traveller community (gens du voyage) on a wide village square in southern France: a row of gleaming modern "
            "white caravans with striped awnings and a few colourful vintage wooden roulotte wagons, plane trees, "
            "acoustic gypsy-jazz guitars resting on folding chairs, long festive outdoor tables with checked tablecloths, "
            "big steaming pots, grilled food, bread and fruit for a family feast, garlands of string lights between the "
            "trees, and a fine gravel petanque square stretching seamlessly across the bottom foreground edge. "
            "Clear bright sunlit sky with soft white clouds, ZERO people, ZERO text, ZERO watermark."),
        # ambiance (tools/prompts_ambiance_pays.py) : homme, femme, (animal, gabarit), (oiseau, gabarit), (bord, gabarit)
        "ambiance": (
            "a smiling Manouche guitarist man in a flat cap, white shirt, dark waistcoat and trousers, carrying an "
            "acoustic gypsy-jazz guitar",
            "a cheerful Traveller woman with long dark hair and gold hoop earrings in a colourful long flowing skirt "
            "and blouse, carrying a big festive dish of roast chicken and potatoes",
            ("a friendly grey lurcher dog", "chien"),
            ("a black-and-white magpie", "pigeon"),
            ("a round brown hedgehog, the beloved niglo mascot", "chat"),
        ),
    },
]

STYLES_F = ["Pointeuse", "Tireuse", "Polyvalente"]
STYLES_M = ["Pointeur", "Tireur", "Polyvalent"]


def ascii_maj(t):
    import unicodedata
    return unicodedata.normalize("NFKD", t).encode("ascii", "ignore").decode().upper()


def main():
    n = len(SPECIAUX)
    with open(OUT_H, "w") as f:
        f.write(f"""/* Personnages spéciaux (identifiants {PREMIER_ID}..{PREMIER_ID + n - 1}), débloqués en fin de World Tour.
   Généré par tools/gen_speciaux.py : ne pas modifier. */
#ifndef SPECIAUX_DATA_H
#define SPECIAUX_DATA_H

#include "world_tour_data.h"

#define WT_NB_SPECIAUX {n}
#define WT_ID_SPECIAL  {PREMIER_ID}
#define WT_ID_MAX      (WT_NB_PAYS * 2 + WT_NB_SPECIAUX)

typedef struct {{
    WtJoueur joueur;
    const char *groupe;  /* ASCII majuscule court (à la place du pays) */
    const char *iso;     /* 3 lettres */
}} WtSpecial;

extern const WtSpecial WT_SPECIAUX[WT_NB_SPECIAUX];

/* Terrains spéciaux : wt_pays WT_TERRAIN_SPECIAL..WT_TERRAIN_MAX (à la suite des pays). */
#define WT_NB_TERRAINS_SPECIAUX {len(TERRAINS)}
#define WT_TERRAIN_SPECIAL      (WT_NB_PAYS + 1)
#define WT_TERRAIN_MAX          (WT_NB_PAYS + WT_NB_TERRAINS_SPECIAUX)

typedef struct {{
    const char *nom;     /* ASCII majuscule, 17 caractères au plus */
    u8 sol;              /* 0..4 comme les pays */
}} WtTerrainSpecial;

extern const WtTerrainSpecial WT_TERRAINS_SPECIAUX[WT_NB_TERRAINS_SPECIAUX];

#endif
""")
    with open(OUT_C, "w") as f:
        f.write("/* Généré par tools/gen_speciaux.py : ne pas modifier. */\n#include \"speciaux_data.h\"\n\n"
                "const WtSpecial WT_SPECIAUX[WT_NB_SPECIAUX] = {\n")
        for s in SPECIAUX:
            f.write(f'    {{ {{ "{ascii_maj(s["nom"])}", {s["style"]}, {s["archetype"]}, {s["pt"]}, {s["tr"]} }}, '
                    f'"{s["groupe_ascii"]}", "{s["iso"]}" }},\n')
        f.write("};\n\nconst WtTerrainSpecial WT_TERRAINS_SPECIAUX[WT_NB_TERRAINS_SPECIAUX] = {\n")
        for i, t in enumerate(TERRAINS):
            assert t["num"] == 116 + i and len(t["nom_ascii"]) <= 17, t["slug"]
            f.write(f'    {{ "{t["nom_ascii"]}", {t["sol"]} }},\n')
        f.write("};\n")
    web = []
    for i, s in enumerate(SPECIAUX):
        wid = PREMIER_ID + i
        sexe = (wid - 1) & 1
        assert (sexe == 1) == s["slug"].endswith("_m"), s["slug"]
        web.append({"wt": wid, "s": s["slug"], "n": s["nom"], "g": s["groupe"], "iso": s["iso"],
                    "sexe": sexe, "style": s["style"], "arch": s["archetype"], "pt": s["pt"], "tr": s["tr"],
                    "role": (STYLES_M if sexe else STYLES_F)[s["style"]], "bio": s["bio"],
                    "fl": DRAPEAUX[s["iso"]][0], "fc": DRAPEAUX[s["iso"]][1],
                    "f": f"speciaux/{s['slug']}.webp",
                    "pret": os.path.exists(os.path.join(REPO, "web/assets/wt/speciaux", f"{s['slug']}.webp"))})
    terrains = []
    for t in TERRAINS:
        nom = f"{t['num']:03d}_{t['slug']}.webp"
        terrains.append({"num": t["num"], "s": t["slug"], "n": t["nom"], "iso": t["iso"], "sol": t["sol"],
                         "fl": DRAPEAUX[t["iso"]][0], "fc": DRAPEAUX[t["iso"]][1],
                         "pret": os.path.exists(os.path.join(REPO, "web/assets/wt/decors", nom))})
    json.dump({"premier": PREMIER_ID, "joueurs": web, "terrains": terrains}, open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"{n} personnages spéciaux -> {os.path.relpath(OUT_C, REPO)}, {os.path.relpath(OUT_JSON, REPO)}")


if __name__ == "__main__":
    main()
