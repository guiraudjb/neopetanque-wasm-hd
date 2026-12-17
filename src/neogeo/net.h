/* Interface réseau multijoueur en ligne (WebSocket via pont WebAssembly).
   Sur cibles sans réseau (Neo Geo native, tests unitaires), les stubs statiques
   se compilent en zéro octet. */
#ifndef NET_H
#define NET_H

#include <stdint.h>
#include <ngdevkit/types.h>
#include "jeu.h"

#ifdef WEB_WASM

int  web_net_match_pending(void);
int  web_net_consume_match(OptionsJeu *o);
int  web_net_abort_requested(void);
void web_net_clear_abort(void);
void web_net_open_lobby(void);
void web_net_send_aim(int vx, int vy, int lancer, int effet, int in_jauge);
int  web_net_poll_aim(int *vx, int *vy, int *lancer, int *effet, int *in_jauge);
void web_net_send_shot(int seq, int vx, int vy, int wx, int wy,
                       int lancer, int effet, int jauge, int puissance, int ecart, uint32_t alea);
int  web_net_take_shot(int seq, int *vx, int *vy, int *wx, int *wy,
                       int *lancer, int *effet, int *jauge, int *puissance, int *ecart, uint32_t *alea);
void web_net_notify_turn(int seq, int equipe, int lance_but, int score0, int score1, int num_mene);
void web_net_notify_end(int gagnant, int score0, int score1);

#else

static inline int  web_net_match_pending(void) { return 0; }
static inline int  web_net_consume_match(OptionsJeu *o) { (void)o; return 0; }
static inline int  web_net_abort_requested(void) { return 0; }
static inline void web_net_clear_abort(void) {}
static inline void web_net_open_lobby(void) {}
static inline void web_net_send_aim(int vx, int vy, int lancer, int effet, int in_jauge) {
    (void)vx; (void)vy; (void)lancer; (void)effet; (void)in_jauge;
}
static inline int  web_net_poll_aim(int *vx, int *vy, int *lancer, int *effet, int *in_jauge) {
    (void)vx; (void)vy; (void)lancer; (void)effet; (void)in_jauge; return 0;
}
static inline void web_net_send_shot(int seq, int vx, int vy, int wx, int wy,
                                     int lancer, int effet, int jauge, int puissance, int ecart, uint32_t alea) {
    (void)seq; (void)vx; (void)vy; (void)wx; (void)wy; (void)lancer; (void)effet;
    (void)jauge; (void)puissance; (void)ecart; (void)alea;
}
static inline int  web_net_take_shot(int seq, int *vx, int *vy, int *wx, int *wy,
                                     int *lancer, int *effet, int *jauge, int *puissance, int *ecart, uint32_t *alea) {
    (void)seq; (void)vx; (void)vy; (void)wx; (void)wy; (void)lancer; (void)effet;
    (void)jauge; (void)puissance; (void)ecart; (void)alea; return 0;
}
static inline void web_net_notify_turn(int seq, int equipe, int lance_but, int score0, int score1, int num_mene) {
    (void)seq; (void)equipe; (void)lance_but; (void)score0; (void)score1; (void)num_mene;
}
static inline void web_net_notify_end(int gagnant, int score0, int score1) {
    (void)gagnant; (void)score0; (void)score1;
}

#endif

#endif
