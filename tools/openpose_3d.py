#!/usr/bin/env python3
"""Générateur OpenPose 3D paramétrique multi-angles pour les gestes de pétanque.

Modélise un rig 3D anatomique rigide (longueurs d'os constantes en mètres, cinématique
inverse des jambes, balancier pendulaire 3D du bras droit, pieds plantés dans le cercle),
puis projette le squelette COCO 18 points sous n'importe quel angle de caméra
(azimut 0..360°, élévation, focale) avec occultation automatique.

Convention d'angles :
  azimut = 0°   : vue de face
  azimut = 90°  : profil droit
  azimut = 180° : vue de dos pure
  azimut = 212° : trois-quarts dos tourné vers la gauche (angle natif Neo Pétanque)
  azimut = 270° : profil gauche

Exemples :
  python3 tools/openpose_3d.py --sortie build/openpose3d/fanny --azimut 212 --elevation 8 --suites
  python3 tools/openpose_3d.py --sortie build/openpose3d/turntable --turntable
"""
import argparse
import math
import os

import numpy as np
from PIL import Image, ImageDraw

# Topologie OpenPose COCO 18 points (couleurs standard ControlNet / Wan 2.2 Fun Control)
MEMBRES = [
    (1, 2), (1, 5), (2, 3), (3, 4), (5, 6), (6, 7),
    (1, 8), (8, 9), (9, 10), (1, 11), (11, 12), (12, 13),
    (1, 0), (0, 14), (14, 16), (0, 15), (15, 17),
]
COULEURS = [
    (255, 0, 0), (255, 85, 0), (255, 170, 0), (255, 255, 0), (170, 255, 0), (85, 255, 0),
    (0, 255, 0), (0, 255, 85), (0, 255, 170), (0, 255, 255), (0, 170, 255), (0, 85, 255),
    (0, 0, 255), (85, 0, 255), (170, 0, 255), (255, 0, 255), (255, 0, 170), (255, 0, 85),
]

# Proportions anatomiques 3D (mètres) : silhouette féminine élancée (~1,68 m)
RIG = {
    "hip_w": 0.125,       # demi-largeur hanches
    "sh_w": 0.180,        # demi-largeur épaules
    "torso_h": 0.48,      # bassin -> base du cou
    "neck_h": 0.13,       # base du cou -> centre tête
    "thigh": 0.43,        # hanche -> genou
    "shin": 0.42,         # genou -> cheville
    "uarm": 0.28,         # épaule -> coude
    "farm": 0.26,         # coude -> poignet
    "ankle_z": 0.06,      # hauteur cheville
    "foot_sep": 0.095,    # demi-écartement des pieds joints dans le cercle
}


