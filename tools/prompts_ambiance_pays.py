#!/usr/bin/env python3
"""Prompts de génération des animations d'arrière-plan des 115 pays du World Tour.

Même chaîne que tools/gen_ambiance_wan_hd.py (Qwen-Image-Edit 2511 pour l'image de base, depuis
une référence de pose existante dans assets/hd_brut, puis Wan 2.2 I2V 14B pour le cycle animé),
même style BD HD cel-shaded, profil droit, fond magenta #FF00FF.

Pour chaque pays, 5 sujets, calqués sur les emplacements du moteur (src/neogeo/ambiance.c) :
  - homme       : passant de fond (cycle de marche)            ref vieux_baguette_1.png
  - femme       : passante de fond (cycle de marche)           ref dame_panier_1.png
  - animal      : animal qui traverse le fond (cycle de trot)  ref chien_1.png / chat_1.png
  - oiseau      : oiseau au bord du terrain : marche + variante « picore » + cycle de vol
                  ref pigeon_1.png / mouette_1.png
  - bord        : animal posé au bord du terrain : variante « repos » + cycle de marche
                  ref chat_1.png / chien_1.png
Soit 7 cycles Wan + 2 variantes statiques par pays.

France, Sénégal et Thaïlande ont déjà leurs passants (village, Dakar, Bangkok) : marqués
« existant », le générateur les saute sauf --forcer.

Les personnes sont des habitants d'aujourd'hui, en tenue de tous les jours ou traditionnelle
portée au quotidien, dessinées avec respect, sans caricature.

Usage :
    python3 tools/prompts_ambiance_pays.py            # écrit assets/ambiance_pays_prompts.json
    python3 tools/prompts_ambiance_pays.py --md       # + docs/ambiance_pays_prompts.md (relecture)
"""
import argparse
import json
import os
import sys

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA_JSON = os.path.join(REPO, "assets/world_tour_115.json")
OUT_JSON = os.path.join(REPO, "assets/ambiance_pays_prompts.json")
OUT_MD = os.path.join(REPO, "docs/ambiance_pays_prompts.md")

STYLE = (
    "Crisp HD 2D comic cel-shaded illustration style with clean dark ink outlines and smooth flat cel shading "
    "(NOT pixel art, NOT 3D). Pure side-profile view facing RIGHT. Centered with comfortable margin all around, "
    "plain flat solid magenta #FF00FF background, NO ground, NO sand, NO grass, NO shadow, NO text."
)
FOND = "Static camera, centered, plain flat solid magenta #FF00FF background, no ground, no shadow."
RESPECT = "Respectful, friendly, natural everyday look, no caricature."

REF = {"homme": "vieux_baguette_1.png", "femme": "dame_panier_1.png",
       "chien": "chien_1.png", "chat": "chat_1.png", "pigeon": "pigeon_1.png", "mouette": "mouette_1.png"}

