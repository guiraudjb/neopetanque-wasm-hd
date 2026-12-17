#!/usr/bin/env python3
"""Génère les tables de données World Tour (115 pays, 230 joueurs H/F, drapeaux, sols,
prompts de décors 16:9 HD) pour Neo Pétanque HD :
  - assets/world_tour_115.json         (base maîtresse complète + prompts GPU)
  - src/gen/world_tour_data.h / .c     (tables C compactes compilées en WASM)
  - web/assets/wt/manifest.json        (métadonnées JS pour lazy-loading, drapeaux, avatars)
  - web/assets/wt/stats.json           (multiplicateurs pt/tr réels du moteur, fiches joueurs en ligne)
"""
import json
import os
import re
import unicodedata

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT_JSON = os.path.join(REPO, "assets/world_tour_115.json")
OUT_H = os.path.join(REPO, "src/gen/world_tour_data.h")
OUT_C = os.path.join(REPO, "src/gen/world_tour_data.c")
OUT_WEB = os.path.join(REPO, "web/assets/wt/manifest.json")
OUT_STATS = os.path.join(REPO, "web/assets/wt/stats.json")

# Continents (0..4)
CONT_EUROPE = 0
CONT_AFRIQUE = 1
CONT_ASIE = 2
CONT_AMERIQUE = 3
CONT_OCEANIE = 4

# Sols physiques existants (0..4 : TERRE, GRAVIER, SABLE, LATERITE, TEMPLE)
SOL_TERRE = 0
SOL_GRAVIER = 1
SOL_SABLE = 2
SOL_LATERITE = 3
SOL_TEMPLE = 4

# Archétypes personnages (jeu.h : FANNY=0, MARIUS=1, KADER=2, LUCIEN=3, AMINA=4, MEI=5)
FANNY, MARIUS, KADER, LUCIEN, AMINA, MEI = 0, 1, 2, 3, 4, 5

# Styles (0=POINTEUR/EUSE, 1=TIREUR/EUSE, 2=POLYVALENT/E)
ST_PT, ST_TR, ST_POLY = 0, 1, 2

