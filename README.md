# Bakko API

Backend dédié de Bakko : **Django 5.2 + Django REST Framework + PostgreSQL**.
Il reprend les règles des migrations Supabase de `bakko-app` (tickets à 10 F, reprise FIFO, scan hors connexion, masquage de la facturation) et les sert en JSON à la PWA.

## Démarrer

Prérequis : Python 3.12+ (testé en 3.14), Docker.

```bash
cd bakko-api
python -m venv .venv
# Windows : .venv\Scripts\activate    ·    macOS/Linux : source .venv/bin/activate
pip install -r requirements-dev.txt

cp .env.example .env          # puis remplace DJANGO_SECRET_KEY et JWT_SIGNING_KEY
docker compose up -d          # PostgreSQL 17 sur 127.0.0.1:5435
python manage.py migrate
python manage.py seed_dev     # 2 boutiques de test (DEBUG uniquement)
python manage.py runserver 127.0.0.1:8000
```

Générer les secrets : `python -c "import secrets; print(secrets.token_urlsafe(50))"`, une valeur pour chaque clé.

### Tests

```bash
python -m pytest              # les tests utilisent la base de DATABASE_URL (Django crée test_bakko)
```

| Fichier | Ce qu'il prouve |
| --- | --- |
| `tests/test_billing.py` | 247 vecteurs générés **depuis le TypeScript de la PWA** (`scripts/gen_split_vectors.mjs`) : même résultat, au franc et au ticket près. Plus un test qui relance Node sur `bakko-app` s'il est présent |
| `tests/test_fifo.py` | Reprise du plus ancien au plus récent, **arrêt au premier achat bloquant** (un achat plus récent et abordable attend quand même) ; même règle pour la remise d'une commande |
| `tests/test_scans.py` | **Double envoi du même `client_uuid`** : une seule ligne, même réponse (201 puis 200) ; rejet au-delà de 72 h ; horloge future ramenée à `now()` ; montants en entiers stricts |
| `tests/test_privacy.py` | **Aucune réponse client** (scan, portefeuille, commandes, profil, export, notifications) ne contient `platform_fee`, `cashback_gross` ou `tickets_deducted` |
| `tests/test_security.py` | 404 neutres, en-têtes de sécurité, CORS, OTP à usage unique, plafond d'essais, rotation des refresh, limites anti-abus |
| `tests/test_startup_security.py` | Refus de démarrer en production (vrai chargement de `settings.py`) : OTP de test, clés courtes, d'exemple ou identiques ; mêmes erreurs dans `check --deploy` ; plafond SMS du jour (429, aucun SMS, alerte unique, remise à zéro le lendemain) |
| `tests/test_payouts_and_account.py` | Stratégies de retrait, refus = remboursement, suppression de compte |
| `tests/test_order_location.py` | Position de livraison : validation (bornes, précision), visible du client et de SA boutique seulement, masquée à la boutique après remise/annulation, purge à 30 jours, effacement avec le compte |

Si la PWA change son calcul : `node scripts/gen_split_vectors.mjs ../bakko-app/src/services/ticketService.ts`, puis relance les tests.

## Règles métier (identiques à la base Supabase)

- **1 ticket = 10 F**, montants en `int` partout : validation stricte (`2500.0` et `"2500"` sont refusés), aucun float.
- Pour un achat de M F au taux t % :
  - part client = `floor(M × t / 100)`
  - coût = `floor(M × (t + 4) / 100)`
  - tickets = `max(1, ceil(coût / 10))`
  - brut = tickets × 10
  - commission = brut − part client

  C'est exactement `_split` (SQL) et `splitOf` (PWA). La formule courte `ceil(M × (t+4) / 100 / 10)` diffère à la marge (1 001 F à 6 % : 10 tickets ici, 11 avec elle) : on garde la règle de la base.