# slug : (homme, femme, (animal, gabarit), (oiseau, gabarit), (bord, gabarit))
# gabarit : chien|chat pour les quadrupèdes, pigeon|mouette pour les oiseaux.
D = {
 "allemagne": ("a cheerful Bavarian man in a green felt hat, checked shirt, leather lederhosen with braces and knee socks, carrying a large soft pretzel",
               "a smiling German woman with a blond braid in a blue-and-white dirndl dress and apron, carrying a wicker basket of flowers",
               ("a black-and-tan dachshund with short legs and long body", "chat"), ("a white stork with long red beak and legs", "mouette"),
               ("a grey hedgehog", "chat")),
 "andorre": ("a Pyrenean hiker man in a red fleece, cargo trousers and hiking boots with a small backpack and walking pole",
             "an Andorran woman in a warm wool cardigan and long skirt carrying a basket of mountain cheeses",
             ("a big fluffy white Pyrenean mountain dog", "chien"), ("a black alpine chough with yellow beak", "pigeon"),
             ("a brown alpine marmot", "chat")),
 "angleterre": ("an English gentleman in a tweed flat cap, tweed jacket and corduroy trousers, holding a folded newspaper and umbrella",
                "an English lady in a floral tea dress and cardigan carrying a wicker basket with a teapot",
                ("a corgi with fox-like face and short legs", "chien"), ("a European robin with orange-red breast", "pigeon"),
                ("a grey squirrel with bushy tail", "chat")),
 "armenie": ("an Armenian grandfather in a flat cap, white shirt and dark waistcoat carrying a string bag of apricots",
             "an Armenian woman in a long embroidered dress and headscarf carrying a stack of lavash flatbread",
             ("a large Armenian gampr shepherd dog with cream coat", "chien"), ("a hoopoe with orange crest and striped wings", "pigeon"),
             ("a tabby street cat", "chat")),
 "autriche": ("a Tyrolean man in a grey loden jacket, alpine hat with feather and knee breeches, carrying a wooden walking stick",
              "an Austrian woman in a green dirndl dress carrying a box of Sachertorte cake",
              ("a brown-and-white Simmental cow wearing a large bell", "chien"), ("an alpine jackdaw", "pigeon"),
              ("a red squirrel with tufted ears", "chat")),
 "belgique": ("a Belgian man in a beige trench coat and scarf carrying a paper cone of fries",
              "a Belgian woman in a striped Breton top and jeans carrying a box of chocolates and a bunch of tulips",
              ("a Belgian Malinois shepherd dog", "chien"), ("a racing pigeon with blue-grey feathers", "pigeon"),
              ("a fluffy white cat", "chat")),
 "bulgarie": ("a Bulgarian villager man in a white embroidered shirt, black waistcoat and wool hat carrying a basket of red roses",
              "a Bulgarian woman in a traditional embroidered sukman dress with red apron, carrying a clay jug of rose water",
              ("a small grey donkey", "chien"), ("a white stork", "mouette"), ("a ginger street cat", "chat")),
 "danemark": ("a Danish man in a navy rain jacket and jeans carrying a bicycle helmet and a paper bag of pastries",
              "a Danish woman with a blond bun in a light trench coat carrying a bouquet and a tote bag",
              ("a Danish-Swedish farmdog, small white with brown patches", "chien"), ("a herring gull", "mouette"),
              ("a long-haired Norwegian forest cat", "chat")),
 "ecosse": ("a Scottish man in a red tartan kilt, sporran, knee socks and tweed jacket carrying bagpipes under his arm",
            "a Scottish woman in a tartan shawl, wool jumper and long skirt carrying a basket of shortbread",
            ("a shaggy red Highland cow with long horns", "chien"), ("a black-headed gull", "mouette"),
            ("a Scottish terrier, black and wiry", "chien")),
 "espagne": ("an Andalusian man in a wide-brimmed cordobés hat, white shirt and short jacket carrying a Spanish guitar",
             "an Andalusian woman in a red polka-dot flamenco dress with a flower in her hair and a folding fan",
             ("a grey Andalusian horse", "chien"), ("a white stork", "mouette"), ("a black cat", "chat")),
 "estonie": ("an Estonian man in a linen shirt, wool waistcoat and cap carrying a loaf of dark rye bread",
             "an Estonian woman in a striped folk skirt, white blouse and floral headpiece carrying a basket of berries",
             ("a red fox", "chat"), ("a barn swallow", "pigeon"), ("a grey tabby cat", "chat")),
 "finlande": ("a Finnish man in a knitted wool sweater and beanie carrying a fishing rod and a birch bark basket",
              "a Finnish woman in a raincoat and rubber boots carrying a basket of blueberries",
              ("a reindeer with velvet antlers", "chien"), ("a whooper swan", "mouette"), ("a Finnish lapphund, fluffy brown dog", "chien")),
 "guernesey": ("a Guernsey fisherman in a navy guernsey knit sweater, cap and boots carrying a lobster pot",
               "a woman in a striped top and sun hat carrying a basket with a jar of Guernsey cream",
               ("a golden-brown Guernsey cow", "chien"), ("a herring gull", "mouette"), ("a Guernsey donkey, small and grey", "chien")),
 "hongrie": ("a Hungarian man in a white shirt, black waistcoat and felt hat carrying a string of dried red paprika",
             "a Hungarian woman in a richly embroidered Matyó-style blouse and full skirt carrying a basket of bread",
             ("a white curly-coated Puli or Komondor dog with long cords", "chien"), ("a white stork", "mouette"),
             ("a Hungarian vizsla, golden-rust dog", "chien")),
 "irlande": ("an Irish farmer in a flat cap, Aran knit sweater and wellington boots carrying a hurling stick",
             "an Irish woman with red curly hair in a green cardigan and long skirt carrying a basket of soda bread",
             ("a white sheep with black face", "chien"), ("a European robin", "pigeon"), ("an Irish setter, red-coated", "chien")),
 "italie": ("an Italian man in a linen suit, straw boater hat and sunglasses carrying an espresso cup and newspaper",
            "an Italian woman in a summer dress and sunglasses carrying a basket of lemons and tomatoes",
            ("a white Italian Lagotto dog with curly coat", "chien"), ("a feral rock pigeon", "pigeon"), ("a tabby cat", "chat")),
 "jersey": ("a Jersey fisherman in a cable-knit jumper and cap carrying a basket of oysters",
            "a woman in a striped Breton top and straw hat carrying a crate of Jersey Royal potatoes",
            ("a fawn Jersey cow with big dark eyes", "chien"), ("a herring gull", "mouette"), ("a brown hare", "chat")),
 "lettonie": ("a Latvian man in a linen shirt, wool trousers and oak-leaf wreath on his head carrying a wheel of cheese",
              "a Latvian woman in a folk skirt and flower wreath on her head carrying a basket of wildflowers",
              ("a white stork walking", "mouette"), ("a white wagtail", "pigeon"), ("a grey tabby cat", "chat")),
 "lituanie": ("a Lithuanian man in a linen shirt with woven belt carrying a basket of amber and bread",
              "a Lithuanian woman in a striped folk skirt, apron and headband carrying a jug of milk",
              ("a white stork", "mouette"), ("a common swift", "pigeon"), ("a ginger cat", "chat")),
 "luxembourg": ("a Luxembourg man in a smart blazer and scarf carrying a briefcase and a bouquet",
                "a Luxembourg woman in a trench coat carrying a box of Quetschentaart plum tart",
                ("a beagle", "chien"), ("a jackdaw", "pigeon"), ("a black-and-white cat", "chat")),
 "monaco": ("an elegant man in a light linen suit, panama hat and sunglasses carrying a yachting cap",
            "an elegant woman in a white summer dress, big sunglasses and wide hat with a small handbag",
            ("a small white poodle", "chat"), ("a yellow-legged gull", "mouette"), ("a Persian cat", "chat")),
 "norvege": ("a Norwegian man in a patterned Nordic wool sweater and beanie carrying a fishing rod and a cod",
             "a Norwegian woman in a red anorak and boots carrying a basket of cloudberries",
             ("a moose with broad antlers", "chien"), ("an Atlantic puffin with colorful beak", "pigeon"),
             ("a Norwegian forest cat", "chat")),
 "pays_bas": ("a Dutch man in a striped shirt, jeans and wooden clogs carrying a wheel of Gouda cheese",
              "a Dutch woman in a white lace bonnet, blue dress and apron carrying a bucket of tulips",
              ("a Frisian black horse", "chien"), ("a grey heron", "mouette"), ("a Dutch Kooikerhondje, small orange-and-white dog", "chien")),
 "pays_de_galles": ("a Welsh man in a rugby jersey in red and a scarf carrying a leek and a rugby ball",
                    "a Welsh woman in a traditional tall black hat, red shawl and checked apron carrying a basket of Welsh cakes",
                    ("a white Welsh mountain sheep", "chien"), ("a red kite in walk pose", "pigeon"),
                    ("a Welsh corgi", "chien")),
 "pologne": ("a Polish man in a wool cap and jacket carrying a bag of obwarzanek bread rings",
             "a Polish woman in a floral Łowicz-striped skirt and flower wreath carrying a basket of pierogi",
             ("a white stork", "mouette"), ("a house sparrow", "pigeon"), ("a ginger tabby cat", "chat")),
 "portugal": ("a Portuguese fisherman in a checked shirt, black wool cap and rolled trousers carrying a string of sardines",
              "a Portuguese woman in a black shawl and long skirt carrying a box of pastéis de nata",
              ("a Portuguese water dog with black curly coat", "chien"), ("a yellow-legged gull", "mouette"), ("a tabby cat", "chat")),
 "roumanie": ("a Romanian shepherd in a white embroidered shirt, sheepskin vest and lambswool hat carrying a wooden flute",
              "a Romanian woman in an embroidered ie blouse and woven apron skirt carrying a basket of eggs",
              ("a brown bear cub", "chat"), ("a white stork", "mouette"), ("a Romanian Mioritic shepherd dog, white and fluffy", "chien")),
 "russie": ("a Russian man in a fur ushanka hat and wool coat carrying a balalaika",
            "a Russian woman in a floral shawl over her shoulders carrying a samovar teapot",
            ("a Borzoi greyhound with long silky coat", "chien"), ("a hooded crow, grey and black", "pigeon"), ("a Russian blue cat", "chat")),
 "saint_marin": ("a San Marino man in a light shirt and cap carrying a crossbow case and bread",
                 "a woman in a summer dress carrying a basket of piadina and grapes",
                 ("a small brown donkey", "chien"), ("an Alpine swift", "pigeon"), ("a white cat", "chat")),
 "serbie": ("a Serbian man in a šajkača cap, white shirt and waistcoat carrying a bottle and a loaf",
            "a Serbian woman in an embroidered folk dress and vest carrying a tray of cakes",
            ("a Šarplaninac grey shepherd dog", "chien"), ("a white stork", "mouette"), ("a tabby cat", "chat")),
 "slovaquie": ("a Slovak shepherd in a wide-brimmed hat, white linen shirt and wide belt carrying a long fujara flute",
               "a Slovak woman in an embroidered folk dress with ribbons carrying a basket of bryndza cheese",
               ("a Slovak Cuvac, big white dog", "chien"), ("a white stork", "mouette"), ("a grey cat", "chat")),
 "slovenie": ("a Slovenian hiker in a red checked shirt and alpine hat with a rucksack",
              "a Slovenian woman in a summer dress carrying a box of kremšnita cream cake",
              ("a Lipizzaner white horse", "chien"), ("a mute swan", "mouette"), ("a Karst shepherd dog, grey", "chien")),
 "suede": ("a Swedish man in a striped shirt, shorts and boat shoes carrying a crayfish basket",
           "a Swedish woman in a white summer dress and flower crown carrying a basket of strawberries",
           ("a moose", "chien"), ("a common gull", "mouette"), ("a ginger cat", "chat")),
 "suisse": ("a Swiss alpine herdsman in a red-embroidered jacket, yellow leather braces and cap carrying a long alphorn",
            "a Swiss woman in a black bodice and white blouse dress carrying a basket of cheese",
            ("a brown Swiss cow wearing a large bell", "chien"), ("an alpine chough", "pigeon"), ("a Saint Bernard dog with a barrel", "chien")),
 "tchequie": ("a Czech man in a check shirt and cap carrying a wooden marionette puppet",
              "a Czech woman in a folk embroidered skirt carrying a tray of trdelník pastries",
              ("a Czech wolfdog, grey", "chien"), ("a white stork", "mouette"), ("a black cat", "chat")),
 "turquie": ("a Turkish street vendor in a vest and cap carrying a tray of simit sesame bread rings on his head",
             "a Turkish woman in a long coat and colorful headscarf carrying a tulip-shaped tea glass tray",
             ("a fluffy white Turkish Van cat walking", "chat"), ("a yellow-legged gull", "mouette"), ("an Anatolian shepherd dog", "chien")),
 "ukraine": ("a Ukrainian man in an embroidered vyshyvanka shirt and wide trousers carrying a loaf of korovai bread",
             "a Ukrainian woman in an embroidered vyshyvanka blouse and flower wreath with ribbons carrying a bunch of sunflowers",
             ("a white stork", "mouette"), ("a barn swallow", "pigeon"), ("a grey tabby cat", "chat")),
 "algerie": ("an Algerian man in a white gandoura robe and chechia hat carrying a tray of mint tea",
             "an Algerian woman in a colorful kaftan dress and scarf carrying a basket of dates and oranges",
             ("a Sloughi sighthound, sandy colored", "chien"), ("a feral pigeon", "pigeon"), ("a sandy desert cat", "chat")),
 "benin": ("a Beninese man in a long patterned bomba tunic and kufi hat carrying a talking drum",
           "a Beninese woman in a bright wax-print pagne dress and headwrap carrying a basin of pineapples on her head",
           ("a small West African dwarf goat", "chien"), ("a cattle egret", "mouette"), ("a black-and-white village dog", "chien")),
 "burkina_faso": ("a Burkinabe man in a Faso Dan Fani striped cotton tunic and cap pushing a bicycle",
                  "a Burkinabe woman in a colorful pagne and headwrap carrying a calabash of shea on her head",
                  ("a grey donkey", "chien"), ("a guineafowl with spotted plumage", "pigeon"), ("a small goat", "chien")),
 "cameroun": ("a Cameroonian man in a colorful embroidered toghu tunic carrying a bunch of plantains",
              "a Cameroonian woman in a kaba ngondo wax-print dress and headwrap carrying a basket of mangoes on her head",
              ("a brown West African goat", "chien"), ("an African grey parrot", "pigeon"), ("a lizard, orange-headed agama", "chat")),
 "comores": ("a Comorian man in a white kandu robe and embroidered kofia cap carrying a bundle of vanilla pods",
             "a Comorian woman in a colorful shiromani wrap with yellow msindzano face mask carrying a basket of ylang-ylang flowers",
             ("a brown zebu", "chien"), ("a grey heron", "mouette"), ("a small goat", "chien")),
 "congo": ("a Congolese sapeur man in a colorful tailored suit, bow tie and hat with a cane",
           "a Congolese woman in a bright wax-print liputa dress and headwrap carrying a basket of fish",
           ("a Basenji dog, tan and white", "chien"), ("a pied kingfisher", "pigeon"), ("a small goat", "chien")),
 "cote_d_ivoire": ("an Ivorian man in a kente-patterned shirt and trousers carrying a football",
                   "an Ivorian woman in a bright pagne dress and tall headwrap carrying a basin of cocoa pods on her head",
                   ("a West African goat", "chien"), ("a cattle egret", "mouette"), ("an orange-headed agama lizard", "chat")),
 "djibouti": ("a Djiboutian man in a white shirt and macawi wrap skirt with a cane",
              "a Djiboutian woman in a flowing colorful dirac dress and light shawl carrying a woven basket",
              ("a dromedary camel", "chien"), ("a brown-necked raven", "pigeon"), ("a small goat", "chien")),
 "egypte": ("an Egyptian man in a light galabeya robe and white turban carrying a tray of bread on his head",
            "an Egyptian woman in a long dress and headscarf carrying a bunch of papyrus and a bag",
            ("a dromedary camel", "chien"), ("a hoopoe", "pigeon"), ("a slim Egyptian Mau cat with spots", "chat")),
 "gabon": ("a Gabonese man in a patterned shirt carrying a bunch of bananas",
           "a Gabonese woman in a wax-print dress and headwrap carrying a basket of cassava",
           ("a mandrill monkey with colorful face", "chat"), ("an African grey parrot", "pigeon"), ("a small goat", "chien")),
 "guinee": ("a Guinean man in a long boubou robe and kufi cap carrying a kora harp",
            "a Guinean woman in a bright wax-print dress and headwrap carrying a basket of mangoes on her head",
            ("an N'Dama cow, fawn", "chien"), ("a cattle egret", "mouette"), ("a small goat", "chien")),
 "libye": ("a Libyan man in a white jard wrap and red chechia cap carrying a tea pot",
           "a Libyan woman in a long patterned dress and scarf carrying a basket of dates",
           ("a dromedary camel", "chien"), ("a feral pigeon", "pigeon"), ("a fennec fox with big ears", "chat")),
 "madagascar": ("a Malagasy man in a straw hat and lamba shawl carrying a bundle of vanilla",
                "a Malagasy woman in a white lamba shawl and long dress carrying a basket of rice on her head",
                ("a zebu with a hump", "chien"), ("a Madagascar fody, bright red", "pigeon"), ("a ring-tailed lemur", "chat")),
 "mali": ("a Malian man in a long indigo boubou and turban carrying a djembe drum",
          "a Malian woman in a bogolan mudcloth dress and headwrap carrying a calabash on her head",
          ("a dromedary camel", "chien"), ("a guineafowl", "pigeon"), ("a small goat", "chien")),
 "maurice": ("a Mauritian man in a light shirt and straw hat carrying a ravanne drum",
             "a Mauritian woman in a colorful sega dress carrying a basket of sugarcane and lychees",
             ("a small Javan deer", "chien"), ("a white-tailed tropicbird", "mouette"), ("a giant Aldabra tortoise", "chat")),
 "mauritanie": ("a Mauritanian man in a flowing light-blue boubou robe and turban carrying a tea pot",
                "a Mauritanian woman in a bright melhfa veil wrap carrying a basket of dates",
                ("a dromedary camel", "chien"), ("a brown-necked raven", "pigeon"), ("a fennec fox", "chat")),
 "maroc": ("a Moroccan man in a striped djellaba with pointed hood and yellow babouches carrying a mint tea tray",
           "a Moroccan woman in a colorful kaftan and headscarf carrying a woven basket of oranges",
           ("a small grey donkey with saddlebags", "chien"), ("a white stork", "mouette"), ("a tabby street cat", "chat")),
 "niger": ("a Tuareg man in an indigo tagelmust turban and robe carrying a sword sheath and tea pot",
           "a Nigerien woman in a colorful pagne dress and headwrap carrying a calabash on her head",
           ("a dromedary camel", "chien"), ("a guineafowl", "pigeon"), ("a small goat", "chien")),
 "ouganda": ("an Ugandan man in a white kanzu robe and suit jacket carrying a bunch of matoke bananas",
             "an Ugandan woman in a gomesi dress with puffed shoulders and sash carrying a basket of fruit",
             ("an Ankole cow with huge horns", "chien"), ("a grey crowned crane", "mouette"), ("a vervet monkey", "chat")),
 "republique_centrafricaine": ("a Central African man in a patterned shirt carrying a basket of fish",
                               "a Central African woman in a wax-print dress and headwrap carrying a basin of cassava on her head",
                               ("a forest buffalo calf", "chien"), ("an African grey parrot", "pigeon"), ("a small goat", "chien")),
 "republique_democratique_du_congo": ("a Kinshasa sapeur man in a bright tailored suit, hat and cane",
                                      "a Congolese woman in a wax-print liputa dress and headwrap carrying a basket of fish",
                                      ("an okapi with striped legs", "chien"), ("an African grey parrot", "pigeon"), ("a small goat", "chien")),
 "seychelles": ("a Seychellois fisherman in a light shirt and straw hat carrying a fish on a line",
                "a Seychellois woman in a bright floral dress carrying a coco de mer nut",
                ("a giant Aldabra tortoise", "chat"), ("a fairy tern, pure white", "mouette"), ("a tabby cat", "chat")),
 "tchad": ("a Chadian man in a long white robe and turban carrying a stick",
           "a Chadian woman in a bright wrapped dress and headscarf carrying a calabash of milk on her head",
           ("a dromedary camel", "chien"), ("a guineafowl", "pigeon"), ("a small goat", "chien")),
 "togo": ("a Togolese man in a kente-woven toga carrying a talking drum",
          "a Togolese woman in a bright wax-print dress and headwrap carrying a basin of pineapples on her head",
          ("a West African dwarf goat", "chien"), ("a cattle egret", "mouette"), ("an orange-headed agama lizard", "chat")),
 "tunisie": ("a Tunisian man in a light jebba robe and red chechia hat carrying a jasmine flower behind his ear and a bird cage",
             "a Tunisian woman in a white sefseri veil wrap carrying a basket of oranges",
             ("a small donkey", "chien"), ("a yellow-legged gull", "mouette"), ("a white cat", "chat")),
 "zambie": ("a Zambian man in a chitenge-print shirt carrying a carved wooden stool",
            "a Zambian woman in a chitenge wrap skirt and headwrap carrying a basket of maize on her head",
            ("a young African elephant calf", "chien"), ("an African fish eagle", "mouette"), ("a warthog", "chien")),
 "afghanistan": ("an Afghan man in a perahan tunban, waistcoat and pakol wool cap carrying a naan bread",
                 "an Afghan woman in a long embroidered dress and colorful scarf carrying a basket of pomegranates",
                 ("a long-haired Afghan hound", "chien"), ("a chukar partridge", "pigeon"), ("a fat-tailed sheep", "chien")),
 "bangladesh": ("a Bangladeshi man in a checked lungi and short kurta carrying a basket of jackfruit",
                "a Bangladeshi woman in a bright cotton sari carrying a clay water pot on her hip",
                ("a water buffalo", "chien"), ("an oriental magpie-robin", "pigeon"), ("a white cattle egret", "mouette")),
 "brunei": ("a Bruneian man in a baju melayu outfit with songkok cap carrying a woven basket",
            "a Bruneian woman in a baju kurung and tudong headscarf carrying a tray of kuih cakes",
            ("a proboscis monkey", "chat"), ("a rhinoceros hornbill", "pigeon"), ("a monitor lizard", "chat")),
 "cambodge": ("a Cambodian man in a krama checked scarf, shirt and trousers carrying a bundle of sugar palm",
              "a Cambodian woman in a silk sampot skirt carrying a basket of lotus flowers",
              ("a white zebu ox", "chien"), ("a white egret", "mouette"), ("a long-tailed macaque", "chat")),
 "chine": ("an elderly Chinese man in a Tang-style jacket carrying a bird cage and a folding fan",
           "a Chinese woman in a qipao dress carrying a red paper lantern",
           ("a Pekingese little dog", "chat"), ("a magpie", "pigeon"), ("a giant panda cub", "chat")),
 "coree_du_sud": ("a Korean man in a hanbok with gat black hat carrying a fan",
                  "a Korean woman in a colorful hanbok dress carrying a bojagi-wrapped gift",
                  ("a Jindo dog, white", "chien"), ("a Korean magpie", "pigeon"), ("a tabby cat", "chat")),
 "inde": ("an Indian man in a white kurta pyjama and Nehru cap carrying a glass of chai",
          "an Indian woman in a bright pink-and-gold sari with bangles carrying a brass pot of flowers",
          ("a white sacred cow", "chien"), ("a peacock with long tail", "pigeon"), ("a rhesus macaque", "chat")),
 "indonesie": ("a Balinese man in a white udeng headcloth and sarong carrying a canang offering tray",
               "a Balinese woman in a kebaya and batik sarong carrying a tall fruit offering on her head",
               ("a long-tailed macaque", "chat"), ("a white Bali myna", "pigeon"), ("a Bali dog, tan", "chien")),
 "iran": ("an Iranian man in a shirt, waistcoat and felt cap carrying a rolled Persian carpet",
          "an Iranian woman in a long manteau and floral headscarf carrying a basket of pomegranates",
          ("a Persian cat walking", "chat"), ("a hoopoe", "pigeon"), ("a Persian greyhound saluki", "chien")),
 "japon": ("a Japanese man in a blue yukata and geta sandals carrying a paper fan",
           "a Japanese woman in a floral kimono with obi sash carrying a paper parasol",
           ("a Shiba Inu dog", "chien"), ("a red-crowned crane", "mouette"), ("a Japanese bobtail cat", "chat")),
 "kazakhstan": ("a Kazakh man in an embroidered chapan robe and fur-trimmed hat carrying a dombra lute",
                "a Kazakh woman in an embroidered velvet dress and saukele-style hat carrying a bowl of baursak",
                ("a Kazakh horse", "chien"), ("a golden eagle", "mouette"), ("a Bactrian camel", "chien")),
 "kirghizistan": ("a Kyrgyz man in a white felt kalpak hat and chapan robe carrying a komuz lute",
                  "a Kyrgyz woman in a long dress, velvet vest and headscarf carrying a felt shyrdak rug",
                  ("a yak", "chien"), ("a golden eagle", "mouette"), ("a Kyrgyz taigan sighthound", "chien")),
 "laos": ("a Lao man in a checked shirt and pha khao ma scarf carrying a sticky rice basket",
          "a Lao woman in a woven sinh silk skirt carrying a silver offering bowl",
          ("a water buffalo", "chien"), ("a white egret", "mouette"), ("a small chicken rooster", "pigeon")),
 "malaisie": ("a Malaysian man in a baju melayu and songkok carrying a kite wau bulan",
              "a Malaysian woman in a floral baju kurung and headscarf carrying a tray of satay",
              ("an orangutan baby", "chat"), ("a rhinoceros hornbill", "pigeon"), ("a monitor lizard", "chat")),
 "mongolie": ("a Mongolian herder in a deel robe with sash and pointed hat carrying a horse-head fiddle",
              "a Mongolian woman in a bright silk deel robe carrying a bowl of milk tea",
              ("a small sturdy Mongolian horse", "chien"), ("a golden eagle", "mouette"), ("a Bactrian camel", "chien")),
 "myanmar": ("a Burmese man in a longyi sarong and gaung baung headwrap carrying a lacquer bowl",
             "a Burmese woman with thanaka paste on her cheeks in a longyi carrying a basket on her head",
             ("a white elephant calf", "chien"), ("a sparrow", "pigeon"), ("a Burmese cat", "chat")),
 "nepal": ("a Nepali man in a daura suruwal and colorful dhaka topi cap carrying a bundle of prayer flags",
           "a Nepali woman in a red kurta and shawl carrying a doko basket on her back",
           ("a yak", "chien"), ("a Himalayan monal pheasant, iridescent", "pigeon"), ("a rhesus macaque", "chat")),
 "pakistan": ("a Pakistani man in a shalwar kameez and waistcoat with a Jinnah cap carrying a cricket bat",
              "a Pakistani woman in a bright shalwar kameez with dupatta carrying a tray of mangoes",
              ("a decorated camel", "chien"), ("a rose-ringed parakeet", "pigeon"), ("a goat", "chien")),
 "philippines": ("a Filipino man in a barong tagalog shirt carrying a guitar",
                 "a Filipino woman in a Filipiniana dress with butterfly sleeves carrying a basket of mangoes",
                 ("a carabao water buffalo", "chien"), ("a Philippine eagle", "mouette"), ("a rooster", "pigeon")),
 "singapour": ("a Singaporean office worker in a short-sleeve shirt carrying a coffee and a durian",
               "a Singaporean woman in a sarong kebaya carrying a tiffin carrier",
               ("an otter", "chat"), ("a Javan myna", "pigeon"), ("a Singapura cat, small and ticked", "chat")),
 "taiwan": ("a Taiwanese man in a polo shirt and cap carrying a bubble tea and a paper lantern",
            "a Taiwanese woman in a qipao-style top carrying a basket of pineapple cakes",
            ("a Formosan mountain dog, black", "chien"), ("a Taiwan blue magpie", "pigeon"), ("a Formosan macaque", "chat")),
 "turkmenistan": ("a Turkmen man in a tall white telpek sheepskin hat and red striped robe carrying a dutar lute",
                  "a Turkmen woman in a long red velvet dress and headscarf carrying a carpet",
                  ("an Akhal-Teke golden horse", "chien"), ("a hoopoe", "pigeon"), ("a Bactrian camel", "chien")),
 "vietnam": ("a Vietnamese man in a conical non la hat carrying a bamboo shoulder pole with baskets",
             "a Vietnamese woman in a white ao dai and non la hat pushing a bicycle with lotus flowers in its basket",
             ("a water buffalo", "chien"), ("a white egret", "mouette"), ("a pot-bellied pig", "chien")),
 "argentine": ("an Argentine gaucho in a wide beret, poncho and bombacha trousers carrying a mate gourd",
               "an Argentine tango dancer woman in a red dress carrying a fan",
               ("a criollo horse", "chien"), ("a rufous hornero bird", "pigeon"), ("a Dogo Argentino white dog", "chien")),
 "bolivie": ("a Bolivian man in a woven chullo hat and poncho carrying a charango",
             "an Aymara woman in a bowler hat, layered pollera skirt and colorful aguayo shawl carrying a bundle on her back",
             ("a llama with colorful tassels", "chien"), ("an Andean condor", "mouette"), ("an alpaca", "chien")),
 "canada": ("a Canadian man in a red plaid lumberjack shirt and toque carrying a maple syrup jug",
            "a Canadian woman in a parka and scarf carrying a hockey stick",
            ("a moose", "chien"), ("a Canada goose", "mouette"), ("a raccoon", "chat")),
 "chili": ("a Chilean huaso in a flat-brimmed hat and colorful chamanto poncho carrying a basket of empanadas",
           "a Chilean woman in a floral cueca dress with a white handkerchief",
           ("a guanaco", "chien"), ("an Andean condor", "mouette"), ("a stray dog with bandana", "chien")),
 "colombie": ("a Colombian coffee farmer in a sombrero vueltiao and white shirt carrying a coffee sack",
              "a Colombian palenquera woman in a bright dress carrying a bowl of tropical fruit on her head",
              ("a donkey", "chien"), ("a scarlet macaw", "pigeon"), ("an iguana", "chat")),
 "costa_rica": ("a Costa Rican man in a straw hat and shirt carrying a bunch of bananas",
                "a Costa Rican woman in a full colorful folk skirt carrying a basket of coffee cherries",
                ("a two-toed sloth walking slowly", "chat"), ("a keel-billed toucan", "pigeon"), ("a white-nosed coati", "chat")),
 "cuba": ("a Cuban man in a guayabera shirt, panama hat carrying a cigar box and a guitar",
          "a Cuban woman in a bright ruffled rumba dress and headwrap carrying a basket of flowers",
          ("a Havanese little dog", "chat"), ("a brown pelican", "mouette"), ("a rooster", "pigeon")),
 "equateur": ("an Ecuadorian man in a panama straw hat and poncho carrying a basket",
              "an Otavalo woman in an embroidered white blouse, dark wrap skirt and gold beads carrying a bundle of woven textiles",
              ("a llama", "chien"), ("a blue-footed booby", "mouette"), ("a Galápagos tortoise", "chat")),
 "etats_unis": ("an American man in a baseball cap, jeans and sneakers carrying a hot dog",
                "an American woman jogger in a hoodie carrying a coffee cup",
                ("a golden retriever", "chien"), ("a bald eagle", "mouette"), ("a grey squirrel", "chat")),
 "guatemala": ("a Guatemalan man in a straw hat and woven shirt carrying a marimba mallet",
               "a Maya woman in a huipil embroidered blouse and corte wrap skirt carrying a basket on her head",
               ("a donkey", "chien"), ("a quetzal with long green tail", "pigeon"), ("a stray dog", "chien")),
 "haiti": ("a Haitian man in a straw hat and colorful shirt carrying a painted tap-tap toy",
           "a Haitian woman in a bright madras dress and headwrap carrying a basket of mangoes on her head",
           ("a donkey with baskets", "chien"), ("a Hispaniolan trogon", "pigeon"), ("a rooster", "pigeon")),
 "mexique": ("a Mexican mariachi man in a charro suit and wide sombrero carrying a guitar",
             "a Mexican woman in an embroidered huipil blouse and flowing skirt carrying a basket of flowers",
             ("a Chihuahua little dog", "chat"), ("a golden eagle", "mouette"), ("a green iguana", "chat")),
 "paraguay": ("a Paraguayan man in a white ao po'i shirt and straw hat carrying a guampa of tereré",
              "a Paraguayan woman in a white embroidered dress carrying a basket of chipa bread",
              ("a capybara", "chien"), ("a toco toucan", "pigeon"), ("a coati", "chat")),
 "perou": ("a Peruvian man in a chullo hat and red poncho carrying a pan flute",
           "a Quechua woman in a montera hat, bright layered skirt and manta shawl carrying a baby lamb",
           ("an alpaca", "chien"), ("an Andean condor", "mouette"), ("a llama", "chien")),
 "republique_dominicaine": ("a Dominican man in a guayabera shirt and straw hat carrying a güira",
                            "a Dominican woman in a bright ruffled dress carrying a basket of plantains",
                            ("a donkey", "chien"), ("a palmchat bird", "pigeon"), ("a rooster", "pigeon")),
 "uruguay": ("an Uruguayan gaucho in a beret and poncho carrying a mate gourd and thermos",
             "an Uruguayan woman in a light dress carrying a candombe drum",
             ("a criollo horse", "chien"), ("a southern lapwing", "pigeon"), ("a stray dog", "chien")),
 "venezuela": ("a Venezuelan llanero man in a straw hat and liqui liqui suit carrying a cuatro guitar",
               "a Venezuelan woman in a floral dress carrying a basket of arepas",
               ("a capybara", "chien"), ("a scarlet ibis", "mouette"), ("a stray dog", "chien")),
 "australie": ("an Australian man in an Akubra hat, shorts and boots carrying a surfboard",
               "an Australian woman in a sundress and sunhat carrying a picnic basket",
               ("a kangaroo hopping", "chien"), ("a sulphur-crested cockatoo", "pigeon"), ("a koala", "chat")),
 "nouvelle_caledonie": ("a Kanak man in a light shirt and sulu wrap carrying a carved wooden spear",
                        "a Kanak woman in a colorful mission robe dress carrying a basket of yams",
                        ("a rusa deer", "chien"), ("a kagu, grey crested bird", "pigeon"), ("a crested gecko", "chat")),
 "nouvelle_zelande": ("a New Zealand farmer in a black singlet, shorts and gumboots carrying a rugby ball",
                      "a Māori woman in a woven flax piupiu skirt and a pounamu necklace carrying a poi ball",
                      ("a white sheep", "chien"), ("a kiwi bird", "pigeon"), ("a sheepdog border collie", "chien")),
 "tahiti": ("a Tahitian man in a pāreu wrap and flower crown carrying a ukulele",
            "a Tahitian woman in a floral pāreu and tiare flower crown carrying a basket of fruit",
            ("a small Polynesian pig", "chien"), ("a white fairy tern", "mouette"), ("a rooster", "pigeon")),
 "vanuatu": ("a Ni-Vanuatu man in a shirt and lavalava wrap carrying a bunch of bananas",
             "a Ni-Vanuatu woman in a bright island dress carrying a woven pandanus basket",
             ("a pig with curled tail", "chien"), ("a Pacific swallow", "pigeon"), ("a coconut crab", "chat")),
 "wallis_et_futuna": ("a Wallisian man in a lavalava wrap and flower garland carrying a kava bowl",
                      "a Wallisian woman in a bright island dress and flower crown carrying a tapa cloth",
                      ("a pig", "chien"), ("a white fairy tern", "mouette"), ("a rooster", "pigeon")),
 "bresil": ("a Brazilian man in board shorts and a football shirt carrying a football",
            "a Brazilian woman in a bright summer dress carrying a coconut with a straw",
            ("a capybara", "chien"), ("a toco toucan", "pigeon"), ("a marmoset monkey", "chat")),
 "israel": ("an Israeli man in a linen shirt and sandals carrying a falafel pita and a bag",
            "an Israeli woman in a summer dress and sunhat carrying a basket of oranges",
            ("a Canaan dog, sandy", "chien"), ("a hoopoe", "pigeon"), ("a tabby cat", "chat")),
 "liban": ("a Lebanese man in a linen shirt carrying a tray of manakish",
           "a Lebanese woman in an elegant summer dress carrying a basket of figs",
           ("a goat", "chien"), ("a hooded crow", "pigeon"), ("a tabby cat", "chat")),
}

