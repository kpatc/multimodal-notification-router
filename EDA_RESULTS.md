# EDA Results

## Objectif

Ce document regroupe l’analyse exploratoire des CSV du challenge. Il complète le fichier de schéma [DATASET_SCHEMA_ANALYSIS.md](/home/josh/Zindi/hackerrank-orchestrate-august26/DATASET_SCHEMA_ANALYSIS.md), qui reste centré sur les colonnes, les clés et les relations.

L’idée ici est de répondre à quatre questions pratiques:

1. Quelle est la taille réelle de chaque table?
2. Quelles sont les distributions de base?
3. Où sont les manquants et les incohérences?
4. Quelles tables semblent les plus utiles pour le routage de messages?

## Vue Générale Du Corpus

Le dataset ne ressemble pas à un simple problème de classification sur texte. Il est plutôt construit comme un système de notification personnalisé, avec:

- un flux de messages entrants à scorer;
- des signaux utilisateur;
- des métadonnées de groupes;
- des métadonnées de businesses;
- un historique de messages et de réactions;
- des médias image et audio.

La structure est suffisamment riche pour faire du routing hybride: règles, retrieval, score de confiance, et éventuellement OCR / ASR.

## Taille Des Tables

| Fichier | Lignes | Colonnes |
|---|---:|---:|
| `messages.csv` | 110 | 11 |
| `sample_messages.csv` | 30 | 16 |
| `users.csv` | 54 | 6 |
| `groups.csv` | 23 | 7 |
| `group_members.csv` | 401 | 9 |
| `business_accounts.csv` | 110 | 11 |
| `user_business_history.csv` | 106 | 11 |
| `message_history.csv` | 412 | 11 |
| `message_events.csv` | 412 | 8 |
| `images.csv` | 20 | 2 |
| `voice_notes.csv` | 13 | 2 |
| `daily_notification_summary.csv` | 756 | 4 |
| `output.csv` | 110 | 6 |

## Distributions Principales

### `messages.csv`

Le set de prédiction est dominé par les groupes:

- `group`: 63 messages, 57.3%
- `business`: 30 messages, 27.3%
- `personal`: 17 messages, 15.5%

Les messages multimodaux sont minoritaires mais non négligeables:

- `image`: 15 messages, 65.2% des messages avec média
- `voice`: 8 messages, 34.8% des messages avec média

En pratique, 23 lignes sur 110 contiennent un média, donc la majorité reste textuelle.

### `groups.csv`

Les groupes sont très fragmentés en type, ce qui est intéressant pour la personnalisation:

- `society`: 3
- `family`: 2
- puis 18 types apparaissent une seule fois chacun.

Les types présents incluent notamment:

- `school_group`
- `coworker`
- `marketplace`
- `friends`
- `alumni`
- `extended_family`
- `college_faculty`
- `tech_community`
- `local_food`
- `book_club`
- `dance_class`
- `caregiving`
- `sports`
- `finance_help`
- `safety`
- `investment_tips`
- `real_estate`
- `college_students`

Lecture pratique: le type de groupe est un signal fort, car il porte déjà une intention implicite.

### `business_accounts.csv`

Le catalogue business est très orienté transactionnel:

- `bank`: 18 lignes, 16.4%
- `telecom`: 9 lignes, 8.2%
- `payments`: 9 lignes, 8.2%
- `food_delivery`: 9 lignes, 8.2%
- `travel`: 6 lignes, 5.5%
- `fintech`: 5 lignes, 4.5%
- `healthcare`: 4 lignes, 3.6%
- `ecommerce`: 4 lignes, 3.6%
- `fashion`: 3 lignes, 2.7%
- `quick_commerce`: 3 lignes, 2.7%

Les catégories de niche présentes une ou deux fois incluent: `ride_booking`, `logistics`, `airline`, `credit_card`, `retail`, `events`, `grocery`, `education`, `real_estate`, `utilities`, `cinema`, `cloud_security`, `fitness_wellness`, `finance`, `restaurant_dining`, `security`, `cashback_rewards`.

### Trust Et Comportement

- `business_accounts.verified`: 84 vérifiés, 76.4%; 26 non vérifiés, 23.6%.
- `group_members.role`: 357 `member`, 89.0%; 44 `admin`, 11.0%.
- `group_members.group_muted_by_user`: 33 lignes mutées, 8.2%.
- `user_business_history.allows_promotions`: 18 oui, 17.0%; 88 non, 83.0%.
- `message_events.message_opened`: 278 oui, 134 non.
- `message_events.message_replied`: 153 oui, 259 non.
- `message_events.notification_dismissed`: 134 oui, 278 non.
- `message_events.muted_after_message`: 134 oui, 278 non.
- `message_events.message_reported`: 55 oui, 357 non.

## Qualité Des Données

La qualité globale est bonne. Les manquants sont surtout structurels.

### `messages.csv`

- `group_id`: 47 manquants, logique pour les messages personnels et business.
- `business_id`: 80 manquants, logique pour les messages personnels et group.
- `sender_user_id`: 30 manquants, logique pour les messages business.
- `message_text`: 8 manquants, surtout quand il s’agit de voice notes.
- `media_type` et `media_id`: 87 manquants, normal car la majorité est textuelle.

### `sample_messages.csv`

Le patron de valeurs manquantes suit le même schéma structurel que `messages.csv`.

### `business_accounts.csv`

- `official_domain`: 5 manquants.
- `domain_used_by_sender`: 1 manquant.

### `user_business_history.csv`

- `promotions_opted_out_at`: 92 manquants.
- `last_reply_at`: 42 manquants.

Ces manquants sont attendus et portent de l’information: ils indiquent l’absence d’opt-out ou d’activité récente.

