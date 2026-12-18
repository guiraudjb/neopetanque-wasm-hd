/* Menus hiérarchisés de Neo Pétanque : navigation unifiée (A:Valider, B:Retour, START:Lancer). */
#include <ngdevkit/neogeo.h>
#include <ngdevkit/bios-ram.h>
#include "horloge.h"
#include "video.h"
#include "son.h"
#include "scene.h"
#include "ihm.h"
#include "aide.h"
#include "classement.h"
#include "prefs.h"
#include "menu.h"
#include "net.h"
#include "world_tour.h"

#define HW_MENU_SPR HW_MONDE

static const char *const FORMATIONS[3] = { "TETE-A-TETE", "DOUBLETTE  ", "TRIPLETTE  " };
static const char *const NIVEAUX[4]    = { "DEBUTANT   ", "AMATEUR    ", "CONFIRME   ", "CHAMPION   " };
static const char *const DIFFS[NB_DIFFICULTES] = { "FACILE     ", "NORMAL     ", "DIFFICILE  ", "TRES DUR   " };
static const char *const FORMATS[NB_FORMATS] = { "13 POINTS  ", "11 POINTS  ", "5 MENES    " };
static const char *const NOMS_EPREUVES[NB_EPREUVES] = { "TIR DE PRECISION ", "TIR SUR LA SOUCHE", "TIR DE L'OEUF    " };
static const char *const DESC_EPREUVES[NB_EPREUVES] = {
    "TOUCHER LA BOULE DANS LE CERCLE",
    "FAIRE TOMBER LA BOULE DE LA SOUCHE",
    "CASSER L'OEUF POSE SUR LA BUCHE"
};

static u8 lire_front(u8 manette_j2)
{
    return manette_j2 ? bios_p2change : (u8)(bios_p1change | bios_p2change);
}

static void vider_ecran_menu(void)
{
    ihm_effacer();
    scene_vider();
    video_masquer(HW_MONDE, HW_MAX);
}

/* ---------------------------------------------------------------- Options (4 onglets) */

static void options_dessiner(u8 onglet, u8 ligne, u8 confirm)
{
    static const char *const ONGLETS[4] = { "AUDIO", "GAMEPLAY", "AFFICHAGE", "DONNEES" };
    static const u8 ONGLET_X[4] = { 2, 10, 21, 32 };
    const Prefs *p = prefs_get();
    u8 i;

    ihm_effacer();
    ihm_centre(2, PAL_JAUNE, "=== OPTIONS ===");
    for (i = 0; i < 4; i++) {
        u8 pal = (i == onglet) ? (ligne == 0 ? PAL_JAUNE : PAL_BLEU) : PAL_BLANC;
        if (i == onglet) ihm_texte((u8)(ONGLET_X[i] - 1), 5, pal, "[");
        ihm_texte(ONGLET_X[i], 5, pal, ONGLETS[i]);
        {
            u8 n = 0;
            while (ONGLETS[i][n]) n++;
            if (i == onglet) ihm_texte((u8)(ONGLET_X[i] + n), 5, pal, "]");
        }
    }

    if (onglet == 0) {
        static const char *const LIB[2] = { "MUSIQUE", "BRUITAGES" };
        const char *val[2];
        val[0] = p->musique ? "OUI" : "NON";
        val[1] = p->bruitages ? "OUI" : "NON";
        for (i = 0; i < 2; i++) {
            u8 y = (u8)(10 + i * 3);
            u8 pal = (ligne == i + 1) ? PAL_JAUNE : PAL_BLANC;
            ihm_texte(6, y, pal, LIB[i]);
            ihm_texte(24, y, pal, "<");
            ihm_texte(27, y, pal, val[i]);
            ihm_texte(33, y, pal, ">");
        }
    } else if (onglet == 1) {
        static const char *const LIB[5] = { "DIFFICULTE", "FORMAT DEFAUT", "CHRONO COUP", "VITESSE JAUGE", "DEFI J2 EN 1J" };
        static const char *const CHR[NB_CHRONOS] = { "40 SEC ", "20 SEC ", "SANS   " };
        static const char *const JAU[NB_JAUGES]  = { "LENTE  ", "NORMALE", "RAPIDE " };
        const char *val[5];
        val[0] = DIFFS[prefs_difficulte()];
        val[1] = FORMATS[p->format];
        val[2] = CHR[p->chrono];
        val[3] = JAU[p->jauge];
        val[4] = p->defi_1j ? "OUI    " : "NON    ";
        for (i = 0; i < 5; i++) {
            u8 y = (u8)(8 + i * 3);
            u8 pal = (ligne == i + 1) ? PAL_JAUNE : PAL_BLANC;
            ihm_texte(4, y, pal, LIB[i]);
            ihm_texte(21, y, pal, "<");
            ihm_texte(23, y, pal, val[i]);
            ihm_texte(36, y, pal, ">");
        }
    } else if (onglet == 2) {
        static const char *const LIB[4] = { "CINEMATIQUES", "RALENTI CARREAU", "AIDES VISEE", "REDUCTION FLASHS" };
        static const char *const AID[NB_AIDES] = { "COMPLETES  ", "CARTE SEULE", "AUCUNE     " };
        const char *val[4];
        val[0] = p->cinematiques ? "OUI        " : "NON        ";
        val[1] = p->ralenti ? "OUI        " : "NON        ";
        val[2] = AID[p->aides_visee];
        val[3] = p->reduire_flashs ? "OUI        " : "NON        ";
        for (i = 0; i < 4; i++) {
            u8 y = (u8)(9 + i * 3);
            u8 pal = (ligne == i + 1) ? PAL_JAUNE : PAL_BLANC;
            ihm_texte(3, y, pal, LIB[i]);
            ihm_texte(22, y, pal, "<");
            ihm_texte(24, y, pal, val[i]);
            ihm_texte(36, y, pal, ">");
        }
    } else {
        static const char *const LIB[2] = { "EFFACER LE CLASSEMENT", "REINITIALISER OPTIONS" };
        for (i = 0; i < 2; i++) {
            u8 y = (u8)(10 + i * 4);
            u8 pal = (ligne == i + 1) ? PAL_JAUNE : PAL_BLANC;
            ihm_centre(y, pal, LIB[i]);
            if (ligne == i + 1) ihm_texte(6, y, PAL_JAUNE, ">");
        }
        if (confirm == 1)
            ihm_centre(19, PAL_ROUGE, "CONFIRMER ?  A:OUI   B:NON");
        else if (confirm == 2)
            ihm_centre(19, PAL_JAUNE, "OPERATION EFFECTUEE !");
    }

    ihm_centre(24, PAL_BLEU, "C D:ONGLET   GAUCHE DROITE:REGLER");
    ihm_centre(26, PAL_BLEU, "B : SAUVEGARDER ET RETOUR");
}

