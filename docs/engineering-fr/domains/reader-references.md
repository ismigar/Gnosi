---
status: implemented
last_verified: 2026-12-30
source_paths:
  - backend/domains/vault/citations/apple_books_api.py
  - backend/domains/vault/citations/apple_reading.py
  - backend/services/resource_kind.py
  - backend/tests/test_apple_books.py
  - backend/services/podcast_brief_review.py
  - backend/services/podcast_automatic.py
  - backend/services/podcast_brief_edits.py
  - backend/agent/behavior/operations/podcast/revision-contract.md
  - backend/agent/behavior/operations/podcast/brief-review-contract.md
  - backend/agent/behavior/operations/podcast/assignment-contract.md
  - backend/services/podcast_outline.py
  - backend/services/podcast_policy.py
  - backend/domains/configuration/source_sections_schema.py
  - frontend/src/features/vault/properties/sourceSectionRelations.ts
  - backend/domains/llm_wiki
  - backend/services/llm_wiki.py
  - backend/services/reading_queue.py
  - backend/services/reading_replacement.py
  - frontend/src/features/literature/records/process-resource
  - backend/services/llm_wiki_reading_runtime.py
  - frontend/src/shared/notifications/resourceProcessingError.ts
  - frontend/src/features/vault/properties/FileAttachmentField.tsx
  - backend/domains/reader
  - backend/domains/literature
  - backend/domains/literature/review_logic.py
  - backend/domains/literature/connectors
  - backend/api/reader.py
  - backend/models/reader.py
  - backend/models/pdf_annotation.py
  - backend/api/vault_routes.py
  - backend/domains/vault/citations/exporting.py
  - backend/domains/vault/citations/normalizers
  - backend/domains/vault/citations/cover_metadata.py
  - backend/domains/vault/citations/metadata_lookup.py
  - frontend/src/features/vault/dashboard/useSources.ts
  - frontend/src/shared/resources/pdfCover.ts
  - backend/api/literature_routes.py
  - backend/services/literature_models.py
  - backend/services/academic_connectors.py
  - backend/services/lookup_normalizers.py
  - backend/services/literature_service.py
  - backend/services/literature_review_service.py
  - backend/services/literature_import_service.py
  - backend/services/literature_ai_service.py
  - backend/services/references_io.py
  - backend/services/import_dedup.py
  - backend/services/audio_summarizer.py
  - backend/services/podcast_feedback.py
  - backend/services/podcast_briefing.py
  - backend/services/podcast_feedback_repair.py
  - backend/agent/behavior/operations/podcast/feedback-contract.md
  - frontend/src/features/reader
  - frontend/src/features/literature
  - frontend/src/features/literature/settings/ResourcesPluginConfig.tsx
  - frontend/src/features/reader/zotero/ZoteroReaderTab.ts
tests:
  - backend/tests/test_reading_safe_retirement.py
  - backend/tests/test_reading_publication_identity.py
  - backend/tests/test_reading_queue.py
  - frontend/src/features/literature/records/ProcessResourceBudget.test.tsx
  - frontend/src/features/literature/records/ProcessResourceWarnings.test.tsx
  - backend/tests/test_podcast_brief_edits.py
  - backend/tests/test_podcast_bounded_rewrites.py
  - backend/tests/test_podcast_synthesis_context.py
  - backend/tests/test_podcast_preparation.py
  - backend/tests/test_podcast_feedback.py
  - backend/tests/test_podcast_feedback_repair.py
  - backend/tests/test_podcast_feedback_repair_transport.py
  - backend/tests/test_reader_source_registry.py
  - backend/tests/test_reader_source_routes.py
  - backend/tests/test_feed_ingester_savepoint.py
  - backend/tests/test_mail_ingester_savepoint.py
  - backend/tests/test_pdf_extraction_cache.py
  - backend/tests/test_llm_wiki_source_sections.py
  - frontend/src/features/vault/properties/sourceSectionRelations.test.ts
  - backend/tests/test_llm_wiki_recovery.py
  - backend/tests/test_llm_wiki_contextual_reading.py
  - backend/tests/test_llm_wiki_reading_runtime.py
  - frontend/src/shared/notifications/resourceProcessingError.test.ts
  - backend/tests/test_reference_covers.py
  - frontend/src/features/vault/dashboard/useSources.test.tsx
  - frontend/src/shared/resources/pdfCover.test.ts
  - frontend/src/features/vault/properties/FileAttachmentField.test.tsx
  - backend/tests/test_reader_analysis_domain.py
  - backend/tests/test_pr6_domain_facades.py
  - backend/tests/test_vault_export_domain_contract.py
  - backend/tests/test_citation_key_and_pubmed.py
  - backend/tests/test_references_io.py
  - backend/tests/test_import_dedup.py
  - backend/tests/test_llm_wiki_pdf_annotations.py
  - backend/tests/test_e2e_import_references_item_type.py
  - backend/tests/test_literature_models.py
  - backend/tests/test_academic_connectors.py
  - backend/tests/test_academic_connectors_domain_contract.py
  - backend/tests/test_lookup_normalizers.py
  - backend/tests/test_html_meta_attr_order.py
  - backend/tests/test_literature_service.py
  - backend/tests/test_literature_import_service.py
  - backend/tests/test_literature_review_service.py
  - frontend/src/features/reader/ReaderDashboard.test.tsx
  - frontend/src/features/reader/page/ReaderArticleContent.test.tsx
  - frontend/src/features/reader/page/ReaderResourceButton.test.tsx
  - frontend/src/features/reader/public-entry.test.ts
  - frontend/src/features/literature/LiteraturePage.test.tsx
  - frontend/src/features/literature/public-entry.test.ts
  - frontend/src/features/literature/settings/ResourcesPluginConfig.test.tsx
---

# Lecteur, références et citations

Les domaines frontend strictement typés `features/reader/` et
`features/literature/` gèrent leurs pages, composants locaux, états et tests.
Chacun expose une entrée publique différée, afin de charger indépendamment
la lecture des flux et la recherche bibliographique. Les styles de Literature
conservent leur ordre de cascade dans la fonctionnalité. Les adaptateurs de
requêtes partagés, l'intégration Zotero, la configuration des fournisseurs et
le rendu des citations ne sont pas dupliqués dans ces domaines.

L’en-tête de la recherche bibliographique place le bouton du profil à côté de Recherche et Révisions. Le bouton ouvre l’éditeur de l’assistant affecté à la recherche bibliographique dans la fenêtre de configuration. À la fermeture de cette fenêtre, le focus revient au bouton et la recherche est conservée. Le bouton se met à jour lorsque la configuration est enregistrée.

Les routes, le stockage, l'analyse et les sources du Reader résident désormais
dans `backend/domains/reader/`; les dépôts, la recherche, la synchronisation et
le stockage bibliographique dans `backend/domains/literature/`. Les anciens
modules API et de services restent des façades de compatibilité aux contrats
publics inchangés.

L'analyse Reader dépendant du vault, l'accès aux résultats, la reprise,
l'annulation, le complément des articles et la génération de podcasts passent
par un contrôle unique du vault actif. L'absence de contexte renvoie une réponse
récupérable de service indisponible avant toute création de tâche ou de thread ;
les chemins valides et les payloads des routes restent stables. La génération
de podcasts utilise directement le générateur canonique typé des sessions de
base de données et le ferme dans le bloc `finally` existant, sans cast ni
fabrique de sessions dupliquée entre orchestration et persistance.

