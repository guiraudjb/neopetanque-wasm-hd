/* Vie autour du terrain : passants et oiseaux dans le décor, animaux au bord du terrain.
 *
 * Deux couches :
 * - fond (coordonnées écran) : des passants traversent le décor sur son sol, au loin, et des
 *   oiseaux passent dans le ciel. Sprites HW_FOND_ANIM, au-dessus du décor, sous le terrain.
 * - bord du terrain (coordonnées du monde, vues par la caméra) : pigeons ou mouettes qui
 *   picorent et s'envolent quand une boule arrive près d'eux ; au village un chat qui somnole
 *   et s'en va quand on le dérange ; au parc un chien qui trotte le long du terrain.
 * Chaque environnement a ses habitants : place de village, parc, plage.
 * Le hasard d'ambiance a son propre générateur : il ne change rien aux parties. */
#include "ambiance.h"
#include "scene.h"
#include "video.h"
#include "camera.h"
#include "ambiance_pays.h"
#include "ambiance_placement.h"

/* Ambiance d'un pays du World Tour (planche web/assets/wt/ambiance/NNN_slug.webp) : le moteur
   garde ses sprites génériques pour la taille et le placement, et marque chaque image d'un tag
   d'angle AMB_TAG(emplacement, image) que le rendu web remplace par la case de la planche.
   Emplacements : 0 homme, 1 femme, 2 animal de fond, 3 oiseau au sol (image 6 : picore),
   4 oiseau en vol, 5 animal du bord, 6 animal du bord au repos. */
#define AMB_TAG(slot, img) ((u8)(32 + (slot) * 8 + (img)))
static u8 pays_demande;     /* 1..AMB_NB_PAYS, pris par ambiance_init */
static u8 pays_amb;         /* 0 : ambiance du terrain ; 1..AMB_NB_PAYS : du pays ou terrain spécial */
static const AmbPlacement *pl;  /* placement propre au décor du pays (si pays_amb) */

void ambiance_pays(int wt_pays)
{
    pays_demande = (wt_pays >= 1 && wt_pays <= AMB_NB_PAYS && AMB_PAYS_DISPO[wt_pays - 1]) ? (u8)wt_pays : 0;
}

static u32 alea = 0x2545F491u;
static u16 hasard(u16 n)
{
    alea = alea * 1664525u + 1013904223u;
    return (u16)((alea >> 16) % n);
}

/* ---------------------------------------------------------------- fond */

typedef struct {
    u16 spr;        /* première image (deux images de marche, à la suite) */
    u8 vitesse;     /* en 1/8 de pixel par image */
    u8 pas;         /* pixels parcourus entre deux images de marche */
    u8 zoom;        /* taille au loin */
    u8 suiveur;     /* 1 : un second passant suit (le chien de son maître) */
} TypePassant;

#define NB_PASSANTS 3
typedef struct {
    u8 actif, type, compagnon;
    s16 x8;         /* position en 1/8 de pixel */
    s8 sens;
    s16 y;          /* ligne des pieds */
    u8 zoom;
} Passant;

typedef struct { u8 actif; s16 x8; s16 y; s8 sens; u8 vitesse; } Oiseau;

static const TypePassant VILLAGE[] = {
    { SPR_VIEUX_BAGUETTE_1, 3, 5, 150, 0 },
    { SPR_DAME_PANIER_1,    4, 5, 150, 0 },
    { SPR_CHAT_1,           7, 4,  85, 0 },
};
static const TypePassant PARC[] = {
    { SPR_JOGGEUSE_1,  11, 6, 150, 0 },
    { SPR_PROMENEUR_1,  4, 5, 150, 1 },     /* suivi de son chien */
    { SPR_POUSSETTE_1,  4, 5, 150, 0 },
};
static const TypePassant PLAGE[] = {
    { SPR_VACANCIER_1,     4, 5, 150, 0 },
    { SPR_DAME_OMBRELLE_1, 3, 5, 150, 0 },
    { SPR_MOUETTE_1,       3, 3,  72, 0 },
};
static const TypePassant AFRIQUE[] = {
    { SPR_DAME_DAKAR_1,   4, 5, 155, 0 },
    { SPR_HOMME_DAKAR_1,  4, 5, 150, 0 },
    { SPR_CHEVRE_DAKAR_1, 6, 4, 110, 0 },
};
static const TypePassant ASIE[] = {
    { SPR_MOINE_BANGKOK_1,     3, 5, 150, 0 },
    { SPR_MARCHANDE_BANGKOK_1, 4, 5, 155, 0 },
    { SPR_SINGE_BANGKOK_1,     7, 4, 105, 0 },
};
/* Pays : homme, femme, animal (boîtes des sprites génériques, images de la planche du pays) */
static const TypePassant PAYS[] = {
    { SPR_VIEUX_BAGUETTE_1, 3, 5, 150, 0 },
    { SPR_DAME_PANIER_1,    4, 5, 150, 0 },
    { SPR_VIEUX_BAGUETTE_1, 6, 4, 110, 0 },     /* animal : boîte haute, vitesse et pas du placement */
};
static const TypePassant CHIEN_SUIVEUR = { SPR_CHIEN_1, 4, 4, 105, 0 };
static const TypePassant *const TYPES[5] = { VILLAGE, PARC, PLAGE, AFRIQUE, ASIE };

