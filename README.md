\# GameLookup API



Une API REST publique et gratuite qui retourne toutes les informations sur un jeu vidéo en utilisant uniquement son nom.



\## 🚀 Fonctionnalités



\- \*\*Recherche unifiée\*\* : Un seul endpoint pour obtenir toutes les infos d'un jeu

\- \*\*Sources multiples\*\* : RAWG API, CheapShark, Steam Store API

\- \*\*Cache intelligent\*\* : SQLite avec TTL de 1 heure pour limiter les requêtes externes

\- \*\*Rate limiting\*\* : Protection contre les abus

\- \*\*Documentation interactive\*\* : Swagger UI automatique

\- \*\*Déploiement gratuit\*\* : Railway, Render ou serveur local



\## 📋 Données disponibles



\### Informations générales

\- Nom, description, date de sortie

\- Développeur, éditeur

\- Genres, tags, catégories

\- Notes (Metacritic, RAWG)

\- Images (cover, screenshots)



\### Prix et disponibilité

\- Prix sur Steam, Epic Games Store, GOG

\- Prix normaux vs prix soldés

\- Pourcentage de réduction

\- Meilleur prix historique



\### Détails techniques

\- Configuration système requise

\- Plateformes supportées

\- Steam App ID



\## 🛠️ Installation locale



\### Prérequis

\- Python 3.11+

\- pip



\### Étapes



1\. \*\*Cloner le projet\*\*

```bash

git clone <votre-repo>

cd gamelookup-api

```



2\. \*\*Installer les dépendances\*\*

```bash

pip install -r requirements.txt

```



3\. \*\*Configurer les variables d'environnement (optionnel)\*\*



Créer un fichier `.env` :

```env

RAWG\_API\_KEY=votre\_cle\_rawg\_ici

ENVIRONMENT=development

DEBUG=true

```



Pour obtenir une clé RAWG gratuite : https://rawg.io/apidocs



\*\*Note\*\* : Si aucune clé n'est fournie, une clé de démo sera utilisée automatiquement.



4\. \*\*Lancer l'API\*\*

```bash

uvicorn main:app --reload

```



L'API sera accessible sur `http://localhost:8000`



\## 📖 Documentation interactive



Une fois l'API lancée, accédez à :

\- \*\*Swagger UI\*\* : http://localhost:8000/docs

\- \*\*ReDoc\*\* : http://localhost:8000/redoc



\## 🔌 Endpoints



\### `GET /api/game/{game\_name}`



Récupère toutes les informations d'un jeu par son nom.



\#### Paramètres



| Paramètre | Type | Requis | Description |

|-----------|------|--------|-------------|

| `game\_name` | string | Oui | Nom du jeu (path parameter) |



\#### Exemple de requête



```bash

curl -X GET "http://localhost:8000/api/game/The%20Witcher%203" \\

&#x20; -H "accept: application/json"

```



\#### Exemple de réponse (200 OK)



```json

{

&#x20; "success": true,

&#x20; "data": {

&#x20;   "name": "The Witcher 3: Wild Hunt",

&#x20;   "slug": "the-witcher-3-wild-hunt",

&#x20;   "description": "The Witcher 3: Wild Hunt is an action role-playing game...",

&#x20;   "release\_date": "2015-05-19",

&#x20;   "metacritic\_rating": 92,

&#x20;   "rawg\_rating": 4.66,

&#x20;   "rawg\_ratings\_count": 15234,

&#x20;   "genres": \["Action", "RPG"],

&#x20;   "platforms": \["PC", "PlayStation 4", "Xbox One", "Nintendo Switch"],

&#x20;   "developers": \["CD PROJEKT RED"],

&#x20;   "publishers": \["CD PROJEKT RED"],

&#x20;   "tags": \["RPG", "Open World", "Story Rich", "Fantasy"],

&#x20;   "cover\_image": "https://media.rawg.io/media/games/618/618c2031a07bbff6b4f611f10b6bcdbc.jpg",

&#x20;   "screenshots": \[

&#x20;     "https://media.rawg.io/media/screenshots/...",

&#x20;     "https://media.rawg.io/media/screenshots/..."

&#x20;   ],

&#x20;   "pricing": {

&#x20;     "steam": {

&#x20;       "appid": "292030",

&#x20;       "current\_price\_usd": 39.99,

&#x20;       "current\_price\_cad": 53.99,

&#x20;       "on\_sale": false,

&#x20;       "discount\_percent": 0

&#x20;     },

&#x20;     "epic": {

&#x20;       "current\_price": 39.99,

&#x20;       "normal\_price": 39.99,

&#x20;       "on\_sale": false,

&#x20;       "discount\_percent": 0

&#x20;     },

&#x20;     "gog": {

&#x20;       "current\_price": 39.99,

&#x20;       "normal\_price": 39.99,

&#x20;       "on\_sale": false,

&#x20;       "discount\_percent": 0

&#x20;     },

&#x20;     "best\_deal": {

&#x20;       "store": "Steam",

&#x20;       "price": 39.99,

&#x20;       "discount": 0,

&#x20;       "historical\_low": 9.99

&#x20;     }

&#x20;   },

&#x20;   "system\_requirements": {

&#x20;     "minimum": {

&#x20;       "os": "64-bit Windows 7, 64-bit Windows 8 (8.1)",

&#x20;       "processor": "Intel CPU Core i5-2500K 3.3GHz / AMD A10-5800K",

&#x20;       "memory": "6 GB RAM",

&#x20;       "graphics": "Nvidia GPU GeForce GTX 660 / AMD Radeon HD 7870",

&#x20;       "storage": "40 GB available space"

&#x20;     },

&#x20;     "recommended": {

&#x20;       "os": "64-bit Windows 10",

&#x20;       "processor": "Intel Core i7-3770 3.4 GHz / AMD FX-8350 4 GHz",

&#x20;       "memory": "8 GB RAM",

&#x20;       "graphics": "Nvidia GTX 770 / AMD Radeon R9 290",

&#x20;       "storage": "40 GB available space"

&#x20;     }

&#x20;   },

&#x20;   "website": "https://thewitcher.com",

&#x20;   "cached": false,

&#x20;   "cache\_expires\_at": "2024-03-22T15:30:00Z"

&#x20; },

&#x20; "timestamp": "2024-03-22T14:30:00Z"

}

```



