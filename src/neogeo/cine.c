/* Cinématiques de coups remarquables, façon manga : gros plan de profil.
   Tirs :
     CINE_CARREAU   : la boule adverse s'envole, celle du tireur reste exactement à sa place ;
     CINE_PATINE    : la boule du tireur recule après l'impact ;
     CINE_CHOC      : impact classique, les deux boules partent ;
     CINE_PALET     : quasi-carreau, la boule du tireur glisse court et reste dans le jeu ;
     CINE_CASQUETTE : tir raté, la boule coiffe la cible par le dessus et passe ; la cible ne bouge pas ;
     CINE_DOUBLE    : deux boules adverses éjectées en un seul tir ;
     CINE_BUT_NOYE  : le tireur fracasse le cochonnet hors limites pour sauver la mène ;
     CINE_SAUTEE    : haute cloche par-dessus une boule-obstacle pour frapper la cible derrière.
   Beaux points :
     CINE_BIBERON      : la boule embrasse le cochonnet (cœur) ;
     CINE_PARFAIT      : arrêt à un souffle du cochonnet ;
     CINE_DEVANT       : vrai devant de boule collé devant la boule adverse ;
     CINE_BOULE_DEVANT : boule devant le cochonnet (« boule d'argent ») ;
     CINE_BEC          : léger appui sur une boule pour dévier vers le cochonnet ;
     CINE_POUSSEE      : le cochonnet est poussé vers les boules alliées.
   Exploits :
     CINE_MENE_PLEINE  : toutes les boules marquent dans la mène ;
     CINE_FANNY        : victoire sans encaisser un seul point (13-0). */
#include <ngdevkit/neogeo.h>
#include <ngdevkit/bios-ram.h>
#include "horloge.h"
#include "video.h"
#include "son.h"
#include "scene.h"
#include "ihm.h"
#include "prefs.h"
#include "cine.h"

#define HW_CINE      HW_MONDE
#define HW_CINE_FIN  HW_HUD
#define SOL_Y        176                /* haut de la bande de sol */
#define CIBLE_X      196                /* centre de la boule visée */
#define BOULE_Y      (SOL_Y - 47)       /* centre des boules posées */
#define CONTACT_X    (CIBLE_X - 96)     /* centre de la boule du tireur au contact */
#define BUT_X        214                /* centre du cochonnet */
#define BUT_Y        (SOL_Y - 46)       /* coin haut du sprite (48 px, cochonnet posé au sol) */
#define DEVANT_BX    224                /* centre de la boule adverse dans le devant de boule */
#define T_CHOC       36
#define T_ROULE      70
#define FOND         MMAP_PALBANK1[4095]
#define LIGNE_TXT    25

static u16 hw;

static void boule(u16 base, s16 cx, s16 cy, u16 phase)
{
    hw = video_sprite(hw, base + (phase & 3), (s16)(cx - 48), (s16)(cy - 48), ZOOM_PLEIN);
}

static void texte_def(u16 def, u16 t)
{
    /* Le texte arrive en grandissant (6 images), centré en x = 160, y = 40. */
    s16 l = (s16)(SPRITES[def].larg * 16);
    u8 k = t >= 6 ? 15 : (u8)(3 + t * 2);
    s16 lz = (s16)((l * (k + 1)) / 16), hz = (s16)((48 * (k + 1)) / 16);
    hw = video_sprite_hv(hw, def, (s16)(160 - lz / 2), (s16)(40 - hz / 2), k, (u8)(k * 17));
}

static int cine_interrompue(u8 interruptible)
{
    return interruptible &&
           ((bios_p1change & (CNT_A | CNT_B)) || (bios_p2change & (CNT_A | CNT_B)) ||
            (bios_statchange & (CNT_START1 | CNT_START2)));
}

/* ---------------------------------------------------------------- tirs remarquables */

