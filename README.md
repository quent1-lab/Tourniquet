# Tourniquet

Un étudiant en médecine a plusieurs centaines d'items à apprendre entre la troisième année et la fin de l'externat, et il doit revoir chacun plusieurs fois. Beaucoup tiennent ce suivi dans un tableur : une ligne par item, des cases pour la fiche, les QCM et les dossiers progressifs, une colonne pour le niveau. Tourniquet remplace ce tableur par un site que l'on héberge soi-même et que l'on partage avec quelques camarades de promotion.

Le programme est commun à une faculté, l'avancement appartient à chacun. Quand un item change de module ou d'intitulé, la correction vaut pour tout le monde et personne ne perd ses cases.

## État du projet

Le site est utilisable, pas encore éprouvé à plusieurs. Il importe un programme, gère des comptes sur invitation, et chacun y coche ses étapes, note ses annales, écrit ses remarques et voit où il en est.

## Installation

Il faut Python 3.12 ou plus récent.

```sh
python3 -m venv .venv
.venv/bin/pip install .
.venv/bin/tourniquet mettre-a-jour
.venv/bin/tourniquet creer-programme "Ma faculté" "Mon programme"
.venv/bin/tourniquet creer-admin moi@exemple.fr "Mon nom"
.venv/bin/tourniquet servir
```

Le site répond alors sur http://localhost:8000. Un programme fictif, `exemples/programme-fictif.json`, permet de l'essayer : il s'importe depuis la page Profil, ou avec `tourniquet importer`. Le même fichier montre le format attendu pour un vrai programme.

## Importer un programme

L'import commence toujours par une simulation. Elle compte les ajouts et les retraits, et surtout elle signale les cas où des cases cochées pourraient passer d'un item à un autre, par exemple un numéro qui change ou un item qui revient sous un nouveau code. Rien n'est écrit avant que cette simulation ait été relue et confirmée. Un item retiré du fichier est archivé, jamais effacé.

L'identifiant de chaque item (`id`) doit rester le même d'une version du fichier à l'autre, même si l'item change de module.

## Administrer le site

Un compte d'administration trouve deux cartes de plus au bas de sa page Profil. La première sert à inviter : elle donne un lien valable sept jours, une seule fois, que l'on envoie soi-même, car le site n'expédie aucun courriel. Elle dépanne aussi quelqu'un qui a perdu son mot de passe. L'avancement des autres n'y apparaît pas.

La seconde concerne le programme. Un item se corrige depuis son détail : numéro, intitulé, module, collèges, fiche LISA. On peut en ajouter, en retirer, en remettre. Tout cela vaut aussitôt pour tout le monde et résiste aux imports suivants, qui signalent les différences avec le fichier sans les écraser, sauf si on le demande.

## Planning

Chacun indique ses partiels, avec une date et le nombre de tours visé pour chaque module, puis ses stages, ses vacances et ses semaines de révision. Tourniquet répartit ce qui reste jusqu'à la veille du partiel : une semaine de stage compte pour moitié, les vacances pour rien, sauf si l'on en décide autrement. Quand deux partiels portent sur des semestres différents, les révisions du second commencent le lendemain du premier, ou à la date qu'on lui donne. Un tour réunit la fiche et le QCM, et compte le jour où le second des deux est fait. Une étape réglée à moins de tours que l'autre n'est plus demandée ensuite. Le DP se compte à part : il pèse autant qu'un tour, le jour où il est fait, et le site le propose après le troisième tour, ou après celui qu'on préfère. Rien n'empêche de le faire avant.

L'objectif vaut pour la semaine. Le calendrier montre aussi une part par jour, à titre indicatif, à côté de ce qui a vraiment été fait. Une semaine manquée ne s'affiche pas comme un retard, elle s'étale sur les suivantes. Après deux semaines, le site connaît le rythme réel de la personne ; si le planning demande nettement plus, ou dépasse le maximum qu'elle s'est fixé, il propose de viser un tour de moins sur un module.

Les tours sans date, indiqués à la première connexion, réduisent ce qui reste à faire mais n'entrent pas dans ce rythme. Le travail des ECOS, lui, s'affiche dans le calendrier et compte dans le rythme réel, sans remplir l'objectif des partiels. Le planning ne dit pas quand revoir un item pour ne pas l'oublier.