EXISTANTS = {
    "france": ["vieux_baguette", "dame_panier", "chat", "pigeon", "oiseau_vol", "chat_assis", "pigeon_2"],
    "senegal": ["dame_dakar", "homme_dakar", "chevre_dakar"],
    "thailande": ["moine_bangkok", "marchande_bangkok", "singe_bangkok"],
}
REPRIS = {
    "senegal": {"homme": "homme_dakar", "femme": "dame_dakar", "animal": "chevre_dakar"},
    "thailande": {"homme": "moine_bangkok", "femme": "marchande_bangkok", "animal": "singe_bangkok"},
}
# France n'est pas dans D : le village canon couvre tout.
D.setdefault("france", None)
D["senegal"] = ("a Senegalese man in a flowing grand boubou and kufi cap", "a Senegalese woman in a wax-print boubou carrying mangoes",
                ("a West African spotted goat", "chien"), ("a pied crow", "pigeon"), ("a small goat", "chien"))
D["thailande"] = ("a Thai Buddhist monk in a saffron robe", "a Thai market woman with a bamboo shoulder pole",
                  ("a golden-brown macaque", "chat"), ("a white egret", "mouette"), ("a Thai ridgeback dog", "chien"))


def nettoyer(t):
    return " ".join(t.split())


def sans_article(t):
    for a in ("a ", "an ", "the "):
        if t.startswith(a):
            return t[len(a):]
    return t