- Même règle à la **validation d'un scan** et à la **remise d'une commande**.
- Sans tickets suffisants : `suspended_no_tickets`. À chaque recharge validée (et à chaque nouvelle validation), les achats en attente passent **du plus ancien au plus récent**, et la reprise **s'arrête au premier qui ne passe pas**. Un nouvel achat attend tant que la file n'est pas vide.
- Scan : idempotent par `client_uuid` (UUID v4, index unique + `INSERT … ON CONFLICT DO NOTHING`), refusé au-delà de 72 h, date du téléphone ramenée à `now()` si elle est dans le futur, 3 scans en attente maximum par 30 min.
- Forfaits dès 200 F (`data` : 200/500/1 000/2 000 ; `call` : 200/500/1 000), retraits `mixx_by_yas` / `flooz` dès 10 000 F. Le montant est réservé à la demande. Un refus par l'équipe le rend.

## Architecture

```
config/            settings (100 % variables d'environnement), urls, container.py (injection des dépendances)
apps/common/       erreurs, permissions par rôle, vues « fail-closed », SQL paramétré, champs stricts, limites
apps/auth_api/     OTP par SMS (passerelle abstraite), JWT, profil, export et suppression du compte
apps/catalog/      catalogue public, favoris, disponibilité des produits (boutique)
apps/wallet/       grand livre du client, notifications, crédit des gains
apps/scans/        scan client (hors connexion) et validation vendeur
apps/orders/       commandes : passer, annuler, faire avancer ; facturées à la remise
apps/tickets/      calcul pur (billing.py), facturation + reprise FIFO (settlement.py), recharges
apps/payouts/      registre de stratégies de retrait (Open/Closed)
apps/ops/          espace de l'équipe Bakko : recharges, forfaits et retraits, commerçants, journal
```

`apps/orders` et `apps/wallet` s'ajoutent aux apps demandées : la remise d'une commande suit la règle du scan, et les gains, forfaits et retraits partagent un même grand livre.

Chaque app sépare :
- `views.py` (contrôleur) ;
- `serializers.py` (DTO **Request** et **Response** distincts, champs listés un à un) ;
- `services/` (logique métier, dépendances reçues par `__init__`) ;
- `repositories/` (contrat `typing.Protocol` + implémentation PostgreSQL ou ORM).

Les services sont regroupés par responsabilité : `ClientScanOperations`, `MerchantScanOperations`, `ClientOrderOperations`, `MerchantOrderOperations`, `MerchantTicketOperations`, `ClientPayoutOperations`, `AdminOperations`, `AccountOperations`. `config/container.py` est le seul endroit qui choisit les implémentations concrètes.

**Argent : SQL paramétré, pas d'ORM.** Le débit de tickets, le journal `ticket_movements`, la reprise FIFO, le crédit des gains et les retraits passent par `connection.cursor()` avec `SELECT … FOR UPDATE`, sous `@transaction.atomic`.
- **Ordre des verrous**, toujours le même pour éviter tout interblocage : le solde de la boutique d'abord, puis l'achat.
- **Garde-fous dans la base :**
  - solde jamais négatif (`CHECK`) ;
  - un achat n'est jamais débité deux fois (`UNIQUE (reason, ref_id)` sur le journal) ;
  - signe des lignes du grand livre contrôlé.
- Le calcul lui-même (`apps/tickets/services/billing.py`) est pur et testé sans base.

**Masquage de la facturation.** Les DTO client héritent de `ClientResponseSerializer`, qui refuse dès la définition de la classe tout champ `cashback_gross`, `platform_fee`, `tickets_deducted` ou `client_share`, et les retire encore à la sortie. Seuls les DTO commerçant (`ScanMerchantResponseSerializer`, `OrderMerchantResponseSerializer`) les montrent, et uniquement pour la boutique concernée.

## Sécurité

- **JWT** (simplejwt) :
  - accès 10 min, refresh 30 jours ;
  - **rotation** : chaque refresh utilisé passe en liste noire ;
  - clé de signature distincte de `DJANGO_SECRET_KEY` ;
  - déconnexion = mise en liste noire.
- **Rôles relus en base à chaque requête**, jamais déduits du seul jeton :
  - `client` : profil complet ;
  - `merchant` : numéro dans `merchant_staff` d'une boutique active ;
  - `admin` : ligne dans `admin_grants`. Aucune route ne l'écrit ; seule la commande `python manage.py grant_admin 90XXXXXX --note "Prénom"` le fait, sur le serveur (`--revoke` pour retirer).