void cine_tir(u8 type, u8 carreau, u8 interruptible)
{
    static const s8 SEC[16] = { -6, 6, -5, 5, -4, 4, -3, 3, -2, 2, -2, 2, -1, 1, 0, 0 };
    static const s8 DIR[6][2] = { { 1, -2 }, { 2, -1 }, { 2, 1 }, { 1, 2 }, { -1, -2 }, { -1, 2 } };
    u16 t, fin_choc = (type == CINE_CHOC || type == CINE_DOUBLE) ? T_CHOC + 16 : T_CHOC + 12;
    u16 duree = fin_choc + 100;
    s16 cible_x = type == CINE_SAUTEE ? 216 : type == CINE_DOUBLE ? 176 : type == CINE_CASQUETTE ? 172 : CIBLE_X;
    s16 contact_x = (s16)(cible_x - (type == CINE_BUT_NOYE ? 70 : type == CINE_CASQUETTE ? 30 : 96));
    s16 contact_y = type == CINE_CASQUETTE ? BOULE_Y - 90 : BOULE_Y;
    s16 ax = -48, ay = 0, bx = cible_x, by = BOULE_Y;
    s16 b2x = (s16)(cible_x + 76), b2y = BOULE_Y;
    u16 pa = 0, pb = 0;
    s32 defile = 0;
    u16 def_txt;
    u8 voix;
    const char *expl;

    switch (type) {
    case CINE_PALET:
        def_txt = SPR_CINE_TXT_PALET; voix = SND_VOIX_PALET;
        expl = "QUASI CARREAU : LA BOULE RESTE EN JEU";
        break;
    case CINE_CASQUETTE:
        def_txt = SPR_CINE_TXT_CASQUETTE; voix = SND_VOIX_CASQUETTE;
        expl = "EFFLEUREE SUR LE DESSUS : ELLE RESTE LA";
        break;
    case CINE_DOUBLE:
        def_txt = SPR_CINE_TXT_DOUBLE; voix = SND_VOIX_DOUBLE;
        expl = "DEUX BOULES CHASSEES D'UN SEUL TIR !";
        break;
    case CINE_BUT_NOYE:
        def_txt = SPR_CINE_TXT_BUT_NOYE; voix = SND_VOIX_BUT_NOYE;
        expl = "LE COCHONNET EST SORTI DU JEU !";
        break;
    case CINE_SAUTEE:
        def_txt = SPR_CINE_TXT_SAUTEE; voix = SND_VOIX_SAUTEE;
        expl = "PASSEE PAR-DESSUS L'OBSTACLE PLEIN FER";
        break;
    default:
        def_txt = carreau ? SPR_CINE_TXT_CARREAU : SPR_CINE_TXT_TIR;
        voix = carreau ? SND_VOIX_CARREAU : SND_VOIX_TIR;
        expl = type == CINE_CARREAU ? "LA BOULE ADVERSE S'ENVOLE, LA VOTRE RESTE !"
             : type == CINE_PATINE  ? "LA BOULE DU TIREUR RECULE APRES LE CHOC"
                                    : "LA BOULE ADVERSE EST CHASSEE";
        break;
    }

    ihm_bandeau_effacer();
    ihm_carte_cacher();
    ihm_icone_cacher();
    ihm_jauge_cacher();
    ihm_portraits_hud_cacher();
    for (t = 0; t < duree; t++) {
        u16 d = t > fin_choc ? (u16)(t - fin_choc) : 0;
        u8 choc = t >= T_CHOC && t < fin_choc;
        s16 sx = choc && (t - T_CHOC) < 16 ? SEC[t - T_CHOC] : 0;
        s16 sy = choc && (t - T_CHOC) < 16 ? (s16)(SEC[t - T_CHOC] / 2) : 0;
        if (t < T_CHOC) {
            s32 q = T_CHOC - t;
            s16 y_haut = type == CINE_SAUTEE ? 14 : type == CINE_CASQUETTE ? -30 : 36;
            ax = (s16)(-48 + ((s32)(contact_x + 48) * t) / T_CHOC);
            if (type == CINE_SAUTEE) {
                /* Haute cloche : passe bien au-dessus de la boule-obstacle en x = 96. */
                s32 mid = (s32)t - (T_CHOC / 2);
                s32 arc = (mid * mid * (BOULE_Y - y_haut)) / ((T_CHOC / 2) * (T_CHOC / 2));
                ay = (s16)(y_haut + arc);
            } else {
                ay = (s16)(contact_y - (s16)((q * q * (contact_y - y_haut)) / (T_CHOC * T_CHOC)));
            }
            if (t % 2 == 0) pa++;
            defile += 10;
        } else if (choc) {
            ax = contact_x; ay = contact_y;
            if (t == T_CHOC) son_jouer(SND_CHOC);
        } else {
            if (d == 1) son_jouer(type == CINE_CASQUETTE ? SND_DECEPTION : SND_APPLAUDISSEMENTS);
            if (type == CINE_CASQUETTE) {
                /* La boule du tireur rebondit par-dessus la cible, qui tremble à peine, et file. */
                ax = (s16)(contact_x + d * 5);
                ay = (s16)(contact_y - d * 3 + (d * d) / 8);
                if (ay > BOULE_Y) ay = BOULE_Y;
                bx = (s16)(cible_x + (d < 16 ? SEC[d] / 2 : 0));
                if (d % 2 == 0) pa++;
            } else if (type == CINE_CARREAU) {
                ax = (s16)(contact_x + (d < 16 ? d * 6 : 96));
                if (d < 28 && d % 2 == 0) pa++;
                bx = (s16)(cible_x + d * 11);
                by = (s16)(BOULE_Y - d * 6 + (d * d) / 4);
                pb++;
            } else if (type == CINE_PATINE) {
                ax = (s16)(contact_x - (d < 36 ? (d * (72 - d)) / 24 : 54));
                if (d < 44 && d % 2 == 0) pa--;
                bx = (s16)(cible_x + d * 12);
                by = (s16)(BOULE_Y - d * 5 + (d * d) / 4);
                pb++;
            } else if (type == CINE_PALET) {
                ax = (s16)(contact_x + (d < 24 ? (d * (48 - d)) / 12 + 30 : 78));
                if (d < 28 && d % 2 == 0) pa++;
                bx = (s16)(cible_x + d * 11);
                by = (s16)(BOULE_Y - d * 5 + (d * d) / 4);
                pb++;
            } else if (type == CINE_DOUBLE) {
                ax = (s16)(contact_x + d * 5);
                bx = (s16)(cible_x + d * 10);
                by = (s16)(BOULE_Y - d * 6 + (d * d) / 5);
                b2x = (s16)(cible_x + 76 + d * 12);
                b2y = (s16)(BOULE_Y - d * 4 + (d * d) / 5);
                if (d % 2 == 0) pa++;
                pb++;
            } else if (type == CINE_BUT_NOYE) {
                ax = (s16)(contact_x + d * 4);
                bx = (s16)(cible_x + d * 14);
                by = (s16)(BUT_Y - d * 8 + (d * d) / 6);
                if (d % 2 == 0) pa++;
            } else {
                /* CINE_CHOC, CINE_SAUTEE */
                ax = (s16)(contact_x + d * 6);
                bx = (s16)(cible_x + d * 12);
                by = (s16)(BOULE_Y - d * 5 + (d * d) / 4);
                if (d % 2 == 0) pa++;
                pb++;
            }
            defile += 3;
        }
        /* ---- dessin */
        hw = HW_CINE;
        if (choc) {
            hw = video_sprite(hw, SPR_CINE_CONCENTRATION_1 + ((t / 2) & 1), 0, 0, ZOOM_PLEIN);
        } else {
            s16 x = (s16)(-(s16)(((defile % 96) + 96) % 96));
            hw = video_sprite(hw, SPR_CINE_VITESSE, x, 0, ZOOM_PLEIN);
            hw = video_sprite(hw, SPR_CINE_SOL, 0, SOL_Y, ZOOM_PLEIN);
        }
        if (type == CINE_SAUTEE) {
            /* Boule-obstacle posée au premier plan devant la cible : la boule A passe par-dessus. */
            boule(SPR_CINE_BOULE_B_0, 96, BOULE_Y, 2);
        }
        if (t < T_CHOC && ax > 0)
            hw = video_sprite(hw, SPR_CINE_TRAINEE, (s16)(ax - 76), (s16)(ay - 12), ZOOM_PLEIN);
        if ((type == CINE_PATINE || type == CINE_PALET) && d > 0 && d < 32)
            hw = video_sprite(hw, (u16)(SPR_CINE_POUSSIERE_1 + ((d / 11) < 3 ? (d / 11) : 2)),
                              (s16)(ax - 24), (s16)(SOL_Y - 30), ZOOM_PLEIN);
        if (type == CINE_BUT_NOYE) {
            if (bx < 360) hw = video_sprite(hw, SPR_CINE_BUT, (s16)(bx - 24 + sx), (s16)(by + sy), ZOOM_PLEIN);
        } else {
            if (bx < 380) boule(SPR_CINE_BOULE_B_0, (s16)(bx + sx), (s16)(by + sy), pb);
            if (type == CINE_DOUBLE && b2x < 380) boule(SPR_CINE_BOULE_B_0, (s16)(b2x + sx), (s16)(b2y + sy), (u16)(pb + 2));
        }
        if (ax > -90 && ax < 380) boule(SPR_CINE_BOULE_A_0, (s16)(ax + sx), (s16)(ay + sy), pa);
        if (choc) {
            u8 k;
            s16 ix = type == CINE_CASQUETTE ? (s16)(contact_x + 15) : (s16)(contact_x + 48);
            s16 iy = type == CINE_CASQUETTE ? BOULE_Y - 45 : BOULE_Y;
            hw = video_sprite(hw, SPR_CINE_ETOILE_1 + ((t / 3) & 1), (s16)(ix - 64), (s16)(iy - 64), ZOOM_PLEIN);
            if (type == CINE_CHOC || type == CINE_DOUBLE || type == CINE_BUT_NOYE || type == CINE_SAUTEE) {
                s16 r = (s16)((t - T_CHOC) * 3);
                for (k = 0; k < 6; k++)
                    hw = video_sprite(hw, ((t + k) & 2) ? SPR_ETINCELLE_1 : SPR_ETINCELLE_2,
                                      (s16)(ix - 8 + DIR[k][0] * r / 2),
                                      (s16)(iy - 8 + DIR[k][1] * r / 2), ZOOM_PLEIN);
            }
        }
        if (t >= fin_choc + 8) texte_def(def_txt, (u16)(d - 8));
        if (t == fin_choc + 8) son_jouer(voix);
        video_masquer(hw, HW_CINE_FIN);
        FOND = (!prefs_get()->reduire_flashs && (t == T_CHOC || t == T_CHOC + 1)) ? 0x7fff : 0x0000;
        if (t >= fin_choc && d == 14) ihm_centre(LIGNE_TXT, PAL_BLANC, expl);
        if (t > 12 && cine_interrompue(interruptible)) break;
        attendre_image();
    }
    FOND = 0x0000;
    video_masquer(HW_CINE, HW_CINE_FIN);
    ihm_effacer_ligne(LIGNE_TXT);
}

