/* Mode World Tour : 115 pays, 230 joueurs (1 femme + 1 homme par pays),
   filtre par continent, sauvegarde de progression, hymnes et décors HD dédiés. */
#ifndef WORLD_TOUR_H
#define WORLD_TOUR_H

#include <ngdevkit/types.h>
#include "jeu.h"
#include "world_tour_data.h"
#include "speciaux_data.h"

/* Charge la progression World Tour depuis le stockage persistant. */
void world_tour_init(void);

/* Lance l'écran World Tour (sélection continent / pays / adversaire F-H-Duo + matchs). */
void world_tour_jouer(const OptionsJeu *base_opt);

/* Progression : les pays s'ouvrent un par un, par difficulté croissante (ordre fixe).
   Battre un pays (joueuse, joueur ou duo) débloque ses deux joueurs pour la partie libre
   et le jeu en ligne. La progression est sauvegardée à chaque victoire. */
u8 world_tour_pays_battu(u8 pid);
u8 world_tour_pays_ouvert(u8 pid);
u8 world_tour_nb_battus(void);
/* Pays de rang r (0 = le plus facile) dans l'ordre de progression. */
u8 world_tour_pays_rang(u8 r);
/* wtid : 1..230 = (pays*2 + sexe) + 1. 1 si son pays est battu. */
u8 world_tour_joueur_debloque(u8 wtid);
/* Joueur World Tour d'un wtid (NULL si wtid hors 1..230). */
const WtJoueur *world_tour_joueur(u8 wtid);
const char *world_tour_style(u8 wtid);
/* Pays d'un joueur (nom ASCII court, code à 3 lettres) ; groupe pour un personnage spécial. */
const char *world_tour_origine(u8 wtid);
const char *world_tour_iso(u8 wtid);
/* Personnages spéciaux (WT_ID_SPECIAL..WT_ID_MAX) : débloqués quand les 115 pays sont battus. */
u8 world_tour_speciaux_debloques(void);
/* Tenue portée par Fanny (gagnée au quiz bonus d'un pays) : 0 = classique, 1..115 = pays + 1. */
u8 world_tour_tenue(void);

#endif