Pour choisir plutôt que suivre la répartition, on prévoit une séance : un jour, un titre, des items, et une ou plusieurs étapes, ou le tour entier. Le jour venu, elle s'affiche en haut de l'accueil et ses items se valident sur place. Une séance laissée de côté reste à sa date, rien ne la reporte.

## Ce que chacun règle pour soi

Depuis la page Profil, chacun choisit les étapes qu'il suit et le nombre de tours de chacune, le nombre de DP par item et le tour après lequel les proposer, les années d'annales, le semestre montré à l'ouverture et l'un des cinq styles de couleur, dont un sombre. Masquer une étape ou un tour n'efface rien. La base n'enregistre que les écarts aux valeurs du programme : si celui-ci change, les autres réglages suivent.

L'onglet ECOS suit de la même façon les situations de départ, ou SDD : trois étapes (fiche, QCM, entraînement), chacune avec son nombre de tours, une maîtrise et une remarque. Elles se rangent par année plutôt que par semestre. Un entraînement peut recevoir une note, facultative, qui se lit sous le nom de la SDD. Une boîte montre les notes du module dans l'ordre des dates et les SDD à reprendre : celles dont la dernière note est la plus basse, sauf si vous les avez dites acquises. Une SDD qui figure dans deux modules n'a qu'un seul suivi, et les ECOS ne sont pas prévus dans l'objectif de la semaine. Le planning montre ce qui a été fait et permet d'indiquer le jour de l'examen. L'administration colle la liste depuis son profil : un titre par module (« Module 3 »), puis une SDD par ligne avec son numéro. Les modules absents de la liste ne changent pas, et réimporter garde les cases cochées tant que le numéro reste le même.

À la première connexion, une page demande où l'on en est : quelqu'un qui arrive en cours de cursus indique ses tours déjà faits par semestre, par module ou par étape, au lieu de cocher chaque item. La même chose se fait ensuite sur plusieurs items choisis dans la liste d'un module. Ces tours s'ajoutent sans date, n'en retirent jamais aucun, et le dernier ajout s'annule d'un bloc depuis le profil.

La même page donne toutes ses données dans un classeur Excel, et permet de supprimer son compte.

## Sur téléphone

Le site s'installe depuis le navigateur, avec son icône et sans barre d'adresse. Sur iPhone : Partager, puis « Sur l'écran d'accueil ». Sur Android : menu du navigateur, puis « Installer » ; il faut pour cela que le site soit servi en HTTPS.

Le site garde sur l'appareil ses propres fichiers et la dernière copie du suivi. Il s'ouvre donc aussitôt, se met à jour ensuite, et se consulte sans connexion ; il dit alors de quand date ce qu'il montre. Rien ne se coche hors connexion. La copie contient aussi les remarques et le bloc-notes : elle s'efface à la déconnexion, à faire sur un ordinateur partagé.

## Relier un assistant

Un assistant qui parle le protocole MCP peut lire le suivi et préparer le planning : « où en suis-je en cardiologie ? », « prévois-moi trois séances de QCM avant mercredi ». La carte Assistant du profil crée un accès et donne la commande à coller. Pour l'instant, seuls les comptes d'administration la voient, le temps de l'éprouver.

On choisit ce que l'accès permet : lire, lire et préparer le planning, ou aussi valider des étapes. Les remarques et le bloc-notes restent à part, car ce que l'assistant lit part chez son fournisseur. Une autre case, réservée à l'administration, permet d'importer les listes de SDD : l'assistant montre d'abord ce qui changerait, puis applique exactement cette liste. En dehors de cela, aucun accès ne touche au compte, aux réglages du profil, aux ajouts groupés ni à l'administration. Il dure un an et se retire à tout moment ; changer de mot de passe les retire tous.

Le point d'entrée est `/mcp`, avec la clé dans l'en-tête `Authorization: Bearer`. Les assistants qui exigent une connexion OAuth ne peuvent pas encore s'y relier. L'objectif de la semaine se calcule à l'écran, l'assistant ne le voit pas : il connaît les partiels, les tours restants et les rythmes.

## Réglages du serveur

| Variable | Rôle | Défaut |
|---|---|---|
| `TOURNIQUET_DOSSIER` | dossier de la base et des sauvegardes | `donnees` |
| `TOURNIQUET_ADRESSE` | adresse publique exacte du site ; en `https://`, les cookies deviennent sécurisés | `http://localhost:8000` |
| `TOURNIQUET_PROXYS` | adresses IP des proxys dont l'en-tête `X-Forwarded-For` est cru | aucune |
| `TOURNIQUET_SAUVEGARDE_MINUTES` | délai entre deux copies automatiques de la base ; `0` les arrête | `15` |
| `TOURNIQUET_SOURCE` | adresse du code source montrée aux utilisateurs | ce dépôt |
| `TOURNIQUET_BASE` | adresse SQLAlchemy d'une autre base | SQLite dans le dossier |

