#!/usr/bin/env python3
"""Pipeline HD Qwen-Image-Edit 2511 + Wan 2.2 I2V 14B (gpu-a & gpu-b)
pour générer des cycles d'animation fluides (6 images) en style BD HD 2D cel-shaded
pour tous les passants d'arrière-plan, animaux au bord du terrain et oiseaux en vol :
  - 7 passants : vieux_baguette, dame_panier, joggeuse, promeneur, poussette, vacancier, dame_ombrelle
  - 4 animaux au sol : chat (+ chat_assis), chien, pigeon (+ pigeon_2 picore), mouette (+ mouette_2 picore)
  - 2 oiseaux en vol : oiseau_vol, mouette_vol

Étapes :
  1. `base`    : redessine chaque sujet en style BD HD 2D net (profil droit, fond magenta #FF00FF)
                 + génère chat_assis, pigeon_2 (picore) et mouette_2 (picore) depuis leurs bases exactes.
  2. `video`   : génère les 13 cycles d'animation Wan 2.2 I2V 14B (480x480, 25 images, 4+4 Lightning)
                 en parallèle sur gpu-a et gpu-b.
"""
import argparse
import concurrent.futures
import json
import os
import time
import urllib.parse
import urllib.request
import uuid

from PIL import Image

REPO_HD = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
HD_BRUT = os.path.join(REPO_HD, "assets/hd_brut")
WORK_DIR = os.path.join(REPO_HD, "build/wan_ambiance_hd")

ORDO = "http://192.168.1.206:7890"
NOEUDS = {"gpu-a": "http://192.168.1.209:8188", "gpu-b": "http://192.168.1.210:8188"}
CLIENT = "neopetanque"

QWEN_MODELE = "qwen_image_edit_2511_fp8_e4m3fn_scaled_lightning_comfyui_4steps_v1.0.safetensors"
NEGATIF_WAN = (
    "pixel art, blurry, lowres, deformed, extra legs, extra arms, extra wings, "
    "walking off screen, drifting off frame, camera pan, camera zoom, ground, sand, shadow, "
    "text, watermark, cluttered background, "
    "色调艳丽，过曝，静态，细节模糊不清，字幕，最差质量，低质量，JPEG压缩残留，丑陋的，残缺的，多余的肢体，畸形的"
)

STYLE = (
    "Crisp HD 2D comic cel-shaded illustration style with clean dark ink outlines and smooth flat cel shading "
    "(NOT pixel art, NOT 3D). Pure side-profile view facing RIGHT. Centered with comfortable margin all around, "
    "plain flat solid magenta #FF00FF background, NO ground, NO sand, NO grass, NO shadow, NO text."
)

