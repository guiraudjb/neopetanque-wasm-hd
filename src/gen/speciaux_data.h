/* Personnages spéciaux (identifiants 231..232), débloqués en fin de World Tour.
   Généré par tools/gen_speciaux.py : ne pas modifier. */
#ifndef SPECIAUX_DATA_H
#define SPECIAUX_DATA_H

#include "world_tour_data.h"

#define WT_NB_SPECIAUX 2
#define WT_ID_SPECIAL  231
#define WT_ID_MAX      (WT_NB_PAYS * 2 + WT_NB_SPECIAUX)

typedef struct {
    WtJoueur joueur;
    const char *groupe;  /* ASCII majuscule court (à la place du pays) */
    const char *iso;     /* 3 lettres */
} WtSpecial;

extern const WtSpecial WT_SPECIAUX[WT_NB_SPECIAUX];

/* Terrains spéciaux : wt_pays WT_TERRAIN_SPECIAL..WT_TERRAIN_MAX (à la suite des pays). */
#define WT_NB_TERRAINS_SPECIAUX 1
#define WT_TERRAIN_SPECIAL      (WT_NB_PAYS + 1)
#define WT_TERRAIN_MAX          (WT_NB_PAYS + WT_NB_TERRAINS_SPECIAUX)

typedef struct {
    const char *nom;     /* ASCII majuscule, 17 caractères au plus */
    u8 sol;              /* 0..4 comme les pays */
} WtTerrainSpecial;

extern const WtTerrainSpecial WT_TERRAINS_SPECIAUX[WT_NB_TERRAINS_SPECIAUX];

#endif