- **Pas d'URL évidente.** Les espaces commerçant et équipe vivent sous `api/v1/<BAKKO_MERCHANT_PREFIX>/` et `api/v1/<BAKKO_ADMIN_PREFIX>/`.
  - Ces préfixes sont obligatoires en production, font 6 à 41 caractères `[a-z0-9-]`, et un mot évident (`admin`, `pro`, `merchant`…) est refusé au démarrage.
  - L'admin Django n'est pas installé, l'API navigable non plus.
  - `APPEND_SLASH=False` : pas de redirection qui trahirait une route.
- **Fail-closed.** Sans session, avec un jeton invalide ou sans le rôle, une route réservée répond `404 {"detail": "Not found."}`, exactement comme une adresse inexistante. Même un POST n'obtient ni 401 ni 405. L'achat ou le produit d'une autre boutique est lui aussi « introuvable ».
- **En-têtes** : `X-Frame-Options: DENY`, `X-Content-Type-Options: nosniff`, `Referrer-Policy: no-referrer`, COOP, HSTS et redirection HTTPS hors DEBUG.
- **CORS strict** : `CORS_ALLOWED_ORIGINS` (la PWA seulement), sans cookies.
- **OTP** :
  - code à 6 chiffres, seule son empreinte HMAC-SHA256 est gardée ;
  - expire en 5 min, 5 essais, usage unique ;
  - l'essai est compté avant la comparaison, hors transaction : un mauvais code ne peut pas annuler son propre décompte ;
  - même réponse que le numéro ait un compte ou non.
- **Limites anti-abus** (DRF) :
  - envoi d'OTP par IP et par numéro ;
  - vérification d'OTP ;
  - scans et retraits par compte.

  En production avec plusieurs processus, mets un cache partagé (`CACHE_URL=rediscache://…`).
- **Aucune fuite.** Les erreurs renvoient un code (`{"error": "invalid_amount"}`), jamais de trace ni de SQL. Les 500 sont journalisées sans le corps de la requête. Aucun numéro, code ou jeton n'est écrit dans les journaux.
- **Zéro secret en dur** : tout vient de `.env` (voir `.env.example`). `DJANGO_SECRET_KEY`, `JWT_SIGNING_KEY` et `DATABASE_URL` n'ont pas de valeur par défaut.
- **Refus de démarrer en production** (`DJANGO_DEBUG=false`, règles dans `config/security.py`). L'API lève `ImproperlyConfigured` au chargement si :
  - `DJANGO_SECRET_KEY` ou `JWT_SIGNING_KEY` est absente, fait moins de 50 caractères ou contient une valeur d'exemple (`change-me`, `secret`, `django-insecure`…) ;
  - les deux clés sont identiques ;
  - `BAKKO_ALLOW_TEST_OTP=true` (connexion sans SMS).

  `python manage.py check --deploy` remonte les mêmes problèmes (`bakko.E001` clés, `bakko.E002` OTP de test). Génère une clé avec `python -c "import secrets; print(secrets.token_urlsafe(64))"`.

### SMS

- **Passerelles** : `BAKKO_SMS_GATEWAY=console` affiche le code dans le terminal (DEBUG seulement), `disabled` n'envoie rien. Pour un vrai fournisseur, écris une classe qui respecte `SmsGateway` (`apps/auth_api/gateways/sms.py`) et branche-la dans `build_sms_gateway`.
- **Numéros de test** (`BAKKO_TEST_OTP`) : acceptés seulement si `BAKKO_ALLOW_TEST_OTP=true`, ce qui est **interdit en production** (refus de démarrer). Utilise des numéros fictifs dédiés (`22899000001`…) sans rôle vendeur ni admin, et ne réutilise jamais un code publié.
- **Plafond global** : `SMS_DAILY_GLOBAL_LIMIT` (500 par défaut) SMS par jour, heure de Lomé, tous numéros confondus, contre le « SMS pumping » (des robots qui demandent des codes pour des milliers de numéros).
  - Au-delà, l'envoi de code répond `429 {"error": "rate_limited"}`, sans enregistrer de nouveau code.
  - Une alerte `sms_daily_limit_reached` est journalisée une seule fois par jour, sans aucun numéro.
  - Les numéros de test ne comptent pas.
  - Le compteur vit dans le cache Django (`apps/auth_api/services/sms_quota.py`). Avec `locmem`, il est compté **par processus**. En production, utilise Redis (`CACHE_URL=rediscache://…`) pour un plafond vraiment global.

