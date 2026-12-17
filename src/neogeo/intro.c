/* Gros plans animés façon jeux de combat Neo Geo des années 90 : sur fond noir, une bande à
   lignes de vitesse (couleur du personnage) traverse l'écran, le gros plan arrive par la droite
   avec un éclair blanc, son expression change (clin d'œil de Fanny, sourire en coin de Marius,
   regard de champion de Kader, éclat de rire de Lucien), son nom s'inscrit.
   - Au démarrage : Fanny (intro_fanny).
   - Mode histoire : chaque adversaire avant son match (intro_perso).
   - Joueur 2 en cours de partie : panneau « NOUVEAU CHALLENGER ! » (intro_challenger).
   Environ 4 s ; A ou START l'abrège. */
#include <ngdevkit/neogeo.h>
#include <ngdevkit/bios-ram.h>
#include "horloge.h"
#include "video.h"
#include "son.h"
#include "scene.h"
#include "ihm.h"
#include "jeu.h"
#include "prefs.h"
#include "intro.h"
#include "world_tour.h"

#define HW_INTRO      HW_MONDE
#define HW_INTRO_FIN  (HW_MONDE + 72)   /* face-à-face : 2 x 11 bandes, 2 x 11 bustes, VS */
#define BANDE_Y       64                /* bande de 128 px de haut */
#define PERSO_X       124               /* gros plan 176 × 192 */
#define PERSO_Y       28
#define DUREE         250
#define FOND          MMAP_PALBANK1[4095]          /* couleur de fond */

static const u16 IMAGES[NB_PERSOS] = {
    SPR_INTRO_FANNY_1, SPR_INTRO_MARIUS_1, SPR_INTRO_KADER_1,
    SPR_INTRO_LUCIEN_1, SPR_INTRO_AMINA_1, SPR_INTRO_MEI_1,
};
static const u16 BANDES[NB_PERSOS] = {
    SPR_BANDE_INTRO, SPR_BANDE_INTRO_BLEU, SPR_BANDE_INTRO_VERT,
    SPR_BANDE_INTRO_JAUNE, SPR_BANDE_INTRO_JAUNE, SPR_BANDE_INTRO,
};
static const char *const NOMS_ESPACES[NB_PERSOS] = {
    "F A N N Y", "M A R I U S", "K A D E R", "L U C I E N", "A M I N A", "M E I",
};
static const u8 PAL_NOM[NB_PERSOS] = { PAL_JAUNE, PAL_BLANC, PAL_JAUNE, PAL_ROUGE, PAL_JAUNE, PAL_ROUGE };

/* Images du gros plan (7). Fanny : 0 visage, 1-4 sourire, 5 l'œil se ferme, 6 clin d'œil, puis
   elle rouvre l'œil. Adversaires : l'expression monte de 0 à 6 et reste. */
static u16 image_perso(u8 perso, u16 t)
{
    if (perso != FANNY) {
        if (t < 70) return 0;
        if (t < 130) return (u16)(1 + (t - 70) / 10);   /* 1 à 6 */
        return 6;
    }
    if (t < 80) return 0;
    if (t < 120) return (u16)(1 + (t - 80) / 10);       /* 1 à 4 */
    if (t < 126) return 5;
    if (t < 175) return 6;
    if (t < 181) return 5;
    return 4;
}

static u8 longueur(const char *c)
{
    u8 n = 0;
    while (c[n]) n++;
    return n;
}

static int interrompu(void)
{
    return (bios_p1change & CNT_A) || (bios_statchange & (CNT_START1 | CNT_START2));
}

