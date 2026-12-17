/* Déroulement d'une partie : mènes, lancer du but, visée, jauge, vol, comptage. */
#ifndef JEU_H
#define JEU_H

#include <ngdevkit/types.h>
#include "regles.h"

/* MODE_HISTOIRE : Fanny (équipe 0, joueur humain) affronte un adversaire choisi (adversaire). */
/* MODE_BONUS : épreuve bonus entre deux adversaires (Fanny seule, 5 boules, epreuve). */
typedef enum { MODE_1J = 0, MODE_2J, MODE_HISTOIRE, NB_MODES, MODE_DEMO = NB_MODES, MODE_BONUS } ModeJeu;
enum { EPREUVE_PRECISION = 0, EPREUVE_SOUCHE, EPREUVE_OEUF, NB_EPREUVES,
       EPREUVE_QUIZ = NB_EPREUVES };     /* quiz de Fanny (World Tour) : hors menu des épreuves */
#define BOULES_QUIZ 3           /* boules pour toucher une des trois cibles-réponses */
#define QUIZ_TRICHE 254         /* jeu_quiz_reponse : bouton « Gagner » du mode triche */
#define BOULES_EPREUVE 5
/* Points bonus du joueur (mode histoire) : beaux coups en match, réussites en épreuve. */
#define BONUS_TIR          150      /* tir réussi qui prend le point */
#define BONUS_CARREAU      300
#define BONUS_PALET        250      /* boule qui reste près de l'impact */
#define BONUS_CASQUETTE    350      /* tir au fer à côté du but sans le bouger */
#define BONUS_DOUBLE       400      /* deux boules adverses dégagées en un coup */
#define BONUS_BUT_NOYE     250      /* but sorti pour sauver la mène */
#define BONUS_SAUTEE       350      /* tir au fer par-dessus une boule écran */
#define BONUS_BIBERON      300      /* la boule pointée touche le cochonnet et prend le point */
#define BONUS_PARFAIT      200      /* à 3 cm au plus du cochonnet, et prend le point */
#define BONUS_DEVANT       150      /* devant de boule (contre boule adverse) qui prend le point */
#define BONUS_BOULE_DEVANT 150      /* boule devant le cochonnet qui prend le point */
#define BONUS_BEC          200      /* s'appuie sur une boule pour prendre le point */
#define BONUS_POUSSEE      250      /* poussée du but qui apporte 2+ points */
#define BONUS_MENE_PLEINE  400      /* toutes les boules de l'équipe marquent */
#define BONUS_FANNY        500      /* victoire à zéro (Fanny) */
enum { FANNY = 0, MARIUS, KADER, LUCIEN, AMINA, MEI, NB_PERSOS };
/* Résultat d'une partie (jeu_resultat) : équipe gagnante 0 ou 1, ou : */
#define RES_INTERROMPUE (-1)    /* A ou START pendant la démo */
#define RES_DEFI        (-2)    /* le joueur 2 a appuyé sur START : nouveau challenger */
#define RES_QUITTER     (-3)    /* le joueur a quitté depuis le menu Pause */

typedef struct {
    u8 mode;            /* ModeJeu */
    u8 formation;       /* Formation */
    u8 terrain;
    u8 niveau;          /* IA : 0 à 3 */
    uint32_t graine;
    u8 arcade;          /* 1 : BIOS en mode MVS (crédits), fin de partie : retour au BIOS */
    u8 manette_j2;      /* 1 : les Bleus jouent avec la manette 2 (seul le joueur 2 a payé) */
    u8 distribution;    /* composition des équipes (0 à 3), voir DISTRIBUTIONS dans jeu.c */
    u8 menes_max;       /* 0 : partie complète ; sinon la partie s'arrête après ce nombre de mènes (démo) */
    u8 aux_points;      /* avec menes_max : après ces mènes, l'équipe qui mène gagne (égalité : mène décisive) */
    u8 vif;             /* arcade : temps morts raccourcis, chrono de 12 s */
    u8 adversaire;      /* MODE_HISTOIRE : personnage de l'équipe 1 (tête-à-tête) */
    u8 jauge;           /* vitesse de la jauge : images pour la remplir (90 = 1,5 s) */
    u8 challenger;      /* MODE_2J après un défi : 1 + personnage du joueur 2 (0 : équipes selon distribution) */
    u8 epreuve;         /* MODE_BONUS : EPREUVE_PRECISION, EPREUVE_SOUCHE ou EPREUVE_OEUF */
    u8 cible;           /* score cible (0 : POINTS_PARTIE = 13 ; sinon 11 ou 13) */
    u8 sans_chrono;     /* 1 : pas de chronomètre de coup (AES uniquement) */
    u8 demo_auto;       /* 1 : démo automatique (y compris en MODE_BONUS) */
    u8 coups_max;       /* 0 : illimité ; sinon arrête la démo après ce nombre de coups */
    u8 wt_pays;         /* 0 : hors World Tour ; 1..115 : pays World Tour (indice wt_pays - 1) */
    u8 wt_adv_mode;     /* 0 : joueuse (F), 1 : joueur (H), 2 : duo mixte (F+H, doublette) */
    u8 en_ligne;        /* 1 : match multijoueur en ligne (WebSocket) */
    u8 mon_equipe;      /* 0 : équipe Bleue (hôte), 1 : équipe Rouge (invité) */
    u8 compo;           /* 1 : équipes composées joueur par joueur (partie libre, en ligne) */
    u8 compo_perso[2][3]; /* archétype (FANNY..MEI) de chaque membre, capitaine d'abord */
    u8 compo_wt[2][3];  /* 0 : légende ; 1..230 : joueur World Tour, (pays*2 + sexe) + 1 (sexe 1 = H) */
    char nom_j1[16];    /* pseudo équipe 0 en ligne (ASCII majuscules) */
    char nom_j2[16];    /* pseudo équipe 1 en ligne (ASCII majuscules) */
} OptionsJeu;

void jeu_demarrer(const OptionsJeu *o);

/* Une image de jeu. Renvoie 1 quand la partie est finie et que le joueur a validé. */
int jeu_image(void);

/* 1 si la dernière partie a été interrompue (A pendant la démo). */
int jeu_interrompu(void);
/* Équipe gagnante de la dernière partie, ou RES_INTERROMPUE, RES_DEFI. */
int jeu_resultat(void);
/* Le joueur 2 arrive en cours de partie à un joueur : la partie s'arrête (RES_DEFI). */
void jeu_defi(void);
/* 1 si une partie à un joueur est en cours (un challenger peut arriver). */
int jeu_defi_possible(void);
/* Points bonus gagnés par l'équipe 0 (joueur humain) pendant la dernière partie ou épreuve. */
u16 jeu_bonus(void);
/* Quiz de Fanny (EPREUVE_QUIZ) : les trois réponses, posées sur trois boules-cibles numérotées,
   et l'en-tête (« QUESTION 1/3 »). À appeler avant jeu_demarrer. */
void jeu_quiz_preparer(const char *const choix[3], const char *entete);
/* Cible touchée en premier (0..2), 255 si aucune après BOULES_QUIZ boules, QUIZ_TRICHE. */
u8 jeu_quiz_reponse(void);
/* Score final de l'équipe e (points de pétanque) de la dernière partie. */
u8 jeu_points(int e);

void jeu_capitaines(u8 distribution, u8 *c0, u8 *c1);
u8   jeu_equipier(u8 distribution, u8 e, u8 k);   /* k-ième joueur de l'équipe e (0 : capitaine) */

#endif