static u8 options_nb_lignes(u8 onglet)
{
    if (onglet == 0 || onglet == 3) return 2;
    return onglet == 1 ? 5 : 4;
}

void menu_options(void)
{
    u8 onglet = 0, ligne = 1, confirm = 0;
    vider_ecran_menu();
    scene_cacher_decor();
    options_dessiner(onglet, ligne, confirm);
    attendre_image();

    for (;;) {
        u8 c = lire_front(0);
        u8 max_l = options_nb_lignes(onglet);
        if (confirm == 1) {
            if (c & CNT_A) {
                if (ligne == 1) classement_reinitialiser();
                else {
                    prefs_reinitialiser();
                    son_jouer(SND_MUSIQUE_TITRE);
                }
                son_jouer(SND_VALIDE);
                confirm = 2;
                options_dessiner(onglet, ligne, confirm);
            } else if (c & CNT_B) {
                son_jouer(SND_BIP);
                confirm = 0;
                options_dessiner(onglet, ligne, confirm);
            }
            attendre_image();
            continue;
        }
        if (c & CNT_B) {
            prefs_sauvegarder();
            son_jouer(SND_BIP);
            break;
        }
        if (c & (CNT_C | CNT_D)) {
            onglet = (u8)((onglet + 4 + ((c & CNT_D) ? 1 : -1)) % 4);
            ligne = 1;
            confirm = 0;
            son_jouer(SND_BIP);
            options_dessiner(onglet, ligne, confirm);
        } else if (c & CNT_UP) {
            ligne = ligne == 0 ? max_l : (u8)(ligne - 1);
            confirm = 0;
            son_jouer(SND_BIP);
            options_dessiner(onglet, ligne, confirm);
        } else if (c & CNT_DOWN) {
            ligne = ligne >= max_l ? 0 : (u8)(ligne + 1);
            confirm = 0;
            son_jouer(SND_BIP);
            options_dessiner(onglet, ligne, confirm);
        } else if (c & (CNT_LEFT | CNT_RIGHT | CNT_A)) {
            int sens = (c & CNT_LEFT) ? -1 : 1;
            confirm = 0;
            if (ligne == 0) {
                if (c & (CNT_LEFT | CNT_RIGHT)) {
                    onglet = (u8)((onglet + 4 + sens) % 4);
                    son_jouer(SND_BIP);
                    options_dessiner(onglet, ligne, confirm);
                }
            } else if (onglet == 3) {
                if (c & CNT_A) {
                    confirm = 1;
                    son_jouer(SND_BIP);
                    options_dessiner(onglet, ligne, confirm);
                }
            } else {
                Prefs *p = prefs_edit();
                if (onglet == 0) {
                    if (ligne == 1) {
                        p->musique = !p->musique;
                        if (p->musique) son_jouer(SND_MUSIQUE_TITRE);
                        else son_jouer(SND_MUSIQUE_STOP);
                    } else {
                        p->bruitages = !p->bruitages;
                    }
                } else if (onglet == 1) {
                    if (ligne == 1) prefs_regler_difficulte((u8)((prefs_difficulte() + NB_DIFFICULTES + sens) % NB_DIFFICULTES));
                    else if (ligne == 2) p->format = (u8)((p->format + NB_FORMATS + sens) % NB_FORMATS);
                    else if (ligne == 3) p->chrono = (u8)((p->chrono + NB_CHRONOS + sens) % NB_CHRONOS);
                    else if (ligne == 4) p->jauge = (u8)((p->jauge + NB_JAUGES + sens) % NB_JAUGES);
                    else p->defi_1j = !p->defi_1j;
                } else {
                    if (ligne == 1) p->cinematiques = !p->cinematiques;
                    else if (ligne == 2) p->ralenti = !p->ralenti;
                    else if (ligne == 3) p->aides_visee = (u8)((p->aides_visee + NB_AIDES + sens) % NB_AIDES);
                    else p->reduire_flashs = !p->reduire_flashs;
                }
                prefs_sauvegarder();
                if (!(onglet == 0 && ligne == 1)) son_jouer(SND_BIP);
                options_dessiner(onglet, ligne, confirm);
            }
        }
        attendre_image();
    }
    vider_ecran_menu();
}

/* ---------------------------------------------------------------- Classement & Joueurs (2 onglets) */