int intro_perso(u8 perso, const char *l1, const char *l2)
{
    u16 t, hw, k;
    s16 bx, fx;
    int abrege = 0;
    ihm_effacer();
    scene_vider();
    scene_cacher_decor();
    video_masquer(HW_INTRO, HW_INTRO_FIN);
    FOND = 0x0000;
    son_jouer(SND_MUSIQUE_INTRO);       /* musique de présentation */
    for (t = 0; t < DUREE; t++) {
        hw = HW_INTRO;
        /* Bande : arrive de la gauche en 16 images, puis ses lignes défilent sans couture (modulo 16 = 1 tuile). */
        bx = t < 16 ? (s16)(-336 + t * 21) : (s16)(-16 + ((t * 4) & 15));
        for (k = 0; k < 23; k++)             /* x < -16 : la Neo Geo le replierait à droite */
            if (bx + k * 16 > -16) hw = video_sprite(hw, BANDES[perso], (s16)(bx + k * 16), BANDE_Y, ZOOM_PLEIN);
        /* Le personnage : de la droite à sa place entre les images 12 et 36, en ralentissant. */
        if (t < 12) fx = 330;
        else if (t < 36) { s16 r = (s16)(36 - t); fx = (s16)(PERSO_X + (r * r * (330 - PERSO_X)) / (24 * 24)); }
        else fx = PERSO_X;
        hw = video_sprite(hw, IMAGES[perso] + image_perso(perso, t), fx, PERSO_Y, ZOOM_PLEIN);
        /* Étincelle du clin d'œil de Fanny, au coin de l'œil fermé. */
        if (perso == FANNY && t >= 124 && t < 172) {
            u16 p = (u16)((t - 124) / 4) & 1;
            hw = video_sprite(hw, p ? SPR_ETINCELLE_2 : SPR_ETINCELLE_1, PERSO_X + 46, PERSO_Y + 60, ZOOM_PLEIN);
            hw = video_sprite(hw, p ? SPR_ETINCELLE_1 : SPR_ETINCELLE_2, PERSO_X + 34, PERSO_Y + 50, ZOOM_PLEIN);
        }
        video_masquer(hw, HW_INTRO_FIN);
        /* Éclair blanc à l'arrivée, puis le nom et le texte. */
        FOND = (!prefs_get()->reduire_flashs && t >= 36 && t < 40) ? 0x7fff : 0x0000;
        if (t == 36) son_jouer(SND_CHOC);
        if (t == 124) son_jouer(perso == FANNY ? SND_VALIDE : SND_APPLAUDISSEMENTS_COURTS);
        if (t == 60) ihm_texte(4, 24, PAL_NOM[perso], NOMS_ESPACES[perso]);
        if (t == 90 && l1) ihm_texte(2, 4, PAL_BLANC, l1);
        if (t == 100 && l2) ihm_texte(2, 6, PAL_JAUNE, l2);
        if (t > 30 && interrompu()) { abrege = 1; break; }   /* pas l'appui qui vient de lancer la partie */
        attendre_image();
    }
    FOND = 0x0000;
    video_masquer(HW_INTRO, HW_INTRO_FIN);
    ihm_effacer();
    return abrege;
}

/* Face-à-face façon jeux de combat Neo Geo : le joueur à gauche, l'adversaire à droite, chacun sur
   sa bande de couleur (défilement en sens contraires), les bustes arrivent des bords, puis l'emblème
   « VS » frappe au centre (zoom croissant), éclair et choc. Noms en haut, équipiers dessous. */
#define VS_XG   (-8)                     /* buste gauche (176 px) : -8 à 168 */
#define VS_XD   152                      /* buste droit : 152 à 328 */
#define VS_Y    (PERSO_Y + 12)           /* bustes un peu plus bas : le haut reste aux noms */
#ifdef WEB_WASM
#define VS_HORS_G (-230)                 /* hors champ 16:9 à gauche */
#define VS_HORS_D 370                    /* hors champ 16:9 à droite */
#else
#define VS_HORS_G (-190)
#define VS_HORS_D 330
#endif
/* tag_g / tag_d : 0 = sprite de l'archétype ; 128 / 144 = planche World Tour F / M
   (en ligne : 128 = joueur de l'équipe bleue, 144 = joueur de l'équipe rouge). */