## Loi n°2019-014 (Togo) : données personnelles

- **Minimisation.** Le profil se limite au prénom, au quartier et au parrainage.
  - Le numéro n'est gardé qu'une fois, sur le compte.
  - Il n'est copié sur une commande que pour une livraison.
  - Les préférences son et vibrations restent dans le téléphone.
  - Les codes OTP sont effacés après usage (`python manage.py purge_otp` pour les expirés).
- **Position de livraison** (facultative, partagée sur un clic du client, pour une livraison seulement) :
  - `delivery_lat`, `delivery_lng`, `delivery_accuracy_m` (précision en mètres, 0 à 50 000) et `delivery_landmark` (repère) ;
  - visibles du client qui a commandé et de la boutique concernée, jamais en public ;
  - **la boutique ne voit plus les coordonnées ni la précision dès que la commande est remise ou annulée** (adresse et repère restent, pour un éventuel litige) ;
  - **effacées 30 jours après la remise ou l'annulation** par `purge_old_order_locations` (voir ci-dessous), la commande elle-même restant dans la comptabilité ;
  - effacées tout de suite avec le compte, et incluses dans l'export.
- **Accès / export** : `GET /api/v1/me/export` renvoie tout ce que Bakko garde sur la personne, en JSON, sans aucun détail de facturation.
- **Suppression** : `DELETE /api/v1/me` avec `{"confirm": "SUPPRIMER"}`.
  - Profil, grand livre, notifications, favoris, codes et sessions sont effacés.
  - Les achats restent dans la comptabilité des boutiques, **anonymisés** (« Client supprimé »).
  - Les achats pas encore facturés sont abandonnés : la boutique ne paie rien.
  - La suppression est refusée tant qu'un forfait ou un retrait est en cours (`pending_payout`).

### Purges quotidiennes

```bash
python manage.py purge_old_order_locations            # commandes remises/annulées depuis plus de 30 jours
python manage.py purge_old_order_locations --dry-run  # compte, sans rien effacer
python manage.py purge_old_order_locations --days 7   # délai plus court si besoin
python manage.py purge_otp                            # codes OTP expirés
```

Le délai part de la dernière mise à jour de la commande (`updated_at`) : une commande remise puis facturée plus tard (recharge de tickets) attend 30 jours après sa facturation. La purge est idempotente et ne modifie pas `updated_at`.

**cron** (chaque nuit à 3 h 15, avec le `.env` de production) :

```cron
15 3 * * * cd /srv/bakko-api && .venv/bin/python manage.py purge_old_order_locations >> /var/log/bakko/purge.log 2>&1
20 3 * * * cd /srv/bakko-api && .venv/bin/python manage.py purge_otp >> /var/log/bakko/purge.log 2>&1
```

**Ou un timer systemd** :

```ini
# /etc/systemd/system/bakko-purge.service
[Unit]
Description=Bakko : purges Loi 2019-014 (positions de livraison, OTP expirés)

[Service]
Type=oneshot
User=bakko
WorkingDirectory=/srv/bakko-api
EnvironmentFile=/srv/bakko-api/.env
ExecStart=/srv/bakko-api/.venv/bin/python manage.py purge_old_order_locations
ExecStart=/srv/bakko-api/.venv/bin/python manage.py purge_otp

# /etc/systemd/system/bakko-purge.timer
[Unit]
Description=Bakko : purges quotidiennes

[Timer]
OnCalendar=*-*-* 03:15:00
Persistent=true

[Install]
WantedBy=timers.target
```

Puis `sudo systemctl enable --now bakko-purge.timer` ; vérifier avec `systemctl list-timers bakko-purge.timer` et `journalctl -u bakko-purge`. Avec Docker : la même commande via `docker compose exec -T api python manage.py purge_old_order_locations`, planifiée par le cron de l'hôte.

## Routes

Client et public (`/api/v1/…`) :

