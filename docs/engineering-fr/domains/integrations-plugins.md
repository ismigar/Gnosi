---
status: implemented
last_verified: 2026-11-03
source_paths:
  - backend/domains/sites/transport_settings.py
  - backend/domains/sites
  - frontend/src/features/websites
  - frontend/src/shared/api/sites.ts
  - extensions/web-publishing
  - extensions/marketplace/build_vault_templates.py
  - extensions/marketplace/catalog_content.py
  - extensions/marketplace/reviewed_templates.py
  - frontend/src/features/vault-management/VaultTemplateMarketplace.tsx
  - frontend/src/features/vault-management/VaultTemplatePrivacyPreview.tsx
  - backend/api/integrations_routes.py
  - backend/api/google_auth_routes.py
  - backend/services/auth_public_surface.py
  - desktop/google-sign-in.js
  - desktop/main.js
  - frontend/src/shared/api/google-auth.ts
  - frontend/src/features/settings/global-settings/AccountProviderChoices.tsx
  - frontend/src/features/settings/global-settings/accountProviders.ts
  - frontend/src/features/settings/global-settings/DavAccountForm.tsx
  - backend/api/microsoft_auth_routes.py
  - backend/api/notion_routes.py
  - backend/api/notion_oauth_routes.py
  - backend/api/vault_routes.py
  - backend/domains/vault/pages/runtime.py
  - backend/domains/vault/registry/state.py
  - backend/domains/notion
  - backend/domains/configuration/api/plugin_lifecycle.py
  - backend/domains/configuration/api/plugin_models.py
  - backend/domains/configuration/api/plugins.py
  - backend/domains/configuration/plugin_state.py
  - backend/domains/plugins
  - backend/services/integration_manager.py
  - backend/services/google_contacts_service.py
  - backend/services/plugin_system.py
  - backend/services/builtin_plugins.py
  - backend/services/plugin_access.py
  - backend/app/lifespan.py
  - backend/domains/calendar/google.py
  - backend/domains/mail/sync/idle.py
  - backend/scheduler/manager.py
  - backend/domains/vault/tables/rules/automations.py
  - backend/api/share_routes.py
  - backend/api/public_routes.py
  - frontend/src/app/routes.tsx
  - frontend/src/app/App.tsx
  - backend/services/plugin_catalog.py
  - backend/services/plugin_signing.py
  - backend/services/plugin_sandbox.py
  - backend/services/plugin_dispatcher.py
  - backend/services/marketplace_http.py
  - backend/services/marketplace_submission.py
  - backend/services/web_clipper.py
  - backend/services/notion_clone.py
  - backend/services/notion_importer.py
  - backend/services/notion_view_recreator.py
  - extensions/examples
  - frontend/src/shared/plugins
  - extensions/mcp
  - extensions/office
  - frontend/src/features/plugin-management
  - frontend/src/features/notion-import
tests:
  - backend/tests/test_sites_url_import.py
  - backend/tests/test_sites_public_http.py
  - backend/tests/test_sites_ssh_transport.py
  - backend/tests/test_sites_generic_configuration.py
  - backend/tests/test_sites_generic_rendering.py
  - backend/tests/test_sites_contact_retry.py
  - frontend/src/features/websites/CreateSiteDialog.test.tsx
  - frontend/src/features/websites/ConnectionAuthentication.test.tsx
  - backend/tests/test_site_management.py
  - frontend/src/shared/api/sites.test.ts
  - frontend/src/features/websites/WebsitesManagement.test.tsx
  - tests/e2e/tests/critical/websites-management.spec.ts
  - backend/tests/test_drupal_retirement.py
  - backend/tests/test_sites.py
  - backend/tests/test_sites_newsletter.py
  - backend/tests/test_sites_pangea_read_recovery.py
  - frontend/src/features/websites/WebsitesPage.test.tsx
  - frontend/src/features/websites/WebsiteAppearance.test.tsx
  - extensions/marketplace/test_reviewed_templates.py
  - frontend/src/features/vault-management/VaultTemplateMarketplace.test.tsx
  - backend/tests/test_integration_secret_storage.py
  - backend/tests/test_google_auth_routes.py
  - desktop/google-sign-in.test.js
  - frontend/src/shared/api/google-auth.test.ts
  - frontend/src/features/settings/global-settings/AccountProviderChoices.test.tsx
  - frontend/src/features/settings/global-settings/settingsController.test.tsx
  - backend/tests/test_microsoft_auth_routes.py
  - backend/tests/test_google_contacts_service.py
  - backend/tests/test_keychain_manager.py
  - backend/tests/test_configuration_plugins_facade.py
  - backend/tests/test_configuration_plugins_route_contract.py
  - backend/tests/test_plugin_domain_contract.py
  - backend/tests/test_builtin_plugins.py
  - backend/tests/test_optional_runtime_boundaries.py
  - backend/tests/test_google_calendar_event_updates.py
  - backend/tests/test_vault_runtime_calendar_contract.py
  - backend/tests/test_app_lifespan.py
  - backend/tests/test_app_async_boundaries.py
  - backend/tests/test_agent_factory_facade.py
  - backend/tests/test_plugin_system.py
  - backend/tests/test_plugin_sandbox.py
  - backend/tests/test_plugin_network_guard.py
  - backend/tests/test_plugin_signing.py
  - backend/tests/test_mcp_tool_contributions.py
  - backend/tests/test_web_clipper.py
  - backend/tests/test_notion_clone.py
  - backend/tests/test_notion_domain_facades.py
  - backend/tests/test_notion_oauth_routes.py
  - backend/tests/test_notion_importer.py
  - backend/tests/test_notion_view_recreator.py
  - backend/tests/test_openapi_contract.py
  - frontend/src/shared/plugins/host.test.ts
  - frontend/src/shared/plugins/registry.test.ts
  - extensions/office/libreoffice-cite/tests
---

# Intégrations et plugins

## Responsabilité

Les intégrations connectent les comptes utilisateur et les systèmes externes. Les plugins étendent Gnosi par des contributions déclaratives et des comportements exécutables bornés. Les serveurs MCP fournissent des outils aux agents via une frontière de protocole distincte.

La frontière HTTP des intégrations est strictement typée sans modifier les
payloads publics. Les tests de connexion Mail et DAV valident les identifiants
textuels requis avant d'ouvrir des sockets. Les URL DAV peuvent viser des
réseaux privés auto-hébergés comme Nextcloud, mais les adresses loopback,
link-local, multicast, réservées et non spécifiées restent bloquées.