Les routes HTTP, les modèles canoniques et les services de revue systématique
sont strictement typés. Le comptage PRISMA, les transitions de sélection, les
preuves d'accès ouvert et les exports CSV/JSON/Markdown/SVG résident dans le
domaine pur `review_logic.py` ; les fonctions historiques restent des façades.

## Couvertures automatiques et modèles de ressources

La création depuis une source charge les modèles de la table avant de comparer
le type Zotero détecté, y compris ses libellés traduits. Le modèle correspondant
fournit le contenu et les valeurs initiales ; les métadonnées importées ont
priorité, mais une couverture existante du modèle est conservée. Sans
correspondance, le modèle par défaut est utilisé. Les nouveaux enregistrements
n'héritent pas des indicateurs de modèle.

La recherche par ISBN interroge Open Library, la Bibliothèque nationale
d’Espagne (BNE), puis Google Books. La BNE ne requiert aucune clé. Pour utiliser
le quota de votre projet Google Books, configurez la variable facultative du
serveur `GOOGLE_BOOKS_API_KEY`. Open Library et Google Books peuvent fournir
la couverture de l’édition.
Les recherches DOI et web utilisent l'image déclarée par l'éditeur via la
consultation existante des URL publiques. La couverture reste facultative et
ne conditionne pas les métadonnées. Si le PDF importé n'a aucune couverture
proposée ou issue du modèle, le navigateur produit un JPEG borné de sa première
page et l'enregistre dans Assets/Covers avant de créer la ressource. Le PDF
original reste joint. Un échec de génération ou d'envoi de la couverture ne
bloque pas la création. Les couvertures en ligne restent des URL externes ;
celles issues du PDF sont locales. L'enrichissement affiche un aperçu sans
présélectionner le remplacement d'une couverture existante.

Une seule notification de progression reste visible après la fermeture du
dialogue de recherche. Elle indique la préparation, le téléversement du PDF,
la création de la couverture, l’enregistrement et l’ouverture au début de chaque
étape. Elle confirme la réussite après l’ouverture de la fiche, ou affiche une
erreur si la création échoue. Les imports par identifiant affichent uniquement
les étapes applicables.

L’import valide les ISBN-10 et ISBN-13 dans le texte des cinq premières pages
du PDF et utilise la recherche par ISBN décrite ci-dessus. En l’absence de DOI,
d’identifiant arXiv et d’ISBN, les éditions sont recherchées par titre et auteur.
Le nom du fichier fournit le titre si celui-ci manque dans les métadonnées.
Lorsqu’un résultat complet confirme une seule édition par son titre et son
auteur, elle est appliquée automatiquement. En cas de doute, on peut choisir
une édition ou conserver les données du PDF.

Les données de la source et du modèle alimentent les colonnes existantes. Les
noms actuels et les alias enregistrés priment sur les équivalences
bibliographiques sans ambiguïté. Les champs sans colonne de destination sont omis.

## Métadonnées bibliographiques complètes

Les nouvelles tables de références utilisent le champ structuré `Autoria`.
L’import depuis une source et l’enrichissement par identifiant associent
les auteurs du fournisseur au champ d’auteur de destination. L’enrichissement
manuel permet de sélectionner les autres suggestions disponibles, y compris les
champs extérieurs au schéma de la table. L’import de références normalise les
auteurs structurés avant de résoudre les alias des champs. Les noms
d’organisations restent ainsi entiers lors de l’import et de la citation.
Les références anciennes peuvent toujours lire les auteurs des champs hérités.

Les champs `Autoría`, `Editors`, `Traductors` et les autres rôles CSL des Ressources utilisent l’éditeur de type `autoria`. La configuration `citation_role` et les métadonnées internes `_citation_roles` maintiennent les rôles distincts lorsque les champs sont renommés. L’extension du schéma est additive et idempotente.

Le schéma Zotero figé génère `reference_catalog.py` et `referenceCatalog.ts` avec `pipeline/skills/zotero_schema/scripts/build_reference_catalog.py`. Les deux convertisseurs CSL partagent le catalogue des champs et des dates, conservent l’année, le mois et le jour et utilisent les anciennes valeurs de `Zotero Extras`. L’import académique conserve les métadonnées complémentaires pendant la déduplication et l’import.

BibTeX et RIS exposent les champs et rôles compatibles. Le champ `gnosimetadata` et la balise `GN` contiennent une extension exclusivement bibliographique pour les deux noms de famille, les collectivités, les types de ressources et les champs sans équivalent dans le format. Gnosi les restaure à la réimportation tout en respectant les modifications externes des champs standard. Les autres logiciels peuvent supprimer cette extension et ne garantissent pas la récupération de ces données. Les chemins locaux et les propriétés personnelles sans rapport avec la bibliographie sont exclus.

## Responsabilité

Ce domaine combine la lecture de flux et de newsletters avec un gestionnaire de références compatible Zotero, le rendu des citations CSL, l'import par identifiant ou depuis le web, la lecture PDF/EPUB et les annotations pouvant servir de preuves citables.

## Ingestion des références

Crossref, Open Library, arXiv, PubMed et les métadonnées HTML possèdent des
normalisateurs typés distincts dans
`backend/domains/vault/citations/normalizers/`. Ils préservent les payloads
Zotero canoniques et le comportement de fonction pure, tandis que
`backend/services/lookup_normalizers.py` reste la façade compatible.

Les références entrent par DOI, ISBN, arXiv, PMID, BibTeX, RIS, fichiers ou URL web. Les résolveurs d'identifiants et le translation-server de Zotero produisent des métadonnées propres aux fournisseurs. Les normalisateurs les convertissent vers le schéma de référence configuré, génèrent une clé de citation stable, dédupliquent les candidats et écrivent un enregistrement dans le vault.

`backend/services/references_io.py` est la frontière typée et déterministe de
BibTeX/RIS. Ses petits assistants d'analyse, de normalisation, de mappage des
champs et de sérialisation préservent l'ordre, l'échappement, la résolution du
type et le contrat public d'import/export, sans persistance ni réseau cachés.
Le déduplicateur pur d'import utilise des structures explicites de métadonnées
et d'index d'identifiants ; sa priorité reste clé de citation, DOI, ISBN puis
titre normalisé. Un élément créé plus tôt dans le même import est ajouté de
manière idempotente aux mêmes index. Les entrées du catalogue CSL et le mapper
déclaratif de Zotero vers Recursos exposent des contrats sérialisables explicites,
tout en conservant les champs supplémentaires arbitraires des fournisseurs à
la frontière JSON externe. Les surlignages de citations gérés par Brain utilisent
les mappings typés SQLAlchemy ; l'unique exception non typée est isolée dans
l'adaptateur facultatif `pypdfium2`, qui ne publie pas de marqueur `py.typed`.

L'orchestration de recherche, strictement en lecture seule, réside dans le domaine
des citations, conserve la priorité DOI → arXiv → PMID → ISBN → URL et fait passer
les URL utilisateur par le téléchargeur protégé contre les SSRF avant toute suggestion.
La table Ressources désignée provient d'une configuration canonique unique ; seuls
les anciens vaults jamais configurés peuvent adopter automatiquement la première
table dotée d'une Citation Key, sous le même verrou que les réglages.

