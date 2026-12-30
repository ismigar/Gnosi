---
status: implemented
last_verified: 2026-12-30
source_paths:
  - backend/migrations/alembic/versions/management_0006.py
  - backend/domains/vault/publishing/models.py
  - frontend/src/shared/offline
  - backend/services/plugin_fields.py
  - backend/domains/llm_wiki/brain_fields.py
  - backend/config/paths_config.py
  - backend/data/management_db.py
  - backend/models/management.py
  - backend/api/vault_routes.py
  - backend/services/page_sidecar.py
  - backend/services/reference_table_config.py
  - backend/services/reference_config_migration.py
tests:
  - backend/tests/test_publication_migration.py
  - backend/tests/test_plugin_required_fields.py
  - backend/tests/test_auto_provisioned_migration.py
  - backend/tests/test_e2e_etag_concurrency.py
  - backend/tests/test_page_sidecar.py
  - backend/tests/test_reference_config_migration.py
---

# Données et stockage

## Configuration bibliographique

`GNOSI_DATA_DIR/config/references.json` contient la désignation de la table
bibliographique, sa désactivation explicite et les paramètres des pièces jointes
liées. Les copies dans le code sont migrées explicitement avec
`scripts/migrate-reference-config.py`, jamais par une requête API ou une copie
implicite au démarrage. Le migrateur préserve l'original et les champs inconnus,
vérifie les octets JSON UTF-8, publie sans remplacer un autre fichier et conserve
un journal privé de récupération. Le démarrage refuse les anciennes configurations
non migrées avant les mises à niveau des bases et les tâches en arrière-plan.

## Responsabilité des données

| Données | Stockage persistant responsable | Règle de reconstruction ou de récupération |
| --- | --- | --- |
| Contenu de page et frontmatter | Vault Markdown | Sauvegarder et versionner comme des fichiers ordinaires. |
| Pièces jointes et fichiers de bibliothèque | Vault actif | Préserver les références relatives ou portables. |
| Métadonnées internes des pages | Fichiers auxiliaires `.gnosi` du vault | Migrer avec la page ; garder les champs internes hors du contenu rédigé par l'utilisateur. |
| Index des pages et wikilinks | Caches de données locales | Reconstruire depuis le vault ; les analyses partielles ne doivent pas remplacer les caches complets. |
| Utilisateurs, espaces de travail, membres, accès aux vaults, PAT et partages | SQLite de gestion | Sauvegarder comme état local de l'application ; ne jamais synchroniser la base active dans le cloud. |
| Index de courrier, lecteur, notifications, annotations et exécutions | SQLite local | Selon le domaine, récupérer depuis les fournisseurs ou les données sources lorsque possible. |
| Jetons OAuth et secrets d'intégration | Secrets locaux ou gestionnaire d'identifiants du système | Reconnecter chaque machine en cas de perte ; ne pas copier dans un vault partagé. |
| Points de contrôle de l'agent | Données locales | Mémoire d'exécution propre à chaque instance, pas contenu du vault. |

## Format du vault

Une page est un fichier Markdown avec frontmatter YAML. Les identifiants stables
permettent aux liens et relations de survivre aux changements de titre. Les liens
visibles utilisent la syntaxe wikilink ; les pièces jointes et propriétés de type
fichier utilisent des chemins portables ou des métadonnées structurées, pas des
chemins absolus propres à une machine.

Les vues de type base de données sont des projections sur les pages et registres.
Elles ne remplacent pas Markdown par un stockage relationnel opaque. La couche de
services du vault résout les définitions de vues, schémas, formules, rollups,
relations et états de présentation.

## Champs obligatoires des plugins

Les contrats enregistrent `config.plugin_roles` avec l'identifiant immuable.
Les processus résolvent les rôles par identifiant et lisent le nom actuel ou
les anciens alias. Le serveur refuse avec HTTP 409 la suppression, le changement
d'identifiant, de type ou de cible d'une relation obligatoire. Le renommage reste
possible et les associations survivent à l'enregistrement du schéma.

L'activation de LLM Wiki reçoit la langue de l'interface : catalan, anglais,
espagnol ou français. La réconciliation corrige les identifiants obsolètes,
associe les champs existants, crée les champs manquants et complète les catalogues.
Les noms personnalisés sont conservés. Les choix nécessaires ne peuvent pas être
supprimés ; leur renommage actualise la correspondance sémantique et les données.

