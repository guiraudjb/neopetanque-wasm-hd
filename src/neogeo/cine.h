#ifndef CINE_H
#define CINE_H
/* Cinématiques plein écran, style manga : tirs remarquables, beaux points et exploits. */
enum {
    CINE_AUCUNE = 0,
    /* Tirs (cine_tir) */
    CINE_CARREAU, CINE_PATINE, CINE_CHOC,
    CINE_PALET, CINE_CASQUETTE, CINE_DOUBLE, CINE_BUT_NOYE, CINE_SAUTEE,
    /* Beaux points (cine_point) */
    CINE_BIBERON, CINE_PARFAIT, CINE_DEVANT,
    CINE_BOULE_DEVANT, CINE_BEC, CINE_POUSSEE,
    /* Exploits de mène / partie (cine_exploit) */
    CINE_MENE_PLEINE, CINE_FANNY
};
/* Cinématique de tir : carreau, patine, choc, palet, casquette, doublé, but noyé, sautée.
   carreau : 1 si le tir est un carreau pur (pour CINE_CARREAU / CINE_PATINE). */
void cine_tir(u8 type, u8 carreau, u8 interruptible);
/* Cinématique de beau point : biberon, point parfait, devant de boule, boule devant, bec, poussée. */
void cine_point(u8 type, u8 interruptible);
/* Cinématique d'exploit : mène pleine, Fanny (13-0). */
void cine_exploit(u8 type, u8 interruptible);
#endif