## Choix du fournisseur du compte

Les paramètres reconnaissent les domaines exacts connus de Google, Microsoft,
iCloud, Yahoo et AOL dès la saisie d'une adresse complète, sans tenir compte des
espaces extérieurs ni des majuscules du domaine. Les domaines connus affichent
uniquement le bouton pour continuer avec leur fournisseur, sans demander si le
compte est Google. Les domaines inconnus conservent le choix explicite et la
configuration manuelle, y compris les comptes Google Workspace. La détection ne
lance pas l'authentification et ne modifie pas les serveurs : continuer reste une
action explicite. L'icône et le libellé de chaque bouton sont centrés ensemble
comme un seul groupe, même lorsque la traduction occupe plusieurs lignes.

## Persistance de l'intégration

Le gestionnaire d'intégrations stocke la configuration non secrète des comptes et les références aux secrets dans les données locales. Chaque machine reconnecte ses comptes indépendamment. Les API de paramètres affichent l'état des connexions avec secrets masqués, valident la configuration, testent la connectivité, choisissent les valeurs par défaut et déconnectent les fournisseurs sans exposer les jetons bruts.

Les callbacks Google et Microsoft OAuth créent ou mettent à jour des enregistrements de fournisseurs. IMAP, SMTP, CalDAV, Notion et adaptateurs similaires normalisent leurs propres paramètres dans le registre d'intégration commun si possible.

Google OAuth conserve les vérificateurs PKCE en attente dans une table d'états
valables dix minutes. L'état du callback est consommé une seule fois, avant
l'échange de jetons ou l'annulation ; les états absents, expirés ou réutilisés
sont rejetés. Seul `GET /api/auth/google/callback` est exempté de la session de
l'application, car le navigateur système ne partage pas le cookie du bureau.
PKCE et la validation de l'état en attente restent obligatoires ; la connexion,
l'état et la santé restent protégés.

Le bureau intercepte la navigation de confiance vers Google sans remplacer les
paramètres. Electron résout la redirection locale authentifiée via
`ClientRequest`, valide la destination d'autorisation Google, puis ouvre le
navigateur système. L'adresse déjà saisie dans les paramètres est transmise comme
`login_hint` ; les paramètres facultatifs `desktop=true` et `ui_locales`
sélectionnent une page de résultat localisée avec `no-store` et `no-referrer`.
Les clients web conservent leur redirection vers le frontend. Le retour aux
paramètres actualise les comptes sans effacer les champs en cours. Configuration
et comptes restent typés à la frontière de l'adaptateur ; Pydantic valide les
réponses d'état et de santé, avec des exceptions de typage limitées aux appels
non typés du SDK Google.

L'adaptateur Google People convertit les réponses de découverte en contacts
Gnosi typés, rafraîchit et persiste les jetons via le gestionnaire d'intégrations,
préserve les mises à jour avec ETag et normalise noms principaux, adresses,
organisations, photos et horodatages du fournisseur. Les objets SDK non typés
restent confinés à cet adaptateur, sans franchir ses fonctions de service typées.

Microsoft OAuth applique la même règle d'état borné : les états d'autorisation
générés expirent après dix minutes et sont consommés avant l'échange de jetons.
Le JSON des jetons et profils Graph est typé à la frontière de l'adaptateur de
routes ; le mapping d'état est validé par Pydantic et les redirections sont
explicitement typées. Une configuration obsolète est ainsi bloquée avant les
appels réseau ; la structure historique du compte de courrier est persistée
sans modifier les redirections ou OpenAPI.

Le MCP Notion hébergé utilise l'enregistrement dynamique de clients OAuth 2.1
et PKCE. Sa frontière typée valide les objets de découverte et d'enregistrement,
exige un identifiant client retourné, préserve l'origine du frontend initiateur
et stocke les valeurs d'accès, de rafraîchissement, de client et d'état en attente
uniquement via les opérations d'IntegrationManager qui prennent en charge les
secrets. La déconnexion efface les trois enregistrements OAuth de Notion.

## Responsabilités du backend et compatibilité

Le domaine de configuration gère les 23 opérations HTTP des plugins intégrés
et tiers. `backend/domains/configuration/api/plugins.py` traduit les requêtes
HTTP, `plugin_lifecycle.py` gère l'activation tenant compte des dépendances et
les transitions d'exécution, `plugin_models.py` porte les contrats Pydantic et
`plugin_state.py` est l'unique responsable des verrous du processus et du magasin
d'état normalisé par vault.

Le paquet typé `backend/domains/plugins/` prend en charge la validation des
manifestes, le confinement des chemins d'installation, la préparation et la
restauration des ZIP, l'export déterministe, la normalisation des autorisations
et le sandbox Node en JSON délimité par lignes. Les modules historiques
`backend/services/plugin_system.py` et `plugin_sandbox.py` restent des façades
minces. Ils sont les seuls propriétaires des constantes de compatibilité, du
registre injecté des gestionnaires hôte, du chemin du runner et des points de
substitution tardive ; l'état du cycle de vie et du sandbox n'est pas dupliqué
entre les couches.

L'intégration Notion appartient à `backend/domains/notion`. Ses modules typés
séparent la conversion de l'import REST, la recréation des vues intégrées, les
phases du clone exact, la découverte du workspace, la persistance des fichiers
et du registre au niveau des routes, et la vérification des clones en lecture seule.
`backend/api/notion_routes.py` conserve la traduction HTTP et l'état de
progression du clone. Les trois chemins historiques
`backend/services/notion_{importer,clone,view_recreator}.py` sont des façades de
compatibilité explicites : les imports, variables globales et points de monkeypatch à
résolution tardive restent disponibles, tandis que l'implémentation canonique
réside dans le paquet du domaine. Les préférences d'import Notion exigent la
racine `LOCAL_DATA` configurée ; les dépendances de clonage et de vérification
utilisent directement l'accesseur typé du vault actif facultatif sans reconvertir
son résultat à chaque route. L'ordre, les méthodes, chemins,
payloads, descriptions et le document OpenAPI de Notion restent identiques
octet par octet.