Si vous modifiez Tourniquet et l'ouvrez à d'autres, la licence vous demande de leur donner accès à votre version : c'est le rôle de `TOURNIQUET_SOURCE`.

Sur Internet, placez le site derrière un proxy qui gère HTTPS et limite la taille des requêtes.

## Sauvegarder et restaurer

Tant que le site tourne, il copie sa base tous les quarts d'heure si quelque chose a changé, contrôle la copie et la range dans `donnees/sauvegardes`. Il garde toutes les copies du dernier jour, puis une par jour pendant un mois. `tourniquet sauvegarder` en fait une tout de suite ; celle-là n'expire pas avec le temps, et contient donc encore les comptes supprimés depuis. `tourniquet restaurer FICHIER --remplacer` met d'abord la base actuelle de côté. Après une restauration, tout le monde doit se reconnecter, et les comptes supprimés entre-temps ne reviennent pas. Une mise à jour (`tourniquet mettre-a-jour`) sauvegarde elle aussi la base avant d'y toucher.

Une sauvegarde rangée sur la même machine disparaît avec elle. Copiez-la ailleurs, puis lancez `tourniquet noter-copie` sur le serveur : l'administration voit la date de la dernière copie en bas de son profil, en rouge au-delà de deux jours.

`tourniquet envoyer-sauvegarde CLES` va plus loin : la commande copie la base et la liste des comptes supprimés, les chiffre avec [age](https://age-encryption.org) pour les clés publiques du fichier `CLES`, puis dépose l'archive par un `PUT` à l'adresse `SAUVEGARDE_URL`, par exemple un lien d'envoi en écriture seule vers un stockage en ligne. Lancez-la chaque nuit. `SAUVEGARDE_EXPIRE`, facultative, donne la date de fin de ce lien : l'administration est prévenue un mois avant, comme elle l'est d'un envoi en échec ou vieux de plus de deux jours. Le lien se donne par l'environnement et n'est jamais affiché. Les anciennes archives se suppriment du côté du stockage.

Pour restaurer une archive, il faut la clé privée, à garder hors du serveur. Site arrêté :

```sh
age -d -i CLE_PRIVEE -o archive.tar tourniquet_AAAAMMJJ_HHMMSS.tar.age
mkdir reprise && tar -xf archive.tar -C reprise
touch donnees/comptes-supprimes.txt reprise/comptes-supprimes.txt
sort -u donnees/comptes-supprimes.txt reprise/comptes-supprimes.txt -o donnees/comptes-supprimes.txt
tourniquet restaurer reprise/tourniquet.db --remplacer
```

Effacez ensuite `archive.tar` et `reprise`, qui sont en clair.

Si un script met le site à jour tout seul, il peut signaler un échec avec `tourniquet noter-echec VERSION` : l'administration le lit en bas de son profil, jusqu'à ce que `tourniquet noter-echec`, sans version, l'efface.

## Développement

```sh
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
.venv/bin/ruff check
```

Les règles du métier vivent dans `tourniquet/programme`, `tourniquet/suivi`, `tourniquet/profil`, `tourniquet/comptes` et `tourniquet/sauvegarde.py`, sans rien savoir du web. L'API (`tourniquet/web`), l'accès des assistants (`tourniquet/assistant`) et la ligne de commande les appellent en disant qui agit. L'interface, dans `tourniquet/statique`, est en JavaScript sans étape de construction et ne passe que par l'API.

Pour ajouter un style de couleur, donnez ses jetons dans `statique/css/styles.css` et son nom dans `tourniquet/profil/service.py`.

La base est en SQLite. Les requêtes et les migrations restent compatibles avec PostgreSQL : en donnant l'adresse d'une base jetable dans `TOURNIQUET_ESSAI_BASE`, les essais s'y exécutent aussi (son contenu est effacé).

## Licence

Tourniquet est distribué sous [licence AGPL, version 3 ou ultérieure](LICENSE). Les polices Gabarito et Figtree sont sous licence SIL Open Font ; leurs textes les accompagnent.