Le type d'idée classe Entité, Concept, Résumé ou Synthèse. La vérification indique
Provisoire, Vérifié, À revoir ou Réfuté, indépendamment de l'état du travail.
La dernière révision concerne le savoir et se distingue de toute modification
du fichier. La génération écrit type, vérification provisoire, ordre et date par
identifiant. Le contrôle automatique, les index et la marque de traitement des
ressources utilisent les mêmes identifiants stables.

## Écritures concurrentes

L’ETag d’une page dépend de ses octets et des indicateurs internes enregistrés. La synchronisation dans le cloud peut changer la date sans invalider l’ETag. Lors d’une écriture, le client envoie l’ETag attendu. Gnosi refuse l’écriture si le contenu enregistré a changé. Les anciens ETag fondés sur l’horodatage exigent une nouvelle lecture. Une écriture atomique ne remplace le fichier qu’une fois la nouvelle version complète.

Renommer nécessite l'index de wikilinks pour actualiser les liens entrants.
L'opération touche l'identité de page, le nom du fichier, le registre, les fichiers
auxiliaires et les index de liens ; elle doit être exécutée de façon coordonnée.

## Base de données de gestion

Les modèles SQLAlchemy représentent :

```mermaid
erDiagram
    USER ||--o{ MEMBERSHIP : rejoint
    WORKSPACE ||--o{ MEMBERSHIP : contient
    WORKSPACE ||--o{ VAULT : enregistre
    VAULT ||--o{ VAULT_ACCESS : accorde
    USER ||--o{ VAULT_ACCESS : reçoit
    USER ||--o{ API_TOKEN : possède
    USER ||--o{ SHARE_LINK : crée
```

Tous les modèles de gestion héritent d'une même `DeclarativeBase` typée de
SQLAlchemy. Les fabriques de moteurs et sessions sont initialisées atomiquement
et renvoient les types concrets `Engine` et `Session`. Les métadonnées et noms de
tables restent la référence pour Alembic et les installations SQLite existantes.

Avant le lancement des tâches, le coordinateur de schémas localise la base de
gestion, chaque vault dynamique et les stockages auxiliaires persistants de Gnosi.
Des lignes de révisions Alembic indépendantes reconnaissent des empreintes
structurelles 2.x révisées, créent des sauvegardes vérifiées et appliquent des
migrations vers l'avant. Les schémas inconnus ou divergents provoquent un arrêt
sans migration de schéma applicative. Les caches dérivés et les bases externes restent hors de ces migrations.

Au démarrage, les bases existantes appartenant à Gnosi sont ouvertes en lecture et écriture sous leur verrou de migration afin que SQLite puisse annuler une transaction interrompue avant d’inspecter le schéma validé. Cette récupération native préserve les données validées et n’autorise pas les migrations de schémas inconnus. Les audits conservent des connexions en lecture seule et laissent intact tout journal de restauration en attente.

Les fichiers `academic_index.sqlite3` concernés appartiennent à la famille
`literature_index`. Les enregistrements OAI et `oai_sync_state` sont durables ;
la table virtuelle FTS peut être reconstruite, mais reste dans la même migration
révisée car ses identifiants de ligne demeurent synchronisés avec les
enregistrements durables. Les connexions d'exécution définissent uniquement les
pragmas opérationnels de SQLite et n'exécutent jamais de DDL de schéma.

Seuls les hachages des PAT et un préfixe reconnaissable sont enregistrés. Les
jetons de partage public sont des identifiants opaques ; leurs lignes conservent
le créateur, le vault, les permissions, l'expiration et l'état de révocation.

## Preuves bibliographiques

Les revues de littérature conservent des instantanés des études et des cellules de preuve dans le coffre. Chaque colonne personnalisée possède un identifiant stable indépendant de son nom. Lors de l’enregistrement, Gnosi vérifie la citation exacte dans le résumé conservé, dans le corps de l’article obtenu auprès d’Europe PMC sous licence compatible ou dans un extrait d’un carnet accessible. La révision de chaque extrait de carnet est épinglée. Les corps d’articles sont conservés dans un fichier géré par le serveur, identifié par la revue, le candidat et l’identifiant PubMed Central.

La revue approfondie conserve les requêtes et les rapports comme activités de la revue. Si OpenAlex ou Semantic Scholar figure parmi les sources sélectionnées, elle suit les citations dans les deux sens à partir de trois travaux au maximum et enregistre les requêtes au fournisseur. Elle fusionne les résultats avant de les filtrer et exclut les rétractations connues avant l’analyse. La carte utilise des identifiants scientifiques publics et distingue les citations directes de la similarité. Avec OpenAlex, Gnosi demande les travaux citants par date de publication décroissante. La réponse de la carte conserve les signalements de doublons possibles, avec l’autre notice et la similarité entre les titres. L’import Zotero RDF conserve les chemins de collections et de sous-collections de chaque référence. Consensus et Connected Papers sont des fournisseurs facultatifs dotés de clés distinctes. Chaque augmentation explicite du budget de lecture enregistre un identifiant d’opération afin qu’une nouvelle tentative ne relève pas une seconde fois le plafond.