def personne(desc, genre, pays):
    qui = "man" if genre == "homme" else "woman"
    d = nettoyer(desc)
    base = (f"Replace the {qui} in Picture 1 with {d} (from {pays}), mid-stride walking to the RIGHT "
            f"(one leg forward, one leg back, full body head-to-feet and everything carried fully inside frame). "
            f"{RESPECT} " + STYLE)
    wan = ("Smooth crisp HD 2D comic cel-shaded walking cycle animation IN PLACE (treadmill walk, stays centered in frame). "
           f"Pure side-profile view facing RIGHT of {d}. Smooth continuous natural alternating walking steps, "
           "clothes swaying gently, carried items steady. " + FOND)
    return {"ref": REF[genre], "base": base, "wan": wan}


def quadrupede(desc, gabarit, verbe="trotting"):
    d = nettoyer(desc)
    base = (f"Replace the animal in Picture 1 with {d}, cute and lively, in pure side-profile facing RIGHT, "
            f"{verbe} with legs mid-stride. " + STYLE)
    wan = (f"Smooth crisp HD 2D comic cel-shaded {verbe} cycle animation IN PLACE (stays centered in frame). "
           f"Pure side-profile view facing RIGHT of {d} moving in a smooth natural gait, limbs cycling smoothly. " + FOND)
    return {"ref": REF[gabarit], "base": base, "wan": wan}