`backend/api/vault_routes.py` reste une façade temporaire de composition pour
les imports historiques. Elle injecte les collaborateurs de chemins, persistance,
runtime, sélection de modèles et verrous de mutation, et réexporte les modèles
et gestionnaires historiques. Les points de chargement, sauvegarde, cycle de
vie, modèle de résumé et verrouillage restent remplaçables dynamiquement pour
les plugins et tests. Certains modules de pages extraits importent encore
dynamiquement cette façade, et les frontières des pages et du registre conservent
des échappatoires de typage. La suppression de ces dépendances historiques reste
inachevée ; un contrôle de typage strict réussi ne prouve pas une séparation
typée complète. L'ordre des routes, les chemins, méthodes, codes d'état, schémas de payloads, identifiants
d'opérations et le contrat OpenAPI généré restent figés durant cette migration.

Le domaine des plugins et le dispatcher partagent un contrat typé de gestionnaire
hôte à deux arguments : arguments bornés et identifiant du plugin appelant.
La façade historique du sandbox conserve son annotation publique introspectable
à un argument pour compatibilité et l'adapte une seule fois au point d'injection
interne. Les tests de contrat figent cette signature. Les RPC du vault importent
à la demande les propriétaires canoniques des pages, du registre et de la
configuration, évitant les cycles et les appels à la façade dynamique.

Le web clipper intégré conserve une logique pure de correspondance des champs.
Les colonnes de destination sont résolues par identifiant immuable, nom actuel
ou alias historique ; un refus explicite reste distinct de la détection
automatique des rôles. Seuls les champs stockés pouvant faire l'objet d'une
saisie sont acceptés. Les valeurs de l'extension sont converties selon le type
du schéma, et les colonnes obsolètes ou dérivées sont écartées avant l'écriture
normale dans le vault.

## Cycle de vie des plugins

```mermaid
stateDiagram-v2
    [*] --> Discovered
    Discovered --> Validated
    Validated --> Installed
    Installed --> Enabled
    Enabled --> Disabled
    Disabled --> Enabled
    Installed --> Removed
    Disabled --> Removed
```

Les paquets de plugins déclarent identité, version, compatibilité, permissions,
contributions et informations d'intégrité. L'installation valide les chemins,
la structure du manifeste, les signatures lorsqu'elles sont requises et les
effets déclarés. L'activation réconcilie de manière idempotente les paramètres,
profils IA, compétences ou outils gérés. La désactivation suspend les
contributions gérées en préservant les personnalisations de l'utilisateur.

La composition de configuration du vault utilise directement les types de
retour stricts des services d'état, de cycle de vie et de résumé des plugins.
Elle conserve les points de façade résolus tardivement pour les tests et
extensions, mais ne convertit plus un état déjà typé : les contrats de persistance
et d'actualisation du runtime ont un seul propriétaire. Les transitions des
plugins intégrés ne résolvent pas de chemin de fichiers. La validation d'un
manifeste tiers résout le répertoire de plugins du vault courant à la demande,
uniquement après avoir identifié une cible externe ; la sélection par requête
du vault et les appels isolés de cycle de vie restent déterministes.

Les capacités secondaires intégrées utilisent le même cycle de vie par vault.
Le registre de référence déclare les dépendances, routes, interfaces et
destinations des paramètres. Le schéma version 2 de `.gnosi/plugins.json`
enregistre les listes explicites `enabled_builtin` et `enabled_third_party`
tout en gardant `disabled` pour les anciens clients. La migration depuis un
schéma ancien ou absent est atomique et idempotente : resources démarre activé,
les autres capacités facultatives démarrent désactivées, et tous les paramètres, permissions et enregistrements
inconnus compatibles avec les versions futures sont conservés.

Les changements de cycle de vie utilisent le contrat général
`POST /api/vault/plugins/{id}/lifecycle`. Un changement avec des prérequis ou
des dépendants activés renvoie d'abord un conflit structuré ; un administrateur
confirme ensuite l'activation groupée ou la cascade. Les routes désactivées
échouent avant d'exécuter leur implémentation, et les tâches externes planifiées
consultent le même registre. La maintenance centrale, Markdown, les vues
calendrier des bases de données, les champs de contacts, les pièces jointes
médias et les dessins ne dépendent pas de ces plugins.

Les paramètres des plugins gèrent installation, activation, autorisations,
mises à jour et suppression. La configuration des capacités actives apparaît
sous Connexions, Connaissances ou Avancé. L'action de configuration ouvre
directement cette destination ; une capacité sans configuration globale ne
crée pas de page vide.

Le code des plugins s'exécute dans un bac à sable avec un environnement restreint
et un délai d'expiration. Les plugins ne reçoivent ni l'environnement complet
de l'hôte ni un accès arbitraire aux secrets.

L'accès réseau direct reste désactivé dans les deux runtimes de plugins. Une
capacité `network` accordée n'expose que le RPC de l'hôte, qui rejette les
destinations privées et borne méthodes, redirections, durée et taille des
réponses. Les cadres UI conservent `connect-src 'none'` ; le parent appelle la
même frontière du backend après avoir vérifié les permissions déclarées et
accordées du plugin.

Les plugins tiers peuvent déclarer la permission supplémentaire `ui:settings`
et appeler `gnosi.registerSettingsPanel(...)`. Les panneaux actifs et autorisés
apparaissent dans le groupe dynamique Extensions, dans l'iframe à origine opaque
du sandbox existant, et disparaissent dès la désactivation, révocation ou
suppression du plugin. Lire ou écrire la configuration du plugin exige en plus
la permission existante `settings`. L'API hôte reste à la version majeure 2.

Le pont UI est réparti entre un hôte typé, des adaptateurs de méthodes contrôlés
par permissions, la gestion du cycle de vie des cadres et un runtime sandbox
TypeScript autonome. Le runtime n'est sérialisé qu'après compilation ; les
tests exécutent aussi la sortie Vite minifiée pour éviter que des dépendances
de l'hôte capturées ne cassent l'iframe. Les deux côtés vérifient la fenêtre
émettrice, pas seulement le marqueur du message ou l'origine opaque. Les réponses
de cadres retirés ou de générations précédentes du document sont ignorées ;
les mutations ne sont jamais rejouées dans un document de remplacement.

Déplacer une iframe active par insertion DOM ordinaire recharge son document.
L'hôte des paramètres utilise un déplacement préservant l'état lorsqu'il est
disponible, sinon attend le réenregistrement du panneau demandé avant rendu.
Le nettoyage du montage appartient à une seule instance de panneau ; les mises
à jour de l'instantané des contributions ne remontent pas un panneau inchangé.
Les tests couvrent les deux déplacements, les refus de permissions, les réponses
obsolètes et les enregistrements répétés. La QA en navigateur réel doit aussi
vérifier ouverture, fermeture, réouverture et remplacement du plugin contre
une API de test isolée.

## Distribution via le catalogue