/* Bande de marche propre à chaque décor : strictement <= 95 (< HORIZON=96) pour que les pieds
   ne soient jamais coupés par HW_SOL / HW_ABORDS, tout en restant sur l'allée libre devant obstacles. */
static const s16 PASSANT_Y_MIN[5] = { 88, 92, 91, 84, 83 };
static const u8  PASSANT_Y_AMP[5] = {  7,  4,  5, 11, 12 };
static const s16 OISEAU_Y_MIN[5]  = {   8,   8,   6,   8,   8 };
static const u8  OISEAU_Y_AMP[5]  = {  38,  38,  28,  38,  38 };

#ifdef WEB_WASM
/* En 16:9 (1920x1080), l'écran virtuel couvre x = -39 à +359 : entrées/sorties hors champ. */
#define PASS_IN_G   (-76)
#define PASS_IN_D   396
#define PASS_OUT_G  (-88)
#define PASS_OUT_D  408
#define OIS_IN_G    (-60)
#define OIS_IN_D    380
#define OIS_OUT_G   (-68)
#define OIS_OUT_D   388
#else
#define PASS_IN_G   (-48)
#define PASS_IN_D   330
#define PASS_OUT_G  (-60)
#define PASS_OUT_D  340
#define OIS_IN_G    (-16)
#define OIS_IN_D    330
#define OIS_OUT_G   (-20)
#define OIS_OUT_D   336
#endif

static u8 terrain;
static Passant passants[NB_PASSANTS + 1];   /* + le chien qui suit */
static Oiseau oiseaux[2];
static u16 attente, attente_oiseau;

static const TypePassant *type_de(const Passant *p)
{
    if (p->compagnon) return &CHIEN_SUIVEUR;
    return pays_amb ? &PAYS[p->type] : &TYPES[terrain][p->type];
}

static u8 vitesse_de(const Passant *p)
{
    return (pays_amb && !p->compagnon && p->type == 2) ? pl->vit_animal : type_de(p)->vitesse;
}

static u8 pas_de(const Passant *p)
{
    return (pays_amb && !p->compagnon && p->type == 2) ? pl->pas_animal : type_de(p)->pas;
}

/* Zoom d'un passant du pays : taille réglée pour des pieds à y = 88, plus grand quand il marche
   plus bas (plus près), comme l'ancien +4 par pixel autour d'un zoom de 150. */
static u8 zoom_pays(u8 z88, s16 y)
{
    s16 z = (s16)(((s32)z88 * (150 + 4 * (y - 88))) / 150);
    return (u8)(z < 6 ? 6 : (z > 255 ? 255 : z));
}

static void nouveau_passant(void)
{
    u8 i;
    if (pays_amb && !pl->pied_amp) return;          /* décor sans sol libre au premier plan (eau) */
    for (i = 0; i < NB_PASSANTS; i++) {
        Passant *p = &passants[i];
        if (p->actif) continue;
        p->actif = 1;
        p->compagnon = 0;
        p->type = (u8)hasard(3);
        p->sens = hasard(2) ? 1 : -1;
        p->x8 = (s16)(p->sens > 0 ? PASS_IN_G * 8 : PASS_IN_D * 8);
        if (pays_amb) {
            const u8 z88[3] = { pl->z_homme, pl->z_femme, pl->z_animal };
            p->y = (s16)(pl->pied_min + hasard(pl->pied_amp + 1));   /* sol du décor du pays */
            p->zoom = zoom_pays(z88[p->type], p->y);
        } else {
            u8 dy = (u8)hasard(PASSANT_Y_AMP[terrain]);
            p->y = (s16)(PASSANT_Y_MIN[terrain] + dy);       /* allée libre du décor (<= HORIZON - 1) */
            p->zoom = (u8)(type_de(p)->zoom + dy * 4);
            if (type_de(p)->suiveur && !passants[NB_PASSANTS].actif) {
                Passant *c = &passants[NB_PASSANTS];
                *c = *p;
                c->compagnon = 1;
                c->x8 = (s16)(p->x8 + p->sens * 28 * 8);     /* le chien devant, au bout de sa laisse */
                c->zoom = (u8)(CHIEN_SUIVEUR.zoom + dy * 4);
            }
        }
        return;
    }
}