def oiseau(desc, gabarit):
    d = nettoyer(desc)
    marche = {
        "ref": REF[gabarit],
        "base": f"Replace the bird in Picture 1 with {d} in pure side-profile facing RIGHT, stepping forward mid-walk. " + STYLE,
        "wan": ("Smooth crisp HD 2D comic cel-shaded walking cycle animation IN PLACE (stays centered in frame). "
                f"Pure side-profile view facing RIGHT of {d} walking with quick alternating steps and a gentle head bob. " + FOND),
    }
    picore = {"depuis": "oiseau",
              "base": (f"Keep the EXACT same {sans_article(d)} from Picture 1, same colors, scale and comic ink style. Show it in pure "
                       "side-profile facing RIGHT leaning its head and beak DOWNWARD pecking at the ground. " + STYLE)}
    vol = {
        "ref": REF[gabarit],
        "base": (f"Redraw this bird as {d} IN MID-AIR FLIGHT in pure side-profile facing RIGHT, wings spread wide UPWARD "
                 "at the top of a wingbeat, feet tucked under its tail. " + STYLE),
        "wan": ("Smooth crisp HD 2D comic cel-shaded flying cycle animation IN PLACE (stays centered in frame). "
                f"Pure side-profile view facing RIGHT of {d} flying smoothly, full rhythmic wing downstrokes and upstrokes. "
                "Static camera, centered, plain flat solid magenta #FF00FF background, no shadow."),
    }
    return marche, picore, vol


