/* Mode World Tour : 115 niveaux (1 par pays) et 230 joueurs (1 femme + 1 homme par pays).
   Chaque pays charge dynamiquement son décor 16:9 HD, ses abords sans couture, son hymne
   national court (écran VS) et les fiches/avatars de ses deux représentants. */
#include <ngdevkit/neogeo.h>
#include <ngdevkit/bios-ram.h>
#include <ngdevkit/backup-ram.h>
#include "horloge.h"
#include "video.h"
#include "son.h"
#include "scene.h"
#include "ihm.h"
#include "intro.h"
#include "prefs.h"
#include "world_tour_data.h"
#include "world_tour.h"

#define SIG_WT 0x4E505754u      /* « NPWT » */
#define HW_WT_PORTRAIT (HW_MONDE + 2)

/* Bitmask de victoires par pays : bit 0 = Femme, bit 1 = Homme, bit 2 = Duo (F+H). */
static _backup_ram struct {
    u32 signature;
    u8 vaincus[WT_NB_PAYS];
    u8 dernier_cont;    /* 0 = TOUS, 1..5 = Europe..Océanie */
    u8 dernier_pays;    /* 0..114 */
    u8 dernier_adv;     /* 0 = F, 1 = H, 2 = Duo */
    u8 parcours;        /* 0 = ENCHAINE, 1 = MATCH UNIQUE */
} bloc_wt;

static u8 wt_pret;

static const u16 PORTRAITS_ARCH[NB_PERSOS] = {
    SPR_PORTRAIT_FANNY, SPR_PORTRAIT_MARIUS, SPR_PORTRAIT_KADER,
    SPR_PORTRAIT_LUCIEN, SPR_PORTRAIT_AMINA, SPR_PORTRAIT_MEI,
};

static const char *const NOMS_FILTRES[6] = {
    "TOUS (115)", "EUROPE (36)", "AFRIQUE (27)", "ASIE (28)", "AMERIQUE (18)", "OCEANIE (6)"
};

static const char *const STYLES_F[3] = { "POINTEUSE", "TIREUSE", "POLYVALENTE" };
static const char *const STYLES_M[3] = { "POINTEUR", "TIREUR", "POLYVALENT" };

static const char *const NOMS_SOL[5] = {
    "TERRE BATTUE", "GRAVIER", "SABLE", "LATERITE", "PIERRE TEMPLE"
};

static const s8 DECALAGE_DIFF[NB_DIFFICULTES] = { -1, 0, 1, 2 };

static char *copier(char *q, const char *t)
{
    while (*t) *q++ = *t++;
    *q = 0;
    return q;
}

static void etoiles_stat(char *dst, u8 val)
{
    /* val : 70 (excellent, 5*) .. 130 (faible, 2*) */
    u8 n = val <= 78 ? 5 : val <= 92 ? 4 : val <= 108 ? 3 : 2;
    u8 i;
    for (i = 0; i < 5; i++) dst[i] = i < n ? '*' : '-';
    dst[5] = 0;
}

void world_tour_init(void)
{
    u8 i;
#ifdef WEB_WASM
    web_backup_load("world_tour", &bloc_wt, (unsigned int)sizeof(bloc_wt));
#endif
    if (bloc_wt.signature != SIG_WT) {
        bloc_wt.signature = SIG_WT;
        for (i = 0; i < WT_NB_PAYS; i++) bloc_wt.vaincus[i] = 0;
        bloc_wt.dernier_cont = 0;
        bloc_wt.dernier_pays = 12;      /* France par défaut */
        bloc_wt.dernier_adv = 0;
        bloc_wt.parcours = 0;
    }
    if (bloc_wt.dernier_cont > 5) bloc_wt.dernier_cont = 0;
    if (bloc_wt.dernier_pays >= WT_NB_PAYS) bloc_wt.dernier_pays = 0;
    if (bloc_wt.dernier_adv > 2) bloc_wt.dernier_adv = 0;
    if (bloc_wt.parcours > 1) bloc_wt.parcours = 0;
    wt_pret = 1;
}

static void wt_sauvegarder(void)
{
    bloc_wt.signature = SIG_WT;
#ifdef WEB_WASM
    web_backup_save("world_tour", &bloc_wt, (unsigned int)sizeof(bloc_wt));
#endif
}