static int intro_versus_core(u8 joueur, u8 adv, const char *nom_g_custom, const char *nom_adv_custom,
                             const char *l1, const char *l2, int wt_pays, u8 tag_g, u8 tag_d)
{
    u16 t, hw, k;
    s16 xg, xd, dec;
    int abrege = 0;
    const char *nom_g = nom_g_custom ? nom_g_custom : NOMS_ESPACES[joueur];
    const char *nom_d = nom_adv_custom ? nom_adv_custom : NOMS_ESPACES[adv];
    /* Fanny en tenue gagnée au quiz World Tour : buste remplacé côté JS (angle 7). */
    if (joueur == FANNY && !tag_g && world_tour_tenue()) tag_g = 7;
    video_fondu_sortie();                   /* le menu s'éteint, le face-à-face apparaît en fondu */
    ihm_effacer();
    scene_vider();
    scene_cacher_decor();
    video_masquer(HW_INTRO, HW_INTRO_FIN);
    FOND = 0x0000;
    if (wt_pays >= 0) web_wt_hymne(wt_pays);
    else son_jouer(SND_MUSIQUE_INTRO);
    for (t = 0; t < DUREE; t++) {
        hw = HW_INTRO;
        /* Bandes : gauche vers la droite, droite vers la gauche (modulo 16 = une tuile, sans couture). */
        dec = (s16)((t * 3) & 15);
        for (k = 0; k < 11; k++) {
            s16 x = (s16)(-16 + dec + k * 16);
            if (x > -16 && x < 160) hw = video_sprite(hw, BANDES[joueur], x, BANDE_Y, ZOOM_PLEIN);
        }
        for (k = 0; k < 11; k++) {
            s16 x = (s16)(160 - dec + k * 16);
            if (x < 320) hw = video_sprite(hw, BANDES[adv], x, BANDE_Y, ZOOM_PLEIN);
        }
        /* Bustes : arrivée des bords entre les images 8 et 32, en ralentissant. */
        if (t < 8) { xg = VS_HORS_G; xd = VS_HORS_D; }
        else if (t < 32) {
            s16 r = (s16)(32 - t);
            xg = (s16)(VS_XG - (r * r * (VS_XG - VS_HORS_G)) / (24 * 24));
            xd = (s16)(VS_XD + (r * r * (VS_HORS_D - VS_XD)) / (24 * 24));
        } else { xg = VS_XG; xd = VS_XD; }
        if (tag_g) video_angle(tag_g);
        hw = video_sprite(hw, IMAGES[joueur] + image_perso(joueur, t), xg, VS_Y, ZOOM_PLEIN);
        if (tag_g) video_angle(0);
        if (xd < VS_HORS_D) {
            if (tag_d) video_angle(tag_d);
            hw = video_sprite(hw, IMAGES[adv] + image_perso(adv, t), xd, VS_Y, ZOOM_PLEIN);
            if (tag_d) video_angle(0);
        }
        if (joueur == FANNY && !tag_g && t >= 124 && t < 172) {    /* étincelle du clin d'œil */
            u16 p = (u16)((t - 124) / 4) & 1;
            hw = video_sprite(hw, p ? SPR_ETINCELLE_2 : SPR_ETINCELLE_1, VS_XG + 46, VS_Y + 60, ZOOM_PLEIN);
            hw = video_sprite(hw, p ? SPR_ETINCELLE_1 : SPR_ETINCELLE_2, VS_XG + 34, VS_Y + 50, ZOOM_PLEIN);
        }
        /* « VS » : grandit de 1/4 à sa taille en 8 images, centré en (160, 112). */
        if (t >= 34) {
            u16 z = t < 42 ? (u16)(64 + (t - 34) * 24) : 255;
            s16 h = (s16)((80 * (z + 1)) >> 8);
            hw = video_sprite_ancre(hw, SPR_CINE_TXT_VS, 160, (s16)(112 + h / 2), (u8)z);
        }
        video_masquer(hw, HW_INTRO_FIN);
        FOND = (!prefs_get()->reduire_flashs && t >= 42 && t < 46) ? 0x7fff : 0x0000;
        if (t == 32) son_jouer(SND_CHUTE);
        if (t == 42) son_jouer(SND_CHOC);
        if (t == 56) son_jouer(SND_VOIX_PARTIE);
        if (t == 124) son_jouer(joueur == FANNY ? SND_VALIDE : SND_APPLAUDISSEMENTS_COURTS);
        /* En haut, sur le noir : le match au centre, les noms au-dessus de chaque tête. l2, en
           doublette et triplette : les équipiers, « gauche|droite », sous les noms. */
        if (t == 60) {
            u8 len_d = longueur(nom_d);
            u8 xd_txt = len_d < 36 ? (u8)(38 - len_d) : 2;
            ihm_texte(2, 5, PAL_NOM[joueur], nom_g);
            ihm_texte(xd_txt, 5, PAL_NOM[adv], nom_d);
        }
        if (t == 70 && l2) {
            char g[40];
            const char *d = l2;
            u8 n = 0;
            while (*d && *d != '|' && n < sizeof g - 1) g[n++] = *d++;
            g[n] = 0;
            ihm_texte(2, 6, PAL_BLANC, g);
            if (*d == '|') {
                u8 len_r;
                d++;
                len_r = longueur(d);
                ihm_texte(len_r < 36 ? (u8)(38 - len_r) : 2, 6, PAL_BLANC, d);
            }
        }
        if (t == 80 && l1) ihm_centre(3, PAL_BLANC, l1);
        if (t > 30 && interrompu()) { abrege = 1; break; }
        attendre_image();
    }
    FOND = 0x0000;
    video_masquer(HW_INTRO, HW_INTRO_FIN);
    ihm_effacer();
    return abrege;
}