# (src_file in hd_brut, base_prompt, wan_prompt)
SUJETS = {
    "vieux_baguette": (
        "vieux_baguette_1.png",
        "Redraw this older Provencal man in a dark beret, white shirt, grey waistcoat, grey trousers and brown shoes "
        "carrying a golden French baguette under his arm, mid-stride walking to the RIGHT (one leg forward, one leg back). "
        + STYLE,
        "Smooth crisp HD 2D comic cel-shaded walking cycle animation IN PLACE (treadmill walk, stays centered in frame). "
        "Pure side-profile view facing RIGHT of an older Provencal man in a beret, grey vest and trousers carrying a baguette "
        "under his arm. He takes smooth continuous natural walking steps, legs alternating clearly, body bobbing gently. "
        "Static camera, centered, plain flat solid magenta #FF00FF background, no ground, no shadow.",
    ),
    "dame_panier": (
        "dame_panier_1.png",
        "Redraw this cheerful Provencal woman with dark hair in a bun wearing a bright floral summer sundress and white "
        "sandals carrying a woven wicker market basket on her arm, mid-stride walking to the RIGHT (one leg forward, one back). "
        + STYLE,
        "Smooth crisp HD 2D comic cel-shaded walking cycle animation IN PLACE (treadmill walk, stays centered in frame). "
        "Pure side-profile view facing RIGHT of a Provencal woman in a floral summer dress carrying a woven market basket. "
        "She takes smooth continuous natural walking steps, legs alternating, skirt swaying gently. "
        "Static camera, centered, plain flat solid magenta #FF00FF background, no ground, no shadow.",
    ),
    "joggeuse": (
        "joggeuse_1.png",
        "Redraw this athletic young woman jogger with brown ponytail, headphones, bright blue zip tracksuit and white "
        "running sneakers in a dynamic mid-stride RUNNING pose facing RIGHT (front knee lifted forward, back leg extended, "
        "elbows bent pumping). " + STYLE,
        "Smooth crisp HD 2D comic cel-shaded RUNNING cycle animation IN PLACE (treadmill jog, stays centered in frame). "
        "Pure side-profile view facing RIGHT of an athletic woman jogger with ponytail, headphones and blue tracksuit. "
        "She runs energetically with big smooth alternating leg strides and pumping arms, ponytail bouncing lightly. "
        "Static camera, centered, plain flat solid magenta #FF00FF background, no ground, no shadow.",
    ),
    "promeneur": (
        "promeneur_1.png",
        "Redraw this friendly man in a beige flat cap, tan casual jacket, khaki trousers and brown shoes holding a "
        "leather dog leash extended forward in his hand, mid-stride walking to the RIGHT (one leg forward, one leg back). "
        + STYLE,
        "Smooth crisp HD 2D comic cel-shaded walking cycle animation IN PLACE (treadmill walk, stays centered in frame). "
        "Pure side-profile view facing RIGHT of a man in a flat cap, tan jacket and khaki trousers holding a dog leash. "
        "He walks calmly with smooth continuous alternating strides, arms and legs swinging naturally. "
        "Static camera, centered, plain flat solid magenta #FF00FF background, no ground, no shadow.",
    ),
    "poussette": (
        "poussette_1.png",
        "Redraw this young mother with brown ponytail, pink short-sleeve top, blue jeans and white sneakers pushing "
        "a cute classic cream-and-navy baby stroller with both hands, mid-stride walking to the RIGHT (one leg forward, "
        "one leg back, entire mother and stroller fully visible). " + STYLE,
        "Smooth crisp HD 2D comic cel-shaded walking cycle animation IN PLACE (treadmill walk, stays centered in frame). "
        "Pure side-profile view facing RIGHT of a young mother in a pink top and jeans pushing a classic baby stroller. "
        "She walks smoothly with continuous alternating strides while the stroller wheels spin smoothly in place. "
        "Static camera, centered, plain flat solid magenta #FF00FF background, no ground, no shadow.",
    ),
    "vacancier": (
        "vacancier_1.png",
        "Redraw this cheerful beach tourist wearing a straw sun hat, sunglasses, red-and-white floral Hawaiian shirt, "
        "blue swim shorts and flip-flops, carrying a rolled green-and-white striped beach mat under his arm, mid-stride "
        "walking to the RIGHT (one leg forward, one leg back). " + STYLE,
        "Smooth crisp HD 2D comic cel-shaded walking cycle animation IN PLACE (treadmill walk, stays centered in frame). "
        "Pure side-profile view facing RIGHT of a cheerful beach tourist in a straw hat, sunglasses, Hawaiian shirt and "
        "shorts carrying a striped beach mat under his arm. Smooth continuous alternating walking strides. "
        "Static camera, centered, plain flat solid magenta #FF00FF background, no ground, no shadow.",
    ),
    "dame_ombrelle": (
        "dame_ombrelle_1.png",
        "Redraw this elegant woman in a wide-brimmed white sun hat, flowing white summer dress and sandals holding "
        "an open light-blue-and-white parasol over her shoulder, graceful mid-stride walking to the RIGHT (one leg "
        "forward, one leg back). " + STYLE,
        "Smooth crisp HD 2D comic cel-shaded walking cycle animation IN PLACE (treadmill walk, stays centered in frame). "
        "Pure side-profile view facing RIGHT of an elegant woman in a white summer dress and sun hat holding a parasol. "
        "She walks gracefully with smooth continuous alternating strides, summer dress swaying gently. "
        "Static camera, centered, plain flat solid magenta #FF00FF background, no ground, no shadow.",
    ),
    "chat": (
        "chat_1.png",
        "Redraw this cute brown-and-black striped tabby cat in pure side-profile facing RIGHT, trotting smoothly "
        "with paws mid-stride and tail curved gently up. " + STYLE,
        "Smooth crisp HD 2D comic cel-shaded trotting cycle animation IN PLACE (treadmill walk, stays centered in frame). "
        "Pure side-profile view facing RIGHT of a cute striped tabby cat trotting lightly, all four paws stepping in a "
        "smooth natural feline gait and tail swaying gently. "
        "Static camera, centered, plain flat solid magenta #FF00FF background, no ground, no shadow.",
    ),
    "chien": (
        "chien_1.png",
        "Redraw this cheerful tricolor beagle dog (brown, black and white coat, floppy ears, wagging tail) in pure "
        "side-profile facing RIGHT, trotting happily with front and back paws mid-stride. " + STYLE,
        "Smooth crisp HD 2D comic cel-shaded trotting cycle animation IN PLACE (treadmill trot, stays centered in frame). "
        "Pure side-profile view facing RIGHT of a cheerful tricolor beagle dog trotting happily, all four paws cycling "
        "smoothly, floppy ears bouncing slightly and tail wagging happily. "
        "Static camera, centered, plain flat solid magenta #FF00FF background, no ground, no shadow.",
    ),
    "pigeon": (
        "pigeon_1.png",
        "Redraw this plump grey city pigeon with iridescent green-purple neck sheen, black wing bars and little red feet "
        "in pure side-profile facing RIGHT, stepping forward mid-walk. " + STYLE,
        "Smooth crisp HD 2D comic cel-shaded walking cycle animation IN PLACE (stays centered in frame). "
        "Pure side-profile view facing RIGHT of a plump grey city pigeon walking with its characteristic rhythmic "
        "head-bobbing motion and quick alternating red feet steps. "
        "Static camera, centered, plain flat solid magenta #FF00FF background, no ground, no shadow.",
    ),
    "mouette": (
        "mouette_1.png",
        "Redraw this bright white coastal seagull with sleek grey wings, black wingtips, yellow beak and orange webbed "
        "feet in pure side-profile facing RIGHT, stepping forward mid-walk. Remove any sand completely! " + STYLE,
        "Smooth crisp HD 2D comic cel-shaded walking cycle animation IN PLACE (stays centered in frame). "
        "Pure side-profile view facing RIGHT of a white seagull with grey wings and yellow beak walking briskly with "
        "smooth alternating orange webbed feet and gentle head bob. "
        "Static camera, centered, plain flat solid magenta #FF00FF background, no ground, no sand, no shadow.",
    ),
    "oiseau_vol": (
        "pigeon_1.png",
        "Redraw this exact grey city pigeon with iridescent green-purple neck and dark wing bars IN MID-AIR FLIGHT "
        "in pure side-profile facing RIGHT, with both wings spread wide UPWARD at the top of a wingbeat, feet tucked "
        "neatly under its tail. " + STYLE,
        "Smooth crisp HD 2D comic cel-shaded flying cycle animation IN PLACE (stays centered in frame). "
        "Pure side-profile view facing RIGHT of a grey pigeon flying smoothly, flapping its wings in full rhythmic "
        "downstrokes and upstrokes. Static camera, centered, plain flat solid magenta #FF00FF background, no shadow.",
    ),
    "mouette_vol": (
        "mouette_1.png",
        "Redraw this exact white coastal seagull with sleek grey wings, black wingtips and yellow beak IN MID-AIR FLIGHT "
        "in pure side-profile facing RIGHT, with long graceful wings arched UPWARD at the top of a wingbeat, feet tucked "
        "under its tail. Remove any sand! " + STYLE,
        "Smooth crisp HD 2D comic cel-shaded flying cycle animation IN PLACE (stays centered in frame). "
        "Pure side-profile view facing RIGHT of a white seagull with grey wings flying gracefully, flapping its long "
        "wings in smooth rhythmic upstrokes and downstrokes. Static camera, centered, plain flat solid magenta #FF00FF background.",
    ),
    "dame_dakar": (
        "dame_panier_1.png",
        "Replace the woman in Picture 1 with an elegant young West African Senegalese woman with rich dark-brown ebony skin, "
        "wearing a vibrant flowing colorful golden-yellow and emerald-green African wax-print boubou dress, matching headwrap "
        "and sandals, gracefully balancing a round woven reed basket filled with colorful tropical mangoes on her head, "
        "mid-stride walking to the RIGHT (one leg forward, one leg back, full body head-to-feet and basket fully inside frame). "
        + STYLE,
        "Smooth crisp HD 2D comic cel-shaded walking cycle animation IN PLACE (treadmill walk, stays centered in frame). "
        "Pure side-profile view facing RIGHT of an elegant West African Senegalese woman in a colorful wax-print boubou dress "
        "and headwrap carrying a woven fruit basket gracefully balanced on her head. Smooth natural walking strides, flowing dress "
        "swaying gently. Static camera, centered, plain flat solid magenta #FF00FF background, no ground, no shadow.",
    ),
    "homme_dakar": (
        "vieux_baguette_1.png",
        "Replace the man in Picture 1 with a friendly smiling West African Senegalese man with rich dark-brown skin, wearing "
        "a crisp sky-blue embroidered traditional Senegalese tunic (boubou), matching patterned kufi cap, white trousers and "
        "leather sandals, carrying a small carved wooden West African djembe drum under his arm, mid-stride walking to the RIGHT "
        "(one leg forward, one leg back, NO baguette, NO beret). " + STYLE,
        "Smooth crisp HD 2D comic cel-shaded walking cycle animation IN PLACE (treadmill walk, stays centered in frame). "
        "Pure side-profile view facing RIGHT of a smiling West African man in a sky-blue embroidered tunic, kufi cap and white "
        "trousers carrying a small wooden djembe drum under his arm. Smooth continuous natural walking strides. "
        "Static camera, centered, plain flat solid magenta #FF00FF background, no ground, no shadow.",
    ),
    "chevre_dakar": (
        "chien_1.png",
        "Replace the animal in Picture 1 with a cute lively small West African brown-and-white spotted dwarf goat with short "
        "curved horns, floppy ears and little upright tail, in pure side-profile facing RIGHT, trotting happily with hooves "
        "mid-stride. " + STYLE,
        "Smooth crisp HD 2D comic cel-shaded trotting cycle animation IN PLACE (treadmill trot, stays centered in frame). "
        "Pure side-profile view facing RIGHT of a cute brown-and-white spotted West African goat trotting briskly, all four "
        "legs stepping in a smooth natural gait, little tail bobbing. "
        "Static camera, centered, plain flat solid magenta #FF00FF background, no ground, no shadow.",
    ),
    "moine_bangkok": (
        "vieux_baguette_1.png",
        "Replace the man in Picture 1 with a serene Thai Buddhist monk with shaved head, warm light-olive Southeast Asian skin, "
        "wearing a traditional bright saffron-orange draped monastic robe and simple sandals, holding a small brass alms bowl "
        "calmly in front of him, mid-stride walking peacefully to the RIGHT (one leg forward, one leg back, NO baguette, NO beret). "
        + STYLE,
        "Smooth crisp HD 2D comic cel-shaded walking cycle animation IN PLACE (treadmill walk, stays centered in frame). "
        "Pure side-profile view facing RIGHT of a serene Thai Buddhist monk in a bright saffron-orange draped robe walking "
        "peacefully with smooth calm alternating steps, robe hem swaying gently. "
        "Static camera, centered, plain flat solid magenta #FF00FF background, no ground, no shadow.",
    ),
    "marchande_bangkok": (
        "dame_panier_1.png",
        "Replace the woman in Picture 1 with a cheerful Southeast Asian Thai market woman with warm light-olive skin, wearing "
        "a traditional woven conical bamboo hat (non la), light indigo-blue cotton tunic, dark trousers and sandals, carrying a "
        "balanced bamboo shoulder pole with two hanging woven baskets filled with bright pink lotus flowers and tropical fruit, "
        "mid-stride walking briskly to the RIGHT (one leg forward, one leg back, entire woman and both baskets fully inside frame). "
        + STYLE,
        "Smooth crisp HD 2D comic cel-shaded walking cycle animation IN PLACE (treadmill walk, stays centered in frame). "
        "Pure side-profile view facing RIGHT of a Southeast Asian market woman in a conical bamboo hat and indigo tunic carrying "
        "a bamboo shoulder pole with two hanging woven baskets. She walks briskly with smooth alternating strides as the baskets "
        "bob gently. Static camera, centered, plain flat solid magenta #FF00FF background, no ground, no shadow.",
    ),
    "singe_bangkok": (
        "chat_1.png",
        "Replace the animal in Picture 1 with a playful cute small Southeast Asian golden-brown macaque monkey with a warm tan "
        "face, small round ears and a long curled tail, in pure side-profile facing RIGHT, scampering/trotting briskly on all "
        "four limbs mid-stride. " + STYLE,
        "Smooth crisp HD 2D comic cel-shaded trotting cycle animation IN PLACE (treadmill scamper, stays centered in frame). "
        "Pure side-profile view facing RIGHT of a cute small golden-brown Southeast Asian macaque monkey scampering cheerfully "
        "on all fours, limbs cycling smoothly and curled tail bobbing playfully. "
        "Static camera, centered, plain flat solid magenta #FF00FF background, no ground, no shadow.",
    ),
}

