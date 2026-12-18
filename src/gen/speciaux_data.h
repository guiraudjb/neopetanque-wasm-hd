/* Personnages spéciaux (identifiants 231..234), débloqués en fin de World Tour.
   Généré par tools/gen_speciaux.py : ne pas modifier. */
#ifndef SPECIAUX_DATA_H
#define SPECIAUX_DATA_H

#include "world_tour_data.h"

#define WT_NB_SPECIAUX 4
#define WT_ID_SPECIAL  231
#define WT_ID_MAX      (WT_NB_PAYS * 2 + WT_NB_SPECIAUX)

typedef struct {
    WtJoueur joueur;
    const char *groupe;  /* ASCII majuscule court (à la place du pays) */
    const char *iso;     /* 3 lettres */
} WtSpecial;

extern const WtSpecial WT_SPECIAUX[WT_NB_SPECIAUX];

#endif