static void classement_joueurs_dessiner(u8 onglet, u8 perso)
{
    static const u16 PORTRAITS[NB_PERSOS] = {
        SPR_PORTRAIT_FANNY, SPR_PORTRAIT_MARIUS, SPR_PORTRAIT_KADER,
        SPR_PORTRAIT_LUCIEN, SPR_PORTRAIT_AMINA, SPR_PORTRAIT_MEI,
    };
    static const char *const NOMS[NB_PERSOS] = { "FANNY", "MARIUS", "KADER", "LUCIEN", "AMINA", "MEI" };
    static const char *const STYLES[NB_PERSOS] = {
        "TIREUSE POLYVALENTE", "POINTEUR DE PRECISION", "TIREUR D'ELITE",
        "POINTEUR REGULIER", "CHAMPIONNE DE DAKAR", "MAITRESSE DE BANGKOK",
    };
    static const char *const STAT_PT[NB_PERSOS] = {
        "***--  (X 1.1)", "*****  (X 0.7)", "**---  (X 1.3)",
        "****-  (X 0.8)", "***--  (X 1.15)", "*****  (X 0.75)",
    };
    static const char *const STAT_TR[NB_PERSOS] = {
        "****-  (X 0.9)", "**---  (X 1.3)", "*****  (X 0.7)",
        "***--  (X 1.2)", "*****  (X 0.75)", "*****  (X 0.80)",
    };
    static const char *const BIO[NB_PERSOS] = {
        "EQUILIBREE, A L'AISE AU TIR AU FER",
        "REDOUTABLE AU POINT PRES DU BUT",
        "FRAPPE SECHE POUR LES CARREAUX",
        "REGULIER SUR TOUS LES TERRAINS",
        "TIR PUISSANT SUR LA LATERITE DE DAKAR",
        "PRECISION REDOUTABLE AU TEMPLE DE BANGKOK",
    };
    u16 hw = (u16)(HW_MENU_SPR + 28);
    u8 i;

    ihm_effacer();
    video_masquer(hw, HW_MAX);
    ihm_centre(2, PAL_JAUNE, "=== CLASSEMENT ET JOUEURS ===");
    ihm_texte(6,  4, onglet == 0 ? PAL_JAUNE : PAL_BLANC, onglet == 0 ? "[TOP 10 HISTOIRE]" : " TOP 10 HISTOIRE ");
    ihm_texte(24, 4, onglet == 1 ? PAL_JAUNE : PAL_BLANC, onglet == 1 ? "[PERSONNAGES]" : " PERSONNAGES ");

    if (onglet == 0) {
        classement_dessiner_lignes(6, -1);
        ihm_centre(27, PAL_BLEU, "C D OU DROITE:JOUEURS   B:RETOUR");
    } else {
        static const u8 TX_PERSO[NB_PERSOS] = { 1, 7, 14, 20, 27, 35 };
        for (i = 0; i < NB_PERSOS; i++) {
            u8 z = (i == perso) ? 136 : 108;
            s16 x = (s16)(6 + i * 52 - (i == perso ? 5 : 0));
            s16 y = (i == perso) ? 54 : 62;
            hw = video_sprite(hw, PORTRAITS[i], x, y, z);
            ihm_texte(TX_PERSO[i], 15, i == perso ? PAL_JAUNE : PAL_BLANC, NOMS[i]);
        }
        ihm_centre(17, PAL_JAUNE, STYLES[perso]);
        ihm_texte(7, 19, PAL_BLEU,  "POINT :"); ihm_texte(16, 19, PAL_BLANC, STAT_PT[perso]);
        ihm_texte(7, 21, PAL_ROUGE, "TIR   :"); ihm_texte(16, 21, PAL_BLANC, STAT_TR[perso]);
        ihm_centre(23, PAL_BLANC, BIO[perso]);
        ihm_centre(26, PAL_BLEU, "< >:PERSO  C D:ONGLET  B:RETOUR");
    }
}

void menu_classement_joueurs(void)
{
    u8 onglet = 0, perso = 0;
    u32 t = 0;
    vider_ecran_menu();
    classement_fond_init();
    classement_joueurs_dessiner(onglet, perso);
    attendre_image();

    for (;;) {
        u8 c = lire_front(0);
        classement_fond_animer(t++, HW_MENU_SPR);
        if (c & CNT_B) {
            son_jouer(SND_BIP);
            break;
        }
        if (c & (CNT_C | CNT_D)) {
            onglet = !onglet;
            son_jouer(SND_BIP);
            classement_joueurs_dessiner(onglet, perso);
        } else if (onglet == 0 && (c & (CNT_LEFT | CNT_RIGHT))) {
            onglet = 1;
            son_jouer(SND_BIP);
            classement_joueurs_dessiner(onglet, perso);
        } else if (onglet == 1 && (c & (CNT_LEFT | CNT_RIGHT))) {
            perso = (u8)((perso + NB_PERSOS + ((c & CNT_RIGHT) ? 1 : -1)) % NB_PERSOS);
            son_jouer(SND_BIP);
            classement_joueurs_dessiner(onglet, perso);
        }
        attendre_image();
    }
    vider_ecran_menu();
}

/* ---------------------------------------------------------------- Épreuves Bonus */

static void epreuves_dessiner(const OptionsJeu *opt, u8 ligne)
{
    u8 i;
    ihm_effacer();
    ihm_centre(3, PAL_JAUNE, "=== EPREUVES BONUS ===");
    ihm_centre(6, PAL_BLANC, DESC_EPREUVES[opt->epreuve % NB_EPREUVES]);
    for (i = 0; i < 3; i++) {
        u8 y = (u8)(13 + i * 3);
        u8 pal = i == ligne ? PAL_JAUNE : PAL_BLANC;
        if (i == 0) {
            ihm_texte(4, y, pal, "EPREUVE");
            ihm_texte(15, y, pal, "<");
            ihm_texte(17, y, pal, NOMS_EPREUVES[opt->epreuve % NB_EPREUVES]);
            ihm_texte(35, y, pal, ">");
        } else if (i == 1) {
            ihm_texte(4, y, pal, "TERRAIN");
            ihm_texte(15, y, pal, "<");
            ihm_texte(17, y, pal, TERRAINS[opt->terrain % NB_TERRAINS].nom);
            ihm_texte(35, y, pal, ">");
        } else {
            ihm_centre(y, pal, i == ligne ? "> LANCER L'EPREUVE <" : "  LANCER L'EPREUVE  ");
        }
    }
    ihm_centre(25, PAL_BLEU, "A OU START:LANCER   B:RETOUR");
}