Le serveur de traduction est un service auxiliaire facultatif. Le mode natif peut fonctionner sans lui ; les résolveurs propres aux identifiants et les références existantes continuent de fonctionner. Les échecs de traduction web renvoient des erreurs permettant d'agir, pas un enregistrement vide présenté comme réussi.

`citations/pdf_fallback.py` dérive une référence citable des métadonnées PDF
lorsque la résolution échoue. `citations/web_capture.py` sélectionne et mappe les
résultats Zotero, tandis que `platform/translation_server.py` gère le transport HTTP.

## Découverte académique fédérée

Le plugin intégré Resources gère la configuration des dépôts, tandis que
`/api/vault/reference-table` reste la source de vérité unique de la table
Resources cible. `/literature` exécute chaque connecteur sélectionné indépendamment
et diffuse des résultats partiels. Une erreur de quota ou de fournisseur est
associée à sa source sans supprimer les résultats des sources opérationnelles.
`backend/domains/literature/connectors/` possède le transport HTTPS borné,
l'audit des requêtes, la normalisation canonique, OAI-PMH et JSON personnalisé,
les graphes de citations et les adaptateurs par famille de fournisseurs.
`backend/services/academic_connectors.py` reste uniquement une façade de
compatibilité. Le port typé résout ses collaborateurs à chaque appel afin que
les tests et intégrations puissent remplacer le transport, la validation, les
parseurs et le dispatch sans dupliquer l'état mutable.

L’adaptateur Dimensions traite `dimensions_api_key` comme une clé API. Chaque
recherche envoie d’abord `{ "key": "..." }` à `https://app.dimensions.ai/api/auth`
par POST, valide le jeton reçu, puis envoie la requête DSL en UTF-8 à `/api/dsl/v2`
avec `Authorization: JWT <token>`. Le jeton est obtenu pour chaque recherche et
n’est pas conservé. Un abonnement avec accès à l’API activé reste nécessaire.

Le transport POST partagé conserve la validation HTTPS, les délais, les limites
de taille et les erreurs sûres d’identifiants et de quota. Il refuse les
redirections afin de ne pas transmettre la clé ou le jeton. L’audit enregistre la
méthode HTTP réelle sans corps de requête ni en-têtes d’autorisation. Les jetons
absents ou invalides et les erreurs de requête sont signalés comme des erreurs du
connecteur. `backend/tests/test_dimensions_connector.py` vérifie ce flux et ses
échecs avec des réponses HTTP simulées ; un test réel nécessite une clé API activée.

`AcademicWork` est le contrat canonique des connecteurs. Les unions déterministes
utilisent, dans l'ordre, le DOI normalisé, le PMID ou PMCID, l'identifiant arXiv
sans version, l'ISBN-13 puis le titre normalisé avec l'année et le nom du premier
auteur. Une similarité approximative de titre n'est qu'un avertissement. Les
travaux fusionnés conservent chaque occurrence de source, emplacement ouvert,
compteur de citations propre au fournisseur, provenance des champs et variante
contradictoire.

L'aperçu est en lecture seule. Ajouter le texte intégral en pièce jointe est
une action manuelle distincte, proposée uniquement pour un emplacement ouvert
vérifié. L'import convertit le travail fusionné via le mapper Resources partagé
compatible Zotero et répète la recherche d'identité sous verrou atomique.
Si un enregistrement Resources correspond déjà, l'API le renvoie au lieu de
créer un doublon.

L'adaptateur d'import précise les types des objets imbriqués des fournisseurs
— publication, identifiants, dates, emplacements en accès ouvert et champs Zotero
supplémentaires — via une frontière de mapping unique avant conversion. Les
payloads des créateurs restent volontairement hétérogènes uniquement à la
frontière Zotero ; les clés déterministes, l'injection des clés de citation,
l'appartenance aux carnets et la réutilisation des doublons restent inchangées.

Les routes asynchrones de littérature et l'orchestration des recherches en arrière-plan
(`create_search` via `start_search_async`, `_execute_search`, `_execute_source`,
`stream_search_events`, `discover_review_citations`, `manual_capture` et
`run_ai_operation`) délèguent les lectures synchrones de métadonnées du Vault, les
recherches d'identifiants et les écritures d'état de recherche via
`asyncio.to_thread(...)`, tout en conservant l'ordonnancement des tâches sur la
boucle d'événements ASGI. Cela permet aux fichiers du Vault stockés dans le cloud
(comme les montages FileProvider OneDrive) de demander et d'attendre leur
matérialisation locale au lieu d'échouer immédiatement avec `MetadataUnavailable`
sur la boucle d'événements.

## Revues de littérature

L'état des revues systématiques réside dans quatre tables du vault gérées de
manière idempotente : `Literature Reviews`, `Literature Activities`,
`Literature Candidates` et `Literature Decisions`, cette dernière ne recevant
que des ajouts. Les stratégies, requêtes exactes aux fournisseurs, erreurs
partielles, opérations IA, décisions de sélection et exports restent ainsi
auditables et synchronisés avec le vault principal.

La sélection par un seul évaluateur et celle en double aveugle partagent les
mêmes phases. En mode aveugle, la décision d'un évaluateur est masquée jusqu'à
la soumission des deux décisions ; les conflits exigent un consensus explicite.
L'IA peut proposer des requêtes modifiables, reclasser, présélectionner ou
synthétiser les métadonnées obtenues, mais ne peut exclure un candidat ni
prétendre disposer de preuves au-delà du titre, résumé ou texte intégral
effectivement fourni. Le repli par chevauchement de tokens et le reclassement
facultatif par embeddings locaux partagent une structure typée d'enregistrement
de classement, préservant le score et l'ordre du rang initial.

Les index OAI et états temporaires de recherche sont reconstructibles et résident
sous `LOCAL_DATA` ; protocoles, historiques, candidats, décisions et artefacts
d'audit restent dans le vault principal. Les identifiants des dépôts utilisent
le Keychain natif ou l'environnement de déploiement, jamais le vault ou l'état
des plugins. Les lignes OAI filtrées conservent la liste canonique typée du
connecteur sans cast a posteriori. L'OCR PDF et l'analyse EPUB facultatifs
limitent leurs exceptions de typage aux imports précis `pypdfium2` et `ebooklib`,
dont les paquets ne publient pas de `py.typed` ; les objets dynamiques ne sortent
pas de l'adaptateur de documents.

## Parcours de citation

```mermaid
flowchart LR
    Record["Page de référence"] --> CSL["Normalisation des éléments de la norme CSL"]
    CSL --> Citeproc["moteur citeproc + style sélectionné"]
    Citeproc --> Text["Citation en texte"]
    Citeproc --> Bibliography["Bibliographie"]
    Annotation["Annotation PDF"] --> Evidence["Citations/éléments de preuve persistants"]
    Evidence --> Record
```

Les valeurs CSL sont dérivées du frontmatter des références avec des correspondances explicites de champs. Les listes de noms, dates, types d'éléments, échappements BibTeX/LaTeX et métadonnées Zotero `extra` nécessitent une normalisation. Le schéma épinglé protège les types et champs compatibles contre les évolutions divergentes en amont.

`backend/domains/vault/citations/exporting.py` gère le nettoyage Markdown, le
sous-ensemble de citations, les marqueurs de bibliographie, l'exécution de
Pandoc et l'empaquetage du téléchargement. La route de compatibilité conserve
sa signature publique et injecte les ports de fichiers, CSL et processus.