| Méthode | Route | Rôle |
| --- | --- | --- |
| GET | `health` | public |
| POST | `auth/otp/request` · `auth/otp/verify` · `auth/refresh` | public (limité) |
| POST | `auth/logout` | connecté |
| GET / DELETE | `me` | connecté |
| POST | `me/profile` | connecté |
| GET | `me/export` | connecté |
| GET | `catalog` | public |
| GET | `favorites` · POST `favorites/<boutique>` `{on}` | client |
| GET | `wallet` · POST `wallet/celebrated` | client |
| GET / POST | `notices` (POST = tout lu) | client |
| POST | `scans` | client |
| GET / POST | `orders` · POST `orders/<id>/cancel` | client |
| POST | `payouts` `{method, amount, phone, operator?}` | client |

Commerçant (`/api/v1/<BAKKO_MERCHANT_PREFIX>/…`) : `shop`, `products/<id>/toggle`, `scans`, `scans/<id>/decision` `{accept}`, `orders`, `orders/<id>/advance`, `orders/<id>/cancel`, `tickets` (GET : solde et historique, POST : demande de recharge).

Équipe (`/api/v1/<BAKKO_ADMIN_PREFIX>/…`) :
- `session` : 200 si admin, 404 sinon ;
- `ticket-orders` et `ticket-orders/<id>/decision` `{decision: validated|refused}` : la validation crédite le solde puis reprend la file FIFO ;
- `payouts` et `payouts/<id>/decision` `{decision: paid|refused, note?}` ;
- `merchants` et `merchants/<id>/suspended`.

Les listes d'historique prennent `?history=1`.

## Brancher la PWA (`bakko-app`)

C'est fait : `bakko-app/src/repositories/ApiDataSource.ts` implémente `BakkoDataSource` (à côté de la démo et de Supabase), avec la gestion des jetons dans `src/repositories/api/session.ts`.

1. **CORS** : en DEBUG, `http://localhost:5180` et `http://127.0.0.1:5180` sont autorisées (voir `CORS_ALLOWED_ORIGINS`).
2. **Côté PWA**, `bakko-app/.env.api` (chargé par `npm run dev:api`) :
   ```
   VITE_DATA_SOURCE=api
   VITE_API_URL=http://127.0.0.1:8000
   VITE_API_MERCHANT_PREFIX=m-3f9a1c2e   # = BAKKO_MERCHANT_PREFIX
   VITE_API_ADMIN_PREFIX=c-7b04d9e1      # = BAKKO_ADMIN_PREFIX
   ```
   Ces préfixes d'API sont indépendants des chemins d'écran `VITE_MERCHANT_PATH` / `VITE_ADMIN_PATH`.
3. **Jetons** : un couple par espace (`bakko-api-auth`, `bakko-api-pro-auth`, `bakko-api-admin-auth`), renouvelé *avant* expiration (les espaces réservés répondent 404, pas 401, à un jeton expiré), un seul refresh à la fois, y compris entre onglets (rotation + liste noire). Refresh refusé ou déconnexion : jetons, mémoire locale et file hors ligne sont effacés.
4. **Temps réel** : l'espace commerçant se resynchronise toutes les ~11 s, onglet visible et en ligne seulement.
5. **En production**, ajouter l'origine de l'API au `connect-src` de la CSP (`vercel.json`, `public/_headers`).

Correspondance avec les fonctions Supabase :

| Supabase | API |
| --- | --- |
| `start_scan` | `POST scans` |
| `decide_scan` | `POST <m>/scans/<id>/decision` |
| `advance_order` | `POST <m>/orders/<id>/advance` |
| `request_tickets` | `POST <m>/tickets` |
| `validate_ticket_order` | `POST <a>/ticket-orders/<id>/decision` |
| `request_redeem` / `request_withdraw` | `POST payouts` (`data`, `call`, `mixx_by_yas`, `flooz`) |
| `my_shop_scans` | `GET <m>/scans` |
| `admin_merchants` | `GET <a>/merchants` |

Le temps réel (Supabase Realtime) n'a pas d'équivalent ici : la PWA recharge au retour au premier plan et au retour du réseau, et l'espace commerçant fait une synchro périodique légère. Des Server-Sent Events pourront la remplacer ensuite.