/* Liste filtrée des indices pays (0..114) pour le filtre `cont` (0 = tous, 1..5 = continent). */
static u8 wt_filtrer(u8 cont, u8 *liste)
{
    u8 i, n = 0;
    for (i = 0; i < WT_NB_PAYS; i++) {
        if (cont == 0 || WT_PAYS[i].continent == (u8)(cont - 1))
            liste[n++] = i;
    }
    return n;
}

static void wt_compter_progres(u8 *pays_ok, u8 *joueurs_ok)
{
    u8 i, p = 0, j = 0;
    for (i = 0; i < WT_NB_PAYS; i++) {
        u8 m = bloc_wt.vaincus[i];
        if (m) p++;
        if (m & 1) j++;
        if (m & 2) j++;
    }
    *pays_ok = p;
    *joueurs_ok = j;
}

static u8 wt_arch_courant(const WtPays *p, u8 adv_mode)
{
    if (adv_mode == 1) return p->homme.archetype;
    return p->femme.archetype;
}

static void wt_dessiner(u8 cont, const u8 *liste, u8 nb, u8 pos, u8 adv_mode, u8 parcours, u8 ligne)
{
    u8 pid = liste[pos];
    const WtPays *p = &WT_PAYS[pid];
    u8 arch = wt_arch_courant(p, adv_mode);
    u8 mask = bloc_wt.vaincus[pid];
    u8 p_ok = 0, j_ok = 0, i;
    char buf[44], *q, st1[8], st2[8];

    wt_compter_progres(&p_ok, &j_ok);
    web_wt_set((int)pid, (int)adv_mode, (int)arch);
    scene_decor(p->sol);

    ihm_effacer();
    video_masquer(HW_MONDE, HW_MAX);

    /* Portrait + drapeau national de l'adversaire (angle 3 -> slot WT côté JS). */
    video_angle(3);
    video_sprite(HW_WT_PORTRAIT, PORTRAITS_ARCH[arch], 254, 52, 232);
    video_angle(0);

    ihm_centre(2, PAL_JAUNE, "=== WORLD TOUR : 115 PAYS ===");

    /* Barre de progression globale */
    q = copier(buf, "PAYS ");
    q = ihm_entier(q, p_ok, 1);
    q = copier(q, "/115   JOUEURS ");
    q = ihm_entier(q, j_ok, 1);
    copier(q, "/230");
    ihm_centre(4, PAL_BLEU, buf);

    /* Ligne 0 : Continent */
    q = copier(buf, "ZONE : < ");
    q = copier(q, NOMS_FILTRES[cont]);
    copier(q, " >");
    ihm_texte(2, 7, ligne == 0 ? PAL_JAUNE : PAL_BLANC, buf);

    /* Ligne 1 : Pays */
    q = copier(buf, "PAYS : < ");
    q = ihm_entier(q, pos + 1, 1);
    *q++ = '/';
    q = ihm_entier(q, nb, 1);
    *q++ = ' ';
    q = copier(q, p->nom);
    if (mask) q = copier(q, " *");
    copier(q, " >");
    ihm_texte(2, 10, ligne == 1 ? PAL_JAUNE : PAL_BLANC, buf);

    /* Infos pays : ISO, continent, sol, difficulté */
    q = copier(buf, p->iso);
    q = copier(q, " - ");
    q = copier(q, WT_NOMS_CONTINENTS[p->continent]);
    q = copier(q, " - ");
    copier(q, NOMS_SOL[p->sol]);
    ihm_texte(2, 12, PAL_BLANC, buf);

    /* Ligne 2 : Adversaire (Femme / Homme / Duo H+F) */
    q = copier(buf, "ADV  : < ");
    if (adv_mode == 0) {
        q = copier(q, "(F) ");
        q = copier(q, p->femme.nom);
        if (mask & 1) q = copier(q, " [OK]");
    } else if (adv_mode == 1) {
        q = copier(q, "(H) ");
        q = copier(q, p->homme.nom);
        if (mask & 2) q = copier(q, " [OK]");
    } else {
        q = copier(q, "DUO F+H ");
        q = copier(q, p->iso);
        if (mask & 4) q = copier(q, " [OK]");
    }
    copier(q, " >");
    ihm_texte(2, 15, ligne == 2 ? PAL_JAUNE : PAL_BLANC, buf);

    /* Style & stats du/des joueur(s) */
    if (adv_mode == 0) {
        etoiles_stat(st1, p->femme.pt);
        etoiles_stat(st2, p->femme.tr);
        q = copier(buf, STYLES_F[p->femme.style]);
        q = copier(q, "  PT:");
        q = copier(q, st1);
        q = copier(q, " TR:");
        copier(q, st2);
    } else if (adv_mode == 1) {
        etoiles_stat(st1, p->homme.pt);
        etoiles_stat(st2, p->homme.tr);
        q = copier(buf, STYLES_M[p->homme.style]);
        q = copier(q, "  PT:");
        q = copier(q, st1);
        q = copier(q, " TR:");
        copier(q, st2);
    } else {
        q = copier(buf, "DOUBLETTE: ");
        q = copier(q, p->femme.nom);
        q = copier(q, " + ");
        copier(q, p->homme.nom);
    }
    ihm_texte(2, 17, PAL_BLANC, buf);

    /* Force pays */
    q = copier(buf, "NIVEAU : ");
    for (i = 0; i < 5; i++) *q++ = i < p->force ? '*' : '-';
    *q = 0;
    ihm_texte(2, 19, PAL_BLANC, buf);

    /* Ligne 3 : Parcours */
    q = copier(buf, "TOUR : < ");
    q = copier(q, parcours == 0 ? "ENCHAINE" : "MATCH UNIQUE");
    copier(q, " >");
    ihm_texte(2, 21, ligne == 3 ? PAL_JAUNE : PAL_BLANC, buf);

    /* Ligne 4 : Lancer */
    ihm_centre(24, ligne == 4 ? PAL_JAUNE : PAL_BLANC,
               ligne == 4 ? ">> LANCER LE MATCH <<" : "   LANCER LE MATCH   ");

    ihm_centre(27, PAL_BLEU, "<>:CHOIX  C/D:ZONE  A:JOUER  B:RETOUR");
}

static int wt_lancer_match(const OptionsJeu *base_opt, u8 pid, u8 adv_mode, u32 graine)
{
    const WtPays *p = &WT_PAYS[pid];
    u8 arch = wt_arch_courant(p, adv_mode);
    OptionsJeu o = *base_opt;
    char l1[40], l2[44], nom_d[24], *q;
    s8 niv;

    web_wt_set((int)pid, (int)adv_mode, (int)arch);

    /* Titre ligne 1 : WORLD TOUR - PAYS (ISO) */
    q = copier(l1, p->nom);
    q = copier(l1 + (q - l1), " (");
    q = copier(q, p->iso);
    copier(q, ")");

    if (adv_mode == 0) {
        copier(nom_d, p->femme.nom);
        q = copier(l2, "TIREUSE|");
        copier(q, STYLES_F[p->femme.style]);
    } else if (adv_mode == 1) {
        copier(nom_d, p->homme.nom);
        q = copier(l2, "TIREUSE|");
        copier(q, STYLES_M[p->homme.style]);
    } else {
        q = copier(nom_d, "DUO ");
        copier(q, p->iso);
        q = copier(l2, "+ MARIUS|+ ");
        copier(q, p->homme.nom);
    }

    intro_versus_wt(FANNY, arch, nom_d, l1, l2, (int)pid);

    o.mode = MODE_1J;
    o.formation = adv_mode == 2 ? FORMATION_DOUBLETTE : FORMATION_TAT;
    o.terrain = p->sol;
    o.adversaire = arch;
    o.wt_pays = (u8)(pid + 1);
    o.wt_adv_mode = adv_mode;
    o.vif = 1;
    o.menes_max = 5;
    o.aux_points = 1;
    o.cible = 13;
    o.challenger = 0;
    o.demo_auto = 0;
    o.coups_max = 0;
    o.sans_chrono = prefs_get()->chrono == CHRONO_SANS ? 1 : 0;
    o.jauge = (u8)(124 - p->force * 8);
    niv = (s8)(((p->force >= 4 ? 2 : p->force >= 2 ? 1 : 0) + (p->force == 5 ? 1 : 0)) +
               DECALAGE_DIFF[prefs_difficulte()]);
    o.niveau = (u8)(niv < 0 ? 0 : niv > 3 ? 3 : niv);
    o.graine = graine;

    jeu_demarrer(&o);
    while (!jeu_image()) attendre_image();
    return jeu_resultat();
}