L'index officiel des plugins et sa signature détachée sont publiés comme
ressources GitHub Release. L'installation depuis le catalogue distant exige
un index signé de confiance ; chaque paquet exige une intégrité SHA-256 et une
signature Ed25519 détachée de confiance. La provenance installée enregistre
l'URL source, la somme de contrôle et l'éditeur vérifié. L'installation de ZIP
locaux reste disponible pour le développement, mais démarre désactivée et
sans aucune permission accordée.

Le JSON du catalogue, l'état par vault, les autorisations et le magasin local
de confiance sont normalisés à leurs frontières dynamiques avant d'atteindre
les services typés de cycle de vie et de signature. Les champs inconnus prévus
pour la compatibilité future restent intacts ; des mappings de clés malformés
se replient sur une collection vide de clés utilisateur sans remplacer la
confiance intégrée.

Les plugins installés peuvent être exportés en ZIP déterministes. La soumission
publique est une opération d'administrateur envoyée à un intermédiaire de
modération explicitement configuré ; Gnosi n'intègre jamais de jeton d'écriture
GitHub. L'intermédiaire met le paquet en quarantaine et ne le publie qu'après
la CI et une revue humaine.

## Frontière MCP

Les serveurs MCP configurés sont des processus indépendants ou des endpoints
distants. Le démarrage découvre leurs schémas d'outils et les normalise dans
le catalogue de l'agent. Les nouvelles tentatives et le traitement de
`Retry-After` sont bornés. Un serveur en échec est signalé sans supprimer les
outils des serveurs opérationnels.

## Exemples et intégrations complémentaires

Le dépôt comprend des exemples de paquets de plugins,
l'extension de citations LibreOffice et un assistant de citations Word. Ces
clients distincts ont des contrats limités avec le backend ; ils ne partagent
pas automatiquement son système de fichiers ni son accès aux identifiants secrets.

## Invariants

- Les secrets des intégrations restent hors de Git et du vault synchronisé.
- La déconnexion supprime ou révoque de manière cohérente la référence locale aux identifiants et les sélections par défaut.
- Les valeurs gérées par les plugins et celles gérées par l'utilisateur restent distinguables.
- Les chemins d'extraction et de plugin d'archives ne peuvent pas échapper à leur racine d'installation.
- La compatibilité et la validation des autorisations se produisent avant l'activation.
- Les index officiels et les paquets distants sont refusés si les métadonnées d'intégrité manquent.
- Les sockets directs des plugins et les connexions du navigateur ne contournent jamais le RPC hôte.
- Une capacité désactivée ne peut pas démarrer une nouvelle route, synchronisation, automatisation ou effet externe.
- Désactiver ou migrer ne supprime jamais les données, paramètres, identifiants ou profils du plugin.
- L'origine et l'effet de l'outil MCP restent visibles après la normalisation du catalogue.

## Aspects de vérification

Exécutez les tests de manifestes, signatures, sandbox, concurrence de l'état,
contributions IA, routage MCP, nouvelles tentatives et connecteurs. Un test
d'intégration réel utilise un compte dédié et ne doit pas modifier
involontairement des données de production.

Le [plugin Génogrammes](genograms.md), facultatif par Vault, ajoute des tables familiales liées, des vues SVG et des exports locaux SVG/PNG/PDF, sans service externe ni IA.

Pour l’inscription du courrier Microsoft sur ordinateur et le consentement institutionnel, consultez le [guide de configuration Microsoft](../microsoft-mail-setup.md).

## Catalogue et modération des modèles de Vault

En mode personnel, Paramètres → Général → Structure des fichiers → Vaults → Depuis le dépôt ouvre le catalogue vérifié. La recherche, les filtres par catégorie et les aperçus du contenu aident à choisir un modèle ; l’installation crée un nouveau Vault. Publier un modèle ouvre un inventaire consultable des fichiers inclus, des exclusions et des données potentiellement sensibles. Actualiser l’inventaire efface l’acceptation précédente.

Le générateur prépare Research Starter Workspace 2.1.0, Study Workspace 1.0.0 et Project Workspace 1.0.0 en catalan, anglais, espagnol et français. Les paquets générés ne deviennent disponibles qu’après signature officielle et publication ; installer l’interface ne publie pas les fichiers du catalogue.

Le tableau privé de modération place les envois en quarantaine et enregistre une approbation ou un rejet définitifs. Les modèles de Vault approuvés proposent un reçu lié au ZIP exact par SHA-256 et taille. L’opérateur de publication télécharge les deux depuis le tableau authentifié, exécute `python -m extensions.marketplace.reviewed_templates`, puis transmet `--reviewed-dir` au générateur du catalogue. La validation rejette les archives dangereuses, les identités divergentes, les identifiants secrets et les identités de modèle dupliquées avant de charger la clé officielle. Les reçus sont des traces d’audit, pas des approbations cryptographiques : ils doivent provenir du processus de maintenance de confiance. Approuver ne signe ni ne publie ; les extensions suivent leur propre processus de publication.


## Contrat de recherche et d’éditeur source des plugins d’interface

L’environnement isolé d’interface à origine opaque expose ces méthodes supplémentaires de l’API v2 :

| Méthode | Permission | Comportement |
|---|---|---|
| `gnosi.vault.search(query, {offset})` | `vault:read` | Utilise la même API de recherche du contenu complet que l’interface du Vault. Renvoie résultats contextuels et pagination. Les requêtes sont fixées au compte, espace de travail et Vault actifs ; tout changement de contexte les annule et rejette les résultats périmés, y compris depuis un autre onglet. Le plugin ne peut pas indiquer un autre Vault. |
| `gnosi.editor.getSelection()` | `vault:read` | Renvoie `vaultId`, `documentId`, `sessionId`, `documentVersion`, `selectionVersion`, `readOnly`, `mainIndex` et `ranges` (`from`, `to`, `text`) de l’éditeur source Markdown actif. Échoue sans éditeur source actif. |
| `gnosi.editor.replaceSelection(text, snapshot)` | `vault:write` | Remplace chaque sélection actuelle dans une seule transaction annulable. L’instantané doit toujours correspondre aux mêmes Vault, page, session, version du document et version de sélection. Pages verrouillées, sélections modifiées et instantanés périmés sont rejetés. La persistance suit le parcours habituel du brouillon et de la sauvegarde automatique. Le texte inséré est limité au total à un million de caractères. |