void ambiance_init(int t, u32 graine)
{
    u8 i;
    terrain = (u8)t;
    pays_amb = pays_demande;
    pays_demande = 0;
    pl = &AMB_PLACEMENT[(pays_amb ? pays_amb : 1) - 1];
    alea ^= graine;
    for (i = 0; i <= NB_PASSANTS; i++) passants[i].actif = 0;
    oiseaux[0].actif = oiseaux[1].actif = 0;
    attente = (u16)(60 + hasard(120));
    attente_oiseau = (u16)(120 + hasard(300));
    ambiance_bord_init();
}

/* Tri des passants par ligne de pieds : le plus proche (plus bas) passe devant. */
void ambiance_fond(void)
{
    u16 hw = HW_FOND_ANIM;
    u8 i, j, ordre[NB_PASSANTS + 1], n = 0;

    if (attente && --attente == 0) { nouveau_passant(); attente = (u16)(180 + hasard(300)); }
    if (attente_oiseau && --attente_oiseau == 0) {
        for (i = 0; i < 2; i++) if (!oiseaux[i].actif) {
            Oiseau *o = &oiseaux[i];
            o->actif = 1;
            o->sens = hasard(2) ? 1 : -1;
            o->x8 = (s16)(o->sens > 0 ? OIS_IN_G * 8 : OIS_IN_D * 8);
            o->y = pays_amb ? (s16)(pl->vol_min + hasard(pl->vol_amp))
                            : (s16)(OISEAU_Y_MIN[terrain] + hasard(OISEAU_Y_AMP[terrain]));
            o->vitesse = (u8)(14 + hasard(10));
            break;
        }
        attente_oiseau = (u16)(240 + hasard(420));
    }

    for (i = 0; i <= NB_PASSANTS; i++) {
        Passant *p = &passants[i];
        if (!p->actif) continue;
        p->x8 = (s16)(p->x8 + p->sens * vitesse_de(p));
        if (p->x8 < PASS_OUT_G * 8 || p->x8 > PASS_OUT_D * 8) { p->actif = 0; continue; }
        for (j = n; j > 0 && passants[ordre[j - 1]].y > p->y; j--) ordre[j] = ordre[j - 1];
        ordre[j] = i;
        n++;
    }
    for (i = 0; i < n; i++) {
        const Passant *p = &passants[ordre[i]];
        const TypePassant *t = type_de(p);
        s16 px = (s16)(p->x8 >> 3);
        u8 step = pas_de(p) > 2 ? (u8)(pas_de(p) - 2) : 2;
        u8 pas = (u8)(((px + 640) / step) % 6);
        u8 af = p->sens < 0 ? (u8)((6 - pas) % 6) : pas;
        video_miroir(p->sens < 0);
        video_angle(pays_amb && !p->compagnon ? AMB_TAG(p->type, af) : af);
        hw = video_sprite_ancre(hw, t->spr, px, p->y, p->zoom);
    }
    for (i = 0; i < 2; i++) {
        Oiseau *o = &oiseaux[i];
        u16 spr = pays_amb ? SPR_PIGEON_1 : (terrain == 2 ? SPR_MOUETTE_VOL_1 : SPR_OISEAU_VOL_1);
        s16 ox;
        u8 bpas, baf;
        if (!o->actif) continue;
        o->x8 = (s16)(o->x8 + o->sens * o->vitesse);
        if (o->x8 < OIS_OUT_G * 8 || o->x8 > OIS_OUT_D * 8) { o->actif = 0; continue; }
        ox = (s16)(o->x8 >> 3);
        bpas = (u8)(((ox + 640) / 4) % 6);
        baf = o->sens < 0 ? (u8)((6 - bpas) % 6) : bpas;
        video_miroir(o->sens < 0);
        video_angle(pays_amb ? AMB_TAG(4, baf) : baf);
        hw = video_sprite(hw, spr, ox, (s16)(o->y + ((o->x8 >> 5) & 3)), pays_amb ? pl->z_vol : ZOOM_PLEIN);
    }
    video_angle(0);
    video_miroir(0);
    video_masquer(hw, HW_SOL);
}