void world_tour_jouer(const OptionsJeu *base_opt)
{
    u8 liste[WT_NB_PAYS];
    u8 nb, cont, pos, adv_mode, parcours, ligne = 1;
    u8 i;
    u32 t = 0;

    if (!wt_pret) world_tour_init();
    cont = bloc_wt.dernier_cont;
    adv_mode = bloc_wt.dernier_adv;
    parcours = bloc_wt.parcours;
    nb = wt_filtrer(cont, liste);
    pos = 0;
    for (i = 0; i < nb; i++) {
        if (liste[i] == bloc_wt.dernier_pays) { pos = i; break; }
    }

    wt_dessiner(cont, liste, nb, pos, adv_mode, parcours, ligne);
    attendre_image();

    for (;;) {
        u8 c = (u8)(bios_p1change | bios_p2change);
        u8 rep = (u8)(bios_p1repeat | bios_p2repeat);
        u8 st = bios_statchange;
        u8 maj = 0;
        t++;

        if (c & CNT_B) {
            son_jouer(SND_BIP);
            break;
        }
        if (c & CNT_UP)   { ligne = ligne == 0 ? 4 : (u8)(ligne - 1); son_jouer(SND_BIP); maj = 1; }
        if (c & CNT_DOWN) { ligne = ligne == 4 ? 0 : (u8)(ligne + 1); son_jouer(SND_BIP); maj = 1; }

        /* Raccourcis C / D : changer de continent directement */
        if (c & (CNT_C | CNT_D)) {
            u8 pid_av = liste[pos];
            cont = (c & CNT_D) ? (u8)((cont + 1) % 6) : (cont == 0 ? 5 : (u8)(cont - 1));
            nb = wt_filtrer(cont, liste);
            pos = 0;
            for (i = 0; i < nb; i++) if (liste[i] == pid_av) { pos = i; break; }
            son_jouer(SND_BIP);
            maj = 1;
        }

        if ((c | rep) & (CNT_LEFT | CNT_RIGHT)) {
            int d = ((c | rep) & CNT_RIGHT) ? 1 : -1;
            if (ligne == 0 && (c & (CNT_LEFT | CNT_RIGHT))) {
                u8 pid_av = liste[pos];
                cont = d > 0 ? (u8)((cont + 1) % 6) : (cont == 0 ? 5 : (u8)(cont - 1));
                nb = wt_filtrer(cont, liste);
                pos = 0;
                for (i = 0; i < nb; i++) if (liste[i] == pid_av) { pos = i; break; }
                son_jouer(SND_BIP);
                maj = 1;
            } else if (ligne == 1) {
                pos = (u8)((pos + nb + d) % nb);
                son_jouer(SND_BIP);
                maj = 1;
            } else if (ligne == 2 && (c & (CNT_LEFT | CNT_RIGHT))) {
                adv_mode = (u8)((adv_mode + 3 + d) % 3);
                son_jouer(SND_BIP);
                maj = 1;
            } else if (ligne == 3 && (c & (CNT_LEFT | CNT_RIGHT))) {
                parcours ^= 1;
                son_jouer(SND_BIP);
                maj = 1;
            }
        }

        if ((c & CNT_A) || (st & (CNT_START1 | CNT_START2))) {
            son_jouer(SND_VALIDE);
            bloc_wt.dernier_cont = cont;
            bloc_wt.dernier_pays = liste[pos];
            bloc_wt.dernier_adv = adv_mode;
            bloc_wt.parcours = parcours;
            wt_sauvegarder();

            for (;;) {
                u8 pid = liste[pos];
                int res = wt_lancer_match(base_opt, pid, adv_mode, t * 2654435761u + (u32)pid * 7919u + 17u);
                if (res == 0) {
                    bloc_wt.vaincus[pid] |= (u8)(1u << adv_mode);
                    bloc_wt.dernier_pays = pid;
                    wt_sauvegarder();
                    if (parcours == 0 && pos + 1 < nb) {
                        pos++;
                        bloc_wt.dernier_pays = liste[pos];
                        wt_sauvegarder();
                        continue;
                    }
                }
                break;
            }
            son_jouer(SND_MUSIQUE_TITRE);
            maj = 1;
        }

        if (maj) wt_dessiner(cont, liste, nb, pos, adv_mode, parcours, ligne);
        attendre_image();
    }

    web_wt_hymne(-1);
    web_wt_set(-1, 0, 0);
    ihm_effacer();
    scene_vider();
    video_masquer(HW_MONDE, HW_MAX);
}