Lisez la sélection juste avant une transformation asynchrone, puis transmettez le même instantané pour le remplacement. En cas de rejet, obtenez une nouvelle sélection et laissez l’utilisateur décider s’il souhaite relancer la transformation. Ne réessayez pas automatiquement sur une sélection modifiée. Les éditeurs se désinscrivent lorsque leur page devient inactive ou est démontée ; les changements de compte, espace de travail et Vault invalident leurs capacités, même en revenant au contexte précédent. Un éditeur monté conserve son contexte original lors de sa réactivation.

L’iframe conserve `sandbox="allow-scripts"` sans `allow-same-origin` ; ces méthodes transmettent des données sérialisables sur le pont de messages existant qui vérifie les permissions. Elles n’exposent ni DOM parent ni instance CodeMirror. Les plugins d’éditeur enrichi et la compatibilité binaire avec des plugins Obsidian arbitraires sont hors de ce contrat.

## Contrat d’activation des modules facultatifs

L’activation est propre au vault. La désactivation retire l’interface facultative
et rejette les nouvelles requêtes protégées ; elle conserve configuration et
données locales. Le travail différé doit conserver son vault d’origine et relire
l’état courant avant une opération externe. Une requête déjà envoyée au
fournisseur ne peut pas être annulée : l’arrêt intervient à la prochaine limite
sûre, sans supprimer les données locales.

Les callbacks de sauvegarde de Calendar vérifient désormais l’activation avant
la programmation et l’exécution, puis avant le patch de l’événement Google.
IMAP IDLE vérifie l’état courant de Mail au démarrage, lors du redémarrage après
modification des identifiants et avant reconnexion ; démarrage et arrêt partagent
un verrou, et la réconciliation ignore les anciennes réponses d’activation.
Les workers en attente reçoivent un signal d’arrêt. Une session IDLE existante
peut attendre le timeout du socket (actuellement 60 secondes) avant de sortir
d’une lecture bloquante ; aucune nouvelle reconnexion n’est autorisée lorsque
le module est désactivé.

La matrice recense les contrôles d’entrée examinés et les exceptions du noyau
partagé. Elle ne certifie ni chaque fournisseur ni chaque tâche déjà programmée.
La configuration partagée des comptes, OAuth et les tests explicites de connexion
restent disponibles indépendamment de l’activation ; ils ne doivent pas relancer
silencieusement les workers facultatifs. Références et lecture font partie de
la promesse de recherche, même si la route actuelle des ressources utilise
l’interrupteur du module intégré.

| Capacité | Limite examinée |
|---|---|
| `genograms` | Endpoint du graphe et interface ; les relations génériques restent centrales. |
| `daily-notes` | Endpoint de création et interface ; la création de pages normales reste centrale. |
| `tags-page` | Palette et vues ; métadonnées et lectures agrégées des tags restent centrales. |
| `page-comments` | Endpoints de commentaires et interface. |
| `share-links` | Contrôles de création, gestion et lecture publique des partages. |
| `canvas-cards` | Interface des cartes ; dessins et pièces jointes restent centraux. |
| `web-clipper` | Contrôle d’état dans l’endpoint public de capture. |
| `project-planning` | Router et interface. |
| `resources` | Router et interface ; actif par défaut, frontière de recherche conservée. |
| `feeds-reader` | Router, scheduler des flux/bulletins et catalogue de sources. |
| `translation` | Endpoints de traduction et interface. |
| `contacts` | Router, scheduler et catalogue ; les champs génériques restent centraux. |
| `mail` | Router, scheduler, catalogue et lifecycle IDLE selon l’état courant. |
| `calendar` | Router, scheduler, catalogue et synchronisation différée ; les vues des bases restent centrales. |
| `social-publishing` | Router, scheduler de publication et interface ; les médias ordinaires restent centraux. |
| `notion-import` | Routers d’importation/OAuth et catalogue de sources. |
| `ai-platform` | Routers IA, surfaces globales et scheduler ; le travail en cours peut terminer. |
| `llm-wiki` | Prérequis IA, transition du lifecycle et scheduler de maintenance. |
| `grounded-notebooks` | Prérequis IA, router et surfaces globales. |
| `automations` | Routes du scheduler et tâches gouvernées ; formules et règles locales restent centrales. |

## Gestion de sites web

La capacité facultative `web-publishing` ajoute un gestionnaire multisite dans `/websites` et des opérations par coffre dans `/api/vault/sites`. La configuration éditoriale est synchronisée; les données privées et les identifiants restent sur l’appareil ou le serveur configuré. Les champs, contenus et pièces jointes publics exigent une sélection explicite. Astro et Pagefind génèrent les versions approuvées; les formulaires, abonnés et files de newsletters utilisent un service PHP/SQLite distinct. La production exige une destination configurée séparément et des paramètres privés d’envoi ; les aperçus capturent toujours des courriels synthétiques sans envoi réel. Voir le `extensions/web-publishing/README.md`.

Les menus de publication utilisent les métadonnées existantes de l’index sans lire les corps ; si l’index est indisponible, la recherche se limite au domaine de la page ou de la table demandée. Les aperçus et révisions de publication depuis la table localisent les entrées des sources natives actives, énumèrent à nouveau leurs dossiers et l’ancien espace de notes à la racine, puis suivent les identités de traduction nécessaires. L’index sert uniquement à les localiser : les originaux sélectionnés sont relus avant d’utiliser identité, appartenance, confidentialité ou contenu. Les corps des domaines imbriqués étrangers au site ne sont pas lus. Chaque instantané est lié au coffre, au site et à la sélection couverte ; les contrôles après rendu, la confirmation et l’activation en file conservent des lectures actuelles indépendantes et rejettent les sources absentes ou dupliquées. Sans localisateur, les pages directes et les originaux de traduction peuvent être retrouvés dans des fichiers nommés par leur titre en lisant uniquement des métadonnées initiales bornées, sans consommer de corps étrangers. Une ligne sélectionnée absente ne déclenche jamais cette recherche élargie de métadonnées.

Pour les vaults dans le cloud sous macOS, la construction complète de l’aperçu local du site utilise un processus enfant dédié, isolé des tâches Python en arrière-plan. Les deux lectures actualisées des sources et les contrôles de confirmation sont conservés. Ce processus accepte uniquement les aperçus, fixe la racine autorisée du vault et limite les canaux de requête et de réponse, avec un signal de vie et un délai de construction. La disparition du parent termine son groupe, y compris le moteur de rendu et PHP pour l’aperçu. Au lancement depuis Finder, PHP est recherché dans le PATH habituel, puis dans les emplacements Homebrew standard, sans modifier le PATH de l’application.