/* ---------------------------------------------------------------- bord du terrain */

enum { BETE_OISEAU, BETE_CHAT, BETE_CHIEN };
enum { POSE_REPOS, POSE_MARCHE, POSE_ENVOL, POSE_PARTI };

#define NB_BETES 4
typedef struct {
    u8 genre, pose, actif;
    s8 sens;
    fx x, y, z;
    u16 t;          /* temps dans la pose */
    u8 img;
} Bete;

static Bete betes[NB_BETES];

static void placer(Bete *b)
{
    s8 cote = hasard(2) ? 1 : -1;
    b->x = cote * (FX(2.4) + (fx)hasard(40) * 1311);          /* 2,4 à 3,2 m : hors du terrain */
    b->y = FX(3.0) + (fx)hasard(90) * 6554;                    /* 3 à 12 m */
    b->z = 0;
    b->sens = hasard(2) ? 1 : -1;
    b->pose = POSE_REPOS;
    b->t = (u16)hasard(120);
    b->actif = 1;
}

void ambiance_bord_init(void)
{
    u8 i;
    for (i = 0; i < NB_BETES; i++) betes[i].actif = 0;
    /* village : chat et pigeons ; parc : chien et pigeons ; plage : mouettes ;
       Dakar : chèvre pie et oiseaux ; Bangkok : petit macaque et oiseaux */
    betes[0].genre = BETE_OISEAU; placer(&betes[0]);
    betes[1].genre = BETE_OISEAU; placer(&betes[1]);
    /* En petit groupe, toujours décalé vers l'extérieur (jamais sur la bordure en bois à ±2 m). */
    betes[1].x = betes[0].x + (betes[0].x > 0 ? FX(0.35) : -FX(0.35));
    betes[1].y = betes[0].y + FX(0.2);
    betes[2].genre = (terrain == 0 || pays_amb) ? BETE_CHAT : (terrain == 2 ? BETE_OISEAU : BETE_CHIEN);
    placer(&betes[2]);
    if (terrain == 2) { betes[3].genre = BETE_OISEAU; placer(&betes[3]); }
}

/* Un objet du jeu bouge-t-il près de (x, y) ? (boule qui roule ou qui tombe) */
static int derange(const Monde *m, fx x, fx y, fx rayon)
{
    u8 i;
    for (i = 0; i < m->n; i++) {
        const Objet *o = &m->obj[i];
        if (o->etat != ETAT_VOL && o->etat != ETAT_ROULE) continue;
        if (fx_abs(o->x - x) < rayon && fx_abs(o->y - y) < rayon && o->z < FX(1.0)) return 1;
    }
    return 0;
}