def rot_x(v, deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([v[0], v[1] * c - v[2] * s, v[1] * s + v[2] * c], dtype=np.float64)


def rot_y(v, deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([v[0] * c + v[2] * s, v[1], -v[0] * s + v[2] * c], dtype=np.float64)


def rot_z(v, deg):
    a = math.radians(deg)
    c, s = math.cos(a), math.sin(a)
    return np.array([v[0] * c - v[1] * s, v[0] * s + v[1] * c, v[2]], dtype=np.float64)


def solve_knee_ik(hip, ankle, l1, l2, bend_dir):
    """Cinématique inverse 2 os exacte (hanche -> genou -> cheville) avec direction du genou."""
    vec = ankle - hip
    d = float(np.linalg.norm(vec))
    max_d = (l1 + l2) * 0.996
    min_d = abs(l1 - l2) + 0.02
    d = max(min_d, min(max_d, d))
    u = vec / max(float(np.linalg.norm(vec)), 1e-6)
    cos_a = max(-1.0, min(1.0, (l1 * l1 + d * d - l2 * l2) / (2.0 * l1 * d)))
    sin_a = math.sqrt(max(0.0, 1.0 - cos_a * cos_a))
    # Composante perpendiculaire dans la direction bend_dir (+Y avant)
    perp = bend_dir - np.dot(bend_dir, u) * u
    pn = float(np.linalg.norm(perp))
    perp = perp / pn if pn > 1e-6 else np.array([0.0, 1.0, 0.0])
    return hip + u * (l1 * cos_a) + perp * (l1 * sin_a)


def solve_arm_fk(shoulder, pitch_deg, abduct_deg, elbow_flex_deg, yaw_deg=0.0, is_right=True):
    """Bras en FK rigide : pitch 0° = pendant verticalement, - = arrière, + = avant (vers +Y)."""
    sign = 1.0 if is_right else -1.0
    # Vecteur bras supérieur depuis (0, 0, -1)
    u = np.array([0.0, 0.0, -1.0], dtype=np.float64)
    # Abduction (écartement latéral hors du buste/jupe)
    u = rot_y(u, -sign * abduct_deg)
    # Balancier avant/arrière autour de X : pitch > 0 amène la main vers +Y (avant)
    u = rot_x(u, pitch_deg)
    if yaw_deg:
        u = rot_z(u, yaw_deg)
    elbow = shoulder + u * RIG["uarm"]

    # Avant-bras : flexion supplémentaire vers l'avant (+pitch)
    f = np.array([0.0, 0.0, -1.0], dtype=np.float64)
    f = rot_y(f, -sign * (abduct_deg * 0.5))
    f = rot_x(f, pitch_deg + elbow_flex_deg)
    if yaw_deg:
        f = rot_z(f, yaw_deg)
    wrist = elbow + f * RIG["farm"]
    return elbow, wrist


def build_pose_3d(params):
    """Construit les 18 articulations COCO en 3D (X=droite, Y=avant/+cible, Z=haut)."""
    hip_z = params["hip_z"]
    hip_y = params.get("hip_y", 0.0)
    torso_pitch = params["torso_pitch"]     # >0 = penché en avant vers +Y
    torso_yaw = params.get("torso_yaw", 0.0)
    head_pitch = params.get("head_pitch", 0.0)

    # Pieds plantés dans le cercle (immobiles durant tout le geste)
    r_ankle = np.array([+RIG["foot_sep"], -0.02, RIG["ankle_z"]])
    l_ankle = np.array([-RIG["foot_sep"], +0.04, RIG["ankle_z"]])

    pelvis = np.array([0.0, hip_y, hip_z])
    r_hip = pelvis + rot_z(np.array([+RIG["hip_w"], 0.0, 0.0]), torso_yaw * 0.4)
    l_hip = pelvis + rot_z(np.array([-RIG["hip_w"], 0.0, 0.0]), torso_yaw * 0.4)

    r_knee = solve_knee_ik(r_hip, r_ankle, RIG["thigh"], RIG["shin"], np.array([+0.12, 1.0, 0.0]))
    l_knee = solve_knee_ik(l_hip, l_ankle, RIG["thigh"], RIG["shin"], np.array([-0.12, 1.0, 0.0]))

    # Colonne vertébrale inclinée vers l'avant (+Y)
    spine_dir = rot_z(rot_x(np.array([0.0, 0.0, 1.0]), -torso_pitch), torso_yaw)
    neck = pelvis + spine_dir * RIG["torso_h"]

    sh_right_vec = rot_z(np.array([1.0, 0.0, 0.0]), torso_yaw)
    r_sh = neck + sh_right_vec * RIG["sh_w"] + np.array([0.0, 0.0, -0.03])
    l_sh = neck - sh_right_vec * RIG["sh_w"] + np.array([0.0, 0.0, -0.03])

    # Tête (regarde toujours vers la cible +Y malgré l'inclinaison du buste)
    head_fwd = rot_z(rot_x(np.array([0.0, 1.0, 0.0]), head_pitch), torso_yaw * 0.5)
    head_up = rot_z(rot_x(np.array([0.0, 0.0, 1.0]), head_pitch), torso_yaw * 0.5)
    head_right = np.cross(head_fwd, head_up)
    head_c = neck + np.array([0.0, 0.0, RIG["neck_h"]]) + spine_dir * 0.02
    nose = head_c + head_fwd * 0.105
    r_eye = head_c + head_fwd * 0.085 + head_right * 0.035 + head_up * 0.025
    l_eye = head_c + head_fwd * 0.085 - head_right * 0.035 + head_up * 0.025
    r_ear = head_c + head_right * 0.080 + head_up * 0.01
    l_ear = head_c - head_right * 0.080 + head_up * 0.01

    # Bras droit (bras lanceur) : FK pendulaire
    r_elbow, r_wrist = solve_arm_fk(
        r_sh,
        pitch_deg=params["r_pitch"],
        abduct_deg=params.get("r_abduct", 10.0),
        elbow_flex_deg=params.get("r_elbow", 8.0),
        yaw_deg=params.get("r_yaw", 0.0),
        is_right=True,
    )

    # Bras gauche : soit posé sur le genou gauche (pointe accroupi), soit FK libre
    if params.get("l_on_knee", False):
        l_wrist = l_knee + np.array([-0.02, 0.02, 0.04])
        l_elbow = solve_knee_ik(l_sh, l_wrist, RIG["uarm"], RIG["farm"], np.array([-0.8, -0.4, 0.2]))
    else:
        l_elbow, l_wrist = solve_arm_fk(
            l_sh,
            pitch_deg=params.get("l_pitch", 0.0),
            abduct_deg=params.get("l_abduct", 10.0),
            elbow_flex_deg=params.get("l_elbow", 8.0),
            yaw_deg=params.get("l_yaw", 0.0),
            is_right=False,
        )

    pts = {
        0: nose, 1: neck,
        2: r_sh, 3: r_elbow, 4: r_wrist,
        5: l_sh, 6: l_elbow, 7: l_wrist,
        8: r_hip, 9: r_knee, 10: r_ankle,
        11: l_hip, 12: l_knee, 13: l_ankle,
        14: r_eye, 15: l_eye, 16: r_ear, 17: l_ear,
    }
    return pts, head_fwd, pelvis, neck


# Poses clés biomécaniques 3D de la pétanque (valables sous TOUS les angles de caméra !)
KEY_POSES = {
    "attente": dict(
        hip_z=0.90, hip_y=0.0, torso_pitch=4.0, torso_yaw=-6.0, head_pitch=0.0,
        r_pitch=6.0, r_abduct=11.0, r_elbow=12.0,
        l_pitch=-2.0, l_abduct=10.0, l_elbow=8.0, l_on_knee=False,
    ),
    # Pointe (accroupie, main gauche sur genou gauche, balancier bas)
    "pointe_prep": dict(
        hip_z=0.60, hip_y=-0.16, torso_pitch=28.0, torso_yaw=-10.0, head_pitch=8.0,
        r_pitch=-10.0, r_abduct=14.0, r_elbow=10.0,
        l_pitch=22.0, l_abduct=12.0, l_elbow=18.0, l_on_knee=True,
    ),
    "pointe_arriere": dict(
        hip_z=0.56, hip_y=-0.18, torso_pitch=32.0, torso_yaw=-16.0, head_pitch=10.0,
        r_pitch=-56.0, r_abduct=16.0, r_elbow=6.0,
        l_pitch=22.0, l_abduct=12.0, l_elbow=18.0, l_on_knee=True,
    ),
    "pointe_lacher": dict(
        hip_z=0.58, hip_y=-0.14, torso_pitch=30.0, torso_yaw=-4.0, head_pitch=8.0,
        r_pitch=24.0, r_abduct=14.0, r_elbow=8.0,
        l_pitch=22.0, l_abduct=12.0, l_elbow=18.0, l_on_knee=True,
    ),
    "pointe_fin": dict(
        hip_z=0.62, hip_y=-0.04, torso_pitch=24.0, torso_yaw=14.0, head_pitch=6.0,
        r_pitch=74.0, r_abduct=10.0, r_elbow=8.0, r_yaw=18.0,
        l_pitch=22.0, l_abduct=12.0, l_elbow=18.0, l_on_knee=True,
    ),
    # Tir au fer (debout, balancier ample, lâcher ferme, bras tendu devant à hauteur d'épaule)
    "tir_arriere": dict(
        hip_z=0.87, hip_y=-0.04, torso_pitch=12.0, torso_yaw=-18.0, head_pitch=4.0,
        r_pitch=-64.0, r_abduct=15.0, r_elbow=5.0,
        l_pitch=12.0, l_abduct=14.0, l_elbow=12.0, l_on_knee=False,
    ),
    "tir_lacher": dict(
        hip_z=0.86, hip_y=0.02, torso_pitch=16.0, torso_yaw=-4.0, head_pitch=4.0,
        r_pitch=24.0, r_abduct=12.0, r_elbow=6.0,
        l_pitch=-10.0, l_abduct=14.0, l_elbow=10.0, l_on_knee=False,
    ),
    "tir_fin": dict(
        hip_z=0.88, hip_y=0.08, torso_pitch=14.0, torso_yaw=16.0, head_pitch=2.0,
        r_pitch=110.0, r_abduct=8.0, r_elbow=4.0, r_yaw=12.0,
        l_pitch=-22.0, l_abduct=16.0, l_elbow=14.0, l_on_knee=False,
    ),
}

# 33 images (4n+1 pour Wan 2.2 Fun Control) ; lâcher exact à l'image 21-22
SUITES = {
    "pointe": [
        ("attente", 1),
        ("pointe_prep", 6),
        ("pointe_arriere", 8),
        ("pointe_lacher", 7),
        ("pointe_fin", 5),
        ("pointe_fin", 6),
    ],
    "tir": [
        ("attente", 1),
        ("tir_arriere", 13),
        ("tir_lacher", 8),
        ("tir_fin", 5),
        ("tir_fin", 6),
    ],
}


def smoothstep(t):
    return t * t * (3.0 - 2.0 * t)


def interp_params(a, b, t):
    out = {}
    for k in a:
        va, vb = a[k], b.get(k, a[k])
        if isinstance(va, bool):
            out[k] = vb if t >= 0.35 else va
        else:
            out[k] = va + (vb - va) * t
    return out


def generer_suite_params(nom):
    etapes = SUITES[nom]
    seq = [dict(KEY_POSES[etapes[0][0]])]
    for cle, n in etapes[1:]:
        pa, pb = seq[-1], KEY_POSES[cle]
        for i in range(1, n + 1):
            seq.append(interp_params(pa, pb, smoothstep(i / n)))
    return seq


def projeter_openpose(pts3d, head_fwd, pelvis, neck, azimut_deg=228.0, elev_deg=7.0,
                      dist=3.2, focale=1520.0, taille=1024):
    """Projette le squelette 3D vers un canvas OpenPose (taille x taille) avec occultation."""
    az = math.radians(azimut_deg)
    el = math.radians(elev_deg)
    cible = np.array([0.0, 0.0, 0.86], dtype=np.float64)
    # az=0 -> (0, +D), az=90 -> (+D, 0), az=180 -> (0, -D), az=212 -> (-sin32*D, -cos32*D)
    cam = cible + np.array([
        dist * math.cos(el) * math.sin(az),
        dist * math.cos(el) * math.cos(az),
        dist * math.sin(el),
    ], dtype=np.float64)

    fwd = cible - cam
    fwd /= np.linalg.norm(fwd)
    right = np.cross(fwd, np.array([0.0, 0.0, 1.0]))
    right /= np.linalg.norm(right)
    up = np.cross(right, fwd)

    cx, cy = taille * 0.5, taille * 0.52

    def proj(p):
        v = p - cam
        z = float(np.dot(v, fwd))
        if z < 0.2:
            return None
        x = cx + (float(np.dot(v, right)) * focale) / z
        y = cy - (float(np.dot(v, up)) * focale) / z
        return (x, y, z)

    p2 = {}
    for k, pt in pts3d.items():
        pr = proj(pt)
        if pr is not None:
            p2[k] = pr

    # 1) Occultation du visage vu de dos : on masque nez (0) et yeux (14, 15) quand on voit la nuque
    cam_to_head = (pts3d[1] - cam)
    cam_to_head /= np.linalg.norm(cam_to_head)
    face_vis = float(np.dot(head_fwd, -cam_to_head))
    masques = set()
    if face_vis < 0.08:
        masques.update((0, 14, 15))
    elif face_vis < 0.35:
        # Vue de profil : cacher l'œil le plus éloigné
        if 14 in p2 and 15 in p2:
            masques.add(14 if p2[14][2] > p2[15][2] else 15)

    # 2) Occultation du coude droit quand il passe devant le torse (vu de dos) :
    # ne masque le coude que lorsqu'il traverse vers la gauche devant la poitrine (jamais bras pendant).
    torso_c = 0.5 * (pelvis + neck)
    torso_z = float(np.dot(torso_c - cam, fwd))
    torso_top = proj(neck)
    torso_bot = proj(pelvis)
    if torso_top and torso_bot and 2 in p2 and 5 in p2:
        tx_min = min(p2[2][0], p2[5][0]) - 8
        tx_max = p2[2][0] - 12
        ty_min = min(torso_top[1], torso_bot[1]) - 15
        ty_max = max(torso_top[1], torso_bot[1]) + 15
        for j in (3, 4):
            if j in p2:
                jx, jy, jz = p2[j]
                if jz > torso_z + 0.04 and tx_min < jx < tx_max and ty_min < jy < ty_max:
                    masques.add(j)

    im = Image.new("RGB", (taille, taille), (0, 0, 0))
    d = ImageDraw.Draw(im)
    lw = max(4, round(13 * taille / 1024))
    jr = max(3, round(8 * taille / 1024))

    for i, (a, b) in enumerate(MEMBRES):
        if a in p2 and b in p2 and a not in masques and b not in masques:
            c = tuple(int(v * 0.65) for v in COULEURS[i])
            d.line([(p2[a][0], p2[a][1]), (p2[b][0], p2[b][1])], fill=c, width=lw)
    for k, (x, y, _) in p2.items():
        if k in masques:
            continue
        d.ellipse([x - jr, y - jr, x + jr, y + jr], fill=COULEURS[k])
    return im


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--sortie", required=True)
    ap.add_argument("--azimut", type=float, default=228.0, help="0=face, 90=profil D, 180=dos, 228=3/4 dos gauche")
    ap.add_argument("--elevation", type=float, default=7.0)
    ap.add_argument("--dist", type=float, default=3.2)
    ap.add_argument("--focale", type=float, default=1520.0)
    ap.add_argument("--taille", type=int, default=1024)
    ap.add_argument("--suites", action="store_true")
    ap.add_argument("--turntable", action="store_true", help="planche multi-angles pour valider le rig 3D")
    a = ap.parse_args()

    os.makedirs(a.sortie, exist_ok=True)

    if a.turntable:
        angles = [0, 45, 90, 145, 180, 212, 270]
        poses = ["attente", "pointe_arriere", "pointe_fin", "tir_arriere", "tir_fin"]
        sz = 200
        sheet = Image.new("RGB", (sz * len(angles), sz * len(poses)), (0, 0, 0))
        dr = ImageDraw.Draw(sheet)
        for r, pname in enumerate(poses):
            pts, hf, pel, nk = build_pose_3d(KEY_POSES[pname])
            for c, ang in enumerate(angles):
                im = projeter_openpose(pts, hf, pel, nk, azimut_deg=ang, elev_deg=a.elevation,
                                       dist=a.dist, focale=a.focale, taille=512).resize((sz, sz), Image.LANCZOS)
                sheet.paste(im, (c * sz, r * sz))
                dr.text((c * sz + 4, r * sz + 4), f"{pname} {ang}°", fill=(255, 255, 255))
        out = os.path.join(a.sortie, "turntable_3d.png")
        sheet.save(out)
        print("Turntable 3D écrit :", out)
        return

    # Poses clés individuelles
    ims = []
    for nom, params in KEY_POSES.items():
        pts, hf, pel, nk = build_pose_3d(params)
        im = projeter_openpose(pts, hf, pel, nk, azimut_deg=a.azimut, elev_deg=a.elevation,
                               dist=a.dist, focale=a.focale, taille=a.taille)
        im.save(os.path.join(a.sortie, f"{nom}.png"))
        ims.append((nom, im.resize((256, 256), Image.LANCZOS)))

    pl = Image.new("RGB", (256 * len(ims), 256))
    dr = ImageDraw.Draw(pl)
    for i, (nom, thumb) in enumerate(ims):
        pl.paste(thumb, (i * 256, 0))
        dr.text((i * 256 + 6, 6), f"{nom} ({a.azimut:.0f}°)", fill=(255, 255, 0))
    pl.save(os.path.join(a.sortie, "planche_poses.png"))
    print(f"Poses clés OpenPose 3D ({a.azimut:.0f}°, élév {a.elevation:.0f}°) -> {a.sortie}")

    if a.suites:
        for gname in SUITES:
            seq = generer_suite_params(gname)
            gdir = os.path.join(a.sortie, gname)
            os.makedirs(gdir, exist_ok=True)
            thumbs = []
            for idx, params in enumerate(seq):
                pts, hf, pel, nk = build_pose_3d(params)
                im = projeter_openpose(pts, hf, pel, nk, azimut_deg=a.azimut, elev_deg=a.elevation,
                                       dist=a.dist, focale=a.focale, taille=a.taille)
                im.save(os.path.join(gdir, f"{idx:03d}.png"))
                if idx in (0, 5, 10, 14, 18, 21, 24, 27, 32):
                    thumbs.append((idx, im.resize((192, 192), Image.LANCZOS)))
            strip = Image.new("RGB", (192 * len(thumbs), 192))
            ds = ImageDraw.Draw(strip)
            for j, (idx, th) in enumerate(thumbs):
                strip.paste(th, (j * 192, 0))
                ds.text((j * 192 + 4, 4), f"{gname} #{idx}", fill=(255, 255, 0))
            strip.save(os.path.join(a.sortie, f"planche_{gname}.png"))
            print(f"  suite {gname}: {len(seq)} images OpenPose 3D -> {gdir}")


if __name__ == "__main__":
    main()
