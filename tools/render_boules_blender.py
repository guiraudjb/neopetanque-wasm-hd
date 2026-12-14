#!/usr/bin/env python3
"""Rend dans Blender 5.2.4 LTS (Cycles PBR, fond transparent) les 3 boules de Neo Pétanque
(boule acier Équipe 1, boule rouge-bronze Équipe 2, cochonnet bois) avec textures PBR
générées via ComfyUI/Qwen + stries 3D gravées en relief réel et éclairage studio provençal fixe.

Pour chaque boule, 4 cinématiques de rotation 3D cohérentes x 16 frames (boucle 360° parfaite) :
  - Ligne 0 (`roule`)  : roulement avant sans effet (face avant monte vers le fond du terrain)
  - Ligne 1 (`droite`) : roulement + effet vers la droite (axe incliné +38°, face avant balaye haut-droite)
  - Ligne 2 (`gauche`) : roulement + effet vers la gauche (axe incliné -38°, face avant balaye haut-gauche)
  - Ligne 3 (`retro`)  : effet rétro / backspin (face avant tourne vers le bas / le joueur)

Sorties :
  assets/hd_brut/boule_rot_sheet.png        (2048x512 = 16x4 frames de 128x128 RGBA)
  assets/hd_brut/boule_rouge_rot_sheet.png  (2048x512)
  assets/hd_brut/cochonnet_rot_sheet.png    (2048x512)
  assets/hd_brut/{boule,boule_rouge,cochonnet}.png (frame 0,0 studio HD)
  build/blender_boules/boules_studio.blend  (scène Blender complète inspectable)

Usage :
  /home/adm1/aitools/blender-5.2.4-linux-x64/blender --background --python tools/render_boules_blender.py
"""
import math
import os
import sys

import bpy
from mathutils import Euler, Matrix, Vector

REPO_HD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HD_BRUT = os.path.join(REPO_HD, "assets/hd_brut")
WORK_DIR = os.path.join(REPO_HD, "build/blender_boules")
TEX_DIR = os.path.join(WORK_DIR, "textures")
FRAMES_DIR = os.path.join(WORK_DIR, "frames")

FRAME_SZ = 128
NB_FRAMES = 16
TILT = math.radians(38.0)

# Axes de rotation 3D exacts (caméra en Y=-4 regardant +Y, +Z=haut, +X=droite)
# Pour le point avant r=(0,-1,0), v = omega x r = (omega_z, 0, -omega_x)
MODES = [
    ("roule",  Vector((-1.0, 0.0, 0.0))),                               # v = (0, 0, +1) -> roule avant
    ("droite", Vector((-math.cos(TILT), 0.0, +math.sin(TILT))).normalized()),  # v = (+sin, 0, +cos) -> effet droite
    ("gauche", Vector((-math.cos(TILT), 0.0, -math.sin(TILT))).normalized()),  # v = (-sin, 0, +cos) -> effet gauche
    ("retro",  Vector((+1.0, 0.0, 0.0))),                               # v = (0, 0, -1) -> backspin rétro
]