void ambiance_bord(const Camera *c, const Monde *m)
{
    u8 i;
    for (i = 0; i < NB_BETES; i++) {
        Bete *b = &betes[i];
        s16 sx, sy;
        fx d, taille;
        u16 spr;
        if (!b->actif) continue;
        b->t++;
        switch (b->pose) {
        case POSE_REPOS:
            if (derange(m, b->x, b->y, b->genre == BETE_CHIEN ? FX(0.6) : FX(1.3))) {
                b->pose = b->genre == BETE_OISEAU ? POSE_ENVOL : POSE_MARCHE;
                b->sens = b->x > 0 ? 1 : -1;          /* s'éloigne du terrain */
                b->t = 0;
                if (b->genre == BETE_CHAT) b->t = 1000; /* le chat file pour de bon */
            } else if (b->t > 90 + hasard(400)) {
                b->pose = POSE_MARCHE; b->t = 0;
                if (hasard(2)) b->sens = (s8)-b->sens;
            }
            /* les oiseaux picorent : tête en bas de temps en temps */
            b->img = (u8)(b->genre == BETE_OISEAU && (b->t / 12) % 3 == 1);
            break;
        case POSE_MARCHE: {
            fx v = b->genre == BETE_CHIEN ? FX(0.012) : (b->genre == BETE_CHAT ? FX(0.010) : FX(0.004));
            if (b->t >= 1000) v = FX(0.05);                        /* chat effrayé : il court */
            /* le long du terrain, en restant hors des limites */
            b->y += b->sens * v;
            if (b->t >= 1000) b->x += (b->x > 0 ? FX(0.02) : -FX(0.02));
            b->img = (u8)((b->t / (b->t >= 1000 ? 3 : (b->genre == BETE_OISEAU ? 6 : 4))) % 6);
            if (b->y < FX(1.0) || b->y > FX(14.0)) b->sens = (s8)-b->sens;
            if (b->t >= 1000 && fx_abs(b->x) > FX(6.0)) { b->pose = POSE_PARTI; b->t = 0; }
            else if (b->t < 1000 && b->t > 60 + hasard(200)) { b->pose = POSE_REPOS; b->t = 0; }
            break;
        }
        case POSE_ENVOL:
            b->z += FX(0.03);
            b->x += b->x > 0 ? FX(0.025) : -FX(0.025);
            b->img = (u8)((b->t / 3) % 6);
            if (b->z > FX(4.0)) { b->pose = POSE_PARTI; b->t = 0; }
            break;
        case POSE_PARTI:                                          /* revient ailleurs plus tard */
            if (b->t > 600 + hasard(600)) placer(b);
            continue;
        }

        if (!(d = camera_projeter(c, b->x, b->y, b->z, &sx, &sy))) continue;
        {
            /* Le sens d'affichage tient compte du sens de la caméra (mène aller vs retour). */
            u16 mir = (b->sens * c->sens) < 0 ? SCENE_MIROIR : 0;
            if (pays_amb) {
                /* planche du pays : oiseau (marche, picore, vol) et animal du bord (marche, repos), à
                   leur hauteur réelle (boîte de 48 px ; le rendu web pose la case par sa hauteur, et
                   les poses fixes, picore et repos, à la longueur de la pose de marche) */
                fx h_oiseau = (fx)pl->oiseau_cm * 655, h_bord = (fx)pl->bord_cm * 655;
                if (b->genre == BETE_OISEAU) {
                    if (b->pose == POSE_ENVOL)           /* envergure : environ 1,8 fois la hauteur */
                        scene_ajouter_rot(SPR_PIGEON_1 | mir, sx, sy, camera_zoom(h_oiseau + (h_oiseau * 4) / 5, d, 32), d,
                                          AMB_TAG(4, b->img));
                    else
                        scene_ajouter_rot(SPR_VIEUX_BAGUETTE_1 | mir, sx, sy, camera_zoom(h_oiseau, d, 48), d,
                                          b->pose == POSE_MARCHE ? AMB_TAG(3, b->img) : (b->img ? AMB_TAG(3, 6) : AMB_TAG(3, 0)));
                } else {
                    scene_ajouter_rot(SPR_VIEUX_BAGUETTE_1 | mir, sx, sy, camera_zoom(h_bord, d, 48), d,
                                      b->pose == POSE_REPOS ? AMB_TAG(6, 0) : AMB_TAG(5, b->img));
                }
            } else if (b->genre == BETE_OISEAU) {
                int mouette = terrain == 2;
                taille = mouette ? FX(0.45) : FX(0.32);
                if (b->pose == POSE_ENVOL) {
                    spr = mouette ? SPR_MOUETTE_VOL_1 : SPR_OISEAU_VOL_1;
                    scene_ajouter_rot(spr | mir, sx, sy, camera_zoom(FX(0.45), d, 16), d, b->img);
                } else if (b->pose == POSE_MARCHE) {
                    spr = mouette ? SPR_MOUETTE_1 : SPR_PIGEON_1;
                    scene_ajouter_rot(spr | mir, sx, sy, camera_zoom(taille, d, 32), d, b->img);
                } else {
                    spr = (u16)((mouette ? SPR_MOUETTE_1 : SPR_PIGEON_1) + b->img);
                    scene_ajouter_rot(spr | mir, sx, sy, camera_zoom(taille, d, 32), d, 0);
                }
            } else if (b->genre == BETE_CHAT) {
                if (b->pose == POSE_REPOS)
                    scene_ajouter_rot(SPR_CHAT_ASSIS | mir, sx, sy, camera_zoom(FX(0.50), d, 32), d, 0);
                else
                    scene_ajouter_rot(SPR_CHAT_1 | mir, sx, sy, camera_zoom(FX(0.50), d, 32), d, b->img);
            } else {
                u16 ani = terrain == 3 ? SPR_CHEVRE_DAKAR_1 : (terrain == 4 ? SPR_SINGE_BANGKOK_1 : SPR_CHIEN_1);
                fx t_ani = terrain == 4 ? FX(0.52) : FX(0.60);
                scene_ajouter_rot(ani | mir, sx, sy, camera_zoom(t_ani, d, 32), d,
                                  b->pose == POSE_MARCHE ? b->img : 0);
            }
        }
    }
}