int menu_epreuves(OptionsJeu *opt, u8 arcade, u8 manette_j2, uint32_t *graine_out)
{
    u8 ligne = 0;
    u32 t = 0;
    vider_ecran_menu();
    if (opt->epreuve >= NB_EPREUVES) opt->epreuve = 0;
    scene_decor(opt->terrain);
    epreuves_dessiner(opt, ligne);
    attendre_image();

    for (;;) {
        u8 c = lire_front(manette_j2);
        u8 st = bios_statchange;
        t++;
        if (arcade) ihm_credits(t, 0);
        if (c & CNT_B) {
            son_jouer(SND_BIP);
            vider_ecran_menu();
            return 0;
        }
        if (c & CNT_UP)   { ligne = ligne == 0 ? 2 : (u8)(ligne - 1); son_jouer(SND_BIP); epreuves_dessiner(opt, ligne); }
        if (c & CNT_DOWN) { ligne = ligne == 2 ? 0 : (u8)(ligne + 1); son_jouer(SND_BIP); epreuves_dessiner(opt, ligne); }
        if (c & (CNT_LEFT | CNT_RIGHT)) {
            int sens = (c & CNT_RIGHT) ? 1 : -1;
            if (ligne == 0) opt->epreuve = (u8)((opt->epreuve + NB_EPREUVES + sens) % NB_EPREUVES);
            else if (ligne == 1) {
                opt->terrain = (u8)((opt->terrain + NB_TERRAINS + sens) % NB_TERRAINS);
                scene_decor(opt->terrain);
            }
            son_jouer(SND_BIP);
            epreuves_dessiner(opt, ligne);
        }
        if ((c & CNT_A) || (!arcade && (st & (CNT_START1 | CNT_START2)))) {
            if (ligne == 2 || (st & (CNT_START1 | CNT_START2))) {
                son_jouer(SND_VALIDE);
                if (graine_out) *graine_out = t * 2654435761u + 7;
                vider_ecran_menu();
                return 1;
            }
            /* Sur une ligne d'option, A avance vers le bouton LANCER pour éviter les clics superflus. */
            ligne = 2;
            son_jouer(SND_BIP);
            epreuves_dessiner(opt, ligne);
        }
        attendre_image();
    }
}

/* ---------------------------------------------------------------- Partie Libre contextuelle */

static u8 libre_format_courant(const OptionsJeu *opt)
{
    if (opt->aux_points && opt->menes_max) return FORMAT_5MENES;
    if (opt->cible == 11) return FORMAT_11PTS;
    return FORMAT_13PTS;
}

static void libre_appliquer_format(OptionsJeu *opt, u8 fmt)
{
    if (fmt == FORMAT_5MENES) {
        opt->cible = 13;
        opt->menes_max = 5;
        opt->aux_points = 1;
        opt->vif = 1;
    } else {
        opt->cible = fmt == FORMAT_11PTS ? 11 : 13;
        opt->menes_max = 0;
        opt->aux_points = 0;
        opt->vif = 0;
    }
}

/* ---------------------------------------------------------------- Composition des équipes */

static const char *const NOMS_LEGENDES[NB_PERSOS] = { "FANNY", "MARIUS", "KADER", "LUCIEN", "AMINA", "MEI" };
static const u16 PORTRAITS_COMPO[NB_PERSOS] = {
    SPR_PORTRAIT_FANNY, SPR_PORTRAIT_MARIUS, SPR_PORTRAIT_KADER,
    SPR_PORTRAIT_LUCIEN, SPR_PORTRAIT_AMINA, SPR_PORTRAIT_MEI,
};

/* Effectif disponible : les 6 légendes, puis les joueurs World Tour débloqués
   (pays battus, dans l'ordre de progression). */
static u8 effectif_perso[NB_PERSOS + WT_ID_MAX];
static u8 effectif_wt[NB_PERSOS + WT_ID_MAX];
static u8 compo_prete;

static char *ajouter(char *q, const char *t)
{
    while (*t) *q++ = *t++;
    *q = 0;
    return q;
}

static u16 effectif_construire(void)
{
    u16 n = 0;
    u8 r;
    for (r = 0; r < NB_PERSOS; r++) { effectif_perso[n] = r; effectif_wt[n] = 0; n++; }
    for (r = 0; r < WT_NB_PAYS; r++) {
        u8 pid = world_tour_pays_rang(r);
        if (!world_tour_pays_battu(pid)) continue;
        effectif_perso[n] = (u8)(WT_PAYS[pid].femme.archetype % NB_PERSOS); effectif_wt[n] = (u8)(pid * 2 + 1); n++;
        effectif_perso[n] = (u8)(WT_PAYS[pid].homme.archetype % NB_PERSOS); effectif_wt[n] = (u8)(pid * 2 + 2); n++;
    }
    if (world_tour_speciaux_debloques())               /* personnages spéciaux : fin du World Tour */
        for (r = 0; r < WT_NB_SPECIAUX; r++) {
            effectif_perso[n] = (u8)(WT_SPECIAUX[r].joueur.archetype % NB_PERSOS);
            effectif_wt[n] = (u8)(WT_ID_SPECIAL + r);
            n++;
        }
    return n;
}

static void compo_depuis_distribution(OptionsJeu *opt)
{
    u8 e, k;
    for (e = 0; e < 2; e++)
        for (k = 0; k < 3; k++) {
            opt->compo_perso[e][k] = jeu_equipier(opt->distribution, e, k);
            opt->compo_wt[e][k] = 0;
        }
}

/* Première ouverture : composition de la distribution ; ensuite, un joueur World Tour qui ne
   serait plus débloqué (progression effacée) redevient une légende. */
static void compo_preparer(OptionsJeu *opt)
{
    u8 e, k;
    if (!compo_prete) { compo_depuis_distribution(opt); compo_prete = 1; }
    for (e = 0; e < 2; e++)
        for (k = 0; k < 3; k++) {
            opt->compo_perso[e][k] %= NB_PERSOS;
            if (opt->compo_wt[e][k] && !world_tour_joueur_debloque(opt->compo_wt[e][k]))
                opt->compo_wt[e][k] = 0;
        }
}

static const char *compo_nom(u8 perso, u8 wt)
{
    const WtJoueur *j = world_tour_joueur(wt);
    return j ? j->nom : NOMS_LEGENDES[perso % NB_PERSOS];
}

static void compo_envoyer_planches(const OptionsJeu *opt)
{
    u8 wt6[6], e, k;
    for (e = 0; e < 2; e++)
        for (k = 0; k < 3; k++) wt6[e * 3 + k] = opt->compo_wt[e][k];
    web_compo_set(wt6);
}

static u16 compo_indice(u16 n, u8 perso, u8 wt)
{
    u16 i;
    for (i = 0; i < n; i++)
        if (effectif_wt[i] == wt && (wt || effectif_perso[i] == perso)) return i;
    return 0;
}

static u8 etoiles_nb(u8 v) { return v <= 78 ? 5 : v <= 92 ? 4 : v <= 108 ? 3 : 2; }