## Lecteur et annotations

Le lecteur Zotero intégré affiche les PDF et EPUB. Gnosi gère le pont qui localise les fichiers, sert des plages d'octets sûres, reçoit les annotations et relie les preuves sélectionnées aux enregistrements du vault. Les annotations contiennent l'URI source, la page, le type, la géométrie, le texte, le commentaire, les étiquettes, une clé gérée stable et les horodatages.

Les endpoints de fichiers vérifient le confinement et gèrent l'hydratation cloud. Les identifiants persistants des annotations empêchent de dupliquer une citation générée à chaque réouverture du document.

Le traitement conserve toutes les citations dans les notes et sélectionne un
sous-ensemble à surligner dans le PDF. Une heuristique locale compare chaque
citation complète au titre et au corps de sa note et privilégie les preuves
principales. Le surlignage couvre au maximum 15% du texte d'une page, avec au
plus deux citations sans chevauchement issues de passages distincts. Ce sont
des plafonds, sans quota obligatoire ; les citations longues ou peu adaptées
restent dans les notes sans surlignage. La géométrie de toutes les citations
est validée indépendamment de cette sélection visuelle. Une nouvelle
synchronisation retire uniquement les anciens surlignages gérés par la
ressource, en conservant les annotations manuelles et celles des autres
ressources.

Les propriétés de fichier ouvrent les pièces jointes PDF et EPUB dans le lecteur
interne avec l’action partagée d’ouverture. Les chemins relatifs au vault sont
convertis en URL de ressources servies ; les liens locaux et les URL externes de
documents utilisent la même route du lecteur. Si aucun tableau de bord ne traite
l’événement, la navigation ouvre la page du lecteur. Ouvrir une pièce jointe ne
modifie pas la valeur enregistrée. Les ressources du lecteur sont compilées avec
le script existant et restent hors du contrôle de version.

## Flux et newsletters

Les modèles de Reader stockent les sources, articles, états de lecture, contenus
intégraux extraits et un compte de newsletter. L'ingestion utilise des points de
sauvegarde transactionnels pour qu'une entrée malformée n'annule pas tout le lot.
Les extraits et l'extraction du texte intégral sont distincts ; une troncature à
l'ingestion ne doit pas supprimer définitivement un contenu source récupérable.

## Navigation du lecteur et enregistrement dans les Ressources

La liste conserve les articles lus et non lus. Les flèches haut et bas déplacent
le focus entre les articles et font défiler la liste pour afficher la ligne
sélectionnée. Quand le focus reste sur une ligne pendant 500 ms, le lecteur ouvre
l'article et le marque comme lu. Déplacer le focus, changer de source ou quitter
la liste annule l'ouverture en attente ; un clic ouvre immédiatement l'article.
Les changements d'état de lecture préservent l'article sélectionné et la
position dans la liste. Le corps est chargé à la demande, et une réponse tardive
concernant une sélection précédente ne peut pas remplacer le corps actuel.

L'action manuelle de marquage comme lu est remplacée par Ajouter aux Ressources
lorsque le module Ressources est activé. L'action attend le corps complet de
l'article et vérifie `/api/vault/reference-table` ; une destination non configurée
produit une erreur indiquant comment y remédier sans créer d'enregistrement.
L'enregistrement appelle `/api/vault/literature/imports` avec le titre, la date
de publication, le nom de la source, l'URL originale et le texte du corps.
L'importateur existant résout la table désignée et gère la persistance ; le
lecteur n'introduit ni second paramètre de table ni chemin séparé d'écriture.

Les actualités utilisent `newspaper-article`, converti en `newspaperArticle` de
Zotero. En l'absence d'identifiant bibliographique plus fort, la déduplication
utilise l'URL HTTP(S) originale sans son fragment avant de considérer le titre,
l'année et l'auteur. La clé enregistrée permet de réutiliser la ressource lors
d'importations répétées, même si l'article porte un autre identifiant local dans
le lecteur. Le bouton empêche les enregistrements simultanés, signale la réussite
et permet de réessayer après un échec.

## Invariants

- Les clés de citation restent stables à moins que l'utilisateur ne modifie explicitement les données d'identité.
- L'importation est dédoublée par des identifiants faisant autorité et des métadonnées normalisées.
- L'échec d'une source fédérée ne peut invalider les résultats déjà renvoyés par les autres.
- La similarité approximative ne fusionne jamais automatiquement des travaux académiques.
- Les métriques de citations restent séparées par fournisseur et ne sont jamais additionnées.
- Les suggestions IA ne deviennent jamais des décisions finales de sélection sans action humaine.
- Les chemins de fichiers lecteurs ne peuvent pas échapper aux racines autorisées.
- L'identité de document et la géométrie de page d'une annotation survivent à des redémarrages.
- Les composants internes du lecteur tiers intégré sont traités comme du code amont ; les modifications locales d'intégration sont explicites et reproductibles.
- Les mots de passe de la configuration de newsletters anciennes sont traités comme des secrets même
quand un ancien modèle expose encore un champ de compatibilité.

## Aspects de vérification

Exécutez les tests de clés de citation, PubMed, types d'éléments, styles CSL,
échappement BibTeX, entrées-sorties de références, annotations, confinement des
chemins, déduplication d'import et points de sauvegarde des flux. Ajoutez les
tests de normalisation des connecteurs, jetons et marqueurs de suppression OAI,
SSRF/XML, erreurs partielles, masquage entre évaluateurs, imports concurrents
et comptages PRISMA. Dans le navigateur, ouvrez un document de test réel et
vérifiez un aller-retour de citation ou d'annotation, puis une recherche
bibliographique progressive, sa provenance et l'import d'un résultat dédupliqué.

## Traitement des sources complètes et délais d’attente

Le traitement conserve la capacité de contexte du modèle choisi et transmet les
sources complètes lorsqu’elles y tiennent. La limite de contexte et le délai
d’exécution sont indépendants. Les requêtes dépassant 96 000 octets UTF-8 disposent
de 900 secondes par tentative et de 1 920 secondes au total ; les phases plus courtes
conservent 240 secondes par requête et 360 au total. Les limites de cinq tentatives et
de 120 secondes d’attente entre les tentatives restent applicables. Le seuil modifie
uniquement le délai, jamais le contenu ni le découpage.

Les dépassements de délai enregistrent un message utile, traduit dans la boîte de
dialogue et les notifications. La lecture dirigée copie les plans enregistrés vers la
nouvelle tâche avant de contacter le fournisseur, préservant la progression en cas
de nouvel échec. Les appels structurés respectent la même limite de contexte que les
autres lectures.

## Fichiers du lecteur PDF

La construction du lecteur installe les dépendances verrouillées avec `npm ci`, conserve la limite mémoire Node du processus appelant et compile uniquement le moteur PDF et la configuration webpack web utilisés par Gnosi. Les variantes Zotero, de développement et mobiles ne sont pas construites en parallèle. La CI transmet les ressources obtenues aux tests natifs avec le SHA exact du candidat ; un artefact absent reste un échec de validation.