\#### Réponse en cas d'erreur (404 Not Found)



```json

{

&#x20; "success": false,

&#x20; "error": {

&#x20;   "code": "GAME\_NOT\_FOUND",

&#x20;   "message": "Aucun jeu trouvé avec le nom 'JeuInexistant'"

&#x20; },

&#x20; "timestamp": "2024-03-22T14:30:00Z"

}

```



\### `GET /api/health`



Vérifier l'état de santé de l'API.



\#### Exemple de requête



```bash

curl -X GET "http://localhost:8000/api/health" \\

&#x20; -H "accept: application/json"

```



\#### Réponse (200 OK)



```json

{

&#x20; "status": "healthy",

&#x20; "version": "1.0.0",

&#x20; "database": "connected",

&#x20; "cache\_entries": 42,

&#x20; "uptime\_seconds": 3600

}

```



\### `GET /api/stats`



Obtenir des statistiques sur l'utilisation de l'API.



\#### Exemple de requête



```bash

curl -X GET "http://localhost:8000/api/stats" \\

&#x20; -H "accept: application/json"

```



\#### Réponse (200 OK)



```json

{

&#x20; "total\_requests": 1523,

&#x20; "cache\_hits": 987,

&#x20; "cache\_misses": 536,

&#x20; "cache\_hit\_rate": 64.8,

&#x20; "total\_games\_cached": 312,

&#x20; "active\_cache\_entries": 156,

&#x20; "expired\_cache\_entries": 156

}

```



\### `DELETE /api/cache/clear`



Vider tout le cache (nécessite authentification en production).



\#### Exemple de requête



```bash

curl -X DELETE "http://localhost:8000/api/cache/clear" \\

&#x20; -H "accept: application/json"

```



\#### Réponse (200 OK)



```json

{

&#x20; "success": true,

&#x20; "message": "Cache vidé avec succès",

&#x20; "entries\_deleted": 312

}

```



\## 🚢 Déploiement sur Railway



\### Méthode 1 : Via GitHub (recommandée)



1\. \*\*Pusher le code sur GitHub\*\*

```bash

git init

git add .

git commit -m "Initial commit"

git remote add origin <votre-repo-github>

git push -u origin main

```



2\. \*\*Créer un compte Railway\*\* : https://railway.app



3\. \*\*Nouveau projet\*\*

&#x20;  - Cliquer sur "New Project"

&#x20;  - Sélectionner "Deploy from GitHub repo"

&#x20;  - Autoriser Railway à accéder à votre repo

&#x20;  - Sélectionner le repository



4\. \*\*Configuration automatique\*\*

&#x20;  - Railway détecte automatiquement le `requirements.txt`

&#x20;  - Build et déploiement automatiques



5\. \*\*Ajouter les variables d'environnement\*\* (optionnel)

&#x20;  - Dans le dashboard Railway → Variables

&#x20;  - Ajouter `RAWG\_API\_KEY` avec votre clé RAWG



6\. \*\*Générer un domaine public\*\*

&#x20;  - Settings → Generate Domain

&#x20;  - Votre API sera accessible sur `https://votre-app.up.railway.app`



\### Méthode 2 : Via Railway CLI



```bash

\# Installer Railway CLI

npm i -g @railway/cli



\# Login

railway login



\# Initialiser le projet

railway init



\# Déployer

railway up



\# Ajouter une variable d'environnement

railway variables set RAWG\_API\_KEY=votre\_cle\_ici



\# Obtenir l'URL publique

railway domain

```



\## 🚢 Déploiement sur Render



1\. \*\*Créer un compte Render\*\* : https://render.com