static void compo_dessiner(const OptionsJeu *opt, u8 ligne, u8 nb, u16 n_eff)
{
    static const char *const ETOILES[6] = { "-----", "*----", "**---", "***--", "****-", "*****" };
    static const char *const STYLES_LEG[NB_PERSOS] = {
        "LEGENDE - TIREUSE", "LEGENDE - POINTEUR", "LEGENDE - TIREUR",
        "LEGENDE - POINTEUR", "LEGENDE - TIREUSE", "LEGENDE - CHAMPIONNE"
    };
    u8 i, y = 7;
    char buf[48], *q;

    ihm_effacer();
    video_masquer(HW_MONDE, HW_MAX);
    ihm_centre(2, PAL_JAUNE, "=== COMPOSITION DES EQUIPES ===");
    q = ajouter(buf, "JOUEURS DEBLOQUES : ");
    q = ihm_entier(q, (int32_t)n_eff, 1);
    q = ajouter(q, "/");
    ihm_entier(q, (int32_t)(NB_PERSOS + WT_ID_MAX), 1);
    ihm_centre(4, PAL_BLEU, buf);

    for (i = 0; i < 2 * nb; i++) {
        u8 ee = (u8)(i / nb), kk = (u8)(i % nb), l = 0;
        u8 w = opt->compo_wt[ee][kk];
        const char *t = compo_nom(opt->compo_perso[ee][kk], w);
        q = ajouter(buf, ee ? "ROUGE " : "BLEU  ");
        *q++ = (char)('1' + kk);
        q = ajouter(q, " < ");
        while (*t && l < 12) { *q++ = *t++; l++; }
        while (l < 12) { *q++ = ' '; l++; }
        *q++ = ' ';
        q = ajouter(q, world_tour_iso(w));
        ajouter(q, " >");
        ihm_texte(2, y, i == ligne ? PAL_JAUNE : (ee ? PAL_ROUGE : PAL_BLANC), buf);
        y = (u8)(y + 2);
        if (kk == nb - 1) y = (u8)(y + 1);
    }
    ihm_centre((u8)(y + 1), ligne == 2 * nb ? PAL_JAUNE : PAL_BLANC,
               ligne == 2 * nb ? "> VALIDER <" : "  VALIDER  ");

    if (ligne < 2 * nb) {
        /* Fiche du joueur sélectionné et son portrait (planche World Tour de son emplacement). */
        u8 e = (u8)(ligne / nb), k = (u8)(ligne % nb);
        u8 perso = opt->compo_perso[e][k], wt = opt->compo_wt[e][k];
        const WtJoueur *j = world_tour_joueur(wt);
        if (j) {
            q = ajouter(buf, world_tour_style(wt));
            q = ajouter(q, "  PT:");
            q = ajouter(q, ETOILES[etoiles_nb(j->pt)]);
            q = ajouter(q, " TR:");
            ajouter(q, ETOILES[etoiles_nb(j->tr)]);
            ihm_centre(22, PAL_BLANC, buf);
            ihm_centre(23, PAL_BLEU, world_tour_origine(wt));
        } else {
            ihm_centre(22, PAL_BLANC, STYLES_LEG[perso % NB_PERSOS]);
        }
        video_angle(wt ? (u8)(128 + 16 * (e * 3 + k)) : 0);
        video_sprite(HW_MENU_SPR, PORTRAITS_COMPO[perso % NB_PERSOS], 262, 40, 112);
        video_angle(0);
    }
    ihm_centre(25, PAL_BLEU, "<>:JOUEUR   A:VALIDER   B:RETOUR");
    ihm_centre(27, PAL_BLANC, "WORLD TOUR : CHAQUE PAYS BATTU = 2 JOUEURS");
}

/* Écran de composition : chaque membre des deux équipes parmi l'effectif débloqué. */
static void compo_editer(OptionsJeu *opt, u8 manette_j2)
{
    u8 nb = (u8)(opt->formation % 3 + 1);
    u8 ligne = 0;
    u16 n_eff = effectif_construire();

    compo_preparer(opt);
    compo_envoyer_planches(opt);
    compo_dessiner(opt, ligne, nb, n_eff);
    attendre_image();
    for (;;) {
        u8 c = lire_front(manette_j2);
        u8 rep = manette_j2 ? bios_p2repeat : (u8)(bios_p1repeat | bios_p2repeat);
        u8 st = bios_statchange;
        u8 maj = 0;
        if (c & CNT_B) { son_jouer(SND_BIP); break; }
        if (c & CNT_UP)   { ligne = ligne == 0 ? (u8)(2 * nb) : (u8)(ligne - 1); maj = 1; }
        if (c & CNT_DOWN) { ligne = ligne == 2 * nb ? 0 : (u8)(ligne + 1); maj = 1; }
        if (ligne < 2 * nb && ((c | rep) & (CNT_LEFT | CNT_RIGHT))) {
            u8 e = (u8)(ligne / nb), k = (u8)(ligne % nb);
            u16 i = compo_indice(n_eff, opt->compo_perso[e][k], opt->compo_wt[e][k]);
            i = ((c | rep) & CNT_RIGHT) ? (u16)((i + 1) % n_eff) : (u16)((i + n_eff - 1) % n_eff);
            opt->compo_perso[e][k] = effectif_perso[i];
            opt->compo_wt[e][k] = effectif_wt[i];
            compo_envoyer_planches(opt);
            maj = 1;
        }
        if ((c & CNT_A) || (st & (CNT_START1 | CNT_START2))) {
            if (ligne == 2 * nb || (st & (CNT_START1 | CNT_START2))) { son_jouer(SND_VALIDE); break; }
            ligne = (u8)(2 * nb);
            maj = 1;
        }
        if (maj) { son_jouer(SND_BIP); compo_dessiner(opt, ligne, nb, n_eff); }
        attendre_image();
    }
    vider_ecran_menu();
}

/* Terrain de partie libre : les 5 terrains classiques, puis les pays battus au World Tour
   (décor HD et musique du pays, sol du pays), dans l'ordre de progression, puis les terrains
   spéciaux (gens du voyage...) une fois le World Tour fini. */