Un cache privé et limité de métadonnées interprétées est authentifié par une clé privée de l’espace et lié au format de l’analyseur. Chaque consultation exige une nouvelle lecture confinée du Markdown original et son SHA-256 ; toute modification est analysée de nouveau. Les entrées contiennent des métadonnées sérialisées, jamais de sortie publique ni d’autorisation de publication. Un cache corrompu, redirigé ou illisible entraîne une analyse des sources. La confirmation reconstruit et vérifie toujours les sources actuelles de façon indépendante.

L’aperçu réutilise au maximum 64 descripteurs initiaux de dossier ; chaque fichier conserve une nouvelle vérification finale du chemin sans suivre les liens. Les pièces jointes validées sont vérifiées par empreinte puis ajoutées à la construction HTML et recherche terminée, évitant une copie intermédiaire dans le dossier public d’Astro.

La création propose un site vierge ou l’import depuis une URL publique. L’opération `POST /api/vault/sites/import/preview`, réservée aux administrateurs, parcourt un nombre limité de pages HTML de la même origine et conserve les images matricielles validées dans une copie privée et temporaire sur l’appareil. Chaque requête et redirection vérifie les adresses publiques et fixe l’adresse de connexion tout en conservant l’identité du serveur et du certificat. Les identifiants, réseaux privés, scripts et formulaires d’origine sont exclus. L’aperçu indique les chemins, les langues, le nombre d’images et les contenus partiels ou non pris en charge. Avec `POST /api/vault/sites/import/create`, la sélection explicite de pages dans cette même copie, liée au propriétaire et au coffre, crée un site modifiable avec une destination locale. Les chemins d’origine et les pages d’accueil par langue sont conservés; les liens hors sélection pointent vers le site d’origine. L’import HTML public ne migre ni les bases du CMS ni les fonctions JavaScript ou serveur. L’adaptateur pilote reste disponible pour les sites existants.

La connexion accepte tout hébergeur donnant accès aux commandes SSH. Elle utilise un agent SSH, une clé précise ou un mot de passe conservé uniquement dans le gestionnaire d’identifiants du système. Chaque mot de passe est lié au coffre, au site, à la destination, au serveur, au port et au compte distant. Il est enregistré explicitement; seule sa présence est indiquée. Le transfert se fait par SSH ou SFTP avec la vérification du serveur par le système. En SFTP, les fichiers sont d’abord écrits dans l’espace privé de la destination; leur intégrité est vérifiée par SSH et PHP avant l’activation. Le test distingue l’accès SFTP des exigences de publication SSH, PHP et SQLite.

Après vérification de l’activation, les publications SSH et Pangea conservent la version distante actuelle et celle qui était active juste avant, par site et destination. Le nettoyage utilise le verrou de publication et vérifie les manifestes avant de supprimer les anciennes versions. Il préserve les services privés, les données utilisateur et les autres espaces. Les transferts en cours sont enregistrés par un marqueur privé sous le même verrou ; les éléments incomplets inconnus sont conservés. Si le nettoyage échoue, le nouveau site reste actif et la tâche terminée affiche `release_retention_pending` ; la publication suivante réessaie le nettoyage. Les deux versions conservées restent restaurables. L’historique et les paquets locaux sont préservés.

Les formulaires permettent de modifier l’ordre, le type, les choix et le caractère obligatoire des champs, ainsi que les libellés, aides, exemples, introductions, boutons, confirmations et textes de confidentialité par langue. Les libellés de consentement, du lien de confidentialité et les messages d’erreur sont aussi personnalisables, avec des textes par défaut pour les valeurs vides. Les choix gardent leurs valeurs autorisées et leurs libellés sont traduisibles. Le formulaire PHP de nouvelle tentative conserve les textes, aides et valeurs saisies sans JavaScript. Les formulaires du site d’origine sont écartés jusqu’à la configuration de nouveaux formulaires. `privacy_urls` définit des destinations de confidentialité par langue dans les formulaires statiques et PHP, avec `privacy_url` comme solution de repli compatible. Ces liens utilisent les règles existantes de validation des URL et d’export des fichiers téléversés.

Formulaires permet aussi de modifier `newsletter_privacy_text` par langue du site avec le même enregistrement automatique. Le formulaire public d’abonnement affiche cette information de premier niveau comme texte échappé avant le consentement, avec le lien de confidentialité traduit. Les anciennes configurations vides conservent leur présentation. `newsletter_names_required` conserve les noms obligatoires par défaut ; sa désactivation rend les deux champs facultatifs dans HTML et le service privé, tout en gardant le courriel et le consentement obligatoires. Les noms facultatifs partiels restent provisoires jusqu’à la double confirmation de l’adresse ; les noms mal formés sont rejetés. Les honeypots de contact et d’abonnement sont exclus de la navigation assistée et vérifiés sur le serveur : seule l’absence du champ `website` ou une chaîne vide est acceptée. Les valeurs zéro remplies et les types mal formés sont rejetés sans créer de données ni de courriels, avant de consommer la limite des envois légitimes.

Les formulaires de contact peuvent utiliser Cloudflare Turnstile par destination. Le navigateur charge le widget uniquement quand la destination fournit une clé publique. Le serveur vérifie le jeton, le nom d’hôte et l’action de contact avant d’enregistrer un message ou de mettre un courriel en file d’attente. Si le jeton manque ou est rejeté, le brouillon est conservé pour permettre une nouvelle tentative. La clé privée reste dans la configuration du serveur entre les publications. Les formulaires de la newsletter conservent leurs contrôles existants.

Les titres de bloc utilisent `heading_level` (H1–H6, H2 par défaut). Le formulaire omet son titre lorsqu’il répète celui de la page ou du bloc qui le contient ; les formulaires intégrés avec un titre différent le conservent.

Les blocs de contenu sélectionné, collections et collaborateurs permettent de configurer des liens finaux, par exemple vers la liste complète. Ils réutilisent l’éditeur de liens par langue, la validation sûre des URL et les limites d’export des fichiers téléversés. Les articles créés dans Pages rejoignent le RSS général de leur langue, ainsi que les nouvelles sources sélectionnées des sites migrés. Les pages statiques, brouillons et remplacements de pages statiques importées restent exclus ; les identifiants importés et les flux de chaque source restent stables.

Les erreurs de validation du catalogue restent visibles sans masquer les sites existants ni empêcher la modification des pages manuelles. La publication exige toujours une révision réussie et la validation des sources.

