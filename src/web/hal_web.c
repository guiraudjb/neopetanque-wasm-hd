/* Couche matérielle WebAssembly HD 1080p (Display-List HAL) pour Neo Pétanque.
   Au lieu de rastériser 320x224 en logiciel CPU, le moteur C exécute la logique exacte
   du jeu et publie une display-list ultra-légère (~7 Ko) rendue à 60 FPS en 1440x1080
   par le GPU du navigateur (Canvas2D accéléré + sprites HD Krea2 + police vectorielle HD). */
#include <stdint.h>
#include <stdlib.h>
#include <string.h>
#include <ngdevkit/neogeo.h>
#include <ngdevkit/bios-ram.h>
#include <ngdevkit/backup-ram.h>
#include <ngdevkit/ng-fix.h>
#include "video.h"
#include "son.h"
#include "horloge.h"
#include "prefs.h"

#ifdef __EMSCRIPTEN__
#include <emscripten/emscripten.h>
#else
#define EMSCRIPTEN_KEEPALIVE
#endif

#define FIX_COLS 40
#define FIX_ROWS 32
#define FIX_VIS_ROWS 28

/* Registres et variables BIOS simulés */
u16 ng_palbank1[4096];
volatile u8 web_reg_p1cnt = 0xff;
volatile u8 web_reg_p2cnt = 0xff;
volatile u8 bios_p1current = 0;
volatile u8 bios_p1change = 0;
volatile u8 bios_p1repeat = 0;
volatile u8 bios_p2current = 0;
volatile u8 bios_p2change = 0;
volatile u8 bios_p2repeat = 0;
volatile u8 bios_statchange = 0;
volatile u8 bios_mvs_flag = 0;          /* 0 = AES (Console) : menu principal complet */
volatile u8 bios_user_mode = 0;
volatile u8 bios_start_flag = 0;
volatile u8 bios_player_mod1 = 0;
volatile u8 bios_player_mod2 = 0;
volatile u8 bios_credit_dec1 = 0;
volatile u8 web_credits_bcd = 0;
volatile u32 images = 0;

/* Entrées brutes envoyées par JS via la résolution Asyncify */
static u8 js_in_p1 = 0;
static u8 js_in_p2 = 0;
static u8 js_in_stat = 0;
static u8 prev_p1 = 0;
static u8 prev_p2 = 0;
static u8 prev_stat = 0;
static u16 hold_p1 = 0;
static u16 hold_p2 = 0;

/* Calque fixe 40x32 (lignes 2..29 visibles) */
static u8 fix_ch[FIX_ROWS][FIX_COLS];
static u8 fix_pal[FIX_ROWS][FIX_COLS];

/* Table des 384 sprites matériels virtuels */
typedef struct {
    u16 def;
    s16 x, y;
    u8 hz;
    u8 zoom;
    u8 miroir;
    u8 angle;
    u8 visible;
    u8 head;
} HwSprite;

static HwSprite hw_spr[HW_SPRITES];
static u8 cur_miroir = 0;
static u8 cur_angle = 0;

/* Paquet binaire Display-List lu directement par JS depuis HEAPU8/HEAPU32/HEAP16 */
typedef struct {
    u16 def;
    s16 x;
    s16 y;
    u16 out_w;
    u16 out_h;
    u8  miroir;
    u8  angle;
} HdSpriteCmd;

typedef struct {
    u32 bg_rgba;
    u32 sprite_count;
    u32 frame_num;
    u32 logo_shine_pos;           /* 0..1000 : balayage reflet métallique du logo, ou 0xFFFFFFFF si inactif */
    u32 fade_alpha;               /* 0 = normal, 255 = noir (fondu entre écrans) */
    u32 fix_pal_fg[16];
    u32 fix_pal_sh[16];
    u8  fix_ch[FIX_VIS_ROWS][FIX_COLS];
    u8  fix_pal[FIX_VIS_ROWS][FIX_COLS];
    HdSpriteCmd sprites[HW_SPRITES];
} HdFramePacket;

static HdFramePacket frame_packet;
static u8 fade_alpha_cur = 0;     /* 0 = normal, 255 = noir */
static u8 fade_in_actif = 0;
static u8 mode_60fps = 1;         /* 1 = 60 FPS natif (PC/Xbox/Mobile), 0 = 30 FPS (TV webOS) */

/* ---------------------------------------------------------------- pont JS */
#ifdef __EMSCRIPTEN__
EM_JS(void, js_son_jouer, (int cmd), {
    if (window.__neoPlaySound) window.__neoPlaySound(cmd);
});

EM_JS(void, js_wt_set, (int pays, int adv_mode, int adv_arch), {
    if (window.__neoSetWorldTour) window.__neoSetWorldTour(pays, adv_mode, adv_arch);
});