static u8 libre_terrain_rang(const OptionsJeu *opt)
{
    u8 r, n = NB_TERRAINS;
    if (!opt->wt_pays) return (u8)(opt->terrain % NB_TERRAINS);
    if (opt->wt_pays >= WT_TERRAIN_SPECIAL)
        return (u8)(NB_TERRAINS + WT_NB_PAYS + opt->wt_pays - WT_TERRAIN_SPECIAL);   /* tout est battu */
    for (r = 0; r < WT_NB_PAYS; r++) {
        u8 pid = world_tour_pays_rang(r);
        if (!world_tour_pays_battu(pid)) continue;
        if (pid + 1 == opt->wt_pays) return n;
        n++;
    }
    return 0;
}

static void libre_terrain_appliquer(OptionsJeu *opt)
{
    scene_decor(opt->terrain);
    if (opt->wt_pays) web_wt_set((int)opt->wt_pays - 1, 3, 0);   /* décor seul */
    else web_wt_set(-1, 0, 0);
}

static void libre_terrain_changer(OptionsJeu *opt, int sens)
{
    u8 nb = NB_TERRAINS, r, k, cible;
    for (r = 0; r < WT_NB_PAYS; r++) if (world_tour_pays_battu(world_tour_pays_rang(r))) nb++;
    if (world_tour_speciaux_debloques()) nb += WT_NB_TERRAINS_SPECIAUX;
    cible = (u8)((libre_terrain_rang(opt) + nb + sens) % nb);
    opt->wt_pays = 0;
    opt->wt_adv_mode = 0;
    if (cible < NB_TERRAINS) {
        opt->terrain = cible;
    } else if (world_tour_speciaux_debloques() && cible >= NB_TERRAINS + WT_NB_PAYS) {
        u8 t = (u8)(cible - NB_TERRAINS - WT_NB_PAYS);
        opt->wt_pays = (u8)(WT_TERRAIN_SPECIAL + t);
        opt->terrain = WT_TERRAINS_SPECIAUX[t].sol;
    } else {
        k = NB_TERRAINS;
        for (r = 0; r < WT_NB_PAYS; r++) {
            u8 pid = world_tour_pays_rang(r);
            if (!world_tour_pays_battu(pid)) continue;
            if (k++ == cible) {
                opt->wt_pays = (u8)(pid + 1);
                opt->terrain = WT_PAYS[pid].sol;
                break;
            }
        }
    }
    libre_terrain_appliquer(opt);
}

static void libre_dessiner(const OptionsJeu *opt, u8 ligne, u8 mvs_2j)
{
    static const char *const LIB[7] = {
        "ADVERSAIRE", "FORMATION", "JOUEURS", "TERRAIN", "NIVEAU CPU", "FORMAT", "LANCER"
    };
    static const u16 PORTRAITS_LIBRE[NB_PERSOS] = {
        SPR_PORTRAIT_FANNY, SPR_PORTRAIT_MARIUS, SPR_PORTRAIT_KADER,
        SPR_PORTRAIT_LUCIEN, SPR_PORTRAIT_AMINA, SPR_PORTRAIT_MEI,
    };
    u8 deux_j = opt->mode == MODE_2J;
    u8 fmt = libre_format_courant(opt);
    u8 i, y = 10;

    ihm_effacer();
    video_masquer(HW_MONDE, HW_MAX);
    ihm_centre(3, PAL_JAUNE, mvs_2j ? "=== MATCH 2 JOUEURS ===" : "=== PARTIE LIBRE ===");
    /* Portrait du capitaine de l'équipe Bleue (composition choisie). */
    video_angle(opt->compo_wt[0][0] ? 128 : 0);
    video_sprite(HW_MENU_SPR, PORTRAITS_LIBRE[opt->compo_perso[0][0] % NB_PERSOS], 256, 36, 112);
    video_angle(0);

    for (i = 0; i < 7; i++) {
        u8 pal = i == ligne ? PAL_JAUNE : PAL_BLANC;
        if (i == 0 && mvs_2j) continue;
        if (i == 4 && deux_j) continue;             /* NIVEAU CPU masqué en 2 JOUEURS */
        if (i == 6) {
            ihm_centre((u8)(y + 1), pal, i == ligne ? "> LANCER LA PARTIE <" : "  LANCER LA PARTIE  ");
            break;
        }
        ihm_texte(3, y, pal, LIB[i]);
        ihm_texte(15, y, pal, "<");
        switch (i) {
        case 0: ihm_texte(17, y, pal, deux_j ? "2 JOUEURS        " : "1J VS CPU        "); break;
        case 1: ihm_texte(17, y, pal, FORMATIONS[opt->formation % 3]); break;
        case 2: {                           /* capitaines « LENA/MEI » ; A : composer */
            char b[20], *q = b;
            const char *t = compo_nom(opt->compo_perso[0][0], opt->compo_wt[0][0]);
            u8 l = 0;
            while (*t && l < 8) { *q++ = *t++; l++; }
            *q++ = '/';
            t = compo_nom(opt->compo_perso[1][0], opt->compo_wt[1][0]);
            while (*t && q < b + 17) *q++ = *t++;
            while (q < b + 17) *q++ = ' ';
            *q = 0;
            ihm_texte(17, y, pal, b);
            break;
        }
        case 3:
            if (opt->wt_pays) {             /* pays battu : son nom, sur 17 colonnes */
                char b[18];
                const char *t = opt->wt_pays >= WT_TERRAIN_SPECIAL
                    ? WT_TERRAINS_SPECIAUX[(opt->wt_pays - WT_TERRAIN_SPECIAL) % WT_NB_TERRAINS_SPECIAUX].nom
                    : WT_PAYS[opt->wt_pays - 1].nom;
                u8 l = 0;
                while (t[l] && l < 17) { b[l] = t[l]; l++; }
                while (l < 17) b[l++] = ' ';
                b[17] = 0;
                ihm_texte(17, y, pal, b);
            } else
                ihm_texte(17, y, pal, TERRAINS[opt->terrain % NB_TERRAINS].nom);
            break;
        case 4: ihm_texte(17, y, pal, NIVEAUX[opt->niveau & 3]); break;
        case 5: ihm_texte(17, y, pal, FORMATS[fmt]); break;
        }
        ihm_texte(35, y, pal, ">");
        y += 2;
    }
    ihm_centre(25, PAL_BLEU, ligne == 2 ? "A:COMPOSER  <>:PRESELECTION  B:RETOUR"
                                         : "A OU START:LANCER   B:RETOUR");
}