L’import Temenos conserve les URL des pièces jointes publiques, les années de publication, les matériaux, les destinations des partenaires et les boutons de partage. Les traductions en brouillon sont exclues avant la collecte de leurs pièces jointes exclusives. Les lectures d’accueil suivent l’ordre configuré, avec une seule version dans la langue originale lorsqu’une traduction manque. Le catalogue importé expose uniquement les identifiants publics et les langues disponibles ; une langue ou une présence dans une collection peut être retirée sans modifier la note originale. Les pages retirées et leurs alias renvoient HTTP 410 et restent retirés après les publications suivantes ; restaurer une version supprime cette marque. La navigation du sitemap XML et des flux RSS utilise la destination choisie, tandis que les liens canoniques HTML conservent l’origine de production.

Les URL RSS des sections et étiquettes, les alias XML, les GUID, les dates et les descriptions complètes sont conservés ; la navigation des flux reste dans la destination choisie.

Les contrôles typographiques utilisent le sélecteur partagé avec recherche et affichent chaque option dans sa police. L’endpoint `/api/vault/sites/{site_id}/theme/font`, réservé aux éditeurs, sert uniquement les fichiers locaux WOFF/WOFF2/TTF/OTF sélectionnés ou explicitement importés dans le même site, sans cache et avec vérification du coffre ou de l’import. Les aperçus utilisent des noms de famille isolés et sont retirés au changement de contexte ou à la fermeture du panneau ; ils ne modifient pas les styles de Gnosi. Les aperçus chargent au maximum 24 familles et 16 Mo, après une pause de 200 ms ; les modifications sans rapport ne les rechargent pas.

La configuration des sites s’enregistre automatiquement avec le mécanisme de brouillon et l’indicateur d’état partagés. Les écritures sont sérialisées, les réponses antérieures préservent les nouvelles modifications et les révisions sont mises à jour après confirmation. La révision et la publication attendent les modifications en cours ; les erreurs préservent le brouillon et permettent de réessayer. La configuration privée et les connexions s’enregistrent aussi automatiquement ; publier et envoyer des campagnes restent des actions explicites.

Les courriels capturés se lisent dans la file via les opérations privées `captured_get` et `captured_apply`, réservées aux administrateurs. Les captures doivent correspondre à la file du site et au destinataire fictif ; les liens sont liés à l’adresse configurée et aux jetons du courriel. La lecture n’exécute aucune action ; l’aperçu HTML désactive navigation et ressources distantes. Les formulaires explicites de test dans Gnosi utilisent la même opération de confirmation, préférences et désabonnement que le POST public. Envoi réel et production restent désactivés ; les liens externes du pilote conservent leur authentification HTTP.

Les brouillons sont enregistrés automatiquement par site et destination dans la table privée `newsletter_drafts`, avec contrôle de révision. La ressource d’administration `/sites/{site_id}/newsletter` fournit uniquement le titre, le chemin, la langue et un extrait de la version publiée active. La vérification compose un résumé ou une lecture à la une avec introduction et jusqu’à 20 pages uniques ordonnées, HTML échappé, texte équivalent et liens vers la destination publiée. Une publication modifiée, un contenu retiré ou une autre langue imposent une nouvelle sélection. Le nettoyage PHP, le thème du courriel et la vérification des destinataires avant la mise en file explicite sont conservés. Toute modification invalide la vérification. Le mode HTML/texte manuel reste disponible. Les brouillons sont exclus du vault, des fichiers publics et de la restauration du site.

Chaque connexion SSH du service privé de Pangea permet jusqu’à trois tentatives après une déconnexion transitoire précédant tout mot de passe ou commande. Les sessions sont sérialisées jusqu’à la fermeture du processus SSH ; l’attente, l’authentification, les pauses et les commandes partagent un délai unique de 45 secondes. Si une interruption de transport identifiée persiste, les lectures (état, listes, exports et courriels capturés) peuvent redémarrer une fois automatiquement dans ce même délai et créneau de connexion. Les erreurs de clé d’hôte, d’authentification, de permissions, de service ou de réponse invalide ne déclenchent pas cette récupération. Les modifications, aperçus de campagnes, mises en file et actions sur les liens capturés ne sont jamais rejoués après une réponse incertaine. Voir `backend/domains/sites/bounded_bridge.py`, `backend/domains/sites/pangea.py` et les tests de récupération.

Le logo, le favicon et les polices sont importés depuis des fichiers (4 Mo maximum) ; les images affichent une miniature transparente. `POST /api/vault/sites/{site_id}/theme/assets` reçoit les fichiers avec un accès réservé aux éditeurs. Les références sont enregistrées automatiquement. Le sélecteur recherche les polices système et les fichiers WOFF/WOFF2/TTF/OTF ; les polices système peuvent varier selon l’appareil. Les fichiers sont isolés par site et publiés uniquement après sélection. Webs ouvre la configuration sans attendre le catalogue, chargé dans Contenus ou Pages et réutilisé jusqu’à l’actualisation.

Les sessions SSH/Suweb bornées de Webs normalisent une copie des paramètres de connexion du pilote externe maintenu. Un `WORKING_DIRECTORY` explicite est prioritaire ; sinon, la valeur historique de `DRUPAL_PATH` fournit le répertoire de travail. Les paramètres d’origine restent inchangés. Cette compatibilité du transport n’active pas la synchronisation de contenu Drupal.

La barre propose **Gérer les hébergements** et **Supprimer le site**, avec confirmation. L’onglet Hébergements permet d’ajouter et de supprimer des connexions locales ou SSH, y compris la dernière. `DELETE /api/vault/sites/{site_id}?revision=N` exige un administrateur et la révision actuelle. La suppression conserve le contenu du vault, les fichiers publiés sur le serveur et l’historique privé ; elle arrête les serveurs locaux et les aperçus, et demande l’arrêt du processus local. Une publication en attente ou un verrou de publication empêche la suppression jusqu’à sa résolution. Les nouveaux aperçus et tâches revérifient la configuration dans la transaction avant leur enregistrement.

Les versions précédentes restent visibles après la suppression de leur hébergement. L’action de restauration est remplacée par une indication d’hébergement supprimé ; le backend revérifie la configuration actuelle sous son verrou de publication et renvoie un conflit contrôlé sans activer de version orpheline.


