/* Données World Tour : 115 pays et 230 joueurs (1 femme + 1 homme par pays).
   Généré automatiquement par tools/gen_wt115_data.py — ne pas éditer à la main. */
#ifndef WORLD_TOUR_DATA_H
#define WORLD_TOUR_DATA_H

#include <ngdevkit/types.h>

#define WT_NB_PAYS       115
#define WT_NB_CONTINENTS 5

enum {
    WT_CONT_EUROPE = 0,
    WT_CONT_AFRIQUE,
    WT_CONT_ASIE,
    WT_CONT_AMERIQUE,
    WT_CONT_OCEANIE
};

enum {
    WT_STYLE_POINTE = 0,
    WT_STYLE_TIR,
    WT_STYLE_POLY
};

typedef struct {
    const char *nom;     /* ASCII majuscule pour calque fixe */
    u8 style;            /* WT_STYLE_* */
    u8 archetype;        /* FANNY..MEI (sprite animé sur le terrain) */
    u8 pt;               /* précision point * 100 (70..130, plus bas = meilleur) */
    u8 tr;               /* précision tir * 100 */
} WtJoueur;

typedef struct {
    const char *nom;     /* ASCII majuscule court */
    const char *iso;     /* code ISO3 (ex. "FRA", "SEN") */
    u8 continent;        /* WT_CONT_* */
    u8 sol;              /* TERRAIN_TERRE..TERRAIN_TEMPLE */
    u8 force;            /* 1..5 (niveau IA et vitesse jauge) */
    WtJoueur femme;      /* joueuse féminine du pays */
    WtJoueur homme;      /* joueur masculin du pays */
} WtPays;

extern const WtPays WT_PAYS[WT_NB_PAYS];
extern const char *const WT_NOMS_CONTINENTS[WT_NB_CONTINENTS];

#endif