2\. \*\*Nouveau Web Service\*\*

&#x20;  - Dashboard → New → Web Service

&#x20;  - Connecter votre repo GitHub



3\. \*\*Configuration\*\*

&#x20;  - \*\*Name\*\* : gamelookup-api

&#x20;  - \*\*Environment\*\* : Python 3

&#x20;  - \*\*Build Command\*\* : `pip install -r requirements.txt`

&#x20;  - \*\*Start Command\*\* : `uvicorn main:app --host 0.0.0.0 --port $PORT`



4\. \*\*Variables d'environnement\*\* (optionnel)

&#x20;  - Ajouter `RAWG\_API\_KEY`



5\. \*\*Déployer\*\*

&#x20;  - Cliquer sur "Create Web Service"

&#x20;  - L'API sera accessible sur `https://votre-app.onrender.com`



\## 🔒 Rate Limiting



L'API implémente un rate limiting pour éviter les abus :



\- \*\*60 requêtes par minute\*\* par IP

\- En cas de dépassement : HTTP 429 (Too Many Requests)



```json

{

&#x20; "success": false,

&#x20; "error": {

&#x20;   "code": "RATE\_LIMIT\_EXCEEDED",

&#x20;   "message": "Trop de requêtes. Limite : 60 requêtes par minute.",

&#x20;   "retry\_after": 45

&#x20; },

&#x20; "timestamp": "2024-03-22T14:30:00Z"

}

```



\## 💾 Cache



\- \*\*Durée\*\* : 1 heure par jeu

\- \*\*Stockage\*\* : SQLite

\- \*\*Invalidation\*\* : Automatique après expiration

\- \*\*Nettoyage\*\* : Automatique toutes les 6 heures



\## 🧪 Tests



\### Exemples de jeux à tester



```bash

\# Jeux populaires

curl "http://localhost:8000/api/game/Elden%20Ring"

curl "http://localhost:8000/api/game/Cyberpunk%202077"

curl "http://localhost:8000/api/game/God%20of%20War"

curl "http://localhost:8000/api/game/Red%20Dead%20Redemption%202"



\# Jeux indépendants

curl "http://localhost:8000/api/game/Hades"

curl "http://localhost:8000/api/game/Celeste"

curl "http://localhost:8000/api/game/Hollow%20Knight"



\# Jeux avec caractères spéciaux

curl "http://localhost:8000/api/game/Portal%202"

curl "http://localhost:8000/api/game/Half-Life%202"

```



\## 📊 Structure des données



\### Codes d'erreur



| Code | Description |

|------|-------------|

| `GAME\_NOT\_FOUND` | Aucun jeu trouvé avec ce nom |

| `RATE\_LIMIT\_EXCEEDED` | Limite de requêtes dépassée |

| `EXTERNAL\_API\_ERROR` | Erreur lors de l'appel à une API externe |

| `VALIDATION\_ERROR` | Données invalides fournies |

| `INTERNAL\_ERROR` | Erreur serveur interne |



\### Plateformes supportées



\- PC (Windows, macOS, Linux)

\- PlayStation (PS4, PS5)

\- Xbox (Xbox One, Xbox Series X/S)

\- Nintendo Switch

\- Mobile (iOS, Android)



\## 🤝 Contribution



Les contributions sont les bienvenues ! Voici comment participer :



1\. Fork le projet

2\. Créer une branche (`git checkout -b feature/AmazingFeature`)

3\. Commit les changements (`git commit -m 'Add AmazingFeature'`)

4\. Push vers la branche (`git push origin feature/AmazingFeature`)

5\. Ouvrir une Pull Request



\## 📝 Licence



Ce projet est sous licence MIT.



\## 🔗 APIs externes utilisées



\- \*\*RAWG\*\* : https://rawg.io/apidocs (clé gratuite requise)

\- \*\*CheapShark\*\* : https://apidocs.cheapshark.com (gratuit, sans clé)

\- \*\*Steam Store\*\* : https://steamapi.xpaw.me (gratuit, sans clé)



\## 💡 Limitations



\- \*\*RAWG API\*\* : 20,000 requêtes/mois (gratuit)

\- \*\*Cache\*\* : Réduit considérablement les appels externes

\- \*\*Rate limiting\*\* : 60 req/min pour protéger l'infrastructure



\## 📞 Support



Pour toute question ou problème :

\- Ouvrir une issue sur GitHub

\- Consulter la documentation interactive : `/docs`



\## 🗺️ Roadmap



\- \[ ] Support de SteamGridDB pour plus d'images

\- \[ ] Intégration IGDB pour notes supplémentaires

\- \[ ] Système de favoris utilisateur

\- \[ ] Webhooks pour notifications de prix

\- \[ ] Export CSV/JSON des données

\- \[ ] GraphQL endpoint



\---



\*\*Note\*\* : Cette API est conçue pour un usage éducatif et personnel. Respectez les conditions d'utilisation des APIs externes.