EM_JS(void, js_wt_hymne, (int pays), {
    if (window.__neoPlayWtAnthem) window.__neoPlayWtAnthem(pays);
});

EM_JS(void, js_present_frame, (void), {
    if (window.__neoPresentFrame) window.__neoPresentFrame();
});

EM_ASYNC_JS(int, js_wait_vblank, (void), {
    return await new Promise((resolve) => {
        window.__neoNextFrame = resolve;
    });
});

EM_JS(void, js_backup_save, (const char *cle_ptr, const uint8_t *data, int len), {
    try {
        const key = 'neopetanque_hd_' + UTF8ToString(cle_ptr);
        let hex = '';
        for (let i = 0; i < len; i++) {
            hex += HEAPU8[data + i].toString(16).padStart(2, '0');
        }
        window.localStorage.setItem(key, hex);
    } catch (e) {}
});

EM_JS(int, js_backup_load, (const char *cle_ptr, uint8_t *dst, int len), {
    try {
        const key = 'neopetanque_hd_' + UTF8ToString(cle_ptr);
        const hex = window.localStorage.getItem(key);
        if (!hex || hex.length < 8 || (hex.length & 1) !== 0 || hex.length > len * 2) return 0;
        const n = hex.length >> 1;
        for (let i = 0; i < n; i++) {
            HEAPU8[dst + i] = parseInt(hex.substr(i * 2, 2), 16) & 0xff;
        }
        for (let i = n; i < len; i++) {
            HEAPU8[dst + i] = 0;
        }
        return 1;
    } catch (e) {
        return 0;
    }
});
#else
static void js_son_jouer(int cmd) { (void)cmd; }
static void js_wt_set(int pays, int adv_mode, int adv_arch) { (void)pays; (void)adv_mode; (void)adv_arch; }
static void js_wt_hymne(int pays) { (void)pays; }
static void js_present_frame(void) {}
static int  js_wait_vblank(void) { return 0; }
static void js_backup_save(const char *cle, const uint8_t *data, int len) { (void)cle; (void)data; (void)len; }
static int  js_backup_load(const char *cle, uint8_t *dst, int len) { (void)cle; (void)dst; (void)len; return 0; }
#endif

void web_backup_load(const char *cle, void *dst, unsigned int taille)
{
    js_backup_load(cle, (uint8_t *)dst, (int)taille);
}

void web_backup_save(const char *cle, const void *src, unsigned int taille)
{
    js_backup_save(cle, (const uint8_t *)src, (int)taille);
}

void web_wt_set(int pays, int adv_mode, int adv_arch)
{
    js_wt_set(pays, adv_mode, adv_arch);
}

void web_wt_hymne(int pays)
{
    js_wt_hymne(pays);
}

/* ---------------------------------------------------------------- vidéo (display-list HD) */

static inline u32 neogeo_vers_rgba(u16 mot)
{
    u32 r5 = (((u32)(mot >> 8) & 15u) << 1) | ((u32)(mot >> 14) & 1u);
    u32 g5 = (((u32)(mot >> 4) & 15u) << 1) | ((u32)(mot >> 13) & 1u);
    u32 b5 = (((u32)mot & 15u) << 1) | ((u32)(mot >> 12) & 1u);
    u32 r8 = (r5 << 3) | (r5 >> 2);
    u32 g8 = (g5 << 3) | (g5 >> 2);
    u32 b8 = (b5 << 3) | (b5 >> 2);
    return 0xFF000000u | (b8 << 16) | (g8 << 8) | r8;
}

void video_charger_palettes(void)
{
    u16 i, c;
    for (i = 0; i < NB_PALETTES_SPRITES; i++)
        for (c = 0; c < 16; c++)
            MMAP_PALBANK1[(PAL_SPRITES_BASE + i) * 16 + c] = PALETTES_SPRITES[i][c];
}

void video_fondu_sortie(void)
{
    u8 i;
    fade_in_actif = 0;
    for (i = 1; i <= 12; i++) {
        fade_alpha_cur = (u8)((u16)i * 255u / 12u);
        attendre_image();
    }
    fade_alpha_cur = 255;
    fade_in_actif = 1;
}

void video_fondu_pas(void)
{
    if (!fade_in_actif) return;
    if (fade_alpha_cur <= 22) {
        fade_alpha_cur = 0;
        fade_in_actif = 0;
    } else {
        fade_alpha_cur = (u8)(fade_alpha_cur - 22);
    }
}

void video_miroir(u8 oui)
{
    cur_miroir = oui ? 1 : 0;
}

void video_angle(u8 angle)
{
    cur_angle = angle;
}

