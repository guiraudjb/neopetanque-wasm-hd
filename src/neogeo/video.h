/* Sprites matériels Neo Geo : placement, réduction, palettes.
 * Un SpriteDef de largeur L tuiles occupe L sprites matériels chaînés (sticky). */
#ifndef VIDEO_H
#define VIDEO_H

#include <ngdevkit/types.h>
#include "sprites.h"

#define PAL_SPRITES_BASE  16     /* palettes 0-15 : calque fixe */
#define ZOOM_PLEIN        255
#ifdef WEB_WASM
#define HW_SPRITES 448          /* sprites matériels étendus HD (381 jeu + portraits HUD) */
#else
#define HW_SPRITES 384          /* sprites matériels (381 utilisables) */
#endif

void video_charger_palettes(void);
/* Fondu au noir de tout l'écran (bloquant, ~12 images), puis retour progressif (video_fondu_pas). */
void video_fondu_sortie(void);
void video_fondu_pas(void);

/* Affiche le sprite def à partir du sprite matériel hw, coin haut gauche en (x, y)
 * pixels écran. zoom : 0-255, 255 = taille réelle. Renvoie le prochain hw libre. */
u16 video_sprite(u16 hw, u16 def, s16 x, s16 y, u8 zoom);

/* Comme video_sprite, avec une réduction horizontale (hz : 0-15, 15 = pleine largeur)
 * indépendante de la réduction verticale (zoom). */
/* Miroir horizontal des sprites dessinés ensuite (personnage qui marche vers la gauche). */
void video_miroir(u8 oui);

/* Rotation 2D des sprites dessinés ensuite (0..255 = 0..360°, pour les boules qui roulent). */
void video_angle(u8 angle);

u16 video_sprite_hv(u16 hw, u16 def, s16 x, s16 y, u8 hz, u8 zoom);

/* Comme video_sprite, mais (x, y) désigne le point d'ancrage bas-centre. */
u16 video_sprite_ancre(u16 hw, u16 def, s16 x, s16 y, u8 zoom);

/* Masque les sprites matériels [hw, fin[. */
void video_masquer(u16 hw, u16 fin);

/* Contexte World Tour HD (web) : chargement dynamique décor/abords/portrait + hymne court.
   pays : -1 pour désactiver, 0..114 pour un pays World Tour ; adv_mode 0 F, 1 H, 2 duo, 3 décor seul. */
void web_wt_set(int pays, int adv_mode, int adv_arch);
void web_wt_hymne(int pays);
/* Joueurs World Tour des équipes composées : wt[e*3+k] (0 = légende), NULL pour effacer.
   Le rendu charge les planches ; tag de sprite 128 + 16 * (e*3+k). */
void web_compo_set(const u8 *wt6);
/* Quiz de Fanny : grande image de la tenue du pays (-1 : aucune) — sprite portrait de Fanny
   dessiné avec l'angle 6 ; tenue portée par Fanny (-1 : classique) ; voix du quiz. */
void web_fanny_quiz(int pays);
void web_fanny_tenue(int pays);
void web_quiz_voix(const char *liste);
/* Mode triche local : 1 (une seule fois) si le bouton « Gagner » a été cliqué. */
int web_triche_prendre(void);

#endif