## Budgets de lecture

Une augmentation du budget cumulatif d’un livre préserve le solde inutilisé. Le solde disponible correspond au total autorisé moins les dépenses et les réservations en cours pour toutes les tâches du livre. Les anciennes autorisations conservent un plafond distinct pour le supplément.

Lors d’une nouvelle tentative, un montant supérieur au plafond exact est accepté uniquement si l’écart est inférieur à un cent américain et si les deux montants donnent le même arrondi au cent (un demi-cent est arrondi vers le haut). Le registre limite le montant au plafond exact. La tâche conserve le solde au moment du refus et la boîte de dialogue affiche l’estimation actuelle.

## Isolation des données locales

`GNOSI_DATA_DIR` désigne la racine de chaque instance. Le résolveur crée les
répertoires de cache, système, points de contrôle, journaux, audio, sorties,
sauvegardes et secrets. Docker utilise `/data` ; les valeurs natives suivent la
convention de données d'application du système. `GNOSI_LOCAL_DATA` reste un alias
obsolète de la série 3.x.

Les fichiers SQLite ne doivent pas être placés sur OneDrive, iCloud Drive, Dropbox
ou une autre couche de synchronisation. Celle-ci ne fournit pas les verrouillages
requis par SQLite et peut corrompre la base ou en créer des versions divergentes.

## Vaults avec fichiers dans le cloud

Les adaptateurs séparent le comportement ordinaire du système de fichiers du
téléchargement local à la demande et de la disponibilité. Les lectures gèrent les
erreurs transitoires par fichier et continuent lorsqu'une réponse partielle est
utile. Une analyse partielle est signalée et ne remplace jamais un cache complet.
Sur macOS, le téléchargement à la demande utilise une action de la session
graphique, car un LaunchAgent peut recevoir `EDEADLK` pour du contenu uniquement en ligne.
Le runtime d'hydratation est indépendant du fournisseur. OneDrive, iCloud Drive, Google Drive, Nextcloud et Dropbox disposent d'adaptateurs
et de préfixes de configuration distincts. Un service inconnu monté sous
`~/Library/CloudStorage` utilise l'adaptateur générique `fileprovider`. Les dossiers
montés ordinaires ou entièrement synchronisés utilisent le système de fichiers local.

## Propriété de la configuration

La configuration fusionne récursivement les paramètres de base avec ceux de
l'utilisateur ou du vault actif dans `.gnosi/params.yaml`. L'environnement est
prioritaire pour les chemins de déploiement et certains comportements de démarrage.
Les identifiants font référence au gestionnaire local de secrets, pas à des valeurs
brutes intégrées dans la configuration du vault.

Les variables du processus sont prioritaires sur le `.env` local de Gnosi. Le
fichier partagé est chargé uniquement si `GNOSI_SHARED_ENV_FILE` le désigne
explicitement et reste en lecture seule pour l'application. Les identifiants gérés
par l'interface utilisent le gestionnaire système, avec repli chiffré sous
`GNOSI_DATA_DIR/secrets`.

## Instantanés publiés et copies chiffrées hors connexion

La révision de gestion `mgmt_0006` ajoute `publication_previews`, `publication_sites` et `publication_revisions` via le processus de migration protégé. Les tables précédentes et empreintes historiques vérifiées sont conservées. Les aperçus expirent ; une révision validée stocke son propre instantané Markdown public, indépendant des modifications ultérieures de la source. La propriété comprend compte, espace de travail et Vault. La révocation empêche de nouvelles lectures du serveur ; elle ne peut retirer les copies déjà téléchargées par un visiteur.

Le compagnon hors connexion stocke une collection chiffrée par phrase secrète par profil de navigateur dans IndexedDB. Elle comprend les notes textuelles sélectionnées et l’état des versions et conflits. Chaque sauvegarde utilise un chiffrement authentifié avec un nouvel IV et une vérification atomique de version locale. Clés et données déchiffrées restent en mémoire jusqu’au verrouillage. Perdre la phrase secrète ou effacer les données du navigateur peut faire perdre des modifications non synchronisées ; la collection n’est ni une sauvegarde ni un chiffrement de bout en bout du serveur.