static u8 libre_sauter(u8 ligne, int sens, u8 mvs_2j, u8 deux_j)
{
    for (;;) {
        if ((ligne == 0 && mvs_2j) || (ligne == 4 && deux_j)) {
            ligne = (u8)((ligne + 7 + sens) % 7);
            continue;
        }
        return ligne;
    }
}

int menu_partie_libre(OptionsJeu *opt, u8 arcade, u8 mvs_2j, u8 manette_j2, uint32_t *graine_out)
{
    u8 ligne;
    u32 t = 0;
    const Prefs *p = prefs_get();

    vider_ecran_menu();
    if (mvs_2j) opt->mode = MODE_2J;
    else if (opt->mode != MODE_1J && opt->mode != MODE_2J) opt->mode = MODE_1J;
    libre_appliquer_format(opt, arcade ? FORMAT_5MENES : p->format);
    opt->jauge = arcade ? 105 : prefs_vitesse_jauge(p->jauge);
    opt->sans_chrono = (!arcade && p->chrono == CHRONO_SANS) ? 1 : 0;
    if (!arcade && p->chrono == CHRONO_20S) opt->vif = 1;

    ligne = libre_sauter(0, 1, mvs_2j, opt->mode == MODE_2J);
    compo_preparer(opt);
    compo_envoyer_planches(opt);
    if (opt->wt_pays > WT_NB_PAYS || (opt->wt_pays && !world_tour_pays_battu((u8)(opt->wt_pays - 1))))
        opt->wt_pays = 0;
    opt->wt_adv_mode = 0;
    libre_terrain_appliquer(opt);
    libre_dessiner(opt, ligne, mvs_2j);
    attendre_image();

    for (;;) {
        u8 c = lire_front(manette_j2);
        u8 st = bios_statchange;
        u8 deux_j = opt->mode == MODE_2J;
        t++;
        if (arcade) ihm_credits(t, 0);
        if (c & CNT_B) {
            son_jouer(SND_BIP);
            vider_ecran_menu();
            web_compo_set(0);
            web_wt_set(-1, 0, 0);
            return 0;
        }
        if (c & CNT_UP) {
            ligne = libre_sauter((u8)((ligne + 6) % 7), -1, mvs_2j, deux_j);
            son_jouer(SND_BIP);
            libre_dessiner(opt, ligne, mvs_2j);
        } else if (c & CNT_DOWN) {
            ligne = libre_sauter((u8)((ligne + 1) % 7), 1, mvs_2j, deux_j);
            son_jouer(SND_BIP);
            libre_dessiner(opt, ligne, mvs_2j);
        } else if (c & (CNT_LEFT | CNT_RIGHT)) {
            int sens = (c & CNT_RIGHT) ? 1 : -1;
            switch (ligne) {
            case 0:
                opt->mode = opt->mode == MODE_1J ? MODE_2J : MODE_1J;
                break;
            case 1:
                opt->formation = (u8)((opt->formation + 3 + sens) % 3);
                break;
            case 2:                         /* présélection : composition de la distribution */
                opt->distribution = (u8)((opt->distribution + NB_PERSOS + sens) % NB_PERSOS);
                compo_depuis_distribution(opt);
                compo_envoyer_planches(opt);
                break;
            case 3:
                libre_terrain_changer(opt, sens);
                break;
            case 4:
                opt->niveau = (u8)((opt->niveau + 4 + sens) % 4);
                break;
            case 5: {
                u8 fmt = (u8)((libre_format_courant(opt) + NB_FORMATS + sens) % NB_FORMATS);
                libre_appliquer_format(opt, fmt);
                if (!arcade && p->chrono == CHRONO_20S) opt->vif = 1;
                break;
            }
            }
            son_jouer(SND_BIP);
            libre_dessiner(opt, ligne, mvs_2j);
        } else if ((c & CNT_A) || (!arcade && (st & (CNT_START1 | CNT_START2))) || (arcade && (c & CNT_A))) {
            if (ligne == 2 && (c & CNT_A) && !(st & (CNT_START1 | CNT_START2))) {
                son_jouer(SND_VALIDE);
                compo_editer(opt, manette_j2);
                libre_terrain_appliquer(opt);
                libre_dessiner(opt, ligne, mvs_2j);
                attendre_image();
                continue;
            }
            if (ligne == 6 || (st & (CNT_START1 | CNT_START2))) {
                son_jouer(SND_VALIDE);
                if (graine_out) *graine_out = t * 2654435761u + 13;
                vider_ecran_menu();
                return 1;
            }
            ligne = 6;
            son_jouer(SND_BIP);
            libre_dessiner(opt, ligne, mvs_2j);
        }
        attendre_image();
    }
}

/* ---------------------------------------------------------------- Menu Principal AES */

#ifdef WEB_WASM
#define NB_ITEMS_PRINCIPAL 8
#define Y0_PRINCIPAL 6

static const char *const ITEMS_PRINCIPAL[NB_ITEMS_PRINCIPAL] = {
    "MODE HISTOIRE",
    "WORLD TOUR (115 PAYS)",
    "MULTI EN LIGNE",
    "PARTIE LIBRE",
    "EPREUVES BONUS",
    "CLASSEMENT ET JOUEURS",
    "COMMENT JOUER",
    "OPTIONS"
};
#else
#define NB_ITEMS_PRINCIPAL 7
#define Y0_PRINCIPAL 7

static const char *const ITEMS_PRINCIPAL[NB_ITEMS_PRINCIPAL] = {
    "MODE HISTOIRE",
    "WORLD TOUR (115 PAYS)",
    "PARTIE LIBRE",
    "EPREUVES BONUS",
    "CLASSEMENT ET JOUEURS",
    "COMMENT JOUER",
    "OPTIONS"
};
#endif