Le lecteur PDF intégré nécessite tous les fichiers Zotero générés dans `frontend/public/zotero-reader`. Exécuter `bash scripts/runtime/build-zotero-reader.sh` avant de compiler une nouvelle copie. Vite vérifie les fichiers d’entrée et de sortie, notamment le moteur PDF, le worker, le visualiseur et la langue de secours. Le paquet de bureau utilise le même validateur. Les mises à jour de l’interface seule doivent aussi copier ce répertoire ; si le host manque, le délai expire avant l’ouverture du document. Le CI de l’interface et les releases préparent ces fichiers.

Lorsque l’adresse source de la preuve d’une citation est vide, le document joint à la ressource est utilisé. Les adresses locales des pièces jointes et les routes HTTP du vault actif partagent le même onglet du lecteur et la même identité des annotations. Le lecteur charge les surlignages existants depuis les deux formes d’URI, les déduplique selon leur identifiant en base de données et enregistre les nouvelles annotations sous l’URI canonique de la pièce jointe. Les annotations générées et manuelles restent disponibles sans retraiter la source ; les documents des autres vaults et les adresses externes conservent des identités distinctes.

## Attribution des champs aux notes générées

Chaque source sélectionne `assignment_field_ids` indépendamment de `index_field_ids`. Une liste absente conserve le comportement historique fondé sur les index ; une liste vide désactive les attributions. Les règles acceptent `ai`, `source`, `fixed` et `empty`. Seuls les champs modifiables peuvent être attribués. Les valeurs IA suivent des schémas typés et les valeurs catégorielles doivent appartenir aux options existantes. La copie et les valeurs fixes conservent zéro et faux ; les règles vides effacent la valeur lors du retraitement, tandis que supprimer une règle conserve les métadonnées existantes.

Le résolveur partagé `backend/domains/llm_wiki/options.py` consulte `config.catalog_ref` du vault actif avant les options locales : la configuration et le traitement utilisent ainsi les mêmes valeurs catégorielles. Un ancien `agent_id` vide sélectionne l’agent principal. L’éditeur attend que les règles de copie et de valeur fixe soient complètes avant de sauvegarder. Les tests de régression comprennent `backend/tests/test_llm_wiki_field_assignments.py` et `backend/tests/test_llm_wiki_processing_domain_contract.py`.

## Sections des sources et paratexte

Le traitement exclut des notes les couvertures, les métadonnées éditoriales,
les épigraphes initiales et les avant-propos, prologues ou préfaces, sauf demande
explicite. La couverture consigne ces passages, conservés comme contexte.

Le Brain conserve `Position` numérique et ajoute une relation unique `Section`
vers une table gérée de sections des sources. Les titres originaux conservent
leur hiérarchie, leur texte et des identités distinctes, même sans numérotation
ou avec des titres répétés. Chaque section appartient à une source et à un
document d'entrée ; les sélecteurs rejettent celles d'autres sources. Les filtres
d'égalité sélectionnent une section ; ceux d'inclusion ses descendants aussi.
Les pages et horodatages restent des repères de citation. L'audio et la vidéo
utilisent les chapitres natifs disponibles ; aucun chapitre n'est inventé.

La mise à jour du schéma conserve les notes et ne lance aucun traitement.
Le retraitement explicite attribue les sections et marque celles disparues comme
anciennes, tout en conservant les relations historiques. L'application dérive
les attributions des segments vérifiés, y compris lors d'une reprise révisée.


### Preuves PDF stables et recherche de citations

L’extraction PDF est conservée localement avec le SHA-256 de tous les octets du
fichier, la version de l’extracteur et une somme de contrôle du texte ordonné et
de ses localisateurs. L’estimation et le traitement partagent cette extraction :
répéter l’OCR ne rend pas invalide une lecture enregistrée si le PDF est inchangé.
Les demandes simultanées partagent une seule extraction. Des octets modifiés, des
entrées corrompues, un échec de l’OCR ou un fichier modifié pendant l’extraction
empêchent la réutilisation et l’enregistrement du cache. L’absence d’OCR sur les
pages contenant des images est une erreur explicite ; les pages blanches restent
acceptées. Les ressources natives sont fermées même en cas d’échec. Le cache
conserve les preuves sans certifier la précision de l’OCR.

Si une page contenant des images est dépourvue de texte intégré et que l’OCR se termine sans erreur mais ne détecte aucun texte, l’extraction se poursuit uniquement si tout l’intérieur de la page rendue est blanc. À 144 ppp, le contrôle exclut une bande de huit pixels au maximum (1,4 mm) de chaque côté pour tolérer les ombres du scanner. Les marques limitées à cette bande peuvent passer inaperçues. Les pages suivantes conservent leur numérotation d’origine.

La géométrie des citations indexe les caractères natifs une seule fois par page
et par synchronisation. Les index ne passent pas d’un fichier à un autre et ne
survivent pas à la synchronisation. Les contrôles de citation intégrale, de
lettres exactes et d’ambiguïté restent identiques ; seules les lectures répétées
des caractères sont éliminées.

Les fils de révision partagent un verrou PDFium par processus. Le rendu des pages, la localisation des citations, le recadrage et la préparation des images pour la reconnaissance de texte conservent le verrou jusqu’à la libération des ressources natives. Tesseract et les appels aux modèles s’exécutent en dehors du verrou.

La publication partielle conserve les surlignages générés et ajoute ceux des notes validées uniquement sur les pages du PDF sans surlignage généré pour cette ressource. À la fin du traitement, les lecteurs ouverts reçoivent `resource-annotations-updated` et rechargent les annotations sans changer de page.

Si PDFium renvoie un glyphe inconnu U+FFFE, un second décodeur PDF peut le
récupérer uniquement si toute la page normalisée a la même longueur et si tous
les autres caractères concordent. La valeur ne vient jamais de la citation
demandée ; toute autre différence empêche la récupération. Les indices de
la géométrie native d’origine sont conservés.

Les abonnements font autorité dans `<Vault>/.gnosi/reader_sources.json`
(version 1). SQLite local en est une projection identifiée par URL. Le premier
accès migre les sources existantes si le registre est absent ; les accès suivants
reconstruisent une base locale après déplacement du Vault ou changement du
répertoire de données. Les identifiants restent locaux et les liens des articles
existants sont conservés. Articles, état de lecture et identifiants du compte de
newsletters restent dans SQLite local ; déplacer le Vault ne les transfère pas.

Création et suppression de sources, import OPML et création d'expéditeurs de
newsletters enregistrent atomiquement le registre avant de valider SQLite. Un
verrou local sérialise les modifications et relit le registre. Une liste vide fait
autorité : une ancienne base ne peut ressusciter les sources supprimées. Des
métadonnées invalides, de version inconnue ou indisponibles dans le cloud
produisent une erreur réessayable sans écrasement. Les URL contenant un nom
d'utilisateur et un mot de passe doivent être nettoyées avant migration. Le
verrou local ne coordonne pas les écritures simultanées entre appareils ; les
conflits restent gérés par le fournisseur cloud.

Les adresses de newsletters acceptent aussi `newsletter://address@example.test`,
enregistré sous la forme `mailto:address@example.test`, y compris dans les imports
OPML ou du registre. Les doublons entre ces formes et les alias contenant des mots
de passe, séparateurs encodés, caractères de contrôle, chemins ou paramètres sont
refusés. Les liens des articles sont conservés. Les entrées RSS et mailto gardent
leur comportement ; cet alias ne configure aucun compte ni identifiant de messagerie.

### Couverture de la journée complète et articles sans contenu