def setup_scene():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.render.engine = "CYCLES"
    scene.cycles.device = "CPU"
    scene.cycles.samples = 16
    scene.cycles.use_denoising = False
    scene.cycles.max_bounces = 2
    scene.cycles.diffuse_bounces = 1
    scene.cycles.glossy_bounces = 2
    scene.cycles.transparent_max_bounces = 2

    scene.render.resolution_x = FRAME_SZ
    scene.render.resolution_y = FRAME_SZ
    scene.render.resolution_percentage = 100
    scene.render.film_transparent = True
    scene.render.image_settings.file_format = "PNG"
    scene.render.image_settings.color_mode = "RGBA"
    scene.view_settings.view_transform = "AgX"
    try:
        scene.view_settings.look = "AgX - Medium High Contrast"
    except Exception:
        pass
    scene.view_settings.exposure = 0.25

    # Environnement HDRI procédural provençal (ciel bleu-doré en haut, sol ocre chaud en bas)
    world = bpy.data.worlds.new("ProvenceStudio")
    scene.world = world
    world.use_nodes = True
    nt = world.node_tree
    nt.nodes.clear()
    tc = nt.nodes.new("ShaderNodeTexCoord")
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    ramp = nt.nodes.new("ShaderNodeValToRGB")
    ramp.color_ramp.interpolation = "B_SPLINE"
    # Z=-1 -> sol ocre chaud, Z=0 -> horizon lumineux crème-azur, Z=+1 -> ciel bleu azur + soleil zénithal
    e0 = ramp.color_ramp.elements[0]
    e0.position = 0.0
    e0.color = (0.48, 0.34, 0.20, 1.0)
    e1 = ramp.color_ramp.elements[1]
    e1.position = 0.46
    e1.color = (0.76, 0.66, 0.50, 1.0)
    e2 = ramp.color_ramp.elements.new(0.54)
    e2.color = (0.82, 0.90, 1.00, 1.0)
    e3 = ramp.color_ramp.elements.new(0.82)
    e3.color = (0.38, 0.62, 0.96, 1.0)
    e4 = ramp.color_ramp.elements.new(1.0)
    e4.color = (1.35, 1.32, 1.25, 1.0)

    map_z = nt.nodes.new("ShaderNodeMapRange")
    map_z.inputs["From Min"].default_value = -1.0
    map_z.inputs["From Max"].default_value = 1.0
    map_z.inputs["To Min"].default_value = 0.0
    map_z.inputs["To Max"].default_value = 1.0

    bg = nt.nodes.new("ShaderNodeBackground")
    bg.inputs["Strength"].default_value = 1.35
    out = nt.nodes.new("ShaderNodeOutputWorld")

    nt.links.new(tc.outputs["Generated"], sep.inputs["Vector"])
    nt.links.new(sep.outputs["Z"], map_z.inputs["Value"])
    nt.links.new(map_z.outputs["Result"], ramp.inputs["Fac"])
    nt.links.new(ramp.outputs["Color"], bg.inputs["Color"])
    nt.links.new(bg.outputs["Background"], out.inputs["Surface"])

    # Caméra orthographique centrée en Y=-4 regardant +Y
    cam_data = bpy.data.cameras.new("CamBoule")
    cam_data.type = "ORTHO"
    cam_data.ortho_scale = 2.16
    cam_obj = bpy.data.objects.new("CamBoule", cam_data)
    scene.collection.objects.link(cam_obj)
    cam_obj.location = (0.0, -4.0, 0.0)
    cam_obj.rotation_euler = (math.radians(90.0), 0.0, 0.0)
    scene.camera = cam_obj

    # Éclairage studio fixe (ne tourne JAMAIS avec la boule -> reflet solaire stable en haut-gauche !)
    def add_area(name, loc, target, energy, size, color):
        ld = bpy.data.lights.new(name, type="AREA")
        ld.energy = energy
        ld.size = size
        ld.color = color
        lo = bpy.data.objects.new(name, ld)
        scene.collection.objects.link(lo)
        lo.location = loc
        direction = Vector(target) - Vector(loc)
        lo.rotation_euler = direction.to_track_quat("-Z", "Y").to_euler()
        return lo

    # Soleil provençal clé en haut-gauche-avant
    add_area("KeySun", (-2.6, -3.0, 3.2), (0, 0, 0), 260.0, 1.5, (1.0, 0.97, 0.90))
    # Rebond chaud du sol ocre en bas-droite
    add_area("GroundBounce", (2.2, -1.8, -2.6), (0, 0, 0), 85.0, 3.0, (1.0, 0.80, 0.58))
    # Contre-jour ciel bleu pour détacher nettement la silhouette ronde
    add_area("SkyRim", (1.6, 2.8, 2.4), (0, 0, 0), 150.0, 2.2, (0.76, 0.88, 1.0))

    return scene