/* ---------------------------------------------------------------- beaux points */

void cine_point(u8 type, u8 interruptible)
{
    u16 t, duree = 170;
    s16 arret;
    s16 ax = -60, but_dx = 0, appui_dx = 0;
    u16 pa = 0;
    s32 defile = 0;
    u16 def_txt;
    u8 voix;
    const char *expl;

    switch (type) {
    case CINE_BIBERON:
        arret = BUT_X - 66; def_txt = SPR_CINE_TXT_BIBERON; voix = SND_VOIX_BIBERON;
        expl = "LA BOULE EMBRASSE LE COCHONNET";
        break;
    case CINE_PARFAIT:
        arret = BUT_X - 74; def_txt = SPR_CINE_TXT_PARFAIT; voix = SND_VOIX_PARFAIT;
        expl = "A UN SOUFFLE DU COCHONNET";
        break;
    case CINE_DEVANT:
        arret = DEVANT_BX - 98; def_txt = SPR_CINE_TXT_DEVANT; voix = SND_VOIX_DEVANT;
        expl = "DEVANT LA BOULE ADVERSE : TIR GENE";
        break;
    case CINE_BOULE_DEVANT:
        arret = BUT_X - 98; def_txt = SPR_CINE_TXT_BOULE_DEVANT; voix = SND_VOIX_BOULE_DEVANT;
        expl = "BOULE DEVANT, BOULE D'ARGENT !";
        break;
    case CINE_BEC:
        arret = BUT_X - 72; def_txt = SPR_CINE_TXT_BEC; voix = SND_VOIX_BEC;
        expl = "APPUI SUR LA BOULE : POINT GAGNE !";
        break;
    default: /* CINE_POUSSEE */
        arret = 148; def_txt = SPR_CINE_TXT_POUSSEE; voix = SND_VOIX_POUSSEE;
        expl = "LE COCHONNET POUSSE VERS VOS BOULES !";
        break;
    }

    ihm_bandeau_effacer();
    ihm_carte_cacher();
    ihm_icone_cacher();
    ihm_jauge_cacher();
    ihm_portraits_hud_cacher();
    son_jouer(SND_ROULE);
    for (t = 0; t < duree; t++) {
        u8 pose = t >= T_ROULE && t < T_ROULE + 14;          /* arrêt sur image à l'arrivée */
        if (t < T_ROULE) {
            s32 u = ((s32)(T_ROULE - t) << 8) / T_ROULE;     /* 256 → 0 */
            ax = (s16)(arret - (((s32)(arret + 60) * ((u * u) >> 8)) >> 8));
            if (t < 30 || (t < 50 && t % 2 == 0) || t % 4 == 0) pa++;
            defile += (u >> 4) + 1;
        }
        /* CINE_BEC : petit choc sur la boule d'appui en passant à t = 42 */
        if (type == CINE_BEC && t == 42) son_jouer(SND_CHOC);
        if (type == CINE_BEC && t >= 42 && t < 54) appui_dx = (s16)((t - 42) / 3);
        /* CINE_POUSSEE : contact avec le cochonnet à t = 42, qui glisse vers la boule alliée */
        if (type == CINE_POUSSEE && t == 42) son_jouer(SND_CHOC);
        if (type == CINE_POUSSEE && t >= 42) {
            u16 k = t < T_ROULE + 10 ? (u16)(t - 42) : (u16)(T_ROULE + 10 - 42);
            but_dx = (s16)(k * 2);
        }
        if (t == T_ROULE) {
            son_jouer(type == CINE_BIBERON ? SND_CHOC : SND_VALIDE);
        }
        if (type == CINE_BIBERON && t >= T_ROULE && t < T_ROULE + 8) but_dx = (s16)((t - T_ROULE) / 2);
        if (t == T_ROULE + 14) son_jouer(SND_APPLAUDISSEMENTS);
        /* ---- dessin */
        hw = HW_CINE;
        if (pose) hw = video_sprite(hw, SPR_CINE_CONCENTRATION_1 + ((t / 2) & 1), 0, 0, ZOOM_PLEIN);
        else {
            s16 x = (s16)(-(s16)(((defile % 96) + 96) % 96));
            hw = video_sprite(hw, SPR_CINE_VITESSE, x, 0, ZOOM_PLEIN);
            hw = video_sprite(hw, SPR_CINE_SOL, 0, SOL_Y, ZOOM_PLEIN);
        }
        if (type == CINE_DEVANT) {
            hw = video_sprite(hw, SPR_CINE_BUT, 50, (s16)(BUT_Y - 8), ZOOM_PLEIN);
            boule(SPR_CINE_BOULE_B_0, DEVANT_BX, BOULE_Y, 1);
        } else if (type == CINE_BEC) {
            /* Boule d'appui légèrement en arrière-plan, frôlée au passage. */
            boule(SPR_CINE_BOULE_B_0, (s16)(104 + appui_dx), (s16)(BOULE_Y - 12), 2);
            hw = video_sprite(hw, SPR_CINE_BUT, (s16)(BUT_X - 24), BUT_Y, ZOOM_PLEIN);
        } else if (type == CINE_POUSSEE) {
            /* Boule alliée au fond à droite qui attend le cochonnet poussé. */
            boule(SPR_CINE_BOULE_A_0, 286, (s16)(BOULE_Y - 8), 0);
            hw = video_sprite(hw, SPR_CINE_BUT, (s16)(154 + but_dx), BUT_Y, ZOOM_PLEIN);
        } else {
            hw = video_sprite(hw, SPR_CINE_BUT, (s16)(BUT_X - 24 + but_dx), BUT_Y, ZOOM_PLEIN);
        }
        if (ax > -90) boule(SPR_CINE_BOULE_A_0, ax, BOULE_Y, pa);
        if (type == CINE_BEC && t >= 42 && t < 56)
            hw = video_sprite(hw, ((t / 3) & 1) ? SPR_ETINCELLE_1 : SPR_ETINCELLE_2, 112, (s16)(BOULE_Y - 16), ZOOM_PLEIN);
        if (t >= T_ROULE && t < T_ROULE + 40) {
            u16 k = (u16)(t - T_ROULE);
            s16 cx = type == CINE_BIBERON ? BUT_X - 20 :
                     type == CINE_DEVANT  ? (s16)((arret + DEVANT_BX) / 2) :
                     type == CINE_POUSSEE ? (s16)(184 + but_dx) :
                                            (s16)((ax + 46 + BUT_X - 20) / 2);
            if (type == CINE_BIBERON)          /* cœur qui monte du point de contact */
                hw = video_sprite(hw, SPR_CINE_COEUR, (s16)(cx - 16), (s16)(BOULE_Y - 40 - k), ZOOM_PLEIN);
            else if (k < 24)
                hw = video_sprite(hw, (k & 4) ? SPR_ETINCELLE_1 : SPR_ETINCELLE_2, (s16)(cx - 8), (s16)(BOULE_Y - 8), ZOOM_PLEIN);
        }
        if (t >= T_ROULE + 16) texte_def(def_txt, (u16)(t - T_ROULE - 16));
        if (t == T_ROULE + 16) son_jouer(voix);
        video_masquer(hw, HW_CINE_FIN);
        FOND = (!prefs_get()->reduire_flashs && t == T_ROULE) ? 0x7fff : 0x0000;
        if (t == T_ROULE + 24) ihm_centre(LIGNE_TXT, PAL_BLANC, expl);
        if (t > 20 && cine_interrompue(interruptible)) break;
        attendre_image();
    }
    FOND = 0x0000;
    video_masquer(HW_CINE, HW_CINE_FIN);
    ihm_effacer_ligne(LIGNE_TXT);
}