# Variantes statiques générées depuis le base.png homologué (même ADN au pixel près)
VARIANTES = {
    "chat_assis": (
        "chat",
        "Keep the EXACT same striped tabby cat from Picture 1, same colors, stripes, scale and comic ink style. "
        "Show the cat calmly SITTING upright in pure side-profile facing RIGHT, paws neatly together in front and "
        "tail curled gently around its body. " + STYLE,
    ),
    "pigeon_2": (
        "pigeon",
        "Keep the EXACT same grey city pigeon from Picture 1, same colors, iridescent neck, scale and comic ink style. "
        "Show the pigeon in pure side-profile facing RIGHT leaning its head and beak DOWNWARD pecking at the ground. "
        + STYLE,
    ),
    "mouette_2": (
        "mouette",
        "Keep the EXACT same white seagull with grey wings and yellow beak from Picture 1, same scale and comic ink style. "
        "Show the seagull in pure side-profile facing RIGHT leaning its head and yellow beak DOWNWARD pecking at the ground. "
        + STYLE,
    ),
}


def preparer_carre(src_path, dst_path, taille=512):
    os.makedirs(os.path.dirname(dst_path), exist_ok=True)
    im = Image.open(src_path).convert("RGB")
    k = min((taille - 48) / im.width, (taille - 48) / im.height)
    nw, nh = max(1, round(im.width * k)), max(1, round(im.height * k))
    im_r = im.resize((nw, nh), Image.LANCZOS)
    bg = Image.new("RGB", (taille, taille), (255, 0, 255))
    bg.paste(im_r, ((taille - nw) // 2, (taille - nh) // 2))
    bg.save(dst_path)
    return dst_path


def televerser(chemin, noeud):
    nom = f"npamb-{uuid.uuid4().hex[:8]}-{os.path.basename(chemin)}"
    boundary = f"----WebKitFormBoundary{uuid.uuid4().hex}"
    with open(chemin, "rb") as f:
        img_bytes = f.read()
    parts = [
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"subfolder\"\r\n\r\nneopetanque_hd\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"type\"\r\n\r\ninput\r\n".encode(),
        f"--{boundary}\r\nContent-Disposition: form-data; name=\"overwrite\"\r\n\r\ntrue\r\n".encode(),
        (
            f"--{boundary}\r\nContent-Disposition: form-data; name=\"image\"; filename=\"{nom}\"\r\n"
            f"Content-Type: image/png\r\n\r\n"
        ).encode() + img_bytes + b"\r\n",
        f"--{boundary}--\r\n".encode(),
    ]
    req = urllib.request.Request(
        f"{NOEUDS[noeud]}/upload/image",
        data=b"".join(parts),
        headers={"Content-Type": f"multipart/form-data; boundary={boundary}"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=60) as r:
        r.read()
    return f"neopetanque_hd/{nom}"


def envoyer(prompt, noeud, libelle):
    body = json.dumps({"prompt": prompt, "client_id": CLIENT}).encode("utf-8")
    req = urllib.request.Request(
        f"{ORDO}/c/{CLIENT}/{noeud}/prompt",
        data=body,
        headers={
            "Content-Type": "application/json",
            "x-labo-libelle": urllib.parse.quote(libelle),
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=30) as r:
        return json.loads(r.read().decode("utf-8"))["prompt_id"]


def attendre(pid, noeud, dossier):
    base = f"{ORDO}/c/{CLIENT}/{noeud}"
    t0 = time.time()
    while True:
        try:
            with urllib.request.urlopen(f"{base}/history/{pid}", timeout=30) as r:
                rec = json.loads(r.read().decode("utf-8")).get(pid)
        except Exception:
            rec = None
        if rec:
            st = rec.get("status") or {}
            if st.get("status_str") == "error":
                raise RuntimeError(f"{noeud} échec : {json.dumps(st.get('messages'), ensure_ascii=False)[:1500]}")
            if st.get("completed"):
                break
        time.sleep(3)
    os.makedirs(dossier, exist_ok=True)
    faits = []
    for s in rec["outputs"].values():
        for f in (s.get("images") or []) + (s.get("videos") or []) + (s.get("gifs") or []):
            if f.get("type") != "output":
                continue
            qs = urllib.parse.urlencode({"filename": f["filename"], "subfolder": f.get("subfolder", ""), "type": "output"})
            with urllib.request.urlopen(f"{base}/view?{qs}", timeout=300) as r:
                data = r.read()
            nom = os.path.join(dossier, f["filename"])
            with open(nom, "wb") as fh:
                fh.write(data)
            faits.append(nom)
    print(f"[{noeud}] terminé en {time.time() - t0:.0f}s -> {len(faits)} fichier(s) dans {dossier}", flush=True)
    return faits


def graphe_edit(image_remote, prompt_txt, graines, prefixe, nom_sortie):
    g = {}

    def n(id_, ct, **inputs):
        g[id_] = {"class_type": ct, "inputs": inputs}
        return [id_, 0]

    src = n("img", "LoadImage", image=image_remote)
    m = n("unet", "UNETLoader", unet_name=QWEN_MODELE, weight_dtype="default")
    m = n("aura", "ModelSamplingAuraFlow", model=m, shift=3.1)
    m = n("cfgn", "CFGNorm", model=m, strength=1.0)
    clip = n("clip", "CLIPLoader", clip_name="qwen_2.5_vl_7b_fp8_scaled.safetensors", type="qwen_image", device="default")
    vae = n("vae", "VAELoader", vae_name="qwen_image_vae.safetensors")
    ent = n("ech", "FluxKontextImageScale", image=src)
    neg = n("neg", "TextEncodeQwenImageEditPlus", clip=clip, prompt="", vae=vae, image1=ent)
    neg = n("negm", "FluxKontextMultiReferenceLatentMethod", conditioning=neg, reference_latents_method="index_timestep_zero")
    pos = n("pos", "TextEncodeQwenImageEditPlus", clip=clip, prompt=prompt_txt, vae=vae, image1=ent)
    pos = n("posm", "FluxKontextMultiReferenceLatentMethod", conditioning=pos, reference_latents_method="index_timestep_zero")
    lat = n("lat", "VAEEncode", pixels=ent, vae=vae)
    for gr in graines:
        s = n(
            f"ks{gr}", "KSampler",
            model=m, positive=pos, negative=neg, latent_image=lat,
            seed=gr, steps=4, cfg=1.0, sampler_name="euler", scheduler="simple", denoise=1.0,
        )
        im = n(f"dec{gr}", "VAEDecode", samples=s, vae=vae)
        n(f"sav{gr}", "SaveImage", images=im, filename_prefix=f"{prefixe}/{nom_sortie}_{gr}")
    return g


def graphe_i2v(img_debut, prompt_txt, prefixe, nom, w=480, h=480, images=25, graine=21):
    g = {}

    def n(id_, ct, **inputs):
        g[id_] = {"class_type": ct, "inputs": inputs}
        return [id_, 0]

    src = n("img", "LoadImage", image=img_debut)
    src = n("fmt", "ImageScale", image=src, upscale_method="lanczos", width=w, height=h, crop="center")

    hi = n("hi", "UNETLoader", unet_name="wan2.2_i2v_high_noise_14B_fp8_scaled.safetensors", weight_dtype="default")
    lo = n("lo", "UNETLoader", unet_name="wan2.2_i2v_low_noise_14B_fp8_scaled.safetensors", weight_dtype="default")
    hi = n("hil", "LoraLoaderModelOnly", model=hi, lora_name="Wan2.2-Lightning_I2V-A14B-4steps-lora_HIGH_fp16.safetensors", strength_model=1.0)
    lo = n("lol", "LoraLoaderModelOnly", model=lo, lora_name="Wan2.2-Lightning_I2V-A14B-4steps-lora_LOW_fp16.safetensors", strength_model=1.0)
    hi = n("his", "ModelSamplingSD3", model=hi, shift=8.0)
    lo = n("los", "ModelSamplingSD3", model=lo, shift=8.0)
    tclip = n("tclip", "CLIPLoader", clip_name="umt5_xxl_fp8_e4m3fn_scaled.safetensors", type="wan", device="default")
    wvae = n("wvae", "VAELoader", vae_name="wan_2.1_vae.safetensors")
    wneg = n("wneg", "CLIPTextEncode", clip=tclip, text=NEGATIF_WAN)
    wpos = n("wpos", "CLIPTextEncode", clip=tclip, text=prompt_txt)

    g["i2v"] = {
        "class_type": "WanImageToVideo",
        "inputs": {
            "positive": wpos,
            "negative": wneg,
            "vae": wvae,
            "start_image": src,
            "width": w,
            "height": h,
            "length": images,
            "batch_size": 1,
        },
    }
    a = n(
        "ks1", "KSamplerAdvanced",
        model=hi, positive=["i2v", 0], negative=["i2v", 1], latent_image=["i2v", 2],
        add_noise="enable", noise_seed=graine, steps=8, cfg=1.0, sampler_name="lcm", scheduler="beta",
        start_at_step=0, end_at_step=4, return_with_leftover_noise="enable",
    )
    b = n(
        "ks2", "KSamplerAdvanced",
        model=lo, positive=["i2v", 0], negative=["i2v", 1], latent_image=a,
        add_noise="disable", noise_seed=graine, steps=8, cfg=1.0, sampler_name="lcm", scheduler="beta",
        start_at_step=4, end_at_step=10000, return_with_leftover_noise="disable",
    )
    vid = n("dec", "VAEDecode", samples=b, vae=wvae)
    n("png", "SaveImage", images=vid, filename_prefix=f"{prefixe}/{nom}")
    vv = n("vid", "CreateVideo", images=vid, fps=16)
    n("mp4", "SaveVideo", video=vv, filename_prefix=f"{prefixe}/{nom}", format="auto", codec="auto")
    return g


def exec_queue(nd, jobs):
    for fn in jobs:
        fn(nd)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("etape", choices=["base", "variantes", "video"])
    ap.add_argument("--sujets", default=",".join(SUJETS.keys()))
    ap.add_argument("--graines", default="1")
    ap.add_argument("--graine", type=int, default=21)
    args = ap.parse_args()

    sujets = [s.strip() for s in args.sujets.split(",") if s.strip()]
    graines = [int(x) for x in args.graines.split(",")]
    par_noeud = {"gpu-a": [], "gpu-b": []}

    if args.etape == "base":
        for i, nom in enumerate(sujets):
            nd = "gpu-a" if i % 2 == 0 else "gpu-b"
            src_fn, p_base, _ = SUJETS[nom]
            def make_b(s=nom, fn=src_fn, pr=p_base):
                def run(noeud):
                    inp = preparer_carre(os.path.join(HD_BRUT, fn), os.path.join(WORK_DIR, s, "src_512.png"))
                    rem = televerser(inp, noeud)
                    pref = f"neopetanque_hd/amb-base-{s}-{time.strftime('%H%M%S')}"
                    pid = envoyer(graphe_edit(rem, pr, graines, pref, f"base_{s}"), noeud, f"HD Amb base {s}")
                    print(f"[{noeud}] base {s} -> {pid}", flush=True)
                    attendre(pid, noeud, os.path.join(WORK_DIR, s, "base"))
                return run
            par_noeud[nd].append(make_b())

    elif args.etape == "variantes":
        for i, (vnom, (parent, pr)) in enumerate(VARIANTES.items()):
            nd = "gpu-a" if i % 2 == 0 else "gpu-b"
            def make_var(vn=vnom, par=parent, ptxt=pr):
                def run(noeud):
                    b_img = os.path.join(WORK_DIR, par, "base.png")
                    rem = televerser(b_img, noeud)
                    pref = f"neopetanque_hd/amb-var-{vn}-{time.strftime('%H%M%S')}"
                    pid = envoyer(graphe_edit(rem, ptxt, graines, pref, vn), noeud, f"HD Amb var {vn}")
                    print(f"[{noeud}] variante {vn} -> {pid}", flush=True)
                    attendre(pid, noeud, os.path.join(WORK_DIR, "variantes", vn))
                return run
            par_noeud[nd].append(make_var())

    else:
        for i, nom in enumerate(sujets):
            nd = "gpu-a" if i % 2 == 0 else "gpu-b"
            _, _, p_wan = SUJETS[nom]
            def make_v(s=nom, pr=p_wan):
                def run(noeud):
                    b_img = os.path.join(WORK_DIR, s, "base.png")
                    rem = televerser(b_img, noeud)
                    pref = f"neopetanque_hd/amb-i2v-{s}-{time.strftime('%H%M%S')}"
                    pid = envoyer(graphe_i2v(rem, pr, pref, s, w=480, h=480, images=25, graine=args.graine),
                                  noeud, f"HD Wan Amb {s}")
                    print(f"[{noeud}] Wan I2V {s} (480x480, 25 imgs) -> {pid}", flush=True)
                    attendre(pid, noeud, os.path.join(WORK_DIR, s, "i2v"))
                return run
            par_noeud[nd].append(make_v())

    with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
        futs = [ex.submit(exec_queue, nd, jobs) for nd, jobs in par_noeud.items() if jobs]
        for fut in futs:
            fut.result()


if __name__ == "__main__":
    main()