# 115 pays dans l'ordre exact 001..115 de Arducible_Fanny_Petanque_World_Tour/Scripts/dialogues.py
# Format :
# (id1, nom_fr, slug, iso3, cont, sol,
#  f_nom, f_style, f_arch, m_nom, m_style, m_arch,
#  rang_force (1..5), flag_layout, [c1, c2, c3], decor_lieu)
RAW_COUNTRIES = [
    # ---- 001..038 (Europe + Arménie #4 + Turquie #37) ----
    (1, "Allemagne", "allemagne", "DEU", CONT_EUROPE, SOL_GRAVIER,
     "Léna", ST_PT, FANNY, "Lukas", ST_TR, LUCIEN, 4, "h3", ["#111111", "#dd0000", "#ffce00"],
     "a charming sunny Bavarian town square with half-timbered houses, chestnut trees, beer-garden awnings, alpine hills in the distance, and a fine gravel petanque courtyard"),
    (2, "Andorre", "andorre", "AND", CONT_EUROPE, SOL_GRAVIER,
     "Laia", ST_PT, FANNY, "Marc", ST_POLY, MARIUS, 2, "v3", ["#10069f", "#fedd00", "#d50032"],
     "a sunlit Pyrenean mountain village square in Andorra with stone slate-roofed chalets, pine-clad peaks, flower boxes, and a crisp mountain gravel court"),
    (3, "Angleterre", "angleterre", "ENG", CONT_EUROPE, SOL_GRAVIER,
     "Chloé", ST_POLY, FANNY, "Oliver", ST_PT, LUCIEN, 3, "cross", ["#ffffff", "#cf142b", "#012169"],
     "a classic sunlit English village green beside brick cottages, a stone church tower, oak trees, red telephone box, and a neat gravel boulodrome"),
    (4, "Arménie", "armenie", "ARM", CONT_ASIE, SOL_TERRE,
     "Ani", ST_PT, FANNY, "Aram", ST_TR, KADER, 2, "h3", ["#d90012", "#0033a0", "#f2a800"],
     "a warm sunlit Yerevan pink-tuff stone square with traditional arches, apricot trees, snow-capped Mount Ararat rising on the horizon, and a compacted earth court"),
    (5, "Autriche", "autriche", "AUT", CONT_EUROPE, SOL_GRAVIER,
     "Hannah", ST_PT, FANNY, "Felix", ST_POLY, LUCIEN, 3, "h3", ["#ed2939", "#ffffff", "#ed2939"],
     "a sunlit Tyrolean alpine park promenade with baroque pastel facades, snowy Alpine ridges, linden trees, and a neat pale gravel petanque court"),
    (6, "Belgique", "belgique", "BEL", CONT_EUROPE, SOL_GRAVIER,
     "Manon", ST_TR, FANNY, "Thomas", ST_PT, MARIUS, 5, "v3", ["#111111", "#fae042", "#ed2939"],
     "a lively sunny Belgian Grand-Place square with stepped gabled guildhouses, ornate belfry tower, blooming flowerbeds, and a fine gravel petanque ground"),
    (7, "Bulgarie", "bulgarie", "BGR", CONT_EUROPE, SOL_TERRE,
     "Elena", ST_PT, FANNY, "Georgi", ST_TR, LUCIEN, 2, "h3", ["#ffffff", "#00966e", "#d62612"],
     "a sunny Bulgarian valley square near blooming rose gardens, traditional Revival-style timber houses, Balkan mountains behind, and a warm earth petanque court"),
    (8, "Danemark", "danemark", "DNK", CONT_EUROPE, SOL_GRAVIER,
     "Freja", ST_POLY, FANNY, "Mikkel", ST_PT, LUCIEN, 4, "cross", ["#c8102e", "#ffffff", "#c8102e"],
     "a bright Nordic waterfront promenade in Copenhagen inspired by Nyhavn with colorful gabled townhouses, wooden sailboats, and a crisp gravel court"),
    (9, "Écosse", "ecosse", "SCO", CONT_EUROPE, SOL_GRAVIER,
     "Isla", ST_TR, FANNY, "Callum", ST_PT, LUCIEN, 3, "saltire", ["#005eb8", "#ffffff", "#005eb8"],
     "a sunlit Scottish Highlands lakeside esplanade with a stone castle on a green hill, heather bushes, loch waters, and a compacted gravel court"),
    (10, "Espagne", "espagne", "ESP", CONT_EUROPE, SOL_TERRE,
     "Lucía", ST_TR, FANNY, "Mateo", ST_POLY, KADER, 5, "h3", ["#aa151b", "#f1bf00", "#aa151b"],
     "a radiant Andalusian sunlit plaza with whitewashed walls, terracotta tiles, orange trees, Moorish arches, and a golden compacted-earth petanque square"),
    (11, "Estonie", "estonie", "EST", CONT_EUROPE, SOL_GRAVIER,
     "Kertu", ST_PT, FANNY, "Rasmus", ST_POLY, LUCIEN, 2, "h3", ["#0072ce", "#111111", "#ffffff"],
     "a crisp sunlit Tallinn medieval square with red-tiled castle turrets, birch trees, Baltic sky, and a light gravel park court"),
    (12, "Finlande", "finlande", "FIN", CONT_EUROPE, SOL_GRAVIER,
     "Aino", ST_PT, FANNY, "Onni", ST_TR, LUCIEN, 3, "cross", ["#ffffff", "#003580", "#ffffff"],
     "a serene sunlit Finnish lakeside park with red wooden sauna cabins, silver birches, pine forests, sparkling blue lake, and a pale gravel court"),
    (13, "France", "france", "FRA", CONT_EUROPE, SOL_TERRE,
     "Fanny", ST_TR, FANNY, "Marius", ST_PT, MARIUS, 5, "v3", ["#002395", "#ffffff", "#ed2939"],
     "a quintessential sunlit Provençal village square in La Ciotat with centuries-old plane trees, ochre stone houses with lavender shutters, stone fountain, café terrace, and golden terre battue court"),
    (14, "Guernesey", "guernesey", "GGY", CONT_EUROPE, SOL_SABLE,
     "Sophie", ST_PT, FANNY, "Liam", ST_POLY, MARIUS, 2, "cross", ["#ffffff", "#e8112d", "#f9dd16"],
     "a breezy sunny Channel Island coastal promenade in St Peter Port with stone harbour fortress, colorful cliffside cottages, turquoise sea, and sandy gravel court"),
    (15, "Hongrie", "hongrie", "HUN", CONT_EUROPE, SOL_GRAVIER,
     "Zsófia", ST_POLY, FANNY, "Bence", ST_TR, LUCIEN, 3, "h3", ["#ce2939", "#ffffff", "#477050"],
     "a sunlit Budapest Danube riverside park overlooking ornate neo-Gothic spires and arched bridge, chestnut trees, and a fine gravel promenade court"),
    (16, "Irlande", "irlande", "IRL", CONT_EUROPE, SOL_GRAVIER,
     "Niamh", ST_TR, FANNY, "Cian", ST_PT, LUCIEN, 2, "v3", ["#169b62", "#ffffff", "#ff883e"],
     "a lush sunlit Irish coastal village square with colorful painted storefronts, rolling emerald hills, stone wall, and a neat gravel boulodrome"),
    (17, "Italie", "italie", "ITA", CONT_EUROPE, SOL_TERRE,
     "Giulia", ST_PT, FANNY, "Marco", ST_TR, KADER, 5, "v3", ["#009246", "#ffffff", "#ce2b37"],
     "a golden sunlit Tuscan piazza with cypress trees, warm terracotta bell tower, arched stone loggia, olive trees, and a smooth ochre earth petanque court"),
    (18, "Jersey", "jersey", "JEY", CONT_EUROPE, SOL_SABLE,
     "Emily", ST_PT, FANNY, "Jack", ST_POLY, MARIUS, 2, "saltire", ["#ffffff", "#df112d", "#f9dd16"],
     "a sunny Jersey seaside esplanade with medieval granite bay castle, coastal lighthouse, sailboats on blue sea, and a compacted sandy court"),
    (19, "Lettonie", "lettonie", "LVA", CONT_EUROPE, SOL_GRAVIER,
     "Elīna", ST_POLY, FANNY, "Jānis", ST_PT, LUCIEN, 2, "h3", ["#9e3039", "#ffffff", "#9e3039"],
     "a bright sunlit Riga park square with Art Nouveau facades, church spires, linden trees, and a crisp pale gravel petanque lane"),
    (20, "Lituanie", "lituanie", "LTU", CONT_EUROPE, SOL_GRAVIER,
     "Gabija", ST_PT, FANNY, "Lukas", ST_TR, LUCIEN, 2, "h3", ["#fdb913", "#006a44", "#c1272d"],
     "a sunlit Vilnius baroque garden square with red brick Gothic church, green parkland, castle hill behind, and a smooth gravel court"),
    (21, "Luxembourg", "luxembourg", "LUX", CONT_EUROPE, SOL_GRAVIER,
     "Claire", ST_PT, FANNY, "Noah", ST_POLY, LUCIEN, 3, "h3", ["#ea141d", "#ffffff", "#00a1de"],
     "a sunlit Luxembourg panoramic terrace overlooking stone viaduct arches, forested valley, slate-roofed towers, and a manicured gravel park court"),
    (22, "Monaco", "monaco", "MCO", CONT_EUROPE, SOL_TERRE,
     "Camille", ST_TR, FANNY, "Léo", ST_PT, MARIUS, 5, "h2", ["#ce1126", "#ffffff", "#ce1126"],
     "a glamorous sunlit Monaco harbourside terrace overlooking Port Hercule, white yachts, Riviera cliffs, palms, Belle Époque palace, and an immaculate ochre court"),
    (23, "Norvège", "norvege", "NOR", CONT_EUROPE, SOL_GRAVIER,
     "Ingrid", ST_PT, FANNY, "Henrik", ST_TR, LUCIEN, 3, "cross", ["#ba0c2f", "#00205b", "#ffffff"],
     "a crisp sunlit Norwegian fjord waterfront with colorful wooden Bryggen houses, dramatic steep green mountains and waterfalls, and a pale gravel court"),
    (24, "Pays-Bas", "pays_bas", "NLD", CONT_EUROPE, SOL_GRAVIER,
     "Sanne", ST_POLY, FANNY, "Daan", ST_TR, LUCIEN, 4, "h3", ["#ae1c28", "#ffffff", "#21468b"],
     "a cheerful sunny Dutch canal-side square with brick gable houses, traditional wooden windmill, blooming tulip beds, and a neat gravel boulodrome"),
    (25, "Pays de Galles", "pays_de_galles", "WAL", CONT_EUROPE, SOL_GRAVIER,
     "Megan", ST_PT, FANNY, "Dylan", ST_TR, LUCIEN, 3, "h2", ["#ffffff", "#00ab39", "#d30731"],
     "a sunlit Welsh valley green beneath a grand stone medieval castle with green hills, stone cottages, and a tidy gravel petanque square"),
    (26, "Pologne", "pologne", "POL", CONT_EUROPE, SOL_GRAVIER,
     "Zuzanna", ST_TR, FANNY, "Kacper", ST_PT, LUCIEN, 3, "h2", ["#ffffff", "#dc143c", "#ffffff"],
     "a vibrant sunny Krakow-style market square with pastel Renaissance townhouses, brick clock tower, chestnut trees, and a smooth gravel court"),
    (27, "Portugal", "portugal", "PRT", CONT_EUROPE, SOL_TERRE,
     "Inês", ST_PT, FANNY, "Tiago", ST_TR, KADER, 4, "v3", ["#006600", "#ff0000", "#ffff00"],
     "a sunlit Lisbon hilltop miradouro square with blue-and-white azulejo tiled facades, terracotta roofs, yellow tram silhouette, jacaranda trees, and warm earth court"),
    (28, "Roumanie", "roumanie", "ROU", CONT_EUROPE, SOL_TERRE,
     "Maria", ST_POLY, FANNY, "Andrei", ST_TR, LUCIEN, 3, "v3", ["#002b7f", "#fcd116", "#ce1126"],
     "a sunlit Transylvanian plaza at the foot of the Carpathian mountains with colorful Saxon houses, medieval clock tower, linden trees, and golden earth court"),
    (29, "Russie", "russie", "RUS", CONT_EUROPE, SOL_GRAVIER,
     "Anastasia", ST_PT, FANNY, "Dmitri", ST_TR, LUCIEN, 3, "h3", ["#ffffff", "#0039a6", "#d52b1e"],
     "a bright sunlit Moscow park esplanade with colorful onion-domed cathedral silhouettes in the distance, birch groves, ornate wrought iron benches, and a wide gravel court"),
    (30, "Saint-Marin", "saint_marin", "SMR", CONT_EUROPE, SOL_TERRE,
     "Chiara", ST_PT, FANNY, "Luca", ST_POLY, MARIUS, 2, "h2", ["#ffffff", "#5eb6e4", "#d4af37"],
     "a sunny cliffside piazza in San Marino beneath medieval stone fortress towers perched on Mount Titano, cypress trees, panoramic hills, and ochre earth court"),
    (31, "Serbie", "serbie", "SRB", CONT_EUROPE, SOL_TERRE,
     "Milica", ST_TR, FANNY, "Nikola", ST_PT, LUCIEN, 3, "h3", ["#c6363c", "#0c4076", "#ffffff"],
     "a warm sunny Belgrade fortress park promenade overlooking the confluence of rivers, historic stone ramparts, lush chestnut trees, and compacted earth court"),
    (32, "Slovaquie", "slovaquie", "SVK", CONT_EUROPE, SOL_GRAVIER,
     "Ema", ST_PT, FANNY, "Jakub", ST_POLY, LUCIEN, 3, "h3", ["#ffffff", "#0b4ea2", "#ee1c25"],
     "a sunlit Slovak town park with a hilltop white castle, High Tatras peaks in the far distance, maple trees, and a crisp pale gravel court"),
    (33, "Slovénie", "slovenie", "SVN", CONT_EUROPE, SOL_GRAVIER,
     "Eva", ST_POLY, FANNY, "Luka", ST_PT, LUCIEN, 3, "h3", ["#ffffff", "#005da4", "#ed1c24"],
     "a postcard-sunny lakeside esplanade at Lake Bled with a tiny island church, clifftop castle, emerald Julian Alps, and a clean gravel petanque court"),
    (34, "Suède", "suede", "SWE", CONT_EUROPE, SOL_GRAVIER,
     "Astrid", ST_TR, FANNY, "Erik", ST_PT, LUCIEN, 4, "cross", ["#006aa7", "#fecc00", "#006aa7"],
     "a sunny Swedish archipelago summer park with traditional Falun-red wooden cottages, birch trees, shimmering Baltic bay, and light gravel court"),
    (35, "Suisse", "suisse", "CHE", CONT_EUROPE, SOL_GRAVIER,
     "Léa", ST_PT, FANNY, "Yann", ST_TR, MARIUS, 5, "cross", ["#ff0000", "#ffffff", "#ff0000"],
     "a radiant Swiss lakeside promenade by Lake Geneva with snow-capped Alps, flower-decked wooden chalets, weeping willows, and immaculate pale gravel court"),
    (36, "Tchéquie", "tchequie", "CZE", CONT_EUROPE, SOL_GRAVIER,
     "Tereza", ST_POLY, FANNY, "Tomáš", ST_TR, LUCIEN, 4, "h2", ["#ffffff", "#d7141a", "#11457e"],
     "a sunny Prague riverside park overlooking terracotta rooftops, Gothic bridge towers, lush linden trees, and a smooth gravel petanque square"),
    (37, "Turquie", "turquie", "TUR", CONT_ASIE, SOL_TERRE,
     "Elif", ST_TR, FANNY, "Kerem", ST_PT, KADER, 4, "circle", ["#e30a17", "#ffffff", "#e30a17"],
     "a radiant sunlit Istanbul Bosphorus terrace with graceful domed mosques and slender minarets across the blue strait, cypress trees, tea awnings, and golden earth court"),
    (38, "Ukraine", "ukraine", "UKR", CONT_EUROPE, SOL_TERRE,
     "Olena", ST_PT, FANNY, "Taras", ST_TR, LUCIEN, 3, "h2", ["#005bbb", "#ffd500", "#005bbb"],
     "a sunny golden-domed Kyiv hillside park framed by chestnut trees, sunflower beds, bright blue sky, and a warm compacted earth petanque court"),

    # ---- 039..065 (Afrique - 27 pays) ----
    (39, "Algérie", "algerie", "DZA", CONT_AFRIQUE, SOL_TERRE,
     "Yasmine", ST_PT, AMINA, "Karim", ST_TR, KADER, 5, "v3", ["#006233", "#ffffff", "#d21034"],
     "a radiant Mediterranean Algiers whitewashed Casbah terrace overlooking the turquoise bay, bougainvillea vines, palm trees, Moorish arches, and warm sunlit earth court"),
    (40, "Bénin", "benin", "BEN", CONT_AFRIQUE, SOL_LATERITE,
     "Laïmath", ST_TR, AMINA, "Marcel", ST_PT, KADER, 5, "h2", ["#008751", "#fcd116", "#e8112d"],
     "a lively sunny Cotonou esplanade with colorful painted market canopies, coconut palms, warm ochre architecture, coastal breeze, and reddish laterite petanque court"),
    (41, "Burkina Faso", "burkina_faso", "BFA", CONT_AFRIQUE, SOL_LATERITE,
     "Aminata", ST_TR, AMINA, "Issa", ST_PT, KADER, 4, "h2", ["#ef2b2d", "#009e49", "#fcd116"],
     "a sunlit Ouagadougou Sahelian plaza with sculptural mud-brick arches, mango and baobab trees, warm terracotta walls, and rich reddish-ochre laterite court"),
    (42, "Cameroun", "cameroun", "CMR", CONT_AFRIQUE, SOL_LATERITE,
     "Clarisse", ST_POLY, AMINA, "Samuel", ST_TR, KADER, 4, "v3", ["#007a5e", "#ce1126", "#fcd116"],
     "a lush sunny Yaoundé hillside square with tropical palm trees, colorful market stalls, green rolling hills in the distance, and warm red-ochre laterite court"),
    (43, "Comores", "comores", "COM", CONT_AFRIQUE, SOL_SABLE,
     "Nadia", ST_PT, AMINA, "Said", ST_POLY, KADER, 2, "h3", ["#3d8e33", "#ffc61e", "#3a75c4"],
     "a sunny Comoros island beachfront square in Moroni with white coral-stone arches, coconut palms, volcanic peak behind, turquoise lagoon, and bright sandy court"),
    (44, "Congo", "congo", "COG", CONT_AFRIQUE, SOL_LATERITE,
     "Grâce", ST_PT, AMINA, "Serge", ST_TR, KADER, 4, "h3", ["#009543", "#fbde4a", "#dc241f"],
     "a sunny Brazzaville riverside promenade beside the mighty Congo river, towering palm trees, vibrant colonial ochre facades, and warm laterite earth court"),
    (45, "Côte d'Ivoire", "cote_d_ivoire", "CIV", CONT_AFRIQUE, SOL_LATERITE,
     "Aya", ST_TR, AMINA, "Kouadio", ST_PT, KADER, 5, "v3", ["#f77f00", "#ffffff", "#009e60"],
     "a sunlit Abidjan lagoon-side esplanade with flamboyant flowering trees, modern skyline across the water, colorful umbrellas, and warm laterite courtyard"),
    (46, "Djibouti", "djibouti", "DJI", CONT_AFRIQUE, SOL_SABLE,
     "Halima", ST_PT, AMINA, "Hassan", ST_POLY, KADER, 2, "h2", ["#6ab2e7", "#12ad2b", "#ffffff"],
     "a bright sunlit Djibouti Red Sea harbour plaza with white Moorish arcades, date palms, shimmering blue bay, and pale compacted coastal sand court"),
    (47, "Égypte", "egypte", "EGY", CONT_AFRIQUE, SOL_SABLE,
     "Nour", ST_POLY, AMINA, "Omar", ST_TR, KADER, 3, "h3", ["#ce1126", "#ffffff", "#111111"],
     "a golden sunlit Giza plateau promenade with distant iconic pyramids under a clear azure sky, date palms, sandstone walls, and compacted golden sand court"),
    (48, "Gabon", "gabon", "GAB", CONT_AFRIQUE, SOL_LATERITE,
     "Mireille", ST_PT, AMINA, "Brice", ST_TR, KADER, 3, "h3", ["#009e60", "#fcd116", "#3a75c4"],
     "a lush tropical Libreville seafront boulevard framed by equatorial rainforest palms, warm ochre pavilions, Atlantic horizon, and reddish laterite court"),
    (49, "Guinée", "guinee", "GIN", CONT_AFRIQUE, SOL_LATERITE,
     "Fatoumata", ST_PT, AMINA, "Mamadou", ST_TR, KADER, 3, "v3", ["#ce1126", "#fcd116", "#009460"],
     "a sunlit Fouta Djallon highland village square in Guinea with lush green plateaus, mango trees, warm ochre walls, and reddish laterite petanque court"),
    (50, "Libye", "libye", "LBY", CONT_AFRIQUE, SOL_SABLE,
     "Salma", ST_PT, AMINA, "Tariq", ST_POLY, KADER, 3, "h3", ["#e70013", "#111111", "#239e46"],
     "a sunlit Mediterranean coastal square near ancient Roman stone columns of Leptis Magna, palm trees, turquoise sea, and golden sand-earth court"),
    (51, "Madagascar", "madagascar", "MDG", CONT_AFRIQUE, SOL_LATERITE,
     "Fanja", ST_TR, AMINA, "Tiana", ST_PT, KADER, 5, "v3", ["#ffffff", "#fc3d32", "#007e3a"],
     "a breathtaking sunlit Madagascar highland square framed by towering majestic baobab trees, traditional red-brick Antananarivo houses with wooden verandas, and rich red laterite court"),
    (52, "Mali", "mali", "MLI", CONT_AFRIQUE, SOL_LATERITE,
     "Kadiatou", ST_PT, AMINA, "Moussa", ST_TR, KADER, 4, "v3", ["#14b53a", "#fcd116", "#ce1126"],
     "a warm golden sunlit Malian plaza inspired by Djenné with iconic Sahelian adobe mud-brick towers, acacia trees, woven awnings, and rich ochre laterite court"),
    (53, "Maurice", "maurice", "MUS", CONT_AFRIQUE, SOL_SABLE,
     "Priya", ST_POLY, AMINA, "Kévin", ST_PT, KADER, 4, "h3", ["#ea2839", "#1a206d", "#00a551"],
     "a radiant Mauritius tropical lagoon esplanade with dramatic Le Morne emerald mountain peak, coconut palms, Creole wooden pavilions, and bright compacted sand court"),
    (54, "Mauritanie", "mauritanie", "MRT", CONT_AFRIQUE, SOL_SABLE,
     "Mariem", ST_PT, AMINA, "Ahmed", ST_TR, KADER, 4, "h3", ["#d01c1f", "#00a95c", "#ffd700"],
     "a golden sunlit Nouakchott oasis plaza with Saharan dunes on the horizon, whitewashed courtyard arches, date palms, and compacted desert sand court"),
    (55, "Maroc", "maroc", "MAR", CONT_AFRIQUE, SOL_TERRE,
     "Salma", ST_PT, AMINA, "Youssef", ST_TR, KADER, 5, "circle", ["#c1272d", "#006233", "#c1272d"],
     "a sumptuous sunlit Marrakech ochre square with a graceful minaret tower, horseshoe arches, lush palm trees, Atlas mountains behind, and warm terracotta earth court"),
    (56, "Niger", "niger", "NER", CONT_AFRIQUE, SOL_LATERITE,
     "Aïcha", ST_PT, AMINA, "Oumarou", ST_POLY, KADER, 3, "h3", ["#e05206", "#ffffff", "#0db02b"],
     "a warm sunlit Niamey Sahelian courtyard with sculptural earthen banco architecture, shade-giving neem trees, Niger river glint, and warm laterite earth court"),
    (57, "Ouganda", "ouganda", "UGA", CONT_AFRIQUE, SOL_LATERITE,
     "Grace", ST_POLY, AMINA, "David", ST_PT, KADER, 2, "h3", ["#111111", "#fcdc04", "#d90000"],
     "a lush green sunlit Lake Victoria shore park in Entebbe with tropical acacia trees, blooming hibiscus, sparkling lake waters, and rich red laterite court"),
    (58, "République Centrafricaine", "republique_centrafricaine", "CAF", CONT_AFRIQUE, SOL_LATERITE,
     "Estelle", ST_PT, AMINA, "Jean", ST_POLY, KADER, 2, "h3", ["#003082", "#ffffff", "#289728"],
     "a warm sunlit Bangui riverside clearing framed by emerald tropical hills, cascading misty waterfall in the distance, palm trees, and red laterite court"),
    (59, "République Démocratique du Congo", "republique_democratique_du_congo", "COD", CONT_AFRIQUE, SOL_LATERITE,
     "Chantal", ST_TR, AMINA, "Patrick", ST_PT, KADER, 3, "h3", ["#007fff", "#f7d618", "#ce1021"],
     "a vibrant sunny Kinshasa boulevard park overlooking the wide Congo river, tropical palms, warm ochre pavilions, and reddish-ochre laterite court"),
    (60, "Sénégal", "senegal", "SEN", CONT_AFRIQUE, SOL_LATERITE,
     "Amina", ST_TR, AMINA, "Ibrahima", ST_PT, KADER, 5, "v3", ["#00853f", "#fdef42", "#e31b23"],
     "a vibrant sunny West African public square in Dakar (Place des Baobabs) with majestic sculptural baobab trees, warm ochre colonial buildings with turquoise shutters, colorful wax awnings, and reddish-ochre laterite court"),
    (61, "Seychelles", "seychelles", "SYC", CONT_AFRIQUE, SOL_SABLE,
     "Mélanie", ST_PT, AMINA, "Daniel", ST_POLY, KADER, 3, "h3", ["#003f87", "#fcd856", "#d62828"],
     "a paradise sunlit Seychelles coastal terrace with iconic giant sculpted granite boulders, turquoise Indian Ocean cove, coconut palms, and bright coral sand court"),
    (62, "Tchad", "tchad", "TCD", CONT_AFRIQUE, SOL_LATERITE,
     "Hawa", ST_PT, AMINA, "Mahamat", ST_TR, KADER, 3, "v3", ["#002664", "#fecb00", "#c60c30"],
     "a warm sunlit Sahelian square in N'Djamena with warm sandstone arcades, shade acacias, desert sun glow, and compacted ochre-red laterite court"),
    (63, "Togo", "togo", "TGO", CONT_AFRIQUE, SOL_LATERITE,
     "Akossiwa", ST_TR, AMINA, "Koffi", ST_PT, KADER, 4, "h3", ["#006a4e", "#ffce00", "#d21034"],
     "a sunlit Togolese courtyard inspired by Lomé and Koutammakou with distinctive earthen turret houses, swaying coconut palms, colorful awnings, and warm laterite court"),
    (64, "Tunisie", "tunisie", "TUN", CONT_AFRIQUE, SOL_TERRE,
     "Inès", ST_PT, AMINA, "Mehdi", ST_TR, KADER, 5, "circle", ["#e70013", "#ffffff", "#e70013"],
     "a dazzling sunlit Sidi Bou Saïd Mediterranean plaza with crisp whitewashed walls, vivid cobalt-blue doors and shutters, bougainvillea, blue sea view, and golden earth court"),
    (65, "Zambie", "zambie", "ZMB", CONT_AFRIQUE, SOL_LATERITE,
     "Chanda", ST_POLY, AMINA, "Kelvin", ST_PT, KADER, 2, "h2", ["#198a00", "#ef7d00", "#de2010"],
     "a sunny Zambian parkland terrace near Victoria Falls with rising golden waterfall mist in the background, lush acacia trees, and warm reddish laterite court"),

    # ---- 066..089 (Asie - 24 pays) ----
    (66, "Afghanistan", "afghanistan", "AFG", CONT_ASIE, SOL_TERRE,
     "Laila", ST_PT, MEI, "Farid", ST_POLY, KADER, 2, "v3", ["#111111", "#d32011", "#007a36"],
     "a serene sunlit Afghan mountain garden courtyard with turquoise-tiled archways, poplar trees, Hindu Kush snow-dusted peaks behind, and warm compacted earth court"),
    (67, "Bangladesh", "bangladesh", "BGD", CONT_ASIE, SOL_TEMPLE,
     "Nusrat", ST_PT, MEI, "Rafiq", ST_POLY, KADER, 2, "circle", ["#006a4e", "#f42a41", "#006a4e"],
     "a lush sunlit Bengali riverside garden with red-brick Mughal pavilions, banyan trees, green river delta landscape, and pale compacted sandstone court"),
    (68, "Brunei", "brunei", "BRN", CONT_ASIE, SOL_TEMPLE,
     "Nurul", ST_POLY, MEI, "Aziz", ST_PT, KADER, 3, "h3", ["#f7e017", "#ffffff", "#111111"],
     "a radiant sunlit Brunei waterfront esplanade with gleaming golden-domed mosque across the water, wooden stilt pavilions, tropical palms, and pale stone-gravel court"),
    (69, "Cambodge", "cambodge", "KHM", CONT_ASIE, SOL_TEMPLE,
     "Srey", ST_TR, MEI, "Sokha", ST_PT, KADER, 5, "h3", ["#032ea1", "#e00025", "#ffffff"],
     "a majestic sunlit Siem Reap temple esplanade with carved sandstone Khmer temple towers inspired by Angkor Wat, sugar palms, lotus moat, and pale stone-gravel court"),
    (70, "Chine", "chine", "CHN", CONT_ASIE, SOL_TEMPLE,
     "Lin", ST_PT, MEI, "Wei", ST_TR, LUCIEN, 4, "canton", ["#de2910", "#ffde00", "#de2910"],
     "a harmonious sunlit Chinese classical park courtyard with curved red-and-gold pagoda roofs, weeping willows, stone arch bridge, bamboo groves, and pale stone-gravel court"),
    (71, "Corée du Sud", "coree_du_sud", "KOR", CONT_ASIE, SOL_TEMPLE,
     "Ji-Yeon", ST_PT, MEI, "Min-Jun", ST_TR, LUCIEN, 4, "circle", ["#ffffff", "#cd2e3a", "#0047a0"],
     "a crisp sunlit Seoul palace courtyard with colorful dancheong wooden hanok eaves, cherry blossom trees, misty mountain backdrop, and pale granite-gravel court"),
    (72, "Inde", "inde", "IND", CONT_ASIE, SOL_TERRE,
     "Ananya", ST_POLY, AMINA, "Arjun", ST_TR, KADER, 3, "h3", ["#ff9933", "#ffffff", "#138808"],
     "a vibrant sunlit Pondicherry seaside promenade blending pastel mustard-yellow French colonial villas, colorful temple gopuram, palm trees, and compacted warm earth court"),
    (73, "Indonésie", "indonesie", "IDN", CONT_ASIE, SOL_TEMPLE,
     "Putri", ST_PT, MEI, "Budi", ST_TR, KADER, 4, "h2", ["#ce1126", "#ffffff", "#ce1126"],
     "a lush sunlit Balinese temple plaza with ornate carved stone split-gate, tropical frangipani trees, terraced emerald rice paddies behind, and pale volcanic gravel court"),
    (74, "Iran", "iran", "IRN", CONT_ASIE, SOL_TERRE,
     "Sara", ST_PT, FANNY, "Reza", ST_TR, KADER, 3, "h3", ["#239f40", "#ffffff", "#da0000"],
     "a radiant sunlit Persian garden square inspired by Isfahan with azure-tiled iwans, cypress trees, reflecting pool, arid mountains behind, and warm ochre earth court"),
    (75, "Japon", "japon", "JPN", CONT_ASIE, SOL_TEMPLE,
     "Yuki", ST_PT, MEI, "Kenji", ST_TR, LUCIEN, 4, "circle", ["#ffffff", "#bc002d", "#ffffff"],
     "a serene sunlit Japanese park esplanade with a vermilion torii gate, blooming sakura cherry blossoms, a traditional pagoda, snow-capped Mount Fuji on the horizon, and raked pale granite court"),
    (76, "Kazakhstan", "kazakhstan", "KAZ", CONT_ASIE, SOL_GRAVIER,
     "Aigerim", ST_POLY, MEI, "Nurlan", ST_TR, LUCIEN, 2, "circle", ["#00afca", "#fec50c", "#00afca"],
     "a bright sunlit Almaty highland park with ornate felt yurts, snow-capped Tian Shan mountain wall behind, golden poplar trees, and crisp steppe gravel court"),
    (77, "Kirghizistan", "kirghizistan", "KGZ", CONT_ASIE, SOL_GRAVIER,
     "Aizada", ST_PT, MEI, "Timur", ST_POLY, LUCIEN, 2, "circle", ["#e8112d", "#ffef00", "#e8112d"],
     "a sunny alpine shore at Lake Issyk-Kul with crisp blue lake waters, snowy peaks, traditional white yurts, pine trees, and fine pale gravel court"),
    (78, "Laos", "laos", "LAO", CONT_ASIE, SOL_TEMPLE,
     "Champa", ST_TR, MEI, "Boun", ST_PT, KADER, 5, "h3", ["#ce1126", "#002868", "#ffffff"],
     "a warm sunlit Luang Prabang temple courtyard with gleaming gold-roofed Buddhist stupas, frangipani trees, Mekong river mist, and pale sandstone petanque court"),
    (79, "Malaisie", "malaisie", "MYS", CONT_ASIE, SOL_TEMPLE,
     "Aisyah", ST_TR, MEI, "Hafiz", ST_PT, KADER, 5, "canton", ["#cc0001", "#ffffff", "#010066"],
     "a bright tropical Kuala Lumpur park esplanade with sleek twin sky-towers in the distance, hibiscus gardens, tropical palms, ornate pavilions, and pale gravel court"),
    (80, "Mongolie", "mongolie", "MNG", CONT_ASIE, SOL_TERRE,
     "Bolor", ST_PT, MEI, "Batu", ST_TR, LUCIEN, 2, "v3", ["#c4272f", "#015197", "#f9cf02"],
     "a wide sunlit Mongolian steppe esplanade with white circular gers, vast azure sky, rolling golden-green hills, distant monastery roof, and compacted earth court"),
    (81, "Myanmar", "myanmar", "MMR", CONT_ASIE, SOL_LATERITE,
     "Su", ST_PT, MEI, "Kyaw", ST_TR, KADER, 4, "h3", ["#fecb00", "#34b233", "#ea2839"],
     "a magical sunlit Bagan temple plain esplanade dotted with warm red-brick pagodas and golden stupas among acacia trees, and compacted reddish-ochre earth court"),
    (82, "Népal", "nepal", "NPL", CONT_ASIE, SOL_GRAVIER,
     "Sita", ST_PT, MEI, "Rohan", ST_POLY, KADER, 2, "h3", ["#dc143c", "#003893", "#ffffff"],
     "a crisp sunlit Kathmandu valley courtyard with carved wooden pagoda temples, colorful prayer flags, towering snowy Himalayan peaks behind, and fine gravel court"),
    (83, "Pakistan", "pakistan", "PAK", CONT_ASIE, SOL_TERRE,
     "Zara", ST_POLY, AMINA, "Bilal", ST_TR, KADER, 2, "v3", ["#ffffff", "#01411c", "#ffffff"],
     "a sunlit Lahore Mughal garden terrace with red sandstone domes, white marble arches, cypress trees, and warm compacted earth court"),
    (84, "Philippines", "philippines", "PHL", CONT_ASIE, SOL_SABLE,
     "Camille", ST_TR, MEI, "Miguel", ST_PT, KADER, 4, "h2", ["#0038a8", "#ce1126", "#fcd116"],
     "a sunny Philippine tropical coastal plaza with Spanish-colonial stone arches, lush palms, turquoise sea and green islands, and bright sandy-gravel court"),
    (85, "Singapour", "singapour", "SGP", CONT_ASIE, SOL_TEMPLE,
     "Chloe", ST_PT, MEI, "Ryan", ST_TR, LUCIEN, 4, "h2", ["#ef3340", "#ffffff", "#ef3340"],
     "a dazzling sunlit Singapore bayfront garden park with futuristic vertical green supertrees, sleek skyline, tropical orchids, and immaculate pale granite-gravel court"),
    (86, "Taïwan", "taiwan", "TWN", CONT_ASIE, SOL_TEMPLE,
     "Yu-Ting", ST_PT, MEI, "Cheng", ST_TR, LUCIEN, 4, "canton", ["#fe0000", "#000095", "#ffffff"],
     "a lively sunlit Taipei park esplanade with an ornate red temple roof, red lanterns, misty green mountains and modern skyscraper spire behind, and pale gravel court"),
    (87, "Thaïlande", "thailande", "THA", CONT_ASIE, SOL_TEMPLE,
     "Mei", ST_PT, MEI, "Somchai", ST_TR, KADER, 5, "h3", ["#a51931", "#f4f5f8", "#2d2a4a"],
     "a radiant sunny Southeast Asian temple esplanade in Bangkok (Temple des Lotus) with an ornate traditional Thai pavilion with gleaming golden spires and crimson roofs, palms, lotus pond, lanterns, and pale stone-gravel court"),
    (88, "Turkménistan", "turkmenistan", "TKM", CONT_ASIE, SOL_TERRE,
     "Gül", ST_PT, FANNY, "Serdar", ST_POLY, KADER, 2, "v3", ["#00843d", "#d22630", "#ffffff"],
     "a bright sunlit Ashgabat marble-and-gold garden esplanade at the edge of the Karakum desert, fountains, cypress trees, and warm pale earth court"),
    (89, "Vietnam", "vietnam", "VNM", CONT_ASIE, SOL_TEMPLE,
     "Linh", ST_TR, MEI, "Minh", ST_PT, KADER, 5, "circle", ["#da251d", "#ffff00", "#da251d"],
     "a sunlit Hoi An and Hanoi lakeside promenade with warm yellow colonial facades, silk lanterns, red wooden bridge, tropical foliage, and pale stone-gravel court"),

    # ---- 090..106 (Amérique - 17 pays) ----
    (90, "Argentine", "argentine", "ARG", CONT_AMERIQUE, SOL_TERRE,
     "Sofía", ST_PT, FANNY, "Mateo", ST_TR, KADER, 3, "h3", ["#74acdf", "#ffffff", "#f6b40e"],
     "a sunny Buenos Aires La Boca & Palermo plaza with colorful painted facades, jacaranda trees in violet bloom, iron lampposts, and warm earth petanque court"),
    (91, "Bolivie", "bolivie", "BOL", CONT_AMERIQUE, SOL_LATERITE,
     "Valeria", ST_PT, FANNY, "Diego", ST_POLY, KADER, 2, "h3", ["#d52b1e", "#f9e300", "#007934"],
     "a high-altitude sunlit Andean square in La Paz with warm terracotta roofs, towering snow-capped Illimani volcano peak, colorful woven awnings, and ochre-red earth court"),
    (92, "Canada", "canada", "CAN", CONT_AMERIQUE, SOL_GRAVIER,
     "Amélie", ST_POLY, FANNY, "Gabriel", ST_TR, MARIUS, 4, "v3", ["#ff0000", "#ffffff", "#ff0000"],
     "a crisp sunlit Old Quebec & Montreal park esplanade with copper-roofed stone chateau silhouette, vibrant maple trees, St Lawrence river, and fine gravel court"),
    (93, "Chili", "chili", "CHL", CONT_AMERIQUE, SOL_TERRE,
     "Camila", ST_PT, FANNY, "Matías", ST_TR, KADER, 3, "canton", ["#ffffff", "#d52b1e", "#0039a6"],
     "a colorful sunny Valparaíso hillside terrace with bright painted cliff houses, Pacific ocean horizon, palm trees, distant Andes, and golden compacted earth court"),
    (94, "Colombie", "colombie", "COL", CONT_AMERIQUE, SOL_TERRE,
     "Valentina", ST_TR, FANNY, "Santiago", ST_PT, KADER, 3, "h3", ["#fcd116", "#003893", "#ce1126"],
     "a radiant sunlit Cartagena colonial plaza with warm yellow and coral-pink walls, wooden balconies draped in bougainvillea, palm trees, and golden earth court"),
    (95, "Costa Rica", "costa_rica", "CRI", CONT_AMERIQUE, SOL_LATERITE,
     "Mariana", ST_POLY, FANNY, "Andrés", ST_PT, KADER, 2, "h3", ["#002b7f", "#ffffff", "#ce1126"],
     "a lush tropical Costa Rican park clearing overlooking a majestic green volcanic cone, toucan-filled palms, vibrant heliconia flowers, and warm volcanic earth court"),
    (96, "Cuba", "cuba", "CUB", CONT_AMERIQUE, SOL_SABLE,
     "Camila", ST_TR, AMINA, "Carlos", ST_PT, KADER, 3, "h3", ["#002a8f", "#ffffff", "#cf142b"],
     "a lively sunlit Havana Malecón seafront promenade with pastel colonial arcades, turquoise Caribbean waves, royal palms, and warm compacted sandy court"),
    (97, "Équateur", "equateur", "ECU", CONT_AMERIQUE, SOL_TERRE,
     "Paula", ST_PT, FANNY, "Sebastián", ST_POLY, KADER, 2, "h3", ["#ffdd00", "#034ea2", "#ed1c24"],
     "a bright sunlit Quito historic square with whitewashed colonial domes, emerald Andean foothills and snowy Cotopaxi volcano behind, and compacted earth court"),
    (98, "États-Unis", "etats_unis", "USA", CONT_AMERIQUE, SOL_GRAVIER,
     "Hannah", ST_TR, FANNY, "Ethan", ST_PT, LUCIEN, 4, "canton", ["#b22234", "#ffffff", "#3c3b6e"],
     "a sunny American metropolitan park esplanade inspired by Central Park and San Francisco with lush green trees, classic red-brick and skyline silhouette, and neat gravel court"),
    (99, "Guatemala", "guatemala", "GTM", CONT_AMERIQUE, SOL_LATERITE,
     "Sofía", ST_PT, FANNY, "Luis", ST_POLY, KADER, 2, "v3", ["#4997d0", "#ffffff", "#4997d0"],
     "a sunlit Antigua Guatemala colonial square with a famous golden baroque arch, lush courtyard trees, dramatic twin volcanic peaks behind, and warm terracotta court"),
    (100, "Haïti", "haiti", "HTI", CONT_AMERIQUE, SOL_LATERITE,
     "Nadège", ST_TR, AMINA, "Jean-Luc", ST_PT, KADER, 3, "h2", ["#00209f", "#d21034", "#ffffff"],
     "a vibrant sunny Caribbean Haitian hilltop square with colorful painted gingerbread houses, royal palms, green mountains with historic stone citadel, and warm laterite court"),
    (101, "Mexique", "mexique", "MEX", CONT_AMERIQUE, SOL_TERRE,
     "Ximena", ST_TR, FANNY, "Alejandro", ST_PT, KADER, 4, "v3", ["#006847", "#ffffff", "#ce1126"],
     "a colorful sunny Mexican plaza inspired by Guanajuato and Oaxaca with warm terracotta and cobalt colonial facades, papel picado banners, agave plants, and golden earth court"),
    (102, "Paraguay", "paraguay", "PRY", CONT_AMERIQUE, SOL_LATERITE,
     "Belén", ST_PT, FANNY, "Rodrigo", ST_POLY, KADER, 2, "h3", ["#d52b1e", "#ffffff", "#0038a8"],
     "a sunlit Paraguayan plaza with warm red sandstone colonial arches, pink-flowering lapacho trees, palm silhouettes, and rich red-ochre earth court"),
    (103, "Pérou", "perou", "PER", CONT_AMERIQUE, SOL_TERRE,
     "Luciana", ST_POLY, FANNY, "Nicolás", ST_TR, KADER, 3, "v3", ["#d91023", "#ffffff", "#d91023"],
     "a breathtaking sunlit Cusco Andean terrace with Inca stone walls, red-tiled colonial roofs, dramatic emerald mountain peaks, and golden compacted earth court"),
    (104, "République Dominicaine", "republique_dominicaine", "DOM", CONT_AMERIQUE, SOL_SABLE,
     "Isabella", ST_PT, AMINA, "Rafael", ST_TR, KADER, 3, "cross", ["#002d62", "#ffffff", "#ce1126"],
     "a radiant sunlit Santo Domingo Zona Colonial plaza with warm coral-stone arches, swaying palms, turquoise Caribbean glimpse, and bright sandy-earth court"),
    (105, "Uruguay", "uruguay", "URY", CONT_AMERIQUE, SOL_GRAVIER,
     "Florencia", ST_PT, FANNY, "Martín", ST_POLY, MARIUS, 3, "canton", ["#ffffff", "#0038a8", "#fcd116"],
     "a charming sunny Colonia del Sacramento riverside square with whitewashed lighthouse, colonial stone walls, sycamore trees, sparkling Rio de la Plata, and fine gravel court"),
    (106, "Venezuela", "venezuela", "VEN", CONT_AMERIQUE, SOL_LATERITE,
     "Gabriela", ST_TR, FANNY, "Daniel", ST_PT, KADER, 3, "h3", ["#ffcc00", "#00247d", "#cf142b"],
     "a dramatic sunlit Venezuelan highland esplanade with towering flat-topped tepui mountains and distant waterfall mist, tropical palms, and warm ochre-red earth court"),

    # ---- 107..112 (Océanie - 6 pays) ----
    (107, "Australie", "australie", "AUS", CONT_OCEANIE, SOL_SABLE,
     "Chloe", ST_TR, FANNY, "Liam", ST_PT, LUCIEN, 4, "canton", ["#00008b", "#ffffff", "#ff0000"],
     "a brilliant sunlit Sydney harbourside park overlooking iconic white sail-shaped opera house roofs, blue bay waters, eucalyptus trees, and golden sandy-gravel court"),
    (108, "Nouvelle-Calédonie", "nouvelle_caledonie", "NCL", CONT_OCEANIE, SOL_SABLE,
     "Vaiana", ST_TR, AMINA, "Kévin", ST_PT, MARIUS, 4, "h3", ["#0035ad", "#ed4135", "#009543"],
     "a radiant sunlit Nouméa lagoon-side promenade with turquoise Pacific reef, columnar araucaria pines, hibiscus bushes, white lighthouse, and bright coral sand court"),
    (109, "Nouvelle-Zélande", "nouvelle_zelande", "NZL", CONT_OCEANIE, SOL_GRAVIER,
     "Amelia", ST_PT, FANNY, "Tane", ST_TR, LUCIEN, 4, "canton", ["#00247d", "#ffffff", "#cc142b"],
     "a crisp sunlit New Zealand lakeside park with lush emerald hills, snow-capped Southern Alps peaks, silver fern trees, and neat pale gravel petanque court"),
    (110, "Tahiti", "tahiti", "PYF", CONT_OCEANIE, SOL_SABLE,
     "Moana", ST_TR, AMINA, "Teva", ST_PT, KADER, 5, "h3", ["#ce1126", "#ffffff", "#ce1126"],
     "a paradise sunlit Tahitian lagoon esplanade with dramatic jagged green volcanic peaks, turquoise water, thatched Polynesian fare pavilions, tiare flowers, and bright sand court"),
    (111, "Vanuatu", "vanuatu", "VUT", CONT_OCEANIE, SOL_SABLE,
     "Leila", ST_PT, AMINA, "Kalu", ST_POLY, KADER, 3, "h2", ["#d21034", "#009543", "#fdce12"],
     "a lush tropical Port-Vila bayfront square in Vanuatu with vibrant green volcanic hills, turquoise South Pacific bay, coconut palms, and bright coral-sand court"),
    (112, "Wallis-et-Futuna", "wallis_et_futuna", "WLF", CONT_OCEANIE, SOL_SABLE,
     "Malia", ST_TR, AMINA, "Sosefo", ST_PT, KADER, 4, "canton", ["#ed2939", "#ffffff", "#002395"],
     "a joyful sunlit Wallis-et-Futuna coastal village square beside a vivid turquoise Pacific lagoon, swaying coconut palms, traditional open fale pavilion, and bright sand court"),

    # ---- 113..115 (Ajouts 2026-07-15 : Brésil, Israël, Liban) ----
    (113, "Brésil", "bresil", "BRA", CONT_AMERIQUE, SOL_SABLE,
     "Beatriz", ST_TR, AMINA, "Lucas", ST_PT, KADER, 4, "circle", ["#009c3b", "#ffdf00", "#002776"],
     "a radiant sunny Rio de Janeiro beachfront promenade with iconic Sugarloaf mountain peak, palm trees, mosaic stone border, blue Atlantic bay, and golden sandy court"),
    (114, "Israël", "israel", "ISR", CONT_ASIE, SOL_TERRE,
     "Noa", ST_PT, FANNY, "Yael", ST_TR, KADER, 4, "h3", ["#ffffff", "#0038b8", "#ffffff"],
     "a sunlit Mediterranean coastal square in Tel Aviv & Jaffa with warm golden honey-stone arches, palm trees, azure sea horizon, and compacted warm earth court"),
    (115, "Liban", "liban", "LBN", CONT_ASIE, SOL_TERRE,
     "Nour", ST_POLY, FANNY, "Tarek", ST_TR, KADER, 4, "h3", ["#ed1c24", "#ffffff", "#00a651"],
     "a warm sunlit Lebanese mountain-and-sea terrace with golden limestone arches, iconic majestic cedar trees, Mediterranean coast below, and warm ochre earth court"),
]