/* ---------------------------------------------------------------- exploits (mène pleine, Fanny 13-0) */

void cine_exploit(u8 type, u8 interruptible)
{
    static const s16 ETOILES[6][2] = { { 44, 62 }, { 276, 66 }, { 70, 126 }, { 250, 122 }, { 116, 86 }, { 204, 88 } };
    u16 t, duree = 150;
    u16 def_txt = type == CINE_FANNY ? SPR_CINE_TXT_FANNY : SPR_CINE_TXT_MENE_PLEINE;
    u8 voix = type == CINE_FANNY ? SND_VOIX_FANNY : SND_VOIX_MENE_PLEINE;
    const char *expl = type == CINE_FANNY ? "VICTOIRE SANS ENCAISSER UN SEUL POINT"
                                          : "TOUTES LES BOULES MARQUENT : CARTON !";
    ihm_bandeau_effacer();
    ihm_carte_cacher();
    ihm_icone_cacher();
    ihm_jauge_cacher();
    ihm_portraits_hud_cacher();
    son_jouer(SND_OVATION);
    for (t = 0; t < duree; t++) {
        u8 k;
        hw = HW_CINE;
        hw = video_sprite(hw, SPR_CINE_CONCENTRATION_1 + ((t / 3) & 1), 0, 0, ZOOM_PLEIN);
        hw = video_sprite(hw, SPR_CINE_SOL, 0, SOL_Y, ZOOM_PLEIN);
        /* Parade de boules et cochonnet en bas de l'écran */
        boule(SPR_CINE_BOULE_A_0, 76, BOULE_Y, (u16)(t / 4));
        hw = video_sprite(hw, SPR_CINE_BUT, 136, BUT_Y, ZOOM_PLEIN);
        boule(SPR_CINE_BOULE_A_0, 244, BOULE_Y, (u16)(t / 4 + 2));
        for (k = 0; k < 6; k++) {
            s16 y = (s16)(ETOILES[k][1] + (((t + k * 7) % 16) < 8 ? -3 : 3));
            hw = video_sprite(hw, ((t / 4 + k) & 1) ? SPR_ETINCELLE_1 : SPR_ETINCELLE_2, ETOILES[k][0], y, ZOOM_PLEIN);
        }
        if (t >= 6) texte_def(def_txt, (u16)(t - 6));
        if (t == 10) son_jouer(voix);
        video_masquer(hw, HW_CINE_FIN);
        FOND = (!prefs_get()->reduire_flashs && (t < 3 || t == 10 || t == 11)) ? 0x7fff : 0x0000;
        if (t == 20) ihm_centre(LIGNE_TXT, PAL_JAUNE, expl);
        if (t > 24 && cine_interrompue(interruptible)) break;
        attendre_image();
    }
    FOND = 0x0000;
    video_masquer(HW_CINE, HW_CINE_FIN);
    ihm_effacer_ligne(LIGNE_TXT);
}