Le mode de révision par défaut est `brief` : il vérifie la narration par rapport aux notes des sources et aux thèmes, autorise au plus une réécriture corrective et, en cas de réécriture, vérifie à nouveau la narration finale avant de générer la voix. La narration doit réussir la révision. Les audits exhaustifs des fragments originaux et les trois cycles complets de rédaction et révision au maximum décrits ci-dessous concernent le mode explicite `full`. La sélection des sources et les garanties de nombre de mots et de publication sont communes aux deux modes ; la section des préférences modifiables ci-dessous décrit le parcours par défaut.

Le podcast quotidien fige tous les articles publiés pendant les 24 heures
précédentes, y compris ceux déjà lus, et exclut les articles datés dans le futur.
Les nouvelles tentatives conservent la sélection, la période, la langue et le
nom du fichier de la tâche principale privée, même pour les anciens instantanés
sans ressources de comportement.

La génération normalise le corps complet, puis essaie le résumé du flux. Les
articles dépourvus des deux sont omis avant la synthèse. L'état expose
`skipped_articles` avec identifiants et titres ; le Lecteur affiche un avis
localisé. Si aucun article n'est lisible, `podcast_no_readable_articles` conserve
le MP3 précédent. Les avis concernent uniquement la tâche et ses entrées figées.

`podcast_briefing.py` découpe les originaux complets en parties et lots de huit
parties au maximum. Chaque partie contient au plus 10 000 tokens comptés et doit
produire une note non vide avec une citation exacte de l'original, un résumé de
400 caractères au plus et une citation de 160 caractères au plus. Les entrées
manquantes, supplémentaires ou mal citées échouent avant leur sauvegarde. Les
points de reprise privés et versionnés ne dépendent pas de la mémoire facultative
de conversation du modèle.

`podcast_outline.py` classe ensemble toutes les fiches et leurs résumés lorsque
la requête respecte la limite de 80 000 tokens et le contexte de l'application,
avec au plus 32 groupes éditoriaux. Les collections plus grandes utilisent une
hiérarchie bornée de 48 fiches et 40 000 tokens au maximum par requête, dans la
limite du contexte. Les champs obligatoires couvrent chaque identifiant opaque.
Le serveur développe les sources, valide des partitions exactes sans doublons
et conserve tous les sujets de chaque groupe.

Le rédacteur automatique produit une narration naturelle unique. Les requêtes initiales conservent tous les résumés originaux lorsque la requête complète tient dans le budget de contexte résolu du modèle sélectionné. Sinon, elles peuvent utiliser des synthèses thématiques dont l’application contrôle les sources ; les corrections conservent les preuves originales. Chaque fait substantiel exige une décision explicite de couverture. Un détail secondaire peut rejoindre un fait déjà couvert, mais le regroupement ne doit pas faire disparaître un sujet minoritaire indépendant.

Le nombre de mots guide la rédaction sans imposer un quota exact. La tolérance de durée par défaut est de 20 % : une cible de dix minutes autorise environ huit à douze minutes. La durée réelle de l’audio doit être mesurée séparément ; une estimation de mots ne démontre pas la durée du MP3.

Si le premier texte s’écarte de la durée indicative, l’appel restant de rédaction reçoit le texte rejeté, le nombre de mots visé et les sources préparées. Les épisodes dont le maximum est inférieur à 4 096 mots utilisent une liste globale de mots prononçables pour toute la narration. Le fournisseur et la validation locale rejettent la prose collée, les marqueurs de transport et les éléments de plus de 128 caractères. Gnosi ancre le remplacement au texte original complet, reconstitue tous les mots retournés et applique la même vérification sémantique avant la voix. Les paragraphes sont flexibles et aucun plafond par thème ne s’applique. Les épisodes plus longs conservent la sélection de passages originaux ou abrégés complets. Si le contexte manque, l’appel rédige un nouveau texte avec les mêmes sources et le même objectif. Le planificateur distingue le fichier enregistré, l’absence d’articles et l’échec. Les schémas de sortie natifs d’OpenAI et DeepInfra omettent le mot-clé d’unicité non pris en charge avant le transport. Le schéma complet vérifie l’unicité pendant la validation locale. Le transport OpenAI omet aussi les enums littéraux contenant des guillemets doubles ou des barres obliques inverses. Les choix complets restent dans le message de l’opération et la validation locale.

Un brouillon automatique relu est corrigé par des modifications locales fondées sur les sources, même lorsque de nombreuses omissions sont détectées. Chaque modification doit correspondre au texte original exact et à l’empreinte immuable du brouillon, traiter les constats requis et préserver la prose hors de son intervalle. Si la correction ne tient pas dans le contexte existant, la génération échoue explicitement au lieu de remplacer tout l’épisode. La narration corrigée passe une dernière revue sémantique avant la synthèse vocale. Le mode bref permet deux revues sémantiques et une correction ; l’approbation est liée à la version actuelle de la politique. La revue brève vérifie les résumés fournis et ne certifie pas toutes les nuances de chaque article original. La revue complète via `podcast_review.py` conserve ses contrôles de preuves. Le rapport `podcast-coverage-report` enregistre le mode effectif et la validation finale.

La reprise conserve la sélection figée des articles et les instructions, tout en actualisant le modèle, la route du fournisseur et le raisonnement explicitement configurés. Les résumés préparés ne sont réutilisables que si l’empreinte complète des sources correspond ; les anciennes préparations doivent correspondre exactement aux originaux figés et aux citations littérales. Les podcasts terminés avec une politique d’approbation obsolète peuvent être revalidés par la reprise normale ; les autres opérations terminées conservent leur protection.

Le choix du modèle doit considérer ensemble le fournisseur réel, le raisonnement, la capacité utile de sortie, le contexte et le délai. Il faut valider cette combinaison sur une journée représentative, avec revue finale du contenu, durée mesurée du MP3 et lecture native. Changer de fournisseur ne sélectionne pas un autre algorithme éditorial. Les adaptateurs peuvent simplifier le schéma transmis à un endpoint fixé ou utiliser un transport JSON, mais le schéma complet original reste validé localement. Une reprise réussie avec préparation en cache ne mesure pas une journée complète depuis zéro. Modifier la configuration de l’agent n’implique aucune route de secours ni aucun appel supplémentaire au modèle.


### Consignes internes de correction bornées

Lorsque les objections confirmées dépassent à elles seules le budget de contexte
du rédacteur, les opérations de synthèse bornées produisent une consigne de
correction obligatoire pour chaque objection. Le rédacteur reçoit un transport
compact en colonnes avec tous les identifiants, types et périmètres de source
originaux ; les objections étayées complètes et leurs confirmations restent
dans les points de reprise existants. Cela n'approuve ni les objections ni la
narration. Les examens de fidélité, de couverture et de l'épisode entier face
aux sources originales conditionnent toujours la publication du texte réécrit.
Aucune limite de contexte, de mots, d'appels, de temps ou de passes sémantiques
n'est augmentée.

Les consignes internes utilisent un alphabet ASCII imprimable imposé par le
schéma, sans guillemets doubles, barres obliques inverses ni caractères de
contrôle. La limite dynamique de caractères correspond donc à la limite
d'octets UTF-8 après double sérialisation, au plus 160 octets ; le backend
vérifie aussi la taille encodée réelle. Les sorties invalides passent par la
réparation de validation bornée existante et ne parviennent pas au rédacteur
sans contrôle. Les sources originales, les objections confirmées complètes et
la narration finale en catalan conservent leur texte Unicode. Cette restriction
de transport ne modifie pas les sources incluses et n'approuve pas l'épisode
final : les examens sémantiques complets et le budget de mots restent requis
avant la synthèse vocale ou la publication.

