# Serveur WebSocket Multijoueur — Neo Pétanque HD

Ce Cloudflare Worker (avec Durable Object `OnlineHub`) gère :
- **Matchmaking rapide** (file d'attente instantanée)
- **Salons privés** par code à 4 caractères et lien d'invitation (`?room=ABCD`)
- **Salons publics** listés en direct
- **Relais 100 % WebSocket (`wss://`)** compatible PC, Mobile, Xbox Edge et LG Smart TV webOS
- **Synchronisation déterministe par coup** (0 ms de lag sur la jauge) + emotes + revanche

## Déploiement en 2 commandes (gratuit sur Cloudflare Workers)

```bash
cd server/cloudflare
npx wrangler login
npx wrangler deploy
```

Wrangler affiche ton URL publique, par exemple :
`https://neopetanque-online.<ton-compte>.workers.dev`

Renseigne ensuite `wss://neopetanque-online.<ton-compte>.workers.dev/ws` dans `DEFAULT_PROD_WS_URL` au début de `web/online.js` (ou teste directement en ajoutant `?ws=wss://...` à l'URL GitHub Pages).

## Test en local (sans compte Cloudflare)

Depuis la racine du dépôt :

```bash
python3 server/dev_ws_server.py
```

Le serveur local écoute sur `ws://localhost:8787/ws` et est détecté automatiquement dès que le jeu est ouvert depuis `http://localhost:...`.