def build_pbr_boule_material(name, tex_path, kind):
    """Matériau PBR combinant la texture ComfyUI/Qwen (projection box triplanaire sans pincement aux pôles)
    et des stries de pétanque 3D gravées en coordonnées objet (relief Bump + contraste net pour lecture
    instantanée de la rotation en jeu)."""
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    nt = mat.node_tree
    nt.nodes.clear()

    out = nt.nodes.new("ShaderNodeOutputMaterial")
    bsdf = nt.nodes.new("ShaderNodeBsdfPrincipled")
    nt.links.new(bsdf.outputs["BSDF"], out.inputs["Surface"])

    tc = nt.nodes.new("ShaderNodeTexCoord")

    # Texture ComfyUI/Qwen en projection BOX (triplanaire douce -> 0 déformation aux pôles !)
    img_node = nt.nodes.new("ShaderNodeTexImage")
    img_node.projection = "BOX"
    img_node.projection_blend = 0.25
    if os.path.exists(tex_path):
        img_node.image = bpy.data.images.load(tex_path, check_existing=True)
    mapping = nt.nodes.new("ShaderNodeMapping")
    mapping.inputs["Scale"].default_value = (1.3, 1.3, 1.3)
    nt.links.new(tc.outputs["Object"], mapping.inputs["Vector"])
    nt.links.new(mapping.outputs["Vector"], img_node.inputs["Vector"])

    # Orienter les stries 3D en diagonale naturelle (évite l'aspect quadrillage droit)
    g_map = nt.nodes.new("ShaderNodeMapping")
    g_map.inputs["Rotation"].default_value = (math.radians(28.0), math.radians(22.0), math.radians(18.0))
    nt.links.new(tc.outputs["Object"], g_map.inputs["Vector"])

    # Séparer X, Y, Z en coordonnées objet orientées pour graver des stries Obut authentiques
    sep = nt.nodes.new("ShaderNodeSeparateXYZ")
    nt.links.new(g_map.outputs["Vector"], sep.inputs["Vector"])

    def add_groove_band(coord_out, center, half_w):
        """Retourne 1.0 à l'intérieur d'une strie gravée (|coord - center| < half_w), 0.0 dehors."""
        sub = nt.nodes.new("ShaderNodeMath")
        sub.operation = "SUBTRACT"
        sub.inputs[1].default_value = center
        nt.links.new(coord_out, sub.inputs[0])

        ab = nt.nodes.new("ShaderNodeMath")
        ab.operation = "ABSOLUTE"
        nt.links.new(sub.outputs["Value"], ab.inputs[0])

        mr = nt.nodes.new("ShaderNodeMapRange")
        mr.clamp = True
        mr.interpolation_type = "SMOOTHSTEP"
        mr.inputs["From Min"].default_value = half_w * 0.45
        mr.inputs["From Max"].default_value = half_w
        mr.inputs["To Min"].default_value = 1.0
        mr.inputs["To Max"].default_value = 0.0
        nt.links.new(ab.outputs["Value"], mr.inputs["Value"])
        return mr.outputs["Result"]

    def max_nodes(outs):
        cur = outs[0]
        for o in outs[1:]:
            m = nt.nodes.new("ShaderNodeMath")
            m.operation = "MAXIMUM"
            nt.links.new(cur, m.inputs[0])
            nt.links.new(o, m.inputs[1])
            cur = m.outputs["Value"]
        return cur

    if kind in ("acier", "rouge"):
        # Stries authentiques de boule de pétanque (type Obut : paires fines usinées qui suivent la sphère 3D)
        gw = 0.028
        grooves = [
            # Paire équatoriale fine
            add_groove_band(sep.outputs["Z"], +0.10, gw),
            add_groove_band(sep.outputs["Z"], -0.10, gw),
            # Paire méridienne fine X
            add_groove_band(sep.outputs["X"], +0.10, gw),
            add_groove_band(sep.outputs["X"], -0.10, gw),
            # Paire méridienne fine Y
            add_groove_band(sep.outputs["Y"], +0.10, gw),
            add_groove_band(sep.outputs["Y"], -0.10, gw),
            # Deux fins cercles latitudinaux pour suivre le roulis même sous un angle rasant
            add_groove_band(sep.outputs["Z"], +0.58, gw * 0.85),
            add_groove_band(sep.outputs["Z"], -0.58, gw * 0.85),
        ]
        groove_mask = max_nodes(grooves)

        # Couleur de base : mix texture ComfyUI + teinte métal calibrée Équipe 1 / Équipe 2
        tint_mix = nt.nodes.new("ShaderNodeMix")
        tint_mix.data_type = "RGBA"
        tint_mix.blend_type = "MIX"
        if kind == "acier":
            tint_mix.inputs["Factor"].default_value = 0.45
            tint_mix.inputs["B"].default_value = (0.58, 0.67, 0.80, 1.0)
            groove_col = (0.05, 0.07, 0.12, 1.0)
            rim_col = (0.14, 0.18, 0.26, 1.0)
            bsdf.inputs["Metallic"].default_value = 0.90
            base_rough = 0.20
        else:
            # Équipe 2 : acier anodisé rouge-rubis / bronze chaud très lisible face à l'acier argenté !
            tint_mix.inputs["Factor"].default_value = 0.50
            tint_mix.inputs["B"].default_value = (0.78, 0.13, 0.11, 1.0)
            groove_col = (0.10, 0.02, 0.02, 1.0)
            rim_col = (0.20, 0.04, 0.04, 1.0)
            bsdf.inputs["Metallic"].default_value = 0.78
            base_rough = 0.22
        nt.links.new(img_node.outputs["Color"], tint_mix.inputs["A"])

        # Assombrir franchement l'intérieur des stries gravées
        col_mix = nt.nodes.new("ShaderNodeMix")
        col_mix.data_type = "RGBA"
        col_mix.inputs["B"].default_value = groove_col
        nt.links.new(groove_mask, col_mix.inputs["Factor"])
        nt.links.new(tint_mix.outputs["Result"], col_mix.inputs["A"])

        # Subtil contour Fresnel sombre sur le bord extrême -> la boule se détache nettement sur le sable clair !
        lw = nt.nodes.new("ShaderNodeLayerWeight")
        lw.inputs["Blend"].default_value = 0.35
        rim_ramp = nt.nodes.new("ShaderNodeMapRange")
        rim_ramp.clamp = True
        rim_ramp.inputs["From Min"].default_value = 0.68
        rim_ramp.inputs["From Max"].default_value = 0.96
        rim_ramp.inputs["To Min"].default_value = 0.0
        rim_ramp.inputs["To Max"].default_value = 0.72
        nt.links.new(lw.outputs["Facing"], rim_ramp.inputs["Value"])

        rim_mix = nt.nodes.new("ShaderNodeMix")
        rim_mix.data_type = "RGBA"
        rim_mix.inputs["B"].default_value = rim_col
        nt.links.new(rim_ramp.outputs["Result"], rim_mix.inputs["Factor"])
        nt.links.new(col_mix.outputs["Result"], rim_mix.inputs["A"])
        nt.links.new(rim_mix.outputs["Result"], bsdf.inputs["Base Color"])

        # Rugosité : lisse satiné sur l'acier, mat dans les stries usinées
        r_map = nt.nodes.new("ShaderNodeMapRange")
        r_map.inputs["From Min"].default_value = 0.0
        r_map.inputs["From Max"].default_value = 1.0
        r_map.inputs["To Min"].default_value = base_rough
        r_map.inputs["To Max"].default_value = 0.65
        nt.links.new(groove_mask, r_map.inputs["Value"])
        nt.links.new(r_map.outputs["Result"], bsdf.inputs["Roughness"])

        # Relief 3D (Bump) : stries en creux profond + micro-brossage de la texture ComfyUI
        inv_g = nt.nodes.new("ShaderNodeMath")
        inv_g.operation = "MULTIPLY"
        inv_g.inputs[1].default_value = -1.0
        nt.links.new(groove_mask, inv_g.inputs[0])

        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.85
        bump.inputs["Distance"].default_value = 0.04
        nt.links.new(inv_g.outputs["Value"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    else:
        # Cochonnet : bois de buis doré-orangé verni + anneau & pastille pyrogravés pour voir la rotation 3D !
        band = add_groove_band(sep.outputs["Z"], 0.0, 0.14)
        band2 = add_groove_band(sep.outputs["X"], 0.0, 0.10)
        mark = max_nodes([band, band2])

        tint_mix = nt.nodes.new("ShaderNodeMix")
        tint_mix.data_type = "RGBA"
        tint_mix.inputs["Factor"].default_value = 0.45
        tint_mix.inputs["B"].default_value = (0.95, 0.56, 0.08, 1.0)
        nt.links.new(img_node.outputs["Color"], tint_mix.inputs["A"])

        col_mix = nt.nodes.new("ShaderNodeMix")
        col_mix.data_type = "RGBA"
        col_mix.inputs["B"].default_value = (0.42, 0.18, 0.03, 1.0)
        nt.links.new(mark, col_mix.inputs["Factor"])
        nt.links.new(tint_mix.outputs["Result"], col_mix.inputs["A"])
        nt.links.new(col_mix.outputs["Result"], bsdf.inputs["Base Color"])

        bsdf.inputs["Metallic"].default_value = 0.0
        bsdf.inputs["Roughness"].default_value = 0.28
        if "Coat Weight" in bsdf.inputs:
            bsdf.inputs["Coat Weight"].default_value = 0.72
            bsdf.inputs["Coat Roughness"].default_value = 0.12

        bump = nt.nodes.new("ShaderNodeBump")
        bump.inputs["Strength"].default_value = 0.22
        bump.inputs["Distance"].default_value = 0.02
        nt.links.new(img_node.outputs["Color"], bump.inputs["Height"])
        nt.links.new(bump.outputs["Normal"], bsdf.inputs["Normal"])

    return mat


def create_boule_sphere(name, mat):
    bpy.ops.mesh.primitive_uv_sphere_add(segments=96, ring_count=48, radius=1.0, location=(0.0, 0.0, 0.0))
    obj = bpy.context.active_object
    obj.name = name
    bpy.ops.object.shade_smooth()
    obj.data.materials.append(mat)
    # Légère orientation initiale des stries pour un rendu 3D photogénique dès la frame 0
    base_rot = Euler((math.radians(24.0), math.radians(18.0), math.radians(22.0)), "XYZ").to_matrix()
    for v in obj.data.vertices:
        v.co = base_rot @ v.co
    obj.data.update()
    return obj


def assemble_sheet(frames_dir, out_sheet, out_static):
    """Assemble les 16x4 frames PNG en une planche 2048x512 RGBA + exporte la frame (0,0) statique."""
    # Utiliser bpy.data.images (évite toute dépendance PIL dans le Python embarqué de Blender)
    W = FRAME_SZ * NB_FRAMES
    H = FRAME_SZ * len(MODES)
    sheet = bpy.data.images.new("SheetTmp", width=W, height=H, alpha=True)
    buf = [0.0] * (W * H * 4)

    for row, (mname, _) in enumerate(MODES):
        # En image PNG (haut -> bas = row 0..3), Blender stocke pixels bas -> haut !
        y_base = (len(MODES) - 1 - row) * FRAME_SZ
        for col in range(NB_FRAMES):
            fp = os.path.join(frames_dir, f"{mname}_{col:02d}.png")
            im = bpy.data.images.load(fp, check_existing=False)
            px = list(im.pixels)
            x_base = col * FRAME_SZ
            for y in range(FRAME_SZ):
                src0 = y * FRAME_SZ * 4
                dst0 = ((y_base + y) * W + x_base) * 4
                buf[dst0:dst0 + FRAME_SZ * 4] = px[src0:src0 + FRAME_SZ * 4]
            if row == 0 and col == 0:
                im.filepath_raw = out_static
                im.file_format = "PNG"
                im.save()
            bpy.data.images.remove(im)

    sheet.pixels.foreach_set(buf)
    sheet.filepath_raw = out_sheet
    sheet.file_format = "PNG"
    sheet.save()
    bpy.data.images.remove(sheet)
    print(f"Planche 3D sauvegardée : {out_sheet} ({W}x{H})", flush=True)


def main():
    os.makedirs(FRAMES_DIR, exist_ok=True)
    scene = setup_scene()

    SPECS = [
        ("boule",       "acier",     os.path.join(TEX_DIR, "tex_boule_acier.png")),
        ("boule_rouge", "rouge",     os.path.join(TEX_DIR, "tex_boule_rouge.png")),
        ("cochonnet",   "cochonnet", os.path.join(TEX_DIR, "tex_cochonnet.png")),
    ]

    for bname, kind, tex_path in SPECS:
        mat = build_pbr_boule_material(f"Mat_{bname}", tex_path, kind)
        obj = create_boule_sphere(f"Boule_{bname}", mat)
        obj.rotation_mode = "QUATERNION"

        sub_dir = os.path.join(FRAMES_DIR, bname)
        os.makedirs(sub_dir, exist_ok=True)

        # Sauvegarder la scène Blender sur la boule acier pour inspection / réutilisation future
        if bname == "boule":
            bpy.ops.wm.save_as_mainfile(filepath=os.path.join(WORK_DIR, "boules_studio.blend"))

        for mname, axis in MODES:
            if mname == "retro":
                # Rétro (axe +X) est exactement l'inverse mathématique de roule (axe -X) :
                # frame k de retro == frame (NB_FRAMES - k) % NB_FRAMES de roule !
                import shutil
                for k in range(NB_FRAMES):
                    src_k = (NB_FRAMES - k) % NB_FRAMES
                    shutil.copy2(
                        os.path.join(sub_dir, f"roule_{src_k:02d}.png"),
                        os.path.join(sub_dir, f"retro_{k:02d}.png"),
                    )
                continue
            for k in range(NB_FRAMES):
                ang = k * (2.0 * math.pi / NB_FRAMES)
                obj.rotation_quaternion = Matrix.Rotation(ang, 3, axis).to_quaternion()
                scene.render.filepath = os.path.join(sub_dir, f"{mname}_{k:02d}.png")
                bpy.ops.render.render(write_still=True)

        assemble_sheet(
            sub_dir,
            os.path.join(HD_BRUT, f"{bname}_rot_sheet.png"),
            os.path.join(HD_BRUT, f"{bname}.png"),
        )
        bpy.data.objects.remove(obj, do_unlink=True)
        bpy.data.materials.remove(mat, do_unlink=True)

    print("Rendu Blender 5.2.4 terminé pour les 3 boules (192 frames PBR 3D) !", flush=True)


if __name__ == "__main__":
    main()
