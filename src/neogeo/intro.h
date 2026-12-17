#ifndef INTRO_H
#define INTRO_H
#include <ngdevkit/types.h>
/* Gros plans animés façon jeux de combat Neo Geo (bande de couleur, personnage qui arrive,
   expression). Fanny fait un clin d'œil ; les adversaires ont chacun la leur. */
void intro_fanny(void);
/* perso : FANNY, MARIUS, KADER, LUCIEN (jeu.h). l1, l2 : deux lignes de texte sous la bande
   (0 : le nom du personnage seul). Renvoie 1 si A ou START l'a abrégée. */
int intro_perso(u8 perso, const char *l1, const char *l2);
/* Face-à-face avant un match : joueur à gauche, adversaire à droite, emblème « VS ». */
int intro_versus(u8 joueur, u8 adv, const char *l1, const char *l2);
/* Face-à-face World Tour : nom personnalisé à droite + hymne national court du pays (0..114). */
int intro_versus_wt(u8 joueur, u8 adv_arch, const char *nom_adv, const char *l1, const char *l2, int wt_pays);
/* Match en ligne : noms libres des deux côtés, planche World Tour (tag 128 / 144) ou archétype (0). */
int intro_versus_en_ligne(u8 joueur, u8 adv, const char *nom_g, const char *nom_d, u8 tag_g, u8 tag_d,
                          const char *l1, const char *l2, int wt_pays);
/* Panneau « NOUVEAU CHALLENGER ! » : le joueur 2 entre en cours de partie. */
void intro_challenger(void);
#endif