Le schéma envoyé au fournisseur utilise une ancre de fin portable plutôt qu'une
assertion anticipée, que Xiaomi rejette comme requête invalide. Le backend exige
indépendamment des caractères ASCII imprimables et exclut les guillemets doubles,
les barres obliques inverses et les sauts de ligne, y compris le saut final accepté
par certains validateurs regex. Le schéma fermé, les identifiants exacts des
objections et la limite réelle d'octets restent contrôlés.

La réparation des consignes internes inspecte toutes les valeurs retournées au
lieu de se limiter au premier diagnostic du schéma. Le dernier appel existant
du modèle reçoit exactement tous les identifiants invalides, les objections
originales confirmées, les nombres réels de caractères et d'octets sérialisés,
et une cible indicative inférieure à la limite stricte existante. Le correctif
ne peut ajouter de clé ni réécrire une consigne valide. L'application restaure
la correspondance complète et répète les contrôles initiaux du schéma, de
l'alphabet et des octets avant de l'enregistrer. Si nécessaire, le brouillon
interne rejeté trop volumineux est omis ; les objections originales et les
comptages restent présents, dans la limite de contexte existante de 40 000 tokens.
Les appels autorisés, le délai partagé et les examens sémantiques finaux ne changent pas.

Une consigne rejetée contenant un Unicode invalide n'a pas de nombre valide
d'octets UTF-8. Son texte interne est exclu de la réparation et le comptage est
explicitement indisponible ; l'objection originale confirmée et le nombre de
caractères restent présents. Le remplacement doit toujours respecter les mêmes
contraintes d'ASCII imprimable et d'octets.

Le motif envoyé au fournisseur encode aussi la même limite dynamique en octets avec un quantificateur borné. Cela rend la limite explicite pour les services qui n’appliquent pas de manière fiable le champ séparé `maxLength`. La limite du schéma, les validations locales ASCII et octets et les revues sémantiques complètes restent inchangées.

Les corrections de longueur transportent le même flux complet et ordonné de mots dans une seule chaîne `token_text`, au lieu d’un élément JSON par mot. Le schéma du fournisseur vérifie la chaîne et toutes les exclusions sans motif global de comptage ; le serveur impose le même intervalle exact de mots prononcés avant la revue sémantique ou la voix. Les réponses hors intervalle passent par la correction automatique bornée existante, avec le compte mesuré et l’objet original reçu du modèle. Tous les marqueurs ordonnés, exclusions explicites et nuances sont vérifiés, et la lecture des anciens tableaux est conservée. Aucun texte n’est tronqué ou remplacé manuellement. Les contrôles de fidélité, de couverture et de l’épisode entier ainsi que les limites de contexte, d’appels et de temps restent inchangés. Les expirations réelles du transport avec comptage contraint motivent cette séparation ; seule une génération automatique réelle achevée peut établir le résultat.

## Préférences modifiables du podcast quotidien

La skill attribuée `core.gnosi-daily-briefing` contient les choix éditoriaux et un bloc JSON `podcast_preferences` dans ses instructions modifiables. Elle peut être personnalisée dans Configuration → IA. Par défaut, elle demande dix minutes et au plus douze groupes thématiques. Le bloc définit aussi le seuil d’articles, les mots par article et la longueur minimale des journées peu chargées. `podcast_policy.py` lit uniquement la skill canonique effective, y compris sa personnalisation attribuée ; les articles, les autres skills et le contexte du bot ne peuvent pas fournir ces paramètres. Les blocs partiels héritent des valeurs originales. Une configuration invalide, dupliquée ou ambiguë échoue avant tout appel au modèle. Chaque tâche fige les préférences résolues, les transmet à la planification, la rédaction et la révision, puis les consigne dans le rapport de couverture.

Le planificateur peut renvoyer moins de thèmes que le maximum configuré ; les journées riches ne sont plus complétées jusqu’à 32 positions. Chaque fiche conserve exactement une attribution à un thème déclaré et tous les identifiants et sujets originaux sont préservés. Le moteur conserve les limites techniques, les validations de schéma et de preuves, la révision des sources originales, la plage de mots, la persistance, l’annulation et les garanties de publication. Modifier la durée change la cible ; la valeur par défaut des journées riches reste 1 380 mots.

Le `review_mode` modifiable utilise `brief` par défaut : une revue globale des résumés des sources et des thèmes principaux, au plus une réécriture corrective et, après réécriture, une nouvelle révision de la narration finale avant la publication normale de la voix. `full` active explicitement les audits exhaustifs des fragments originaux. Les métadonnées enregistrées identifient la portée réelle.

Dans le mode `brief` par défaut, au plus quatre lots indépendants sont préparés simultanément. Chaque lot conserve sa requête et sa clé de cache initiales, le contexte authentifié et la validation ; les résultats sont remis dans l’ordre des sources. Une annulation ou un échec empêche toute publication partielle. La reprise réutilise les mêmes points validés. Le raisonnement facultatif par défaut du fournisseur est désactivé pour l’extraction lorsque le modèle déclare le permettre ; les choix explicites du profil restent prioritaires. Le mode `full` explicite conserve une extraction séquentielle.

La synthèse brève utilise le budget de contexte résolu du modèle sélectionné, après les réserves existantes pour la réponse et les instructions. Le plan, la rédaction et la revue unique reçoivent directement toutes les notes des sources lorsqu’elles tiennent dans ce budget, sans imposer des résumés intermédiaires par un plafond distinct de 80 000 unités. Le comptage conservateur et la vérification finale du budget de chaque requête restent appliqués. Les petits contextes conservent la compression de secours ; le mode `full` explicite conserve son plafond de synthèse de 80 000 unités.

Les réécritures sémantiques courtes en mode `brief` conservent le contrat de liste `word_tokens_v1` lorsque le maximum de mots et les marqueurs de groupes ne dépassent pas 2 048 éléments. Les réductions de longueur en mode `brief` utilisent la même liste bornée lorsqu’elles sont admissibles ; les autres réparations initiales conservent le transport compact `word_text_v1` ; le serveur impose toujours la même plage globale exacte de mots, les marqueurs ordonnés et les exclusions avant la revue ou la voix. Une composition `brief` trop longue utilise la requête existante de réduction de longueur même si toutes les preuves tiendraient : elle conserve la composition rejetée exacte, les indications mesurées actuelles, tous les groupes de sujets et tous les identifiants de fragments, sans renvoyer les résumés originaux ni d’anciens commentaires sémantiques. Cette étape peut seulement raccourcir une prose étayée ; ensuite, l’unique revue du jour reçoit toujours tous les résumés originaux. L’allongement des textes trop courts conserve les preuves. Aucun texte n’est coupé, aucun plafond rigide par groupe n’est introduit et les limites d’appels, d’étapes, de contexte et de durée restent inchangées. Le mode complet et les épisodes longs gardent leur comportement ; les transports pris en charge déjà enregistrés restent lisibles.

