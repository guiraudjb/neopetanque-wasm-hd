/* Placement de l'ambiance de chaque pays (indice 0..115 = pays ou terrain spécial - 1).
   Généré par tools/gen_ambiance_placement.py depuis assets/ambiance_placement.json : ne pas modifier. */
#ifndef AMBIANCE_PLACEMENT_H
#define AMBIANCE_PLACEMENT_H

#include <ngdevkit/types.h>

typedef struct {
    u8 pied_min, pied_amp;          /* ligne des pieds des passants (pixels virtuels) ; amp 0 : aucun passant */
    u8 z_homme, z_femme, z_animal;  /* zooms quand les pieds sont à y = 88 (boîte de 48 px) */
    u8 pas_animal, vit_animal;      /* cycle de marche et vitesse de l'animal de fond */
    u8 vol_min, vol_amp, z_vol;     /* bande et zoom des oiseaux en vol (boîte de 32 px) */
    u8 bord_cm, oiseau_cm;          /* hauteur réelle de l'animal du bord et de l'oiseau au sol */
} AmbPlacement;

#define AMB_NB_PLACEMENTS 116
extern const AmbPlacement AMB_PLACEMENT[AMB_NB_PLACEMENTS];

#endif