u16 video_sprite(u16 hw, u16 def, s16 x, s16 y, u8 zoom)
{
    return video_sprite_hv(hw, def, x, y, (u8)(zoom >> 4), zoom);
}

u16 video_sprite_hv(u16 hw, u16 def, s16 x, s16 y, u8 hz, u8 zoom)
{
    const SpriteDef *d;
    u16 col;
    if (def >= NB_SPRITES || hw >= HW_SPRITES) return hw;
    d = &SPRITES[def];
    for (col = 0; col < d->larg && (hw + col) < HW_SPRITES; col++) {
        hw_spr[hw + col].visible = 0;
        hw_spr[hw + col].head = 0;
    }
    hw_spr[hw].def = def;
    hw_spr[hw].x = x;
    hw_spr[hw].y = y;
    hw_spr[hw].hz = hz & 15;
    hw_spr[hw].zoom = zoom;
    hw_spr[hw].miroir = cur_miroir;
    hw_spr[hw].angle = cur_angle;
    hw_spr[hw].visible = 1;
    hw_spr[hw].head = 1;
    return (u16)(hw + d->larg);
}

u16 video_sprite_ancre(u16 hw, u16 def, s16 x, s16 y, u8 zoom)
{
    const SpriteDef *d;
    s16 larg, haut;
    if (def >= NB_SPRITES) return hw;
    d = &SPRITES[def];
    larg = (s16)(d->larg * ((zoom >> 4) + 1));
    haut = (s16)(((u32)d->haut * 16u * ((u16)zoom + 1u)) >> 8);
    return video_sprite(hw, def, (s16)(x - larg / 2), (s16)(y - haut), zoom);
}

void video_masquer(u16 hw, u16 fin)
{
    if (fin > HW_SPRITES) fin = HW_SPRITES;
    for (; hw < fin; hw++) {
        hw_spr[hw].visible = 0;
        hw_spr[hw].head = 0;
    }
}

/* ---------------------------------------------------------------- calque fixe */

void ng_cls(void)
{
    memset(fix_ch, ' ', sizeof(fix_ch));
    memset(fix_pal, 0, sizeof(fix_pal));
}

void ng_text(u8 x, u8 y, u8 pal, const char *texte)
{
    if (y >= FIX_ROWS || !texte) return;
    while (*texte && x < FIX_COLS) {
        fix_ch[y][x] = (u8)*texte++;
        fix_pal[y][x] = pal & 15;
        x++;
    }
}

/* ---------------------------------------------------------------- construction display-list HD */

static void web_build_display_list(void)
{
    u32 count = 0;
    int i, s;

    frame_packet.bg_rgba = neogeo_vers_rgba(MMAP_PALBANK1[4095]);
    frame_packet.frame_num = images;
    frame_packet.fade_alpha = fade_alpha_cur;

    /* Détecter l'animation du reflet sur le logo (palette SPR_LOGO_TITRE) */
    {
        static const u8 BANDES[10] = { 11, 12, 13, 14, 4, 5, 6, 7, 8, 9 };
        u16 pal = (u16)(PAL_SPRITES_BASE + SPRITES[SPR_LOGO_TITRE].palette);
        int best = -1;
        u32 best_diff = 0;
        for (i = 0; i < 10; i++) {
            u16 cur = MMAP_PALBANK1[pal * 16 + BANDES[i]];
            u16 orig = PALETTES_SPRITES[SPRITES[SPR_LOGO_TITRE].palette][BANDES[i]];
            if (cur != orig) {
                u32 dr = ((cur >> 8) & 15u) - ((orig >> 8) & 15u);
                if (dr > best_diff) {
                    best_diff = dr;
                    best = i;
                }
            }
        }
        frame_packet.logo_shine_pos = (best >= 0) ? (u32)(best * 100) : 0xFFFFFFFFu;
    }

    for (i = 0; i < 16; i++) {
        frame_packet.fix_pal_fg[i] = neogeo_vers_rgba(MMAP_PALBANK1[i * 16 + 1]);
        frame_packet.fix_pal_sh[i] = neogeo_vers_rgba(MMAP_PALBANK1[i * 16 + 2]);
    }

    for (i = 0; i < FIX_VIS_ROWS; i++) {
        memcpy(frame_packet.fix_ch[i], fix_ch[i + 2], FIX_COLS);
        memcpy(frame_packet.fix_pal[i], fix_pal[i + 2], FIX_COLS);
    }

    for (s = 0; s < HW_SPRITES; s++) {
        const HwSprite *sp = &hw_spr[s];
        const SpriteDef *d;
        u16 out_w, out_h;
        if (!sp->visible || !sp->head) continue;
        d = &SPRITES[sp->def];
        out_w = (u16)((int)d->larg * ((int)sp->hz + 1));
        out_h = (u16)(((u32)d->haut * 16u * ((u32)sp->zoom + 1u)) >> 8);
        if (out_w == 0 || out_h == 0) continue;
        frame_packet.sprites[count].def = sp->def;
        frame_packet.sprites[count].x = sp->x;
        frame_packet.sprites[count].y = sp->y;
        frame_packet.sprites[count].out_w = out_w;
        frame_packet.sprites[count].out_h = out_h;
        frame_packet.sprites[count].miroir = sp->miroir;
        frame_packet.sprites[count].angle = sp->angle;
        count++;
    }
    frame_packet.sprite_count = count;
}