La planification regroupe les récits répétés et les angles complémentaires d’un même fait avant de répartir les groupes. Elle évite de consacrer plusieurs positions à un événement tout en cachant des domaines minoritaires dans des groupes génériques. La relecture brève vérifie la couverture concrète de tous les sous-sujets avant la fidélité factuelle ; le titre d’un groupe ne prouve pas la présence de ses axes indépendants. Les détails courants peuvent être condensés, mais l’absence d’un domaine substantiel ou d’une enquête d’intérêt public reste une omission matérielle. La relecture unique et les limites existantes d’appels, de temps et de sortie sont conservées.

Lorsqu’un brouillon relu en mode `brief` respecte déjà la plage globale de mots et que toutes les preuves tiennent dans le contexte choisi, la correction sémantique utilise `grounded_edits_v1` au lieu de régénérer l’épisode. Le modèle renvoie des remplacements bornés, ancrés de façon unique dans le brouillon immuable exact, avec les indices des problèmes à partir de zéro et son SHA-256. Le serveur rejette les empreintes périmées, les ancrages ambigus ou superposés, les problèmes non référencés et un résultat hors de la plage de mots. Le texte non modifié est conservé à l’identique ; toutes les notes des sources, les groupes thématiques et les problèmes restent disponibles. L’étape conserve deux appels, 300 secondes et la limite de jetons de sortie. Aucune modification partielle n’est publiée et la synthèse vocale normale ne reprend qu’après validation. Les réécritures complètes et les premières corrections de longueur conservent les transports précédents.


Les corrections factuelles peuvent chevaucher partiellement un passage cité à sa position originale ; des mots communs ailleurs ne lient pas une correction. La requête inclut le nombre initial de mots et la marge nette globale. La validation renvoie ensemble les erreurs d’ancrage, de problèmes et de longueur dans le même budget de réparation ; les décomptes partiels sont identifiés et ne sont jamais publiés. Les affirmations de la relecture sont confrontées à toutes les preuves pour distinguer les faits rapportés des règles qu’ils enfreignaient.

Lorsque des clauses littérales complètes sont disponibles, `grounded_anchor_ids_v1` utilise un remplacement ou une valeur nulle par identifiant d’ancre du service et exige toutes les attributions des constats. Une valeur nulle conserve la clause originale à l’identique ; une chaîne vide la supprime délibérément. Le modèle ne recopie pas les ancres originales. Le service restaure le schéma original, le hachage, les ancres disjointes, tous les constats et le budget de l’épisode. La réparation restante `grounded_edit_alternatives_v1` exige deux variantes entières, une compacte et une plus longue, pour chaque identifiant fixe. Chaque variante doit résoudre les constats attribués. Le serveur ne choisit que des phrases proposées entières dans la plage globale de mots de remplacement, rétablit les marqueurs et répète les validations originales et la revue sémantique finale. Aucun texte n’est tronqué et aucun quota de mots par clause n’est imposé ; le délai et les appels restent identiques.

Un remplacement rejeté parce qu’il répète le texte peut conserver son ancre originale unique dans la même réparation restante des mots. Le remplacement doit réellement changer et résoudre les constats attribués ; les modifications périmées, ambiguës, chevauchantes, incomplètes ou encore identiques restent rejetées. Le budget complet est ainsi traité sans élargir les modifications ni le nombre d’appels.

L’index des clés de citation vérifie la table connue dans le cache avant d’ouvrir les fichiers sans clé. Les tables de tâches ou de notes sans rapport ne provoquent pas de lecture de fichiers dans le nuage lors de l’enregistrement d’une référence. Les métadonnées incomplètes et les fichiers de la table de références conservent la lecture de secours de l’en-tête ; sans table de références configurée, le comportement historique sans périmètre de table est conservé.

La fenêtre de traitement affiche le plafond du livre dans la devise choisie. La valeur par défaut est de 5 USD. Si le propriétaire autorise une exception pour ce livre, la fenêtre affiche le plafond cumulé et tient compte du solde supplémentaire disponible. Elle déduit les frais et réservations de la ressource, y compris ceux des tentatives précédentes. Lorsque le budget est épuisé, le livre reste en attente et conserve les passages enregistrés.

Chaque décision du réviseur correspond à un passage. Gnosi enregistre chaque nouvelle observation avant de réserver le montant de la correction. Si une réponse contient une erreur de format, les décisions valides des autres passages sont conservées. À la reprise, le réviseur doit répondre à chaque observation en attente et Gnosi vérifie la citation de son évaluation dans le PDF avant la synthèse.

### Modifier un index de ressource généré

L’éditeur visuel affiche les titres, les idées et les sous-notes de l’index sous forme de blocs modifiables. Le chevron déplie les sous-notes sans ouvrir la vue code. L’enregistrement préserve le Markdown, les liens et les citations. Les plans personnalisés qui ne peuvent pas être représentés sans risque restent affichés dans l’aperçu et peuvent être modifiés dans la vue code. Cela modifie le texte de l’index, pas les notes de lecture liées.

### Importation depuis Apple Books

Sous macOS, l’application de bureau peut afficher les fichiers et les achats sans les importer. Choisissez une référence ou une copie pour les éléments sélectionnés. Avant l’enregistrement, Gnosi vérifie à nouveau la table de ressources active et applique le modèle du type détecté. La copie des livres protégés est impossible. Le suivi de lecture nécessite une ressource liée. Si la vérification en arrière-plan ne peut pas lire les métadonnées locales, elle signale leur indisponibilité.

## File de traitement des ressources et reprise

Un éditeur authentifié consulte et modifie la file via `/llm-wiki/queue` dans l’API du Vault. `backend/services/reading_queue.py` conserve une file par ordre d’arrivée pour chaque combinaison d’utilisateur, d’espace de travail et de Vault. Les entrées en attente peuvent être déplacées, suspendues ou retirées. Suspendre la file empêche les nouveaux démarrages et laisse les tâches actives se terminer. De une à huit ressources peuvent être traitées simultanément. Après le redémarrage du serveur, examinez les interruptions et relancez explicitement la file. Consulter l’état n’autorise aucune dépense.

Le calcul inclut les réservations en cours et les frais engagés. Un plafond cumulé en USD laissé vide conserve les plafonds individuels. Un plafond inférieur aux frais engagés est refusé. Avant un démarrage différé, Gnosi revérifie la ressource et l’estimation. Une interruption peut laisser des fragments compatibles, des décisions de révision ou une synthèse partielle. Reprendre le travail restant peut entraîner des frais.

Le redémarrage à zéro efface la progression enregistrée au lancement du traitement. Dans `backend/services/reading_replacement.py`, `index_and_retire` vérifie les nouvelles notes avant et après leur indexation. Seul un remplacement complet et validé, avec un seul index pour la ressource et sans avertissement, omission ni tâche en attente, permet de retirer les originaux confirmés. Leurs révisions doivent toujours correspondre. Gnosi actualise ensuite l’index. Un remplacement incomplet conserve les originaux pour vérification. La reprise les protège sans renouveler l’autorisation de les mettre à la corbeille.

Quand cette option est disponible, la publication avec avertissements réutilise le travail enregistré sans nouvel appel au modèle. Les notes en attente conservent le motif et la source. Les vérifications ou surlignages manquants du PDF restent en attente. Voir les tests de la file dans `backend/tests/test_reading_queue.py` et de la publication avec avertissements dans `frontend/src/features/literature/records/ProcessResourceWarnings.test.tsx`.