int intro_versus(u8 joueur, u8 adv, const char *l1, const char *l2)
{
    return intro_versus_core(joueur, adv, 0, 0, l1, l2, -1, 0, 0);
}

int intro_versus_wt(u8 joueur, u8 adv_arch, const char *nom_adv, const char *l1, const char *l2, int wt_pays)
{
    return intro_versus_core(joueur, adv_arch, 0, nom_adv, l1, l2, wt_pays, 0, wt_pays >= 0 ? 128 : 0);
}

int intro_versus_en_ligne(u8 joueur, u8 adv, const char *nom_g, const char *nom_d, u8 tag_g, u8 tag_d,
                          const char *l1, const char *l2, int wt_pays)
{
    return intro_versus_core(joueur, adv, nom_g, nom_d, l1, l2, wt_pays, tag_g, tag_d);
}

void intro_fanny(void)
{
    intro_perso(FANNY, 0, 0);
}

/* « NOUVEAU CHALLENGER ! » : écran noir, éclairs blancs, le texte arrive par la droite sur une
   bande rouge, avec une sirène de bips. Environ 3 s, sans interruption possible. */
void intro_challenger(void)
{
    u16 t, hw, k;
    s16 tx;
    ihm_effacer();
    scene_vider();
    scene_cacher_decor();
    son_jouer(SND_MUSIQUE_INTRO);       /* musique de présentation */
    for (t = 0; t < 180; t++) {
        hw = HW_INTRO;
        for (k = 0; k < 23; k++) {
            s16 x = (s16)(-16 + ((t * 6) & 15) + k * 16);
            if (x > -16) hw = video_sprite(hw, SPR_BANDE_INTRO, x, BANDE_Y, ZOOM_PLEIN);
        }
        tx = t < 20 ? (s16)(330 - (t * (330 - 16)) / 20) : 16;
        hw = video_sprite(hw, SPR_CINE_TXT_CHALLENGER, tx, BANDE_Y + 40, ZOOM_PLEIN);
        video_masquer(hw, HW_INTRO_FIN);
        FOND = (!prefs_get()->reduire_flashs &&
                (t < 4 || (t >= 20 && t < 24) || (t / 8) % 6 == 0)) ? 0x7fff : 0x0000;
        if (t % 16 == 0 && t < 96 && (t < 20 || t > 64)) son_jouer(SND_BIP);
        if (t == 20) son_jouer(SND_CHOC);
        if (t == 22) son_jouer(SND_VOIX_CHALLENGER);
        if (t == 30) ihm_centre(4, PAL_ROUGE, "ATTENTION !");
        if (t == 60) ihm_centre(24, PAL_BLANC, "LE JOUEUR 2 ENTRE DANS LA PARTIE");
        attendre_image();
    }
    FOND = 0x0000;
    video_masquer(HW_INTRO, HW_INTRO_FIN);
    ihm_effacer();
}