/* ---------------------------------------------------------------- son */

void son_init(void)
{
    js_son_jouer(3);
}

void son_jouer(unsigned char commande)
{
    const Prefs *p = prefs_get();
    if ((commande >= SND_MUSIQUE_PROVENCE && commande <= SND_MUSIQUE_TITRE) ||
        (commande >= SND_MUSIQUE_PARC && commande <= SND_MUSIQUE_BANGKOK)) {
        if (!p->musique) return;
    } else if ((commande >= SND_CHOC && commande <= SND_VALIDE) ||
               (commande >= SND_VOIX_TITRE && commande <= SND_VOIX_FANNY)) {
        if (!p->bruitages) return;
    }
    js_son_jouer((int)commande);
}

/* ---------------------------------------------------------------- horloge & entrées */

static void maj_entrees(void)
{
    u8 p1 = js_in_p1;
    u8 p2 = js_in_p2;
    u8 st = js_in_stat;

    bios_p1current = p1;
    bios_p1change = (u8)(p1 & ~prev_p1);
    bios_p2current = p2;
    bios_p2change = (u8)(p2 & ~prev_p2);
    bios_statchange = (u8)(st & ~prev_stat);

    if (p1 && p1 == prev_p1) {
        hold_p1++;
        bios_p1repeat = (hold_p1 >= 20 && ((hold_p1 - 20) % 6) == 0) ? p1 : 0;
    } else {
        hold_p1 = 0;
        bios_p1repeat = 0;
    }

    if (p2 && p2 == prev_p2) {
        hold_p2++;
        bios_p2repeat = (hold_p2 >= 20 && ((hold_p2 - 20) % 6) == 0) ? p2 : 0;
    } else {
        hold_p2 = 0;
        bios_p2repeat = 0;
    }

    web_reg_p1cnt = (u8)~p1;
    web_reg_p2cnt = (u8)~p2;
    prev_p1 = p1;
    prev_p2 = p2;
    prev_stat = st;
}

void attendre_image(void)
{
    static u8 demi = 0;
    if (mode_60fps) {
        /* 60 FPS natif : 1 rendu + 1 lecture d'entrées par pas 60 Hz (PC, Xbox, Mobile) */
        int packed;
        web_build_display_list();
        js_present_frame();
        packed = js_wait_vblank();
        js_in_p1 = (u8)(packed & 0xff);
        js_in_p2 = (u8)((packed >> 8) & 0xff);
        js_in_stat = (u8)((packed >> 16) & 0xff);
        images++;
        maj_entrees();
        video_fondu_pas();
        return;
    }
    demi ^= 1;
    if (demi) {
        /* 1 rendu complet + 1 attente Asyncify (33.33 ms = 30 FPS exacts) tous les 2 pas 60 Hz */
        int packed;
        web_build_display_list();
        js_present_frame();
        packed = js_wait_vblank();
        js_in_p1 = (u8)(packed & 0xff);
        js_in_p2 = (u8)((packed >> 8) & 0xff);
        js_in_stat = (u8)((packed >> 16) & 0xff);
        images++;
        maj_entrees();
    } else {
        /* 2e pas de physique/logique 60 Hz immédiat sans rendu -> vitesse de jeu 100 % normale */
        images++;
        maj_entrees();
    }
    video_fondu_pas();
}

/* ---------------------------------------------------------------- exports WASM */

extern int neopetanque_main(void);

EMSCRIPTEN_KEEPALIVE
void web_set_fps_mode(int fps60)
{
    mode_60fps = fps60 ? 1 : 0;
}

EMSCRIPTEN_KEEPALIVE
void *web_get_frame_packet(void)
{
    return (void *)&frame_packet;
}

EMSCRIPTEN_KEEPALIVE
int web_get_logo_def(void)
{
    return (int)SPR_LOGO_TITRE;
}

EMSCRIPTEN_KEEPALIVE
void web_start_game(void)
{
    neopetanque_main();
}
