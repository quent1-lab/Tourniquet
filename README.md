# Tourniquet

Un étudiant en médecine a plusieurs centaines d'items à apprendre entre la troisième année et la fin de l'externat, et il doit revoir chacun plusieurs fois. Beaucoup tiennent ce suivi dans un tableur : une ligne par item, des cases pour la fiche, les QCM et les dossiers progressifs, une colonne pour le niveau. Tourniquet remplace ce tableur par un site que l'on héberge soi-même et que l'on partage avec quelques camarades de promotion.

Le programme est commun à une faculté, l'avancement appartient à chacun. Quand un item change de module ou d'intitulé, la correction vaut pour tout le monde et personne ne perd ses cases.

## État du projet

Le développement commence. Aujourd'hui, le site sait importer un programme, gérer des comptes sur invitation, afficher les items d'un semestre et sauvegarder sa base. Cocher ses révisions, noter ses annales et suivre sa progression viennent ensuite. Attendez donc un peu avant d'y confier votre année.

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

## Réglages du serveur

| Variable | Rôle | Défaut |
|---|---|---|
| `TOURNIQUET_DOSSIER` | dossier de la base et des sauvegardes | `donnees` |
| `TOURNIQUET_ADRESSE` | adresse publique exacte du site ; en `https://`, les cookies deviennent sécurisés | `http://localhost:8000` |
| `TOURNIQUET_PROXYS` | adresses IP des proxys dont l'en-tête `X-Forwarded-For` est cru | aucune |
| `TOURNIQUET_SOURCE` | adresse du code source montrée aux utilisateurs | ce dépôt |
| `TOURNIQUET_BASE` | adresse SQLAlchemy d'une autre base | SQLite dans le dossier |

Si vous modifiez Tourniquet et l'ouvrez à d'autres, la licence vous demande de leur donner accès à votre version : c'est le rôle de `TOURNIQUET_SOURCE`.

Sur Internet, placez le site derrière un proxy qui gère HTTPS et limite la taille des requêtes.

## Sauvegarder et restaurer

`tourniquet sauvegarder` copie la base pendant que le site tourne, contrôle la copie et garde les trente dernières. `tourniquet restaurer FICHIER --remplacer` met d'abord la base actuelle de côté. Après une restauration, tout le monde doit se reconnecter, et les comptes supprimés entre-temps ne reviennent pas. Une mise à jour (`tourniquet mettre-a-jour`) sauvegarde elle aussi la base avant d'y toucher.

Une sauvegarde rangée sur la même machine disparaît avec elle. Copiez-la ailleurs.

## Développement

```sh
.venv/bin/pip install -e ".[dev]"
.venv/bin/pytest
.venv/bin/ruff check
```

Les règles du métier vivent dans `tourniquet/programme`, `tourniquet/comptes` et `tourniquet/sauvegarde.py`, sans rien savoir du web. L'API (`tourniquet/web`) et la ligne de commande les appellent en disant qui agit. L'interface, dans `tourniquet/statique`, est en JavaScript sans étape de construction et ne passe que par l'API.

La base est en SQLite. Les requêtes et les migrations restent compatibles avec PostgreSQL : en donnant l'adresse d'une base jetable dans `TOURNIQUET_ESSAI_BASE`, les essais s'y exécutent aussi (son contenu est effacé).

## Licence

Tourniquet est distribué sous [licence AGPL, version 3 ou ultérieure](LICENSE). Les polices Gabarito et Figtree sont sous licence SIL Open Font ; leurs textes les accompagnent.