static void principal_dessiner(u8 ligne)
{
    static const char *const *const ITEMS = ITEMS_PRINCIPAL;
    static const char *const AIDES[NB_ITEMS_PRINCIPAL] = {
        "5 ADVERSAIRES, EPREUVES BONUS, TOP 10",
        "115 PAYS, 230 JOUEURS H/F, HYMNES HD",
#ifdef WEB_WASM
        "SALONS PRIVES, MATCHMAKING ET REVANCHE",
#endif
        "1J VS CPU OU 2J : TERRAIN ET REGLES",
        "PRECISION, SOUCHE, OEUF : 5 BOULES",
        "MEILLEURS SCORES ET FICHES DES JOUEURS",
        "APPRENDRE LES COMMANDES ET LES REGLES",
        "AUDIO, GAMEPLAY, AFFICHAGE ET DONNEES"
    };
    u8 i;

    ihm_effacer();
    ihm_centre(3, PAL_JAUNE, "=== MENU PRINCIPAL ===");
    for (i = 0; i < NB_ITEMS_PRINCIPAL; i++) {
        u8 y = (u8)(Y0_PRINCIPAL + i * 2);
        u8 pal = i == ligne ? PAL_JAUNE : PAL_BLANC;
        ihm_centre(y, pal, ITEMS[i]);
    }
    ihm_centre(23, PAL_BLANC, AIDES[ligne]);
    ihm_centre(26, PAL_BLEU, "A OU START:VALIDER   B:ECRAN TITRE");
}

/* Curseur du menu principal : une boule qui roule sur place devant l'élément choisi et glisse
   d'une ligne à l'autre (sprite HW_HUD, au-dessus du décor). */
static void curseur_boule(u8 ligne, u32 t)
{
    static s16 y_aff = -1;
    static const s8 BALANCE[8] = { 0, 1, 2, 1, 0, -1, -2, -1 };
    const char *txt = ITEMS_PRINCIPAL[ligne];
    u8 n = 0;
    s16 x, y = (s16)((Y0_PRINCIPAL + ligne * 2 - 2) * 8 - 4);      /* rangée de texte r : écran (r - 2) x 8 */
    while (txt[n]) n++;
    x = (s16)(((40 - n) / 2) * 8 - 20 + BALANCE[(t / 4) & 7]);
    if (y_aff < 0) y_aff = y;
    y_aff = (s16)(y_aff + (y - y_aff + (y > y_aff ? 2 : -2)) / 3);   /* glisse vers la ligne */
    if ((y_aff > y ? y_aff - y : y - y_aff) < 2) y_aff = y;
    video_sprite(HW_HUD, SPR_LOGO_BOULE_0 + ((t / 6) & 3), x, y_aff, 128);
}

MenuAction menu_principal_aes(OptionsJeu *opt, uint32_t *graine_out)
{
    static u8 ligne = 0;
    u32 t = 0;

    vider_ecran_menu();
    scene_decor(opt->terrain);
    principal_dessiner(ligne);
    attendre_image();

    for (;;) {
        u8 c = lire_front(0);
        u8 st = bios_statchange;
        t++;
        if (web_net_match_pending()) {
            vider_ecran_menu();
            return MENU_EN_LIGNE;
        }
        if (c & CNT_B) {
            son_jouer(SND_BIP);
            vider_ecran_menu();
            return MENU_RETOUR_TITRE;
        }
        if (c & CNT_UP)   { ligne = ligne == 0 ? (NB_ITEMS_PRINCIPAL - 1) : (u8)(ligne - 1); son_jouer(SND_BIP); principal_dessiner(ligne); }
        if (c & CNT_DOWN) { ligne = ligne == (NB_ITEMS_PRINCIPAL - 1) ? 0 : (u8)(ligne + 1); son_jouer(SND_BIP); principal_dessiner(ligne); }
        if ((c & CNT_A) || (st & (CNT_START1 | CNT_START2))) {
            son_jouer(SND_VALIDE);
            video_masquer(HW_HUD, HW_HUD + 2);          /* la boule-curseur ne suit pas dans les sous-menus */
            if (graine_out) *graine_out = t * 2654435761u + 1;
#ifdef WEB_WASM
            switch (ligne) {
            case 0:
                opt->mode = MODE_HISTOIRE;
                opt->wt_pays = 0;
                vider_ecran_menu();
                return MENU_HISTOIRE;
            case 1:
                vider_ecran_menu();
                return MENU_WORLD_TOUR;
            case 2:
                web_net_open_lobby();
                break;
            case 3:
                opt->wt_pays = 0;
                if (menu_partie_libre(opt, 0, 0, 0, graine_out)) return MENU_PARTIE_LIBRE;
                scene_decor(opt->terrain);
                principal_dessiner(ligne);
                break;
            case 4:
                opt->wt_pays = 0;
                if (menu_epreuves(opt, 0, 0, graine_out)) return MENU_EPREUVE_BONUS;
                scene_decor(opt->terrain);
                principal_dessiner(ligne);
                break;
            case 5:
                menu_classement_joueurs();
                scene_decor(opt->terrain);
                principal_dessiner(ligne);
                break;
            case 6:
                aide_jouer(1, 1);
                scene_decor(opt->terrain);
                principal_dessiner(ligne);
                break;
            case 7:
                menu_options();
                scene_decor(opt->terrain);
                principal_dessiner(ligne);
                break;
            }
#else
            switch (ligne) {
            case 0:
                opt->mode = MODE_HISTOIRE;
                opt->wt_pays = 0;
                vider_ecran_menu();
                return MENU_HISTOIRE;
            case 1:
                vider_ecran_menu();
                return MENU_WORLD_TOUR;
            case 2:
                opt->wt_pays = 0;
                if (menu_partie_libre(opt, 0, 0, 0, graine_out)) return MENU_PARTIE_LIBRE;
                scene_decor(opt->terrain);
                principal_dessiner(ligne);
                break;
            case 3:
                opt->wt_pays = 0;
                if (menu_epreuves(opt, 0, 0, graine_out)) return MENU_EPREUVE_BONUS;
                scene_decor(opt->terrain);
                principal_dessiner(ligne);
                break;
            case 4:
                menu_classement_joueurs();
                scene_decor(opt->terrain);
                principal_dessiner(ligne);
                break;
            case 5:
                aide_jouer(1, 1);
                scene_decor(opt->terrain);
                principal_dessiner(ligne);
                break;
            case 6:
                menu_options();
                scene_decor(opt->terrain);
                principal_dessiner(ligne);
                break;
            }
#endif
        }
        curseur_boule(ligne, t);
        attendre_image();
    }
}