assert len(RAW_COUNTRIES) == 115, f"Expected 115 countries, got {len(RAW_COUNTRIES)}"


def to_ascii_upper(s: str) -> str:
    s = unicodedata.normalize("NFD", s)
    s = "".join(ch for ch in s if unicodedata.category(ch) != "Mn")
    s = s.replace("'", "'").replace("’", "'")
    return s.upper()


def short_country_ascii(nom: str) -> str:
    m = {
        "République Centrafricaine": "CENTRAFRIQUE",
        "République Démocratique du Congo": "RD CONGO",
        "République Dominicaine": "REP DOMINICAINE",
        "Wallis-et-Futuna": "WALLIS FUTUNA",
        "Nouvelle-Calédonie": "N-CALEDONIE",
        "Nouvelle-Zélande": "N-ZELANDE",
        "Pays de Galles": "PAYS DE GALLES",
    }
    return to_ascii_upper(m.get(nom, nom))


def hex_to_u32(h: str) -> int:
    h = h.lstrip("#")
    return int(h, 16) & 0xFFFFFF


def stats_from_style(style: int, force: int):
    """Retourne (pt_q8, tr_q8) où 100 = 1.00 (plus petit = plus précis, cf. CARAC jeu.c 0.70..1.30)."""
    # force 1..5 -> facteur global 1.15 -> 0.78
    base = 1.16 - (force - 1) * 0.085
    if style == ST_PT:
        pt = max(0.68, base - 0.14)
        tr = min(1.32, base + 0.14)
    elif style == ST_TR:
        pt = min(1.32, base + 0.14)
        tr = max(0.68, base - 0.14)
    else:
        pt = max(0.72, base - 0.02)
        tr = max(0.72, base - 0.02)
    return int(round(pt * 100)), int(round(tr * 100))