### `message_events.csv`

- `reaction_time_minutes`: 134 manquants, principalement lorsque le message n’a pas déclenché de réaction mesurable.

### Interprétation

- Le dataset est cohérent.
- Les manquants sont majoritairement conditionnels.
- Il faut les exploiter comme signaux de structure, pas les imputer brutalement.

## Cardinalités Et Couverture Des Relations

Les jointures principales sont bien couvertes:

- `messages.user_id`: 32 utilisateurs uniques.
- `messages.group_id`: 17 groupes uniques dans les messages entrants.
- `messages.business_id`: 22 businesses uniques dans les messages entrants.
- `messages.sender_user_id`: 13 expéditeurs utilisateurs uniques.
- `message_history.message_id`: 412 identifiants historiques uniques.
- `group_members.group_id + user_id`: 401 paires uniques.
- `user_business_history.user_id + business_id`: 106 paires uniques.
- `message_events.user_id + message_id`: 412 paires uniques, alignées exactement sur `message_history`.

Couverture relationnelle observée:

- `messages` reliés à un groupe: 63 / 110
- `messages` reliés à un business: 30 / 110
- `messages` reliés à un sender_user_id: 80 / 110
- `message_history` reliés à un groupe: 208 / 412
- `message_history` reliés à un business: 155 / 412
- `message_history` reliés à un sender_user_id: 257 / 412

Conclusion: `message_history.csv` et `message_events.csv` sont les tables les plus intéressantes pour faire du retrieval de contexte et de l’évidence.

## Profondeur Sur Le Temps Et Le Texte

### Fenêtres De Temps

- `messages.csv created_at`: du 2026-07-18 08:07:00 au 2026-07-31 21:26:00
- `message_history.csv created_at`: du 2026-03-01 07:12:00 au 2026-07-16 17:46:00
- `daily_notification_summary.csv date`: du 2026-07-04 au 2026-07-17

Lecture: l’historique couvre plusieurs mois, alors que le set de prédiction est concentré sur une fenêtre très récente.

### Longueur Des Messages

- `messages.csv`: 102 messages textuels exploitables
  - min: 63 caractères
  - médiane: 158 caractères
  - moyenne: 158.3 caractères
  - max: 345 caractères
- `message_history.csv`: 408 messages textuels exploitables
  - min: 33 caractères
  - médiane: 102.5 caractères
  - moyenne: 121.4 caractères
  - max: 345 caractères

Lecture: les messages entrants sont en moyenne un peu plus longs que l’historique, ce qui est utile pour détecter les explications, les arnaques déguisées et les notifications riches.

### Forwards Et Médias

- `messages.forwarded_count`
  - `0`: 78
  - `2`: 9
  - `7`: 4
  - `3`: 4
  - `11`: 3
  - `10`: 3
  - `8`: 3
  - `9`: 3
  - `1`: 2
  - `6`: 1
- `messages` avec média: 23 / 110
- `messages` avec texte: 102 / 110
- `message_history` avec média: 23 / 412
- `message_history` avec texte: 408 / 412

Lecture: la plupart des messages sont à forwarded_count 0, mais une petite queue de valeurs fortes existe, probablement liée à la viralité, au spam, ou aux chaînes de groupe.

## Exemples Concrets Observés

### Messages Entrants

- `msg_023`: message business de banque / paiement, plutôt transactionnel.
- `msg_091`: demande d’un code de connexion à 6 chiffres, pattern de social engineering très suspect.
- `msg_090`: coordination personnelle sur un colis, faible urgence.
- `msg_048`: scan QR + paiement immédiat dans un groupe, contenu à risque élevé.
- `msg_040`: chaîne de forwards dans un groupe familial, faible valeur / viralité.
- `msg_005`: coordination logistique pour récupérer une veste, message pratique et local.

### Groupes

- `group_001`: Mehra Family
- `group_002`: Green Acres Society Notices
- `group_003`: International School Parents Group

### Businesses

- `business_001`: Amazon India
- `business_051`: Bank of America
- `business_011`: Myntra
- `business_061`: Grab

### Historique

- `message_0107`: demande de frais de reattempt + OTP pour libérer un colis, très suspect.
- `message_0029`: rappel de maintenance de société, utile et temporel.
- `message_0231`: message personnel de pickup d’un kurta set, coordination simple.
- `message_0080`: message de type chaîne / positivité avec forwarded_count élevé.

## Lecture Fonctionnelle Pour Le Routing

Ce corpus suggère 6 familles de signaux à hiérarchiser:

1. Contexte relationnel: utilisateur, groupe, business, historique.
2. Urgence temporelle: créneau, deadline, update same-day.
3. Sécurité: OTP, PIN, QR, lien suspect, domaine louche.
4. Fatigue utilisateur: do-not-disturb, dismissals, reports, muted groups.
5. Répétition / viralité: forwarded_count, templates récurrents, groupes très actifs.
6. Multimodalité: image posters / screenshots et voice notes.

## Implications Pratiques

Le meilleur baseline n’est pas un simple classifieur texte. Il devrait être hybride:

- règles de sécurité en premier;
- récupération d’historique en second;
- personnalisation par utilisateur/groupe/business;
- score de confiance calibré;
- OCR / ASR seulement quand nécessaire.

En clair:

- `notify` pour les messages utiles, urgents ou relationnellement attendus;
- `digest` pour les messages bons mais non critiques;
- `mute` pour les chaînes, les arnaques, les répétitions ou les contenus non désirés.

## Prochaine Étape Recommandée

Construire un pipeline déterministe avec:

1. une couche de features tabulaires,
2. une couche de règles risque / urgence,
3. un retrieval d’évidence historique,
4. une écriture de `output.csv` au bon format.