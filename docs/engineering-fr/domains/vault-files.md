---
status: implemented
last_verified: 2026-12-30
source_paths:
  - backend/domains/vault/home_canvas.py
  - frontend/src/features/home-canvas
  - backend/domains/vault/pages/title_metadata.py
  - backend/domains/llm_wiki
  - backend/services/llm_wiki_suggestions.py
  - frontend/src/shared/ui/filesystem-picker
  - desktop/ipc-handlers.js
  - backend/domains/vault/pages/creation_recovery.py
  - backend/domains/vault/pages/creation_inputs.py
  - backend/services/handwriting_download.py
  - backend/services/active_vault_middleware.py
  - backend/api/public_routes.py
  - backend/api/vault_routes.py
  - backend/api/vaults_routes.py
  - backend/domains/vault
  - backend/domains/vault/media/routes.py
  - backend/domains/media
  - backend/platform/files
  - backend/utils/metadata_io.py
  - desktop/native/file-access.m
  - backend/services/media_service.py
  - backend/services/graph_service.py
  - backend/services/page_sidecar.py
  - backend/services/frontmatter_fallback.py
  - backend/services/field_resolver.py
  - backend/services/translation_helpers.py
  - backend/services/relation_sync.py
  - backend/services/vault_templates.py
  - backend/api/vault_templates_routes.py
  - frontend/src/features/vault/VaultDashboard.tsx
  - frontend/src/features/vault/dashboard/Dashboard.tsx
  - frontend/src/features/vault/navigation/VaultShell.tsx
  - frontend/src/features/vault
  - frontend/src/shared/editor
  - frontend/src/shared/records
  - frontend/src/shared/record-views
  - frontend/src/shared/page-search
  - backend/domains/vault/search
  - frontend/src/shared/bookmarks
  - frontend/src/shared/api/bookmarks.ts
tests:
  - tests/e2e/tests/critical/daily-work.spec.ts
  - tests/e2e/tests/restart/persistence.spec.ts
  - backend/tests/test_drupal_retirement.py
  - backend/tests/test_record_title_roundtrip.py
  - frontend/src/features/vault/editor/block-editor/page-editor/usePageMetadata.test.tsx
  - backend/tests/test_e2e_option_catalogs.py
  - backend/tests/test_translation_lifecycle_binding_contract.py
  - backend/tests/test_vault_content_search.py
  - backend/tests/test_page_save_concurrency.py
  - frontend/src/shared/page-search/useVaultContentSearch.test.tsx
  - frontend/src/shared/page-search/GlobalSearchModal.test.tsx
  - frontend/src/shared/api/vault-search.test.ts
  - frontend/src/shared/editor/VaultMarkdown.transclusions.test.tsx
  - backend/tests/test_vault_bookmarks.py
  - frontend/src/shared/api/bookmarks.test.ts
  - frontend/src/shared/bookmarks/useBookmarks.test.tsx
  - frontend/src/shared/bookmarks/bookmark-routes.test.ts
  - frontend/src/features/vault/dashboard/bookmark-target.test.ts
  - frontend/src/shared/bookmarks/BookmarksSection.test.tsx
  - frontend/src/shared/bookmarks/bookmarks.test.ts
  - tests/e2e/tests/disposable/knowledge-parity.spec.ts
  - frontend/src/features/vault/dashboard/Dashboard.document-controls.test.tsx
  - frontend/src/features/vault/navigation/VaultShell.test.tsx

  - backend/tests/test_llm_wiki_idea_classification.py
  - backend/tests/test_llm_wiki_note_migration.py
  - backend/tests/test_page_reference_titles.py
  - backend/tests/test_suggestion_localization.py
  - frontend/src/shared/records/pageReferenceTitle.test.ts
  - frontend/src/features/agent/inbox/BrainReviewFindings.test.tsx
  - desktop/main-filesystem-picker.test.js
  - backend/tests/test_page_creation_recovery_executor.py
  - backend/tests/test_page_creation_index_reconciliation.py
  - backend/tests/test_handwriting_download.py
  - backend/tests/test_home_canvas.py
  - frontend/src/features/home-canvas/HomeCanvas.test.tsx
  - backend/tests/test_vault_selector_authorization.py
  - frontend/src/features/vault/editor/block-editor/editor-effects/lifecycle.test.tsx
  - frontend/src/features/vault/dashboard/DashboardContent.test.tsx
  - frontend/src/features/vault/dashboard/DocumentPane.test.tsx
  - frontend/src/features/vault/views/db-view-embed/DbViewEmbed.test.tsx
  - frontend/src/shared/ui/PanePortal.test.tsx
  - frontend/src/shared/records/hooks/keyboardSubscriptions.test.tsx
  - backend/tests/test_translation_http_open_contract.py
  - backend/tests/test_sync_comment_open_contract.py
  - backend/tests/test_sync_comment_bootstrap.py
  - backend/tests/test_translation_open_helpers_contract.py
  - backend/tests/test_translation_open_io_contract.py
  - backend/tests/test_translation_open_services_contract.py
  - backend/tests/test_translation_open_effects_contract.py
  - backend/tests/test_translation_lifecycle_binding_contract.py
  - backend/tests/test_translation_request_validation_contract.py
  - backend/tests/test_public_clip_receipt_contract.py
  - backend/tests/test_translation_provider_contracts.py
  - backend/tests/test_table_workspace_security_contract.py
  - backend/tests/test_vault_page_foundation_typed_composition.py
  - backend/tests/test_vault_page_index_object_contract.py
  - backend/tests/test_vault_sidebar_summary_projection.py
  - backend/tests/test_vault_delete_aliases.py
  - backend/tests/test_vault_core_typed_composition.py
  - backend/tests/test_vault_media_typed_composition.py
  - backend/tests/test_vault_citation_export_typed_composition.py
  - backend/tests/test_vault_citation_lookup_typed_composition.py
  - backend/tests/test_citation_shared_lookup_contracts.py
  - backend/tests/test_drawing_typed_composition.py
  - backend/tests/test_pdf_annotation_typed_composition.py
  - backend/tests/test_vault_markdown_writer_domain_contract.py
  - backend/tests/test_vault_page_write_helpers_domain_contract.py
  - backend/tests/test_page_preview_contract.py
  - backend/tests/test_page_write_inventory_contract.py
  - backend/tests/test_page_write_open_contract.py
  - backend/tests/test_page_write_open_cache_contract.py
  - backend/tests/test_page_write_citation_contract.py
  - backend/tests/test_purge_cleanup.py
  - backend/tests/test_purge_inverse_relations.py
  - backend/tests/test_e2e_etag_concurrency.py
  - backend/tests/test_page_detail_revision_snapshot.py
  - backend/tests/test_page_sidecar.py
  - backend/tests/test_graph_frontmatter_fallback.py
  - backend/tests/test_files_provider.py
  - backend/tests/test_vault_coordinated_consumers.py
  - backend/tests/test_coordinated_files.py
  - backend/tests/test_media_upload.py
  - backend/tests/test_media_service_domain_contract.py
  - backend/tests/test_vault_assets_files_containment.py
  - backend/tests/test_vault_assets_files_route_contract.py
  - backend/tests/test_vault_translation_domain_contract.py
  - backend/tests/test_relation_sync.py
  - backend/tests/test_translation_helpers.py
  - backend/tests/test_vault_templates.py
  - backend/tests/test_vault_templates_routes.py
  - backend/tests/test_vault_table_asset_lifecycle_contract.py
  - backend/tests/test_vault_table_routes_composition_contract.py
  - backend/tests/test_vault_legacy_facade.py
  - tests/e2e/tests/e2e/vault.spec.ts
---

# Vault et fichiers

Un changement explicite du titre d’un enregistrement met à jour le titre canonique de la page et sa propriété principale de titre enregistrée, après normalisation des noms des champs. L’en-tête et les propriétés partagent cette règle ; une fermeture immédiate envoie la dernière sauvegarde automatique. Les modifications de métadonnées seules conservent le titre et les autres champs.

L’enregistrement automatique sérialise les écritures de page dans le client web. Une version obsolète renvoie un conflit (409), et non une erreur de page introuvable (404), même lorsque la lecture conditionnelle omet le corps. Les pages inexistantes renvoient toujours 404 ; les conflits ne remplacent jamais silencieusement un contenu plus récent.

Les sauvegardes complètes par PUT conservent la détection initiale des conflits et résolvent à nouveau la page et l’ETag après acquisition du verrou d’écriture. Une sauvegarde ou un renommage concurrent ne peut écraser une version plus récente pendant l’attente du verrou. Une sauvegarde conditionnelle rejette aussi une page supprimée pendant l’attente.

## Espace d’accueil personnel

La disposition de l’accueil appartient au membre authentifié dans le Vault et l’espace de travail actifs. Le client la lit et l’enregistre via `/api/vault/home-canvas`, où chaque bloc enregistre `width` (`1`–`3` colonnes) et `height` (`1`–`3` lignes, `1` par défaut). L’édition s’active avec `GnosiToggle` et les modifications s’enregistrent automatiquement en série via des requêtes `PUT /api/vault/home-canvas` en file. Le backend valide une révision opaque puis remplace la disposition de manière atomique dans `.gnosi/home/`. En l’absence de disposition enregistrée, les blocs par défaut apparaissent. Enregistrer une liste vide conserve un accueil vide. La page épinglée reste la destination par défaut jusqu’à ce que le membre choisisse son espace de blocs dans les réglages. Les blocs des extensions inactives sont masqués et conservent leur position et leurs réglages. La dernière note modifiée par le membre et les dates de consultation des applications sont propres à l’appareil.

Les blocs de connaissances sélectionnent les pages via `/api/vault/home-knowledge-catalog`. Cette requête lit les métadonnées de navigation en cache et indique si elles couvrent tout le Vault. L’accueil peut afficher les entrées indexées sur l’appareil lorsque d’autres documents sont hors ligne. Pour le graphe, `/api/vault/link-neighborhood` lit les liens sortants de la note centrale et consulte les liens entrants dans l’index du Vault actif. Lorsque deux fichiers partagent le même identifiant de page, l’index des liens entrants retient le même fichier que la navigation. Le bloc signale quand ces liens sont incomplets. Le Lecteur utilise l’identifiant d’épisode fourni par `/api/reader/podcast/info` et associe la position de reprise à cette version du fichier.

Les commandes Précédent et Suivant rétablissent les sélections conservées en mémoire pour les 100 dernières visites au maximum. Lorsque les paramètres sont ouverts, ils gèrent ces commandes. Une boîte de dialogue ouverte au-dessus d’un tableau actif a la priorité pour les raccourcis clavier.

L’index lit les fichiers Markdown sans en-tête de métadonnées et préserve leur contenu. Le dossier `Library` à la racine contient des pièces jointes et reste en dehors des index de notes et de liens. L’accueil filtre le catalogue partagé pour afficher les éléments de connaissance. Si le résultat est vide et incomplet après la synchronisation du calendrier, l’accueil demande une actualisation en arrière-plan et consulte à nouveau le catalogue jusqu’à six fois.

Lorsqu’une traduction existe déjà, le service de pages la met à jour sous l’identité de la personne qui en a fait la demande. Pour un texte en prose, le traducteur de fiches extrait le texte des réponses structurées de l’agent. Si la source est un bloc de code délimité ou un document JSON, il conserve la réponse intégrale.

## Recherche du contenu complet et composition

`GET /api/vault/search` lit les corps Markdown complets, titres, alias, étiquettes et propriétés du Vault actif autorisé. Les fichiers cachés, historiques, corbeilles, tableaux de bord et chemins résolus hors du Vault sont exclus. Les résultats incluent extraits contextuels, ligne source, total et pagination stable (50 par défaut, maximum 100). Les sauvegardes mettent à jour le cache existant ; les changements externes suivent son invalidation par observateur/TTL.

La grammaire accepte les phrases entre guillemets, AND implicite ou explicite, OR, NOT, la négation par moins, les parenthèses et les expressions régulières avec indicateurs `i`, `m`, `s`. Les champs sont `title`, `path`, `file`, `tag`, `is`, `content`, `line`, `block`, `section`, `task`, `task-todo` et `task-done` ; `[name]` et `[name:value]` interrogent les métadonnées initiales. La recherche littérale ignore la casse et les accents. Les étiquettes littérales conservent leurs limites hiérarchiques dans les groupes. Les limites de tokens CommonMark distinguent sections, blocs et tâches des exemples de code. Taille, profondeur, expressions régulières et évaluation totale ont des limites explicites ; une requête invalide ou trop coûteuse renvoie 422. Le budget de deux secondes est partagé entre tous les documents et ne compte que l’évaluation de la requête. Charger l’inventaire ou attendre des fichiers du disque ou du cloud ne le consomme pas. Chaque expression régulière conserve son délai individuel. Cette recherche textuelle déterministe est indépendante de la recherche sémantique et des systèmes de récupération des carnets.

Le dialogue de recherche globale et les blocs Markdown `query`/`search` partagent API et pagination. L’éditeur visuel propose un bloc de requête. L’identité de la requête comprend Vault, espace de travail et utilisateur ; tout changement de périmètre efface les résultats visibles et rejette les réponses en cours. Le Markdown public n’exécute pas de requêtes au Vault. Les marque-pages unifiés acceptent les pages, références de titres ou blocs, requêtes, routes de graphe, vues portables de Gnosi et liens HTTP(S) ; l’étoile de la page est un raccourci vers la même collection.

Les transclusions affichent le Markdown enrichi complet pour `![[note]]`, les titres et références de bloc. Elles partagent liens et ressources avec l’aperçu Markdown, préservent les exemples littéraux, se rafraîchissent avec la source et signalent les destinations absentes ou vides. Une vérification des ancêtres par branche et une profondeur limitée empêchent la récursion. Les lectures fixent le contexte capturé et ignorent les réponses périmées. Le partage public d’une page n’autorise pas la lecture de transclusions privées.

Dans l’éditeur de blocs, les transclusions affichent un document complet modifiable et enregistrent automatiquement la note originale après 700 ms. La modification des titres et blocs remplace uniquement le corps sélectionné en conservant les références et le reste du contenu. Les requêtes PATCH envoient uniquement le contenu avec la version originale et le contexte capturé ; les conflits suspendent l’enregistrement et conservent le brouillon local. L’accès en lecture seule désactive la modification. Les transclusions modifiables conservent leur éditeur après les événements d’enregistrement et désactivent l’actualisation manuelle pour éviter de perdre un brouillon.

Les liens et images de référence des transclusions de titre ou de bloc conservent les définitions de la note complète. Le compositeur utilise des libellés de référence distincts pour le contenu déplacé et la destination, préservant chaque lien et le texte entre crochets auparavant littéral.

L’éditeur source utilise CodeMirror pour la coloration Markdown, les sélections multiples, la saisie Vim facultative et l’aperçu. Il conserve le transfert entre pages, la lecture seule et les sauvegardes ordonnées. Raccourcis, thèmes nommés et extraits CSS se configurent dans Paramètres ; les extraits rejettent les ressources réseau et le mode d’apparence sûr permet de récupérer l’interface. Voir les [contrats des plugins](integrations-plugins.md) pour le remplacement de sélections et la recherche soumis aux permissions.

Le compositeur de notes prévisualise l’extraction vers une nouvelle note ou la fusion dans une note existante. Le plan inclut les liens entrants affectés et les versions exactes des fichiers. L’application acquiert les verrous de page dans l’ordre, revérifie les versions, préserve historique et fichiers auxiliaires, puis annule les modifications en cas d’échec. L’extraction laisse une transclusion dans la source. Les sessions collaboratives actives et liens absolus ambigus sont rejetés pour éviter un déplacement incohérent. La révision se ferme et masque son contenu si le compte, l’espace de travail ou le Vault actifs changent, y compris depuis un autre onglet. Les sauvegardes et réponses en attente ne peuvent pas appliquer l’opération examinée dans le nouveau contexte.

Les cartes de page du canvas permettent une édition explicite et des sauvegardes conditionnelles. Les brouillons restent en mémoire lorsqu’une disposition démonte un dessin, limités au compte, espace de travail, Vault et page. Il faut les sauvegarder avant de fermer l’application. L’import/export JSON Canvas préserve les nœuds, arêtes et métadonnées personnalisées compatibles ; les structures non prises en charge sont rejetées et les ressources ne sont pas copiées. Les dispositions enregistrées restaurent les onglets de notes, dessins, PDF et EPUB, le document actif, la position de lecture et la géométrie des panneaux après validation des destinations.

Un alias inactif peut être retiré du registre si une autre entrée du même espace de travail conserve le dossier. La suppression utilise la même identité sélectionnée que le catalogue et protège toujours l’entrée active et la dernière entrée du vault principal. Le retrait d’une entrée partagée préserve le dossier, les bases de données locales, les caches et l’index des fichiers ; la suppression des fichiers est refusée tant qu’un autre vault enregistré utilise le même chemin, y compris dans un autre espace de travail.

## Marque-pages unifiés et synchronisation entre appareils

La barre latérale présente une seule collection de **Marque-pages**.
L’appartenance d’une page entière détermine à la fois l’étoile de la page et
son menu contextuel ; la métadonnée `favorite` de la page est une entrée de
migration, jamais une deuxième liste modifiable de favoris. Les libellés des
pages peuvent conserver des alias personnalisés, et les groupes, l’ordre
manuel et le tri appartiennent à la collection. Les tableaux de bord,
enregistrements et modèles restent des destinations de page. Les tables,
vues enregistrées, dessins, lecteurs de documents (PDF/EPUB/instantané),
carnets et autres sections de l’application disposant d’une route utilisent
une destination `route` relative au Vault (par exemple,
`/knowledge/table/<table>/view/<view>`). Les raccourcis du lecteur conservent
la source, le type et le numéro de page. Le client résout chaque route avec
le slug actuel du Vault sur l’appareil. Seules les douze racines d’application
auditées sont autorisées ; les origines externes, le préfixe d’un autre Vault,
les caractères de contrôle, les barres obliques inverses et la traversée de
chemins encodée sont rejetés. Cela préserve les types de destination sans
dupliquer des catégories telles que favoris, tableaux de bord et notes dans
le modèle de raccourcis.

La création et la modification des signets utilisent une boîte de dialogue adaptable et accessible au clavier.
Le sélecteur recherche les titres parmi les pages chargées et utilise la recherche existante
dans tout le Vault pour les autres notes, avec une liste limitée et paginée.
Les tableaux de bord sont un choix explicite de l’interface avec une appartenance canonique `page` ;
leurs noms et icônes proviennent de l’arborescence latérale. La note ou la vue ouverte
peut être enregistrée sans saisir d’adresse, et les vues courantes sont des choix nommés.
Les sections utilisent le même analyseur de titres et de blocs que les transclusions.
Les groupes existants sont des choix visibles et les nouveaux noms sont facultatifs ;
la barre latérale permet de filtrer les signets et de replier les groupes. La saisie
d’adresses et de références reste disponible dans les contrôles avancés facultatifs.
Si une modification échoue, le dialogue et le brouillon sont conservés ; le stockage
synchronisé et la validation des routes restent inchangés.

`/api/vault/bookmarks` et ses opérations d’importation, d’élément, de page,
d’ordre et de tri résolvent `get_workspace_context`, en utilisant l’identité
authentifiée plutôt que `X-User-ID`. Chaque collection d’utilisateur et
d’espace de travail est stockée dans le Vault sélectionné, sous
`.gnosi/bookmarks/<scope-hash>/`. Les utilisateurs ayant un rôle de lecteur
peuvent gérer leurs propres raccourcis sans écrire le contenu des notes. Les
indicateurs partagés de favoris existants sont découverts côté serveur à
partir de l’index complet des pages dont les métadonnées ont été récupérées,
y compris celles qui arrivent plus tard du cloud. Chaque navigateur importe
son ancienne liste par périmètre et l’ordre des favoris uniquement après
confirmation du serveur ; les entrées locales originales sont conservées
pour permettre une nouvelle tentative. Les reçus de migration préservent les
alias et groupes distincts et empêchent les importations supprimées de
réapparaître lorsqu’un autre appareil se reconnecte.

Chaque modification ajoute une opération JSON atomique et immuable. Les
processus locaux utilisent un verrou de fichier hors du Vault synchronisé.
Les appareils indépendants peuvent échanger les fichiers d’opérations au
moyen de leur synchronisation habituelle des dossiers sans remplacer toute
la collection. La relecture utilise des horloges Lamport et des UUID
d’opération ; les modifications concurrentes d’éléments différents sont
conservées, tandis que celles d’un même élément ont un gagnant déterministe.
L’historique et les reçus de suppression sont conservés ; le coût de
relecture est linéaire par rapport à la longueur du journal et aucune
compaction n’est actuellement effectuée. Les métadonnées corrompues,
indisponibles dans le cloud ou liées symboliquement échouent visiblement
sans être remplacées.

Les clients utilisent un cache limité au compte, à l’adresse e-mail, à
l’espace de travail et au Vault, l’actualisent toutes les quinze secondes
ainsi qu’au retour du focus ou de la connexion, et sérialisent les lectures
avec les écritures. Les modifications capturent le contexte sélectionné et
ne peuvent pas être envoyées à un autre compte ou Vault. Les éléments en
cache restent visibles en cas d’erreur ; la modification nécessite une
synchronisation initiale réussie et les échecs d’enregistrement conservent
le brouillon en cours. La synchronisation nécessite le même serveur ou une
copie synchronisée du même Vault et la même identité authentifiée de compte
et d’espace de travail. Les Vaults locaux indépendants n’acquièrent pas
automatiquement un nouveau transport cloud.

## Contrats des commentaires et des traductions

La persistance des commentaires valide uniquement le dictionnaire ou la liste
racine stockée ; les clés inconnues, les valeurs imbriquées et l’identité des
enregistrements sont conservées. Les modèles HTTP valident toujours les réponses.
`comments/composition.py` construit des dépendances résolues à l’utilisation
au point d’enregistrement initial et accepte l’import de la façade ou des
commentaires en premier. L’import Markdown conserve le découpage natif de
l’ID lors des collisions de noms. Les abonnements SSE restent limités au
vault et retirent leur propre file lors de l’annulation.

Les helpers de traduction, la recherche, les effets sur les métadonnées et
les services de lignes et de pages utilisent des métadonnées ouvertes sans
supposer que toutes les clés YAML sont textuelles. Le cycle de vie vérifie
les propriétaires réels des callbacks et un protocole de connecteur chargé
à la demande ; les dépendances capturées le restent et les membres remplaçables
sont résolus tardivement. Les résultats de création de pages utilisent un
contrat de lecture de champs, distinct des métadonnées mutables. Les handlers
d’écriture enregistrés conservent leur retour asynchrone et le contexte injecté
facultatif. Les résultats Web Clipper passent par le modèle de réponse
existant sans coercition des champs.

Ces changements préservent les limites de capture des erreurs des fournisseurs,
la récupération ordonnée du disque, les langues cibles dupliquées et l’ordre
d’écriture des statuts. Les tests synthétiques utilisent des doubles de
fournisseurs sans comptes cloud réels ; ils ne certifient ni tout le backend
ni une migration cloud.

## HTTP de traduction et publication retirée

Les routes de traduction conservent les schémas de requête et de réponse existants.
La traduction en lot filtre les identifiants non textuels et déduplique les chaînes
après retrait des espaces. Les entrées textuelles conservent leurs valeurs de repli
pour les entrées vides et leurs erreurs natives face au JSON malformé. Les appelants
Python non JSON dont l’opération strip personnalisée renvoie une valeur non
textuelle reçoivent une erreur de type explicite ; ce contrôle réservé au HTTP ne
normalise ni YAML ni les métadonnées des plugins. Un JSON généré valide dont la
forme de réponse est incorrecte atteint la validation HTTP, pas le repli sur erreur
fournisseur. Des transports synthétiques et des fichiers temporaires vérifient ces
contrats sans lire d’identifiants secrets ni appeler de fournisseur.

Gnosi n’expose plus le mappage des champs Drupal, la synchronisation des lignes,
la planification automatique, les commandes de synchronisation ni le proxy MCP
Drupal. Les enregistrements importés historiques et les métadonnées opaques
restent des données de l’utilisateur ; la lecture et l’écriture des métadonnées
génériques préservent les champs inconnus. Ce retrait ne modifie aucun site
hébergé indépendamment.

## Responsabilité

Le domaine Vault établit la correspondance entre les fichiers Markdown
portables et leurs ressources, d'une part, et les pages, dossiers, pièces
jointes, recherches, schémas, historiques, corbeille, exports, citations et
sélection de plusieurs Vaults, d'autre part. C'est le domaine le plus vaste et
le principal garant de la souveraineté des données.

La reconnaissance locale de l'écriture manuscrite est un adaptateur
d'ingestion facultatif à la frontière du domaine Vault. Les objets de modèle
et de traitement restent isolés en tant que valeurs d'exécution issues de
bibliothèques tierces ; le service expose un résultat typé contenant le texte,
la reconnaissance brute, les valeurs des lignes, l'identité du modèle et
l'état de correction, sans modifier le contrat public de téléversement. Les
dictionnaires d'état, de préchauffage et de reconnaissance sont validés par des
modèles de réponse Pydantic dédiés, tout en conservant leur structure
historique de dictionnaire pour les appels directs et une interface OpenAPI
identique octet par octet.

Le catalogue des Vaults ne marque qu'une seule identité du registre comme active,
même lorsque d'anciens alias partagent un dossier. La sélection suit l'en-tête
de la requête, le paramètre de requête, puis le cookie, parmi les entrées
correspondant au dossier actif résolu. La sélection actuelle du navigateur prime
sur les indicateurs du catalogue en cache, ce qui synchronise le menu, le
sélecteur des paramètres et le nom du Vault affiché. Changer de Vault ne réécrit
ni les alias du registre ni les métadonnées des favoris.

## Cycle de vie des pages

```mermaid
sequenceDiagram
    participant UI as Interface du Vault ou éditeur
    participant R as API du Vault
    participant C as Contexte du Vault
    participant F as Fournisseur de fichiers
    participant I as Index des pages et des liens
    UI->>R: Lire la page par identifiant stable
    R->>C: Identifier le Vault actif autorisé
    C->>I: Résoudre le chemin actuel par identifiant
    I->>F: Lire le Markdown si le cache ne suffit pas
    F-->>R: Contenu, métadonnées et ETag
    R-->>UI: Représentation modifiable
    UI->>R: Enregistrer avec l’ETag attendu
    R->>F: Écriture atomique si l’ETag correspond toujours
    R->>I: Actualiser les index de pages et de relations
```

L'identité d'une page est indépendante de son titre et de son chemin. Le
frontmatter est normalisé aux frontières d'écriture, tout en préservant les
clés créées par l'utilisateur. L'état strictement interne est stocké dans des
fichiers annexes de `.gnosi` lorsque son exposition dans le frontmatter
polluerait ou déstabiliserait le contenu portable.

La lecture et l'écriture des fichiers annexes utilisent un contrat explicite
unique de correspondance des métadonnées, y compris pour les résultats de
séparation, de fusion et de persistance portable. Le mécanisme de repli partagé
et tolérant du frontmatter renvoie les valeurs scalaires de premier niveau
sous forme d'objets typés lorsqu'une récupération YAML est nécessaire ; le
contenu imbriqué mal formé reste délibérément ignoré. Ces contrats ne
convertissent pas les valeurs de l'utilisateur et ne modifient pas les
protections existantes pour les fichiers cloud.

La lecture des fichiers auxiliaires accepte les plateformes comme Windows,
où les statistiques des fichiers ne fournissent pas `st_blocks`. Si le nombre
de blocs est indisponible, le JSON local est lu normalement ; un zéro explicite
évite toujours la lecture d’un fichier uniquement dans le cloud pour ne pas
bloquer pendant son téléchargement. Les pages enregistrées et leurs indicateurs
internes doivent rester lisibles après le redémarrage de l’application.

`pages/markdown_writer.py` est la frontière canonique de sérialisation : il
récupère ou crée un identifiant stable manquant, associe les clés du schéma aux
noms utilisés pour le stockage, retire les champs virtuels, écrit l'état interne
dans le fichier annexe, enrichit les relations portables et matérialise les
instantanés de vues avant l'écriture atomique du fichier.
`services/field_resolver.py` est responsable de ce contrat de correspondance
des clés du schéma. Il accepte les identifiants immuables des champs, leurs noms
actuels et leurs anciens alias, résout les conflits de manière déterministe et
n'émet que les noms actuels lisibles par l'utilisateur aux frontières de
stockage et de réponse, tout en préservant les métadonnées locales sans rapport.

`pages/save_helpers.py` gère la préparation des métadonnées pour les sauvegardes
complètes, le choix de la destination, la réutilisation des identifiants
existants et la création d'une version avant écriture.
`pages/patch_helpers.py` gère les lectures tenant compte des ETags, la
préparation des métadonnées PATCH, le déplacement des fichiers et la mise à jour
coordonnée des caches de pages, de corps, de citations et de documents analysés.
Les huit noms historiques des fonctions auxiliaires privées restent de fines
façades de compatibilité, et chaque dépendance remplaçable ou cache mutable est
résolu par un port typé à liaison tardive.

## Métadonnées ouvertes et HTTP validé

Les documents internes du registre et des pages utilisent `dict[object, object]` :
le YAML historique peut contenir des clés non textuelles et des valeurs
d'extensions sans schéma déclaré. Les vérifications de dictionnaire préservent
l'identité ; les fusions de fichiers annexes et la correspondance des noms
conservent les champs inconnus. Cela se distingue de la validation HTTP publique.
`PageInfo` conserve sa validation initiale des clés textuelles et son schéma
OpenAPI, tandis que la construction et l'affectation de l'index préservent le
document ouvert. Les caches de réponse gardent les objets de page existants
sans cloner leurs métadonnées ni leurs verrous.

`backend/utils/open_values.py` isole les opérations natives sur des entrées opaques.
Ses exceptions de typage, limitées aux entrées, préservent les protocoles Python
d'itération, de conversion numérique, de longueur et de correspondance ainsi
que leurs erreurs ; elles n'affirment jamais la structure d'un enregistrement
retourné. Les tests comparent le moment des appels, les séquences historiques,
les valeurs mal formées et l'identité des objets partagés. Cela élimine les
espaces de noms dynamiques larges de la composition du registre et des fondations
des pages, pas tous les types historiques du backend.

## Contrats d'aperçu et d'écriture

`pages/preview_routes.py` vérifie les dépendances de la façade avec leurs
propriétaires réels. Les réponses courte et complète partagent une structure
de cache typée et préservent les valeurs opaques du titre, de l'icône et de la
couverture. La matérialisation précède la lecture ; seul errno 35 suit la séquence
de tentatives existante. Les requêtes simultanées partagent le même résultat,
et le cache est mis à jour avant de notifier les requêtes en attente.

Les sauvegardes complètes et partielles conservent les métadonnées ouvertes,
les ETags annulables, le moment des copies superficielles et la résolution du
callback avant l'évaluation des arguments. Les auxiliaires de citation préservent
l'identité du dictionnaire avec des clés textuelles ou non textuelles. L'inventaire
des documents et le résolveur de chemins conservent les mutations et le
comportement face aux entrées mal formées.

Deux cas historiques sont caractérisés sans être modifiés par cette refactorisation :
un conflit d'ETag dans l'auxiliaire PATCH atteint le 404 existant avant la branche
409 du service ; annuler le propriétaire d'un aperçu retire son entrée en cours
sans terminer son futur partagé. Ce sont des limites de compatibilité, pas une
validation réussie de concurrence. Les schémas publics et le comportement
ordinaire d'écriture restent inchangés.

## Frontière du backend

La lecture et l'écriture des pages, les aperçus, la duplication, l'historique
et la corbeille sont implémentés dans `backend/domains/vault/pages`, tandis que
le téléversement des ressources, les icônes et la diffusion des images résident
dans `backend/domains/vault/assets`. La diffusion de fichiers confinée aux
chemins autorisés, les routes Library/raw/thumbnail, les jetons de fichiers
locaux, les téléversements de propriétés, les liens portables et la suppression
physique résident dans `backend/domains/vault/files`. Ces paquets séparent les
schémas de requête stricts, les adaptateurs de routes, les services applicatifs,
les dépôts et les responsables uniques des verrous mutables, des caches et des
réserves de jetons. Tout nouveau comportement du Vault relève de la frontière
du domaine correspondante.

La frontière transitoire `pages/runtime.py` préserve l'état dynamique du module
historique de routes tout en exigeant un Vault actif avant de construire des
chemins de fichiers ou des moteurs de règles. Ses modèles de requête s'appuient
désormais directement sur Pydantic, ce qui évite les classes de base dépendant
de l'environnement d'exécution sans modifier leur identité de module publique
ni le contrat HTTP généré.

`backend/domains/media` gère la résolution de la racine des médias, le parcours
récursif adapté au fournisseur et son cache dérivé persistant, les fichiers
annexes synchronisés de métadonnées et de vues enregistrées, les filtres, la
pagination, l'arborescence de dossiers à chargement différé, les téléversements
confinés aux chemins autorisés, l'extraction EXIF et la sérialisation stable des
fichiers. `backend/services/media_service.py` reste la façade Python compatible :
elle préserve la classe historique, le singleton, la forme des objets
appelables, les descripteurs, l'état et les erreurs, tout en résolvant tardivement
l'état mutable et les dépendances remplaçables. Son constructeur interne possède
désormais une annotation de retour explicite `None`, supprimant l'ancienne
exception de typage de ce constructeur sans modifier le comportement
de construction. La façade vérifie l'existence d'un Vault actif avant de franchir
une frontière du système de fichiers et utilise les contrats de médias typés
pour les racines, les parcours, les requêtes, les téléversements, les données EXIF
et les informations sérialisées des fichiers. Les modules du domaine n'importent
jamais le routeur HTTP ni la façade de compatibilité.

Les routes HTTP des médias importent directement le routeur partagé et les
services stables. `media/composition.py` préserve la résolution tardive du service
et des callbacks de duplication par des interfaces nommées ; les jetons de
fichier et verrous gardent leurs propriétaires canoniques. Le service concret
est vérifié contre le contrat des routes sans conversion des résultats.
Les valeurs JSON du fournisseur restent inchangées pour les clients Python ;
les modèles HTTP existants valident la réponse publique. La conversion unique
de façade et les annotations historiques des métadonnées restent une dette explicite.

Les routes de dessins importent directement le routeur partagé et les services
typés de dessins et d'historique. `drawings/composition.py` limite les collaborateurs
résolus tardivement à `DrawingVaultPort` : chemins, corbeille, sérialisation et
callbacks d'historique. Le port ne contient aucun membre `Any` ; son unique
conversion de compatibilité reste transitoire jusqu'à la composition indépendante
des fournisseurs historiques. Elle ne prouve pas le typage complet de la façade
ni du modèle de requête historique partagé. Les résultats ne sont pas normalisés
pour satisfaire le typage : les appels directs gardent les données originales et
les modèles HTTP imposent le contrat existant. Sauvegardes, récupération,
permissions, moment d'appel des callbacks, valeurs des métadonnées et ordre des routes sont préservés.

La composition des aperçus et des sauvegardes de pages partage également un
routeur dont le type a été précisé, pour la résolution des titres et
l'enregistrement délégué des aperçus et des écritures. L'identité des caches,
la correspondance des alias, les vérifications du Vault actif et les schémas
de routes générés restent inchangés.

Les routes de traduction et de boutons générés précisent le type de leur
routeur à liaison tardive à la frontière du module. Les opérations conservées
préservent les contrôles de rôles, les traitements en arrière-plan et la
correspondance des erreurs externes tout en restant couvertes par le typage strict.

Le stockage propre aux tables a des responsables explicites.
`assets/table_paths.py` gère les chemins confinés des ressources, les répertoires
par propriété, les révisions et les fonctions de renommage évitant les
collisions ; `assets/persistence.py` gère l'ingestion récursive des métadonnées
et la suppression confinée des ressources d'enregistrement ;
`assets/quarantine.py` gère la suppression des tables résistante aux arrêts
brutaux et la récupération au démarrage. `tables/folders.py` gère la création et
la migration du répertoire physique `BD/<database>/<table>` de la table. Ces
modules reçoivent de la façade de compatibilité des ports limités au système
de fichiers et au registre, et n'importent jamais le routeur HTTP.

`tables/routes.py` gère désormais les 23 opérations historiques de bases de
données, tables, catalogues d'options, vues enregistrées et schémas de dossiers,
dans leur ordre d'origine. Ses gestionnaires strictement typés délèguent aux
services existants de lignes, de cycle de vie, de propriétés, d'options et de
vues ; `tables/composition.py` constitue l'ensemble immuable de dépendances de
ces routes ainsi que des requêtes de lignes et de l'enrichissement des
métadonnées. `tables/security.py` n'expose que les deux fabriques typées
d'autorisation de l'espace de travail, évitant une dépendance statique du
domaine des tables envers la vaste composition d'authentification historique.
Le routeur historique enregistre les routes du domaine à plat pour rester
compatible avec les consommateurs de l'inventaire des routes et réexporte les
objets Python appelables pris en charge.

`backend/api/vault_routes.py` est désormais un module d'initialisation de
compatibilité, sans porter l'implémentation du domaine. Les modules
typés de `backend/domains/vault` gèrent les comportements restants des API,
annotations, citations, dessins, fichiers, connaissances, liens,
médias, pages, registres, tables et traductions. Le module d'initialisation
charge et enregistre ces responsables dans l'ordre historique du code source,
tandis que `facade_bridge.py` préserve les imports pris en charge, les variables
globales mutables et les points de substitution par monkeypatch à liaison
tardive. Le routeur parent conserve un inventaire à plat d'`APIRoute` et un
document OpenAPI déterministe pour les opérations conservées.
La façade n'a donc besoin d'aucune dérogation aux garde-fous du code source.

`pages/foundation.py` déclare ses fonctions avant de charger la façade. Son point
d'entrée `initialize_foundation` lie les fournisseurs existants une seule fois,
à leur position initiale dans le démarrage, même si le module des pages est
importé en premier. Les appels répétés conservent les mêmes objets de
dépendances, callbacks capturés et ordre des routes ; l'association à une autre
façade est refusée. Les tests isolés comparent les deux ordres d'importation,
les annotations résolues et le document OpenAPI complet du Vault, et vérifient
les anciennes clés YAML, les sidecars et les déplacements de fichiers. Cela
supprime un cycle d'initialisation, sans prouver le typage complet des contrats
de métadonnées historiques encore présents.

Le comportement du cycle de vie des traductions relève de
`backend/domains/vault/translation` : le chargement facultatif des fournisseurs,
la récupération des fichiers cloud, la traduction des lignes et des pages
entières, les effets minimaux sur les métadonnées et la propagation de
l'obsolescence aux éléments enfants constituent des services typés distincts.
La frontière partagée des fonctions auxiliaires pures canonicalise les identités
sources, détecte les changements traduisibles et les champs de langue,
réutilise les libellés d'options existants et ne traduit que les sous-champs
textuels des images tout en conservant leur ressource source.

Les fournisseurs de traduction sont chargés dans les blocs existants de gestion
d'erreurs au moment de la requête, par import de leurs propriétaires typés réels,
sans assertions de type sur les modules. Les fonctions retournées conservent
leur identité, leurs arguments nommés natifs et leur remplacement tardif. Les
protocoles de page décrivent le contrat positionnel commun du contenu et des
langues, avec un argument d'identifiant secret uniquement nommé. Les modules ou
membres absents gardent les mêmes erreurs HTTP ; les identifiants indisponibles
gardent le retour de clé vide. Charger ces adaptateurs ne charge aucun modèle de
traduction et ne lit aucun identifiant secret au démarrage de l'application.

L'autorisation des tables utilise les types réels de `workspace_service`.
La dépendance `get_workspace_context` capturée initialement et les résolutions
ultérieures de `require_role` gardent leur identité et leur moment de résolution ;
les contrôles renvoient la même instance de `WorkspaceContext` ou la même erreur
de permission. Les seuils des rôles, les règles d'authentification et la sélection
du workspace restent inchangés.

## Index et caches

L'index des pages accélère la production de listes, la résolution des
identifiants, l'accès au frontmatter et la recherche. L'index des wikilinks
résout les liens entrants afin que le renommage des pages puisse mettre à jour
les références. Les caches de corps et de documents analysés évitent les
lectures répétées. Chaque cache est dérivé et doit permettre une reconstruction
à froid.

`links/document_inventory.py` gère l'inventaire TTL par Vault utilisé par les
liens globaux. Il exclut l'historique et la corbeille, isole les fichiers
illisibles, inclut les tableaux de bord JSON et se replie sur un parcours du
disque lorsque l'index du fournisseur est indisponible.
`links/document_cache.py` gère les caches persistants des corps Markdown et du
frontmatter analysé, indexés par mtime. Le routeur ne fournit que les chemins
des caches actifs, l'analyseur et le composant d'écriture JSON sécurisé : le
comportement des caches est donc indépendant du fournisseur de fichiers.
`links/relation_sync.py` gère les mises à jour idempotentes du système de
fichiers et des caches lors des changements de relations directes et inverses.
La correspondance pure des schémas reste un port de règles typé distinct :
elle résout les champs de relation à partir des noms actuels normalisés et des
alias, exige un champ inverse unique sans ambiguïté et n'émet que des
opérations d'ajout ou de retrait sur les identifiants canoniques des relations.
Le routeur de compatibilité fournit les entrées-sorties des pages à liaison
tardive.

Le démarrage charge d'abord les instantanés valides du disque, puis lance
l'actualisation. Un parcours partiel du fournisseur de fichiers est signalé
comme tel et ne peut pas remplacer un cache dont on sait qu'il est complet.
Les défaillances sont isolées par fichier, de sorte qu'un fichier de substitution
disponible uniquement en ligne ou orphelin ne retire pas le reste du Vault
d'une réponse.

`pages/index_entries.py` gère les lectures bornées du frontmatter, les nouvelles
tentatives en cas de verrou cloud et la normalisation des entrées de cache.
`pages/index_service.py` gère la découverte, l'actualisation, les tables de
correspondance inverse des identifiants et les instantanés dédupliqués.
`pages/resolver.py` gère la résolution par identifiant stable, UUID canonique,
titre indexé et parcours à froid borné.
`pages/tags.py` gère l'agrégation, indépendante du fournisseur, des étiquettes
du frontmatter et des étiquettes sémantiques des tables, y compris leur
déduplication par page. Le routeur de compatibilité injecte les ports du Vault
actif, du registre, du calendrier et des caches ; aucun de ces services
n'importe donc la façade HTTP.

Le module d'exécution du registre référence les propriétaires typés réels des
callbacks et de l'état, utilise le décorateur standard de gestionnaire de
contexte pour les cycles de mutation et traite l'absence de Vault actif comme
une absence de racine des pièces jointes cloud. L'ordre des routes de registre
et de tables, le verrouillage, les caches et les candidats de pièces jointes
propres aux fournisseurs restent inchangés.

L'API centrale du Vault importe directement son routeur et ses services et
limite les collaborateurs résolus tardivement à `CoreVaultPort`. La création
de pages accepte les métadonnées ouvertes sans coercition ; l'insertion dans
l'index met à jour le propriétaire existant du cache. Les noms d'utilisateur
conservent le repli du nom vers l'adresse e-mail puis l'identifiant. La création
de notes quotidiennes transmet l'utilisateur déjà autorisé au service canonique,
au lieu d'appeler un gestionnaire HTTP avec une dépendance non résolue.
Les callbacks explicites des plugins conservent leurs deux arguments historiques.
Les permissions, contrôles de plugins, récupération des notes existantes,
verrou de création et schémas HTTP publics restent inchangés.

La composition du formatage, de la recherche, du catalogue et des exports de
citations utilise des contrats explicites de données et de callbacks, sans
conversion des résultats. Les propriétés du registre gardent leur identité ;
les consommateurs en lecture acceptent des interfaces de mapping et de séquence.
Les références importées reçoivent le contexte de l'utilisateur autorisé avec
le gestionnaire canonique ; les callbacks tardifs à deux arguments restent
compatibles. Déduplication, formats, téléchargements et erreurs Pandoc sont
inchangés. Tous les environnements conservent la désignation bibliographique dans
`GNOSI_DATA_DIR/config/references.json`. L'ancienne configuration nécessite
`scripts/migrate-reference-config.py` : cette migration explicite sans écrasement
préserve les octets, champs inconnus et l'original, avec un journal privé et un
retour arrière récupérable. Le démarrage vérifie ce prérequis avant les migrations
de bases ou les tâches. La validation temporaire ne consulte jamais les anciens fichiers.

La recherche de métadonnées, la reconnaissance PDF, la traduction d'URL, la
promotion Zotero, les mises à jour en lot et l'enregistrement des catalogues et
recherches de citations partagent cette même frontière HTTP au type précisé.
Les mécanismes de repli des fournisseurs, les permissions d'édition et
l'unicité des clés de citation restent à liaison tardive et conservent leur
comportement.

La recherche bibliographique importe directement les services et déclare sous
`TYPE_CHECKING` des alias vérifiés des propriétaires réels des callbacks, sans
conversion de modules ni de résultats. Leur remplacement tardif reste possible.
Les tests couvrent les deux ordres d'importation, les schémas HTTP exacts,
le remplacement d'un callback pendant une recherche et la préservation des
métadonnées inconnues. Le repli sur le titre des citations conserve les
erreurs natives de Python via `citations/title_regex.py` : son unique exception
documentée au contrôle de types concerne uniquement la validation native des
entrées incorrectes, jamais les données applicatives renvoyées. Les anciens types
des fournisseurs de registre et de pages restent une dette distincte.

L'import Markdown, les commentaires en ligne, les blocs synchronisés, la
navigation par liens et les mentions non liées partagent un routeur typé de
synchronisation des pages. Les modèles de requête utilisent directement Pydantic
tout en conservant leur identité de module historique, préservant ainsi les
noms des schémas, le comportement SSE et le document OpenAPI produit.

Le CRUD des annotations PDF importe directement le routeur partagé et les
dépendances d'autorisation et de persistance. Des payloads `TypedDict` nommés
décrivent les dictionnaires renvoyés aux appelants Python, sans conversion de
type ni `Any`. Les rectangles stockés conservent le décodage JSON d'origine ;
les modèles HTTP valident toujours leur forme. Les identités des schémas, le
filtrage par URI source, l'ordre par page et date de création, les permissions d'édition, les mises
à jour avec champs nuls ou omis et le schéma SQLite restent inchangés. Les tests
SQLite et HTTP isolés couvrent les deux ordres d'importation : façade d'abord
ou domaine d'abord.

L'administration du Vault échoue désormais explicitement avec une réponse
signalant l'indisponibilité du service lorsque le chemin du Vault principal
est absent, au lieu de construire un chemin à partir de `None`. Les annotations
de réponse historiques restent figées, et le renommage logique franchit
l'ancienne frontière des descripteurs ORM sans modifier les dossiers sur disque,
les slugs, les règles de purge ni les contrôles de confinement des chemins.

Le catalogue de modèles de Vault, l'installation, l'export et la soumission
modérée exposent des frontières de requête et de réponse typées. Les
gestionnaires valident chaque dictionnaire avant de le renvoyer, tout en
désactivant la publication des modèles de réponse sur les routes de
compatibilité ; les schémas FastAPI figés et le contrat de dictionnaire pour
les appels directs restent ainsi inchangés. Les vérifications de signature,
les constats de confidentialité, les paquets déterministes et le retour
arrière en cas d'échec d'enregistrement restent inchangés.

## Fournisseurs de fichiers

Au démarrage ou au changement de Vault, le téléchargement de toutes les métadonnées cloud de `.gnosi` est demandé, notamment les compétences, plugins, sidecars, l’état du Wiki, icônes et sauvegardes. Le lecteur demande également les fichiers individuels à la demande. Deux processus auxiliaires et des délais de dix secondes bornent le travail du fournisseur ; les lectures concurrentes partagent une demande et les échecs imposent trente secondes avant une nouvelle tentative. Les lectures asynchrones renvoient une erreur 503 récupérable sans bloquer la boucle d’événements. Les métadonnées distantes ne sont jamais remplacées par des valeurs par défaut : les lecteurs propagent l’indisponibilité et les écritures atomiques exigent que le fichier original soit disponible localement. Les fichiers inexistants peuvent être créés normalement. Le téléchargement en arrière-plan exclut les arbres de liens symboliques. Si le fournisseur échoue, la disponibilité ne peut être garantie ; la configuration critique reste fermée par sécurité.


L'abstraction des fournisseurs sélectionne un comportement adapté au stockage
local, au File Provider générique de macOS, à OneDrive, à iCloud Drive, à Google
Drive, à Nextcloud ou à Dropbox. Le code ordinaire du domaine continue de
travailler avec `Path` ; l'adaptateur ajoute la détection des fichiers de
substitution, l'hydratation, la disponibilité et la correspondance des chemins.
Définissez explicitement `GNOSI_FILES_PROVIDER` lorsque la détection automatique
du chemin est ambiguë.

Sur macOS, Gnosi lit les fichiers cloud sélectionnés avec l’auxiliaire signé
`Contents/Resources/native/gnosi-file-access`. Une lecture coordonnée par
`NSFileCoordinator` fournit les octets et la révision à partir du même
descripteur ouvert. Les consommateurs conservent une copie locale privée pendant
le décodage, l’extraction de texte ou le service de plages HTTP. Les demandes
simultanées d’une même révision partagent le téléchargement. La file réserve de
la capacité aux lectures actives lorsque des aperçus ou préchargements sont en
attente. Chaque lecture sélectionne un fichier et respecte les choix de
conservation du Vault. Docker conserve l’auxiliaire de l’hôte. Les modes `open`
et `direct` restent des options explicites.

La réponse HTTP indique la cause d’indisponibilité. Les téléchargements en
attente et les déconnexions renvoient 503 avec un délai. Un défaut de permission
renvoie 403 et un disque plein renvoie 507. L’interface peut retenter une lecture
dans la limite de son délai. Chaque tâche persistante gère ses nouvelles
tentatives et ses points de reprise.

La découverte de l'index utilise les indicateurs de fichiers sans données pour
conserver des références accessibles sans ouvrir tous les documents cloud.
Les entrées existantes plus complètes survivent aux fichiers illisibles ; la
matérialisation n'a pas besoin de modifier le mtime pour actualiser une référence.
Une analyse initiale échouée n'est pas marquée comme initialisée. La navigation
latérale et la table demandée obtiennent les métadonnées nécessaires, tandis que
les lectures de pages et de pièces jointes matérialisent le fichier sélectionné.
Le préchargement massif de l'arbre critique est désactivé par défaut
pour l'accès coordonné natif.

La validation du code du 14 septembre comprend des tests synthétiques d'échec,
d'annulation, de déduplication et d'absence de lectures massives, ainsi qu'une
lecture réelle d'un fichier de substitution OneDrive. Ce téléchargement a pris
2,2 secondes ; les lectures directes suivantes du même fichier de 3,9 KiB ont pris
0,24–1,03 ms, sans mesurer le rendu complet de la page.

Le changement est empaqueté dans le DMG local signé ad hoc
`Gnosi-3.0.2-on-demand-arm64.dmg`, puis installé depuis cette image. Le backend
empaqueté a réussi un test isolé des vaults, pages et favoris. Un PDF OneDrive réel
de 428 327 octets, initialement sans données ni blocs locaux, est devenu disponible
via l'endpoint Library de l'application installée. Une requête HTTP Range de
16 octets a pris 3,5959 secondes au premier accès et 14,8 ms au suivant ; les deux
ont renvoyé 206 et un en-tête PDF. Ce ne sont pas des mesures du rendu complet du
document. L'application installée liste les trois vaults existants ; sa barre
latérale renvoie 2 672 pages et 19 favoris, et l'interface ouvre un favori avec le
contenu de sa page. L'option d'éjection seule de l'image a également été testée avec
succès. Il ne s'agit pas d'une release publiée ou notarisée par Apple ; les autres
fournisseurs cloud et Windows n'ont pas été testés en conditions réelles.
L'affichage immédiat de tous les favoris sur un nouvel appareil nécessite encore
des métadonnées de navigation portables : les noms de fichiers ne permettent pas
de déduire les favoris présents uniquement dans un document non téléchargé.

Les chemins du File Provider Dropbox sont détectés explicitement. Un service
inconnu sous `~/Library/CloudStorage` sur macOS utilise l'adaptateur
`fileprovider` sans effets de bord ; tout dossier entièrement synchronisé ou
monté de manière ordinaire utilise `local`. Un nouvel adaptateur nommé n'est
nécessaire que pour un signal de fichier de substitution différent ou un
mécanisme d'hydratation propre au fournisseur. `GNOSI_DATA_DIR` reste local
quel que soit le fournisseur du Vault.

Seuls le Markdown portable du Vault et les pièces jointes peuvent résider dans
une arborescence synchronisée. Les bases SQLite, les verrous, les caches
dérivés, les secrets et `GNOSI_DATA_DIR` restent dans le stockage local de
l'application. Un dossier Nextcloud entièrement synchronisé se comporte comme
`local` ; les déploiements avec fichiers virtuels utilisent le fournisseur
correspondant ou l'adaptateur générique `fileprovider`. WebDAV et les API cloud
directes sont des transports de transfert ou de sauvegarde, pas un stockage
actif pour SQLite. La destination des sauvegardes et le fournisseur du Vault
sont configurés indépendamment.

## Pièces jointes et propriétés contenant des fichiers

Lorsqu’une recherche par ISBN ou DOI complète les auteurs d’une ressource qui possède déjà une clé de citation, la recherche de citations suivante lit les auteurs mis à jour dans les métadonnées enregistrées.

Dans les tableaux et les galeries, l’action d’ouverture des ressources utilise
les pièces jointes locales. Le point d’accès `POST /api/vault/open-resource`
accepte un chemin de fichier ou une liste de pièces jointes et renvoie le code
HTTP 404 si aucune pièce jointe locale ne peut être résolue. Une ancienne
requête contenant aussi un URI Zotero peut ouvrir sa pièce jointe locale.

Les écritures choisissent une destination autorisée dans le Vault actif,
normalisent les noms, évitent les collisions et renvoient des métadonnées
portables. Les liens de fichiers sont rattachés à la racine de l'hôte courant
au moment de la lecture. Les opérations de téléversement et de suppression
vérifient le confinement ; un chemin fourni par le client ne constitue jamais
une autorisation suffisante.

Les gestionnaires des routes de ressources et de fichiers sont des exports
canoniques du domaine. Le routeur historique du Vault les enregistre à leurs
positions historiques et injecte des ports limités aux recherches dans le
registre, à la résolution des chemins et à la sélection des fournisseurs. Il ne
doit pas gérer une seconde table de correspondance des jetons locaux, un second
verrou d'icônes personnalisées ni un second sémaphore de flux de fichiers. Les
décorateurs répétés `/local-file/{token}` conservent leur ordre de routes
d'origine, de bas en haut, et chaque déplacement structurel doit préserver les
en-têtes de streaming et le document OpenAPI exact.

Les métadonnées contenant des fichiers sont normalisées récursivement sans
modifier leur structure de liste ou d'objet. Les chemins `Assets/` existants et
les URL HTTP distantes restent des références ; les URL de données et les
fichiers locaux approuvés sont copiés atomiquement dans le répertoire de
ressources de la propriété. Le nettoyage physique résout chaque candidat sous
la racine `Assets` du Vault actif avant de le supprimer, empêchant ainsi une
chaîne de traversée de chemins dans le frontmatter de sortir du Vault.

## Corbeille et opérations destructives

`drawings/service.py` gère la découverte des dessins Tldraw et des anciens
dessins Excalidraw, les lectures, les instantanés d'historique soumis à un
délai minimal, les écritures atomiques et la suppression récupérable. Les
opérations sur le système de fichiers s'exécutent hors de la boucle
d'événements, et la suppression réutilise le même contrat de fichier annexe
de corbeille du Vault que les pages.

La suppression ordinaire est récupérable : les pages et les ressources
associées passent par le modèle de corbeille du Vault. La purge est distincte
et supprime le contenu ainsi que les métadonnées dérivées et les relations
inverses. `trash/purge.py` gère le passage irréversible sur le système de
fichiers et le nettoyage de l'historique, des fichiers annexes de métadonnées
et des commentaires, derrière les ports à liaison tardive de la façade.
La suppression d'un Vault du registre retire par défaut la ligne logique du
registre ; la suppression physique du dossier exige un signal explicite
distinct et des contrôles de confinement renforcés.

La suppression d'une table commence par déplacer atomiquement chaque
arborescence de ressources appartenant à la table vers
`.gnosi/pending-cleanup/table-assets/in-progress-*` et par écrire un manifeste
confiné. La validation du registre renomme ensuite ce répertoire en `ready-*`
avant une purge en arrière-plan. La récupération au démarrage restaure une
quarantaine en cours lorsque la table existe encore, la purge lorsque le
registre persistant atteste la suppression et laisse intactes les entrées
illisibles ou inconnues. Les révisions de ressources couvrent les liens
symboliques sans suivre leurs cibles et empêchent la suppression après un
aperçu obsolète.

## Modèles de Vault

Le dépôt de modèles est un catalogue signé utilisé à l'exécution ; les
ressources des paquets ne sont pas suivies dans le dépôt Git de l'application.
La création à partir d'un modèle vérifie, avant toute écriture, la signature
détachée de l'index, le SHA-256 du paquet, la signature de l'éditeur, le manifeste,
l'inventaire des fichiers, les limites de l'archive, les chemins, les types de
fichiers et les liens. L'extraction se déroule dans un répertoire frère
temporaire sous la racine des Vaults. Le répertoire complet est mis en place
atomiquement, puis seulement enregistré dans la base de gestion : un échec ne
peut donc pas exposer un Vault partiel.

La validation des archives se décompose en validation bornée des entrées,
décodage du manifeste, comparaison de l'inventaire et contrôles d'intégrité du
payload. Ces étapes pures et typées conservent le même contrat de paquet qui
refuse l'opération en cas d'erreur, tout en maintenant chaque fonction
auxiliaire sous la limite de complexité du backend.

L'export repose sur une liste d'autorisation et est déterministe. Il exclut
`.gnosi`, les plugins, les magasins de confiance, le courrier, la corbeille,
l'historique, le contenu exécutable, les fichiers d'environnement, les liens,
les fichiers illisibles et les contenus trop volumineux. Un aperçu répertorie
chaque fichier inclus ou exclu et analyse des fichiers texte de taille bornée
pour détecter des valeurs ressemblant à des identifiants d'accès. Les éléments
détectés nécessitent une confirmation explicite. Les plugins recommandés sont
des identifiants dans le manifeste ; le code exécutable des plugins n'est jamais
transporté dans un modèle de Vault.

La soumission publique est distincte de l'export et exige un accès
administrateur. Elle utilise un intermédiaire de modération facultatif plutôt
que des identifiants GitHub intégrés à Gnosi. Les champs supplémentaires des
accusés de réception propres à cet intermédiaire sont préservés sans perte par
un modèle de réponse autorisant les champs supplémentaires ; les payloads
d'échec du catalogue conservent leur structure historique pour la récupération
hors ligne et après une erreur de signature.

## Invariants de concurrence

`daily/service.py` gère la découverte de dossiers et de tables indépendamment
du fournisseur, la normalisation des dates, l'initialisation à partir de
modèles, la production de listes et le processus atomique de récupération ou
de création des notes quotidiennes. Le routeur de compatibilité conserve les
décorateurs FastAPI publics et injecte les commandes de pages à liaison tardive
afin que les plugins et les tests existants conservent leurs points de
substitution.

- Les ETags obsolètes entraînent le rejet des écrasements.
- La création de registres et de notes quotidiennes utilise de nouvelles
  vérifications protégées contre les courses concurrentes.
- Les mises à jour des pages, du registre, de l'index des liens et des fichiers
  annexes restent cohérentes après un renommage ou une suppression.
- Les chemins absolus reçus d'un client sont résolus sous des racines approuvées.
- Les liens symboliques et la traversée de chemins ne peuvent pas sortir du
  périmètre du Vault sélectionné.
- L'extraction d'un modèle ne peut pas publier un répertoire partiel ni
  l'enregistrer prématurément.
- Les exports de modèles ne peuvent pas inclure l'état d'exécution ni le
  contenu exécutable des plugins.
- Les allers-retours Markdown préservent le contenu sensible à l'échappement
  et la syntaxe des wikilinks.

## Frontend

`VaultDashboard` gère l'historique de navigation et sélectionne les interfaces
de page, de table, de dessin, de galerie, de tableau, de calendrier, de
chronologie, de flux ou de lecture. `VaultShell` fournit le cadre ; des
composants spécialisés implémentent les éditeurs et les vues. Le frontend met
en cache l'état des interactions, mais considère le contenu des pages et les
ETags du backend comme faisant autorité.

Le déplacement révisé place `VaultDashboard.tsx` à la racine de la feature et
son orchestration dans `features/vault/dashboard/`. La composition des tables
et l'édition des cellules résident dans `features/vault/views/vault-table/` ;
les champs et options du schéma dans `features/vault/schema/schema-config/` ;
les propriétés de page, documents enrichis, effets et persistance dans
`features/vault/editor/block-editor/`. Le rendu, les hooks d'enregistrements
et les contrôles de vue réutilisables appartiennent à `shared/editor/`,
`shared/records/` et `shared/record-views/` ; ils n'importent jamais l'UI du Vault.
Un module n'est public que via la racine de la feature ou son entrée exacte
révisée dans le manifeste ; un fichier de composition n'est pas public par défaut.
Ces changements préservent routes API et formats de stockage ;
la vérification d'intégration reste une étape distincte.

Les transitions de Markdown vers la vue visuelle publient les brouillons en
attente avant de monter l'éditeur enrichi, empêchant ainsi un contenu parent
obsolète de remplacer une modification non enregistrée. Les sauvegardes
limitées aux métadonnées omettent le corps ; les formules par défaut préservent
les valeurs imbriquées des relations et des plugins. Les tests de régression
couvrent ces transmissions, ainsi que les identifiants des options du schéma,
l'identité des lignes de table et les extensions de métadonnées inconnues.

### Continuité des onglets de documents

Les onglets ouverts de page, tableau et PDF conservent leurs vues montées après
la première visite, même lorsqu'un document passe entre le panneau principal et
les panneaux divisés. Fermer un onglet libère sa vue. Revenir du PDF d'une
citation restaure le focus sur la carte d'origine de la galerie et les positions
de défilement imbriquées sans défiler lors de la prise de focus ; la navigation
par flèches reprend depuis cette carte. Les défilements de mise en page en
attente ne peuvent pas remplacer la position enregistrée, et une entrée au
clavier ou au pointeur annule toute frame de restauration restante.

Les panneaux masqués sont inertes. Leurs raccourcis globaux de sélection,
d'édition et de navigation cèdent aux panneaux visibles, et leurs menus rendus
dans des portails sont masqués avec l'onglet propriétaire. L'expansion des
groupes de galerie est conservée par session, page et vue d'ancrage enregistrée,
plutôt que par les identifiants de bloc régénérés de l'éditeur. Cet état
d'interaction ne modifie ni le contenu des pages, ni les définitions de vues
enregistrées, ni les ETags.

## Points de vérification

Exécutez les tests de concurrence ETag, de confinement des chemins,
d'entrées-sorties sécurisées, de courses concurrentes du registre, de renommage,
de corbeille et de purge, de numérotation des pièces jointes, de relations,
d'actualisation des index, ainsi que des parcours Vault représentatifs avec
Playwright. Les incidents liés aux fournisseurs cloud exigent également la
lecture réelle d'un fichier de substitution, car les tests locaux sur jeux
de données ne peuvent pas reproduire le comportement de File Provider.

## Récupération des métadonnées de la barre latérale

Le résumé et l’arbre compact de la barre latérale récupèrent les entrées incomplètes de la racine, du Wiki et des tableaux de bord via le fournisseur de fichiers actif avant de relire leurs métadonnées. Cela s’applique aussi aux instantanés en cache. La récupération restaure les identifiants canoniques et parents, les indicateurs de base de données, les favoris et les icônes, actualise la recherche par identifiant et reconstruit l’instantané versionné pour supprimer les doublons. Les entrées complètes et les catalogues de tables ne déclenchent pas cette récupération. Les lectures partielles de l’en-tête réessaient les deux codes d’erreur transitoire du cloud (11 et 35), avec un tampon et un état des délimiteurs vides à chaque réouverture du fichier. Les lectures échouées conservent les métadonnées existantes en cache.

Changer de bibliothèque avec une note ouverte ferme son éditeur. BlockNote peut détruire la vue ProseMirror avant que React exécute le nettoyage de navigation des éléments intégrés. Ce nettoyage restaure les gestionnaires de clavier précédents uniquement si la vue est encore active et conserve les gestionnaires installés ; il ne rappelle jamais `setProps` sur une vue détruite. Les tests de régression utilisent une vraie vue ProseMirror et couvrent les deux ordres de fermeture afin qu’une exception ne supprime pas toute l’interface.

## Reprise des créations par périmètre et téléchargements manuscrits

Les demandes de création enregistrent un reçu privé et des checkpoints avant les effets récupérables. La reprise conserve l’ID original de la page et les entrées typées figées, vérifie les révisions du document et de la configuration, et contrôle l’accès avant chaque effet. Seul le travail non commencé est rejoué. Une étape d’index commencée ne peut être réconciliée qu’après vérification des entrées enregistrées et de la postcondition actuelle ; les autres effets incertains restent bloqués. La reprise ne sélectionne jamais de code exécutable à partir de données stockées. Le navigateur consulte la demande enregistrée et ouvre la page existante au lieu de créer un doublon après une réponse perdue.

Le vault effectif sélectionné par en-tête, query ou cookie est également l’identité utilisée par l’autorisation. Un vault explicitement absent, non autorisé ou non monté échoue sans se rabattre sur un autre vault.

L’ouverture du canvas de dessin ne télécharge ni ne charge automatiquement un modèle OCR. L’état distingue poids absents, téléchargement, téléchargé, chargement, annulation et échec. L’annulation est limitée au propriétaire et concerne le transfert, pas une inférence active. Les fichiers ne deviennent visibles dans le cache qu’après vérification de leur taille et checksum ; les fichiers partiels sont supprimés. L’interface affiche la taille transférée et l’état traduit. Les essais synthétiques de transfert et de canvas vérifient ces contrats, sans attester la précision sur des manuscrits réels ni les fichiers cloud non matérialisés.

Le backend de bureau inclut SciPy pour que Transformers puisse charger le modèle de reconnaissance sur le processeur. Avec le modèle TrOCR par défaut, Gnosi lit le vocabulaire et les règles de fusion d’origine de RoBERTa et traite les images des traits avec Pillow. Le test du backend empaqueté vérifie que la reconnaissance est disponible même lorsque le cache du modèle est vide.

## Notes générées, références lisibles et révision des connaissances

Le type d’idée est une affectation par IA par défaut selon l’ID de propriété, indépendamment des champs d’index. Le contrat existant des dimensions transmet les libellés traduits autorisés et une brève justification `classification_reason` ; les valeurs vides représentent une abstention expliquée. Les affectations explicites copiées, fixes ou vides sont prioritaires. L’interprétation, la révision et l’enregistrement conservent la valeur, et `llm_wiki_idea_classification` enregistre sa version, sa méthode et sa provenance. Le retraitement préserve les valeurs modifiées manuellement. Une classification ancienne absente doit être complétée, sans appliquer Concept implicitement.

Le Cerveau ne crée, ne lie et ne renseigne plus l’état de vérification ni la date de dernière révision. L’état de travail et les dates système appartiennent à l’application ; les affectations de la ressource ne peuvent pas les écraser. Les nouvelles notes de lecture sont des brouillons. L’état existant et la date de création sont conservés lors du retraitement. La catégorie des notes anciennes fondée sur les dates est retirée ; l’API conserve `stale` comme liste vide avec un compteur nul pour compatibilité. Les notes générées remplacées restent un signalement distinct.

La commande explicite de migration est `python -m backend.domains.llm_wiki.note_migration --vault /path/vault --output /private/report --action preview`. Les actions `classify`, `apply` et `rollback` séparent le travail gouverné du modèle de la modification des données. La simulation ne fait que lire ; la classification réutilise les résultats des notes inchangées et les budgets de lecture existants sans réinitialiser les dépenses. L’application retire les champs et les références des vues et de la configuration par ID et rôle, conserve le corps et les autres métadonnées, vérifie une sauvegarde compressée, compare chaque original avant écriture et journalise la progression pour la reprise. Les sauvegardes et rapports doivent rester hors du vault synchronisé et de Git. La migration du schéma enregistre `note_fields_revision` et son exécution répétée est idempotente. L’action facultative `retire` applique uniquement le retrait des champs et le nettoyage de l’état de travail, signale la classification en attente et ne sollicite aucun modèle ; utiliser un répertoire de sortie distinct pour chaque phase appliquée.

Le traitement des ressources crée des notes de lecture avec le statut `Esborrany` et les dates canoniques de création et de modification de la table. Le retraitement conserve la date de création et le statut de travail existant, actualise la modification et préserve les identifiants stables et le texte de l'utilisateur.

Les liens internes affichent les titres actuels dans les éditeurs, relations, tables, galeries, kanban, recherches, graphes, mentions et prédécesseurs de planification. Le résolveur partagé accepte les identifiants, routes de page, deux ordres de wikilink et citations de ressources `gnosi-cite:`. Les références inconnues affichent un texte provisoire localisé pendant le chargement du titre. Les index de relations conservent leurs clés gérées et identifiants enregistrés avec des libellés lisibles.

Les aperçus de lecture masquent les commentaires HTML de traitement, dont les délimiteurs `<!-- ... -->`. Les commentaires littéraux dans les blocs de code et le code en ligne restent visibles ; le Markdown enregistré est préservé.

Pour proposer des connexions avec l’IA, Gnosi sélectionne localement des notes de lecture et des notes permanentes. Il écarte les modèles, les notes remplacées et les lectures en attente de révision. Si l’ensemble dépasse 32 Kio, Gnosi alterne les ressources et privilégie les mots rares qu’elles ont en commun. Certaines connexions peuvent échapper à la sélection. Gnosi envoie au plus une demande de génération et l’omet si aucune comparaison n’est possible.

Chaque nouvelle proposition relie deux ou trois notes issues de ressources connues différentes ou inclut une note permanente. Elle doit expliquer le lien et citer un extrait de chaque note dans le même ordre. Gnosi vérifie que les extraits figurent dans les notes correspondantes. Le lecteur juge l’interprétation. Chaque analyse ajoute au plus huit nouvelles propositions à examiner.

Les connexions des connaissances demandent leurs textes dans la langue active via le paramètre de requête facultatif `locale`. L'agent des connaissances traduit uniquement les titres et explications et met en cache chaque langue par proposition. Les preuves et identifiants des notes sont conservés. Les lectures du cache évitent un nouvel appel au modèle et une proposition rejetée pendant la traduction n'est pas restaurée.

Le dialogue de révision regroupe les notes et ressources concernées en catégories dépliables avec des liens par titre et des lots de vingt entrées. Ouvrir un résultat ferme le dialogue et ouvre son enregistrement. La vérification des notes orphelines reconnaît `[[id|title]]` et `[[title|id]]`. La révision ne retraite pas automatiquement les ressources et ne crée pas de note permanente.

Sur le bureau, la sélection des fichiers et dossiers utilise la capacité IPC fiable et validée `pick-filesystem` et le dialogue natif du système. Annuler ferme le sélecteur sans appliquer de sélection ; les sélections multiples conservent le type de fichier ou dossier de chaque chemin. Windows et Linux proposent d'abord un choix natif entre fichiers et dossiers pour la sélection combinée. Le navigateur interne reste disponible aux clients web sans le pont de bureau.

L’en-tête d’un seul document affiche Fermer l’onglet uniquement lorsque l’identifiant actif correspond à un onglet ouvert. Conserver un onglet inactif ne doit pas afficher l’action de fermeture sur l’écran d’accueil. Les contrôles d’ouverture et de recherche restent disponibles, et fermer le dernier onglet actif supprime son bouton de fermeture.

Ajoutez `--resource-id <id>` à `preview` pour classer un seul document ; les actions suivantes réutilisent cette sélection enregistrée. La classification lie le propriétaire personnel vérifié, exclut les contextes joints et les mémoires révisées, désactive les délégations et réserve au maximum 4 096 tokens de sortie par lot sans modifier les plafonds de dépenses.

Les titres repliables acceptent Alt/Option+Entrée lorsque le curseur est dans le titre. Le bouton natif est accessible avec Tab et activé avec Entrée ou Espace, avec un focus visible, une étiquette traduite et l’état développé. L’activation conserve le curseur ou le focus du bouton et l’état de déploiement enregistré. Entrée sans modificateur conserve son comportement d’édition ; les paragraphes enfants, les contrôles intégrés et la composition de texte ne replient pas une section parente.

La traduction interne des lignes et pages crée les enregistrements dérivés via le service canonique de création des pages, sans appeler un handler HTTP avec des dépendances FastAPI non résolues. Les remplacements de création à deux arguments restent pris en charge. Le test d’intégration des catalogues active explicitement la traduction dans le Vault temporaire pour atteindre la règle de blocage des brouillons.

## Révisions de la lecture des détails Markdown

La lecture d’une page Markdown associe le corps et son ETag au même instantané coordonné. `read_page_revision` calcule un identifiant `sha256-` à partir des octets d’origine et des indicateurs persistants du fichier annexe dans leur forme canonique, avant la résolution asynchrone du titre. Un changement d’horodatage dans le cloud reste sans effet. Modifier l’une des deux entrées invalide la révision même si la taille et la date restent identiques. Les clients utilisant un ancien identifiant temporel doivent relire la page avant de l’enregistrer. En cas de conflit, le contenu le plus récent est préservé.

## Présentation des aperçus de recherche

Les résultats de recherche renvoient un texte lisible plutôt que des fragments du Markdown enregistré. Les extraits retirent les marques de titres, d’emphase, de liens, de tableaux et de tâches, conservent le texte visible des colonnes, encadrés et sections repliables, et omettent les blocs de code et la configuration JSON sérialisée. La conversion précède la troncature afin que les longues destinations des liens ne déplacent pas la correspondance visible. L’évaluation de la requête et la ligne source renvoyée utilisent toujours le document original.

La recherche classe les documents correspondants avant de générer les extraits, étiquettes et lignes d’origine uniquement pour la page de résultats demandée. Le total et l’ordre déterministe restent indépendants de la pagination.

La boîte de recherche globale utilise `ModalPortal` dans le corps du document et la couche partagée `--z-command`. Les en-têtes des tableaux intégrés et leurs commandes restent sous le fond assombri, même lorsque la page crée son propre contexte d’empilement. Échap et la navigation des résultats conservent le comportement modal existant.

La recherche résout les dossiers des tables, les alias des titres et les schémas une fois par requête. La normalisation des accents conserve le contrat des classes de combinaison Unicode avec une table partagée. **Modifier avec l’IA…** ouvre une demande pour toute la page avec une instruction suggérée pour mettre des passages en gras. Le résultat complet est prévisualisé avant que **Appliquer la modification** remplace le document original. Si le document change, est verrouillé ou si la page change, l’ancien aperçu est refusé ; générer ne sauvegarde pas l’article.

Les sérialiseurs des copies générées de vues échappent les débuts de commentaires HTML dans les éléments de liste, les en-têtes et les cellules, et encodent les identifiants de vue incompatibles avec les attributs de commentaire. Les valeurs des lignes ne peuvent donc pas créer de limites structurelles de résultat. La publication web rejette séparément les anciennes structures de résultat ambiguës et préserve les octets et l’empreinte de la page native tout en projetant son texte rédigé.

## Nettoyage coordonné des baux d’instantanés

`backend/platform/files/snapshots.py` suit explicitement les attentes en cours, les baux actifs des consommateurs et la rétention des transferts sur chaque répertoire privé `VaultFileSnapshot` (`_SnapshotState`). `backend/utils/metadata_io.py` et `await_snapshot` réclament ou libèrent leurs emplacements d’attente de manière déterministe, afin que le répertoire temporaire d’instantané soit supprimé dès la fermeture du dernier bail, l’annulation du dernier demandeur ou l’expiration d’un transfert, sans attendre le dépilement du thread de travail ni le ramasse-miettes. `TemporaryDirectory` reste le mécanisme de secours pour les appelants directs qui inspectent un résultat `Future` sans prendre de bail.

## Listes imbriquées et progression de la révision

L’éditeur et l’aperçu Markdown replient initialement les éléments contenant des sous-listes. Utilisez le chevron pour en voir le contenu. L’éditeur accepte également `Alt+Enter`. Le repli conserve le contenu enregistré.

La boîte de dialogue explique les erreurs d’estimation et les contrôles qui restent à effectuer lors de la publication avec avertissements. La division d’un groupe conserve toutes les objections. Une note individuelle passe en révision manuelle après trois échecs ou si plus de six objections restent en suspens. Les autres notes peuvent avancer. Les phases compatibles réutilisent le préfixe commun de la requête et conservent les données individuelles et le schéma de réponse.

## Onglets de documents et opérations sur les enregistrements

Le menu de bureau envoie `gnosi:new-page` pour ouvrir le formulaire de création et `gnosi:quick-open-document` pour ouvrir le sélecteur de documents. Sous macOS, les raccourcis sont respectivement `Command+N` et `Command+T`. Le formulaire propose la page parente ou la table active. Pour une table, choisissez un modèle ou un enregistrement vide. Si vous appuyez sur Entrée pendant le chargement des modèles, le formulaire attend que la sélection soit déterminée.

Les actions de la carte s’ouvrent hors de son cadre pour rester visibles sur les fiches courtes. La table intégrée affiche une notification pendant la mise à la corbeille des enregistrements. La traduction des lignes exécute le traducteur synchrone de champs avec `asyncio.to_thread` pour laisser la boucle événementielle disponible.