def build_decor_prompt(lieu: str) -> str:
    return (
        "Redraw Picture 1 in the EXACT same lush hand-painted 2D arcade game illustration style, "
        "horizon height, and sunlit warm composition, transforming the scenery into "
        f"{lieu}, stretching seamlessly across the bottom foreground edge. "
        "Clear bright sunlit sky with soft white clouds, ZERO people, ZERO text, ZERO watermark."
    )


def main():
    countries = []
    for row in RAW_COUNTRIES:
        (id1, nom_fr, slug, iso3, cont, sol,
         f_nom, f_style, f_arch, m_nom, m_style, m_arch,
         force, flag_layout, flag_cols, decor_lieu) = row
        f_pt, f_tr = stats_from_style(f_style, force)
        m_pt, m_tr = stats_from_style(m_style, force)
        # Préserver les stats exactes pour les 3 héros/bosses canon
        if slug == "france":
            f_pt, f_tr = 110, 90   # Fanny
            m_pt, m_tr = 70, 130   # Marius
        elif slug == "senegal":
            f_pt, f_tr = 115, 75   # Amina
        elif slug == "thailande":
            f_pt, f_tr = 75, 80    # Mei

        countries.append({
            "id": id1 - 1,
            "num": id1,
            "nom": nom_fr,
            "nom_ascii": short_country_ascii(nom_fr),
            "slug": slug,
            "iso3": iso3,
            "continent": cont,
            "sol": sol,
            "force": force,
            "flag": {"layout": flag_layout, "colors": flag_cols},
            "decor_prompt": build_decor_prompt(decor_lieu),
            "decor_file": f"decors/{id1:03d}_{slug}.webp",
            "abords_file": f"abords/{id1:03d}_{slug}.webp",
            "hymne_file": f"hymnes/{id1:03d}_{slug}.mp3",
            "joueuse": {
                "nom": f_nom,
                "nom_ascii": to_ascii_upper(f_nom),
                "style": f_style,
                "archetype": f_arch,
                "pt": f_pt,
                "tr": f_tr,
                "portrait_file": f"portraits/{id1:03d}_{slug}_f.webp",
            },
            "joueur": {
                "nom": m_nom,
                "nom_ascii": to_ascii_upper(m_nom),
                "style": m_style,
                "archetype": m_arch,
                "pt": m_pt,
                "tr": m_tr,
                "portrait_file": f"portraits/{id1:03d}_{slug}_m.webp",
            },
        })

    # 1. Master JSON (for GPU scripts & tooling)
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    with open(OUT_JSON, "w", encoding="utf-8") as f:
        json.dump({"version": 1, "count": len(countries), "countries": countries}, f, ensure_ascii=False, indent=2)

    # 2. Compact Web Manifest (loaded at runtime by web/app.js)
    os.makedirs(os.path.dirname(OUT_WEB), exist_ok=True)
    web_countries = []
    for c in countries:
        web_countries.append({
            "id": c["id"],
            "n": c["nom"],
            "s": c["slug"],
            "iso": c["iso3"],
            "c": c["continent"],
            "sol": c["sol"],
            "fl": c["flag"]["layout"],
            "fc": c["flag"]["colors"],
            "f": [c["joueuse"]["nom"], c["joueuse"]["style"], c["joueuse"]["archetype"]],
            "m": [c["joueur"]["nom"], c["joueur"]["style"], c["joueur"]["archetype"]],
        })
    with open(OUT_WEB, "w", encoding="utf-8") as f:
        json.dump({"v": 32, "countries": web_countries}, f, ensure_ascii=False, separators=(",", ":"))

    # 2b. Multiplicateurs d'erreur réels (pt, tr ×100 ; plus bas = plus précis), lus par web/online.js
    #     pour que les fiches joueurs affichent les valeurs utilisées par jeu.c. Fichier séparé :
    #     gen_wt115_persos_wan.py réécrit manifest.json pendant la génération des persos.
    with open(OUT_STATS, "w", encoding="utf-8") as f:
        json.dump({"v": 1, "pttr": [[c["joueuse"]["pt"], c["joueuse"]["tr"], c["joueur"]["pt"], c["joueur"]["tr"]]
                                    for c in countries]}, f, separators=(",", ":"))

    # 3. C header + source (src/gen/world_tour_data.h & .c)
    os.makedirs(os.path.dirname(OUT_H), exist_ok=True)
    h_txt = """/* Données World Tour : 115 pays et 230 joueurs (1 femme + 1 homme par pays).
   Généré automatiquement par tools/gen_wt115_data.py — ne pas éditer à la main. */
#ifndef WORLD_TOUR_DATA_H
#define WORLD_TOUR_DATA_H

#include <ngdevkit/types.h>

#define WT_NB_PAYS       115
#define WT_NB_CONTINENTS 5

enum {
    WT_CONT_EUROPE = 0,
    WT_CONT_AFRIQUE,
    WT_CONT_ASIE,
    WT_CONT_AMERIQUE,
    WT_CONT_OCEANIE
};

enum {
    WT_STYLE_POINTE = 0,
    WT_STYLE_TIR,
    WT_STYLE_POLY
};

typedef struct {
    const char *nom;     /* ASCII majuscule pour calque fixe */
    u8 style;            /* WT_STYLE_* */
    u8 archetype;        /* FANNY..MEI (sprite animé sur le terrain) */
    u8 pt;               /* précision point * 100 (70..130, plus bas = meilleur) */
    u8 tr;               /* précision tir * 100 */
} WtJoueur;

typedef struct {
    const char *nom;     /* ASCII majuscule court */
    const char *iso;     /* code ISO3 (ex. "FRA", "SEN") */
    u8 continent;        /* WT_CONT_* */
    u8 sol;              /* TERRAIN_TERRE..TERRAIN_TEMPLE */
    u8 force;            /* 1..5 (niveau IA et vitesse jauge) */
    WtJoueur femme;      /* joueuse féminine du pays */
    WtJoueur homme;      /* joueur masculin du pays */
} WtPays;

extern const WtPays WT_PAYS[WT_NB_PAYS];
extern const char *const WT_NOMS_CONTINENTS[WT_NB_CONTINENTS];

#endif
"""
    with open(OUT_H, "w", encoding="utf-8") as f:
        f.write(h_txt)

    lines = [
        '/* Données World Tour : 115 pays, 230 joueurs (généré par tools/gen_wt115_data.py). */',
        '#include "world_tour_data.h"',
        '',
        'const char *const WT_NOMS_CONTINENTS[WT_NB_CONTINENTS] = {',
        '    "EUROPE", "AFRIQUE", "ASIE", "AMERIQUE", "OCEANIE"',
        '};',
        '',
        'const WtPays WT_PAYS[WT_NB_PAYS] = {',
    ]
    for c in countries:
        jf, jm = c["joueuse"], c["joueur"]
        lines.append(
            f'    {{ "{c["nom_ascii"]}", "{c["iso3"]}", {c["continent"]}, {c["sol"]}, {c["force"]}, '
            f'{{ "{jf["nom_ascii"]}", {jf["style"]}, {jf["archetype"]}, {jf["pt"]}, {jf["tr"]} }}, '
            f'{{ "{jm["nom_ascii"]}", {jm["style"]}, {jm["archetype"]}, {jm["pt"]}, {jm["tr"]} }} }},'
        )
    lines.append('};')
    lines.append('')
    with open(OUT_C, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))

    # Stats summary
    by_cont = [0] * 5
    for c in countries:
        by_cont[c["continent"]] += 1
    print(f"OK: {len(countries)} pays, {len(countries)*2} joueurs générés.")
    print(f"Continents: Europe={by_cont[0]}, Afrique={by_cont[1]}, Asie={by_cont[2]}, Amérique={by_cont[3]}, Océanie={by_cont[4]}")
    print(f"  -> {OUT_JSON} ({os.path.getsize(OUT_JSON)//1024} Ko)")
    print(f"  -> {OUT_WEB} ({os.path.getsize(OUT_WEB)//1024} Ko)")
    print(f"  -> {OUT_H}, {OUT_C} ({os.path.getsize(OUT_C)//1024} Ko)")


if __name__ == "__main__":
    main()
