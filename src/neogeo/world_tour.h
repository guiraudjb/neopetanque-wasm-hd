/* Mode World Tour : 115 pays, 230 joueurs (1 femme + 1 homme par pays),
   filtre par continent, sauvegarde de progression, hymnes et décors HD dédiés. */
#ifndef WORLD_TOUR_H
#define WORLD_TOUR_H

#include <ngdevkit/types.h>
#include "jeu.h"

/* Charge la progression World Tour depuis le stockage persistant. */
void world_tour_init(void);

/* Lance l'écran World Tour (sélection continent / pays / adversaire F-H-Duo + matchs). */
void world_tour_jouer(const OptionsJeu *base_opt);

#endif
