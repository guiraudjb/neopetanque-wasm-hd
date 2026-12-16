/* Préférences du joueur persistées dans la RAM sauvegardée (_backup_ram). */
#ifndef PREFS_H
#define PREFS_H

#include <ngdevkit/types.h>

enum { FORMAT_13PTS = 0, FORMAT_11PTS, FORMAT_5MENES, NB_FORMATS };
enum { CHRONO_40S = 0, CHRONO_20S, CHRONO_SANS, NB_CHRONOS };
enum { JAUGE_LENTE = 0, JAUGE_NORMALE_OPT, JAUGE_RAPIDE, NB_JAUGES };
enum { AIDES_COMPLETES = 0, AIDES_CARTE, AIDES_AUCUNE, NB_AIDES };
enum { DIFF_FACILE = 0, DIFF_NORMAL, DIFF_DIFFICILE, DIFF_TRES_DUR, NB_DIFFICULTES };

typedef struct {
    u8 musique;         /* 1 = OUI, 0 = NON */
    u8 bruitages;       /* 1 = OUI, 0 = NON */
    u8 format;          /* FORMAT_13PTS, FORMAT_11PTS, FORMAT_5MENES */
    u8 chrono;          /* CHRONO_40S, CHRONO_20S, CHRONO_SANS (AES/Web) */
    u8 jauge;           /* JAUGE_LENTE (160 = 2,7 s), JAUGE_NORMALE_OPT (120 = 2,0 s), JAUGE_RAPIDE (90 = 1,5 s) */
    u8 defi_1j;         /* 1 = OUI, 0 = NON (Nouveau Challenger en 1J AES) */
    u8 cinematiques;    /* 1 = OUI, 0 = NON */
    u8 ralenti;         /* 1 = OUI, 0 = NON */
    u8 aides_visee;     /* AIDES_COMPLETES, AIDES_CARTE, AIDES_AUCUNE */
    u8 reduire_flashs;  /* 0 = NON, 1 = OUI */
    /* Ajouté ensuite : 0 (sauvegarde d'une version antérieure) donne DIFF_NORMAL. */
    u8 difficulte;      /* 0 : normal, 1 : facile, 2 : difficile, 3 : très dur (prefs_difficulte) */
} Prefs;

void prefs_init(void);
const Prefs *prefs_get(void);
Prefs *prefs_edit(void);
void prefs_sauvegarder(void);
void prefs_reinitialiser(void);
u8 prefs_vitesse_jauge(u8 code);
u8 prefs_difficulte(void);
void prefs_regler_difficulte(u8 d);

#endif