L’éditeur de Pages propose des blocs sélectionnables, des aperçus ordinateur/mobile, un ordre modifiable à la souris et au clavier, annuler/rétablir et des réglages de largeur, alignement et espacement. Le texte nouveau réutilise l’éditeur Markdown enrichi. Ajouter une page statique importée crée une substitution éditoriale explicite tout en conservant la copie originale, la langue et l’URL. Les lignes texte/image simples deviennent des blocs divisés ; les compositions complexes conservent leur HTML avec édition sûre du texte. L’aperçu HTML est isolé sans scripts ni chargements externes. Le rendu public assainit le HTML et conserve les colonnes statiques, séparées des images de blog pleine largeur. La publication reste explicite. Webs activé apparaît en bas du menu ; le bouton des options masquées apparaît uniquement si des options restent.

Les paramètres des réseaux sociaux du pied de page proposent une icône nommée et un champ URL pour chaque réseau disponible, et conservent séparément les liens personnalisés. Une URL vide masque le réseau. Le pied publié affiche des icônes de couleur primaire avec noms accessibles et infobulles ; les liens propres à une langue suivent la langue de la page.

Le pied contient le formulaire d’abonnement, une rangée de colonnes adaptative et une ligne plus petite pour le copyright et les liens légaux. La disposition automatique place Plan/RSS à gauche, les liens de soutien au centre et les réseaux à droite. Navigation et langues propose un éditeur du pied : activez la personnalisation, ajoutez ou réordonnez les colonnes, définissez leur langue/alignement et composez des blocs en pleine largeur ou dans chaque colonne avec l’éditeur visuel des pages. Textes, images, galeries, contenus sélectionnés, collections, formulaires et boutons partagent les garanties des fichiers et de l’export ; les blocs Liens, Réseaux sociaux et Lettre d’information utilisent les paramètres du site. Le copyright et les liens légaux voisins sont modifiables. Les blocs répétés ont leurs propres identifiants ; une disposition explicitement vide reste vide.

Les cartes de Webs affichent leur contenu par défaut. Les composants peuvent demander explicitement une carte repliable ; les sous-sections continuent de se replier indépendamment sans démonter les brouillons ni les téléversements en cours. Les pages acceptent des lignes de une à quatre colonnes ; chaque colonne propose du texte enrichi, l’insertion d’images et les contrôles de blocs existants. Lignes et colonnes peuvent être réordonnées ou supprimées, avec annulation et rétablissement par page. Toutes les modifications de contenu et de disposition sont enregistrées automatiquement par le mécanisme sérialisé du site, même après repli ou changement d’onglet. Les blocs plats et le HTML importé restent inchangés jusqu’à leur modification explicite. Les colonnes publiques ont une largeur égale sur ordinateur et s’empilent sur mobile. Les sous-sections repliables sont fermées par défaut ; les ouvrir ou les replier ne suspend pas l’enregistrement automatique.

CSS avancé présente les feuilles de base, de modèle et de disposition comme des couches modifiables distinctes, en plus du CSS supplémentaire. Sans remplacement, l’original est utilisé ; un remplacement vide supprime la couche. Les modifications sont enregistrées automatiquement par site et peuvent restaurer l’original. La publication valide chaque couche et génère un fichier CSS identifié par son contenu avant les règles du thème et des pages. Le gestionnaire typographique propose les polices système ou importées, la détection des métadonnées des fichiers et un catalogue Google Fonts/Fontsource. Une URL de spécimen, sélection ou CSS Google Fonts importe les variantes normale et grasse sans saisir de nom ni de chemin. Les téléchargements réutilisent le lecteur public borné avec adresse réseau fixée ; le CSS du fournisseur est analysé sans être publié. Les polices deviennent des fichiers locaux immuables du site et sont sélectionnées par l’enregistrement automatique existant. Le catalogue renvoie à l’origine et à la licence ; les visiteurs utilisent les fichiers publiés localement.

Apparence regroupe la palette de marque, les couleurs générales et les affectations de l’en-tête, du corps, du pied de page et des boutons. La couleur secondaire de marque et le texte atténué sont indépendants. Les affectations peuvent hériter, référencer une couleur de la palette, sélectionner blanc/noir ou utiliser une couleur personnalisée ; les références restent liées après modification de la palette et l’enregistrement automatique préserve les autres tokens et fichiers du thème. Les logos ne sont pas recolorés : le fond de l’en-tête doit garder leurs formes visibles. Les affectations régionales explicites activent une couche CSS `appearance` entre composants et ajustements de page/bloc ; le parseur CSS place les anciennes règles sans couche dans les composants tout en conservant le texte enregistré des feuilles. Sans affectation régionale, le comportement antérieur est conservé et CSS avancé reste la couche finale. Voir `frontend/src/features/websites/WebsiteColors.tsx`, `extensions/web-publishing/renderer/src/lib/color-tokens.json` et `backend/domains/sites/stylesheets.py`.

Les lectures des Markdown, registres et pièces jointes sélectionnés tolèrent l’hydratation transitoire du cloud en recommençant la lecture complète ou la copie bornée au maximum trois fois. Chaque tentative fixe la source résolue et vérifie l’identité du descripteur et du chemin ainsi que le nombre d’octets ; les données instables et les copies temporaires sont écartées. Les modifications persistantes, les liens hors de la racine autorisée et les fichiers trop volumineux restent des erreurs. Une différence avec le hash d’une pièce jointe révisée est définitive, et une véritable modification après révision rejette la confirmation avant de modifier la sélection publique ou de créer une tâche. Cette récupération ne répète aucune mutation de publication.

## Statistiques du site web

L'onglet Statistiques lit le récapitulatif mensuel public Webalizer/AWFFull de chaque site via `GET /api/vault/sites/{site_id}/statistics`. La configuration facultative `statistics_url` utilise par défaut `/webalizer/` sur l'origine du site. Les contrôles d'accès d'éditeur et de Vault s'appliquent ; les réponses ne sont pas mises en cache. Les lectures HTTP publiques réutilisent le transport à adresse fixée, refusent les adresses privées et les redirections vers celles-ci, et limitent la requête à vingt secondes et un MiB. Le HTML distant est converti en compteurs mensuels et n'est jamais rendu dans l'application.

Le tableau de bord propose un sélecteur de mois, des cartes de visites, pages, requêtes, clients et transfert, un graphique de visites et un historique accessible. Il affiche la date de mise à jour de la source et l'heure de consultation. Les mois en cours sont partiels, les clients du serveur ne sont pas des personnes uniques et les données peuvent inclure des robots. Les rapports incompatibles ou inaccessibles affichent une erreur visible avec une possibilité d'actualisation, plutôt que des totaux nuls.