def bord(desc, gabarit):
    d = nettoyer(desc)
    marche = quadrupede(d, gabarit, "walking")
    repos = {"depuis": "bord",
             "base": (f"Keep the EXACT same {sans_article(d)} from Picture 1, same colors, scale and comic ink style. Show it calmly "
                      "RESTING (sitting or lying, whatever is natural for this animal) in pure side-profile facing RIGHT. "
                      "Anatomically correct: exactly ONE tail. If it has a tail, the tail from Picture 1 is now LOWERED and "
                      "wrapped along its body: NO raised tail, never a second tail. Four legs, one head. " + STYLE)}
    return marche, repos


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--md", action="store_true")
    a = ap.parse_args()
    pays = json.load(open(DATA_JSON, encoding="utf-8"))["countries"]
    # terrains spéciaux (tools/gen_speciaux.py) : même traitement, numéros 116...
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
    from gen_speciaux import TERRAINS
    for t in TERRAINS:
        pays = pays + [{"num": t["num"], "slug": t["slug"], "nom": t["nom"]}]
        D[t["slug"]] = t["ambiance"]
    out, manque = [], []
    for c in pays:
        slug = c["slug"]
        ent = {"num": c["num"], "slug": slug, "nom": c["nom"], "existant": EXISTANTS.get(slug, [])}
        t = D.get(slug)
        if t is None:
            if slug != "france":
                manque.append(slug)
            ent["sujets"] = {}
            out.append(ent)
            continue
        h, f, (an, ga), (oi, go), (bo, gb) = t
        o_marche, o_picore, o_vol = oiseau(oi, go)
        b_marche, b_repos = bord(bo, gb)
        ent["sujets"] = {
            "homme": personne(h, "homme", c["nom"]),
            "femme": personne(f, "femme", c["nom"]),
            "animal": quadrupede(an, ga) if ga in ("chien", "chat") else oiseau(an, ga)[0],
            "oiseau": o_marche, "oiseau_2": o_picore, "oiseau_vol": o_vol,
            "bord": b_marche, "bord_repos": b_repos,
        }
        # Passants déjà produits (Dakar, Bangkok) : le générateur les reprend tels quels.
        for cle, spr in REPRIS.get(slug, {}).items():
            ent["sujets"][cle] = {"existant": spr}
        out.append(ent)
    if manque:
        raise SystemExit(f"pays sans description : {manque}")
    os.makedirs(os.path.dirname(OUT_JSON), exist_ok=True)
    json.dump({"style": STYLE, "pays": out}, open(OUT_JSON, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    n = sum(len(e["sujets"]) for e in out)
    nw = sum(1 for e in out for s in e["sujets"].values() if "wan" in s)
    print(f"{len(out)} pays, {n} images de base, {nw} cycles Wan -> {os.path.relpath(OUT_JSON, REPO)}")
    if a.md:
        os.makedirs(os.path.dirname(OUT_MD), exist_ok=True)
        with open(OUT_MD, "w", encoding="utf-8") as fh:
            fh.write("# Ambiance des 115 pays : sujets à générer\n\n| # | Pays | Homme | Femme | Animal (fond) | Oiseau | Bord du terrain |\n|---|---|---|---|---|---|---|\n")
            for c in pays:
                t = D.get(c["slug"])
                if not t:
                    fh.write(f"| {c['num']} | {c['nom']} | *village canon* | | | | |\n")
                    continue
                h, f, (an, _), (oi, _), (bo, _) = t
                fh.write(f"| {c['num']} | {c['nom']} | {nettoyer(h)} | {nettoyer(f)} | {nettoyer(an)} | {nettoyer(oi)} | {nettoyer(bo)} |\n")
        print("->", os.path.relpath(OUT_MD, REPO))


if __name__ == "__main__":
    main()
