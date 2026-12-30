---
status: implemented
last_verified: 2026-12-30
source_paths:
  - scripts/ci/pre_pr_resources.py
  - scripts/check_public_pipeline.py
  - scripts/check_backend_types.py
  - package.json
  - .github/workflows/ci.yml
  - .github/workflows/build-release.yml
  - Dockerfile.backend
  - scripts/ci/build_container_image.py
  - scripts/ci/pre_pr.py
  - scripts/ci/browser_acceptance.py
  - scripts/ci/acceptance_backend.py
  - scripts/ci/pre_pr_commands.py
  - desktop/update-policy.js
  - backend/tests
  - frontend/src
  - frontend/tests/contracts
  - frontend/feature-public-entries.json
  - tests/e2e
  - pyproject.toml
  - frontend/package.json
  - frontend/scripts/check-bundle-size.ts
  - frontend/scripts/lint.mjs
  - frontend/scripts/lint-files.mjs
  - frontend/scripts/lint-worker.mjs
  - frontend/scripts/typecheck.mjs
  - frontend/scripts/typecheck-worker.mjs
tests:
  - backend/tests/test_pre_pr_resources.py
  - pipeline/tests/test_public_pipeline.py
  - backend/tests/test_ci_backend_parser.py
  - backend/tests/test_root_typecheck_contract.py
  - backend/tests/test_ci_scheduling_contract.py
  - backend/tests/test_ci_container_build.py
  - backend/tests/test_ci_docker_python_policy.py
  - backend/tests/test_pre_pr_validation.py
  - frontend/tests/bundle-size.test.ts
  - frontend/tests/contracts/lint-runner.test.ts
  - frontend/scripts/lint-worker.test.mjs
  - frontend/tests/contracts/typecheck-runner.test.ts
  - tests/e2e/tests/accessibility/accessibility.spec.ts
---

Les tâches lourdes de CI suivent cet ordre : backend, frontend, acceptation native du navigateur puis Docker. Le Mac et la VM Linux partagent les ressources physiques ; le frontend utilise un seul processus de test. Un échec précédent ne supprime pas les vérifications suivantes, mais les restrictions des forks et l’annulation restent applicables. Les suites isolées de dessins et de citations disposent de cinq minutes par processus, importations initiales et assertions comprises. Les tests intégrés des outils générés utilisent le délai de production inchangé ; une régression distincte vérifie le délai explicite.

Toutes les exécutions de CI utilisent des machines locales : Linux ARM64 pour backend, native smoke et Docker ; macOS ARM64 pour frontend ; macOS X64 pour la documentation. Si un exécuteur compatible est indisponible, les tâches restent en attente. Aucune PR, aucun envoi ni validation de version ne bascule vers les exécuteurs GitHub. Les permissions de lecture seule, dépendances et restrictions au même dépôt sont conservées ; les forks ne peuvent pas s’exécuter sur les machines du propriétaire.

Les groupes de `concurrency` du workflow utilisent un préfixe propre à la CI,
le nom du workflow et le numéro de PR. Un nouveau commit annule les tâches
précédentes en cours et en attente de cette PR uniquement. L’annulation n’est
activée que pour les événements `pull_request` ; les autres utilisent le
`github.run_id` unique, afin que les envois et les vérifications réutilisables
de versions ne s’annulent pas mutuellement et n’entrent pas en conflit avec le
verrou de version du workflow appelant. Les noms des vérifications obligatoires,
les périmètres complets des tests, les permissions de lecture seule et les
restrictions des forks restent inchangés. L’ajout de capacité ne supprime pas
les dépendances existantes entre les tâches.

Le job frontend désactive le cache distant des dépendances dans
`setup-node` : il omet `cache` et définit explicitement
`package-manager-cache: false`. Cela évite d’attendre les restaurations
facultatives bloquées et supprime les envois vers le cache distant, tout en
conservant le magasin local de pnpm. `pnpm install --frozen-lockfile` continue
d’installer et de vérifier les dépendances, et toutes les vérifications frontend
et desktop restent obligatoires. Cela ne supprime pas l’accès réseau nécessaire
pour obtenir les dépendances manquantes.

Le job frontend natif demande explicitement Python 3.11 géré pour macOS ARM64
avec `UV_PYTHON=cpython-3.11-macos-aarch64-none` et vérifie `platform.machine()`
avant d’installer les dépendances. Un interpréteur Intel installé ne doit pas
sélectionner silencieusement les dépendances x86_64 via Rosetta. Le workflow CI
partagé définit un délai de lecture HTTP de 120 secondes, trois nouvelles
tentatives HTTP, au plus quatre téléchargements simultanés et deux fils
d’installation pour toutes les installations Python directes : frontend, backend,
smoke natif et documentation. Les tâches et étapes doivent hériter de ces valeurs
sans les redéfinir. La vérification préalable de l’interpréteur frontend dispose
de cinq minutes. Les installations complètes `uv sync --frozen`, y compris le smoke
natif, disposent de quarante-cinq minutes ; l’installation figée de `docs-ci`
dispose de quinze minutes. Cela permet les téléchargements à froid sur les
exécuteurs locaux. Ces limites
préservent les nouveaux environnements par tâche,
l’isolation du cache et tous les tests ; elles ne masquent pas les erreurs
d’installation et ne garantissent pas la disponibilité du réseau. La
configuration des exécuteurs, des paquets de version et des tests reste inchangée.

Le CI partagé fixe `uv` à `0.10.0` pour que le nombre existant de nouvelles
tentatives couvre aussi les délais de lecture après réception d’une partie
d’un paquet. Avec `0.9.15`, cet échec pendant le transfert pouvait arrêter
l’installation sans réessayer, malgré les tentatives HTTP configurées. Il utilise
la [correction amont des délais de transfert](https://github.com/astral-sh/uv/pull/17875),
sans boucle supplémentaire ni délai plus long. Les téléchargements terminés
restent dans le cache de la même tâche ; une installation échouée fait toujours
échouer la tâche. Les dépendances figées de l’application et les versions de
l’installateur pour Pages et l’empaquetage des versions restent inchangées.

# Stratégie de test

## Niveaux de vérification de la qualité

```mermaid
flowchart TB
    Static["Contrôles statiques\nSyntaxe de Python, ESLint, i18n"] --> Unit["Tests unitaires\normalisateurs, politiques, algorithmes"]
    Unit --> Integration["Tests d'intégration\nroutes, stockage, adaptateurs"]
    Integration --> E2E["Playwright\nnavigateur réel et services actifs"]
    E2E --> Visual["Inspection visuelle et instantanés de régression"]
    Integration --> Deploy["Tests de bon fonctionnement de Docker et des paquets"]
```

Aucun niveau ne suffit à lui seul. Un build du frontend détecte les erreurs d'import et de syntaxe, mais pas une interaction défaillante. Un test unitaire de route ne prouve pas l'intégration dans le navigateur. Une capture d'écran ne prouve ni la persistance ni l'autorisation.

## Validation unifiée avant une PR

Préparez d’abord les dépendances figées JavaScript, d’exécution et de documentation :

```bash
pnpm install --frozen-lockfile
uv sync --frozen --group docs-ci
uv run --frozen --no-sync python scripts/ci/pre_pr.py --base-ref origin/main
```

Sur macOS, utilisez `--resource-profile mac-idle` pour une validation locale limitée. Il remplace le heap par 1536 MiB, exécute à priorité 10 avec un worker et un thread de calcul, et surveille un budget RSS de 2 GiB pour la commande et ses descendants. Chaque phase ne démarre qu’après 30 secondes de pression mémoire normale. Les contrôles statiques ont une limite de cinq minutes, sauf le lint complet du frontend, qui dispose d’un budget explicite de dix minutes pour l’analyse typée à froid. Les compilations conservent leur limite de dix minutes. Les suites complètes Python et frontend disposent respectivement de 40 et 25 minutes, d’après les durées observées avec un seul processus de test. Les autres suites conservent une limite de quinze minutes.

## Mémoire de l’analyse statique du frontend

`pnpm lint:frontend` découvre les fichiers avec le parcours configuré d’ESLint,
puis les vérifie par lots de 16 fichiers au maximum, dans des processus nouveaux
et séquentiels. Chaque processus conserve le service de types pour 192 fichiers
au maximum. Après chaque lot, il rend la main et récupère la mémoire temporaire.
La découverte n’analyse pas le code et ne remplit pas le cache de
lint ; seules les vérifications CLI suivantes peuvent établir le succès. Chaque
lot conserve toutes les règles, le contrôle typé avec project service, les
exclusions et le seuil de zéro avertissement. Un lot en échec arrête la commande.
`GNOSI_ESLINT_CACHE` active toujours le cache basé sur le contenu. L’environnement
canonique de validation conserve cette option explicite de l’analyseur tout en
isolant les sélecteurs de l’application, les identifiants et les indicateurs de
tests sur des services réels. Préparez les caches réutilisés avec
`scripts/ci/prepare_analysis_cache.py` afin que les types des sources importées, la
configuration et les fichiers de dépendances invalident les résultats obsolètes ;
le cache reste désactivé par défaut. Les limites de
heap, de RSS et de durée de mac-idle restent inchangées. Les régressions comparent
la découverte à ESLint réel et couvrent les erreurs dans les lots suivants, les
règles typées, l’invalidation du cache et la terminaison du processus enfant.

Un avertissement pendant 2 secondes, une pression critique, un timeout, un dépassement RSS ou un échec de supervision arrêtent les processus concernés et laissent la validation incomplète. Aucun nouvel essai ni augmentation automatique du plafond. Arrêtez les autres jobs de validation; ne fermez pas les applications de l’utilisateur et ne chargez pas de modèles locaux pendant cet audit. Les suites Node de contrats et desktop utilisent explicitement `--test-concurrency=1`.

```bash
uv run --frozen --no-sync python scripts/ci/pre_pr.py --base-ref origin/main --resource-profile mac-idle
```

L’environnement Python figé est vérifié sans installer de paquets ni retirer les paquets supplémentaires.

L’entrée Python directe évite la vérification automatique externe des dépendances
par pnpm. L’alias de paquet `check:pre-pr` est également disponible après leur
installation. Utilisez `--quick` pour les contrôles statiques et contrats CI,
ou `--list` pour inspecter le plan sans l’exécuter. Aucun ne valide toute la PR.
Le plan complet par défaut exécute aussi la compatibilité API, toutes les
vérifications de types backend/pipeline, la politique des ressources figées,
les suites complètes Python, frontend et desktop, le build de production du
frontend et la validation complète de documentation avec mise à jour.

La base fournie par `--base-ref` est résolue une seule fois en commit immuable ;
la commande ne récupère pas de références et ne change pas de branche. Elle
indique `HEAD` et valide l’arbre de travail courant, y compris les modifications
suivies, indexées ou non. Résolvez les conflits et examinez/indexez ou ignorez
les fichiers non suivis avant de commencer pour que les contrôles de l’index
n’omettent pas de nouveau code. Python 3.11 et Node doivent partager la même architecture.

Les phases s’exécutent consécutivement avec le heap Node révisé de 4 Gio et
un seul processus de test frontend. La première erreur arrête la validation,
conserve son code de sortie et nomme la phase en échec ; elle n’est ni réessayée
ni transformée en succès. Les outils absents et les interruptions restent des
échecs. Lisez le journal de la première phase en échec avant de déterminer si
la cause est le code, les dépendances ou l’infrastructure.

L’environnement enfant utilise `GNOSI_VALIDATION_ROOT` et des répertoires
temporaires de données/vault, désactive les tests contre des services réels,
retire les variables d’identifiants héritées et dirige les cibles réelles du
backend et du navigateur vers un port loopback fermé. Le répertoire personnel
réel reste inchangé. `UV_NO_SYNC=1`, `UV_FROZEN=1` et
`pnpm_config_verify_deps_before_run=error` empêchent les installations implicites
par les commandes enfants ; utilisez si nécessaire la préparation figée explicite
ci-dessus. La validation ne démarre ni l’application personnelle, ni les
conteneurs, ni la création de paquets de version.

Le mode complet régénère volontairement la documentation. Examinez et indexez
ces différences, puis répétez la validation documentaire avant PR avec la
même base ; aucune différence supplémentaire ne doit apparaître. Les régressions
comparent le plan complet à toutes les commandes de validation frontend/backend
existantes de CI afin de détecter les omissions lorsque celle-ci évolue.

Un succès local n’est pas un succès GitHub : les cinq contrôles obligatoires
doivent réussir sur le commit final de la PR, y compris le démarrage natif réel
et la persistance Docker sur leurs exécuteurs. La validation locale ne reproduit
pas les téléchargements sans cache, la planification des exécuteurs, les autres
systèmes, les installateurs ou le déploiement. La commande ne publie ni ne fusionne de commits.

Si le code ou `HEAD` change pendant la validation, celle-ci échoue et doit être répétée ;
seules les différences prévues des catalogues générés sont exclues.

Avant de démarrer une phase mac-idle, la préparation attend au maximum 90
secondes pour observer 30 secondes consécutives de pression normale. Un
avertissement réinitialise la séquence normale ; une pression critique, une
supervision illisible ou l’expiration laisse la vérification incomplète sans
lancer la commande. Cette attente ne répète jamais une phase démarrée ou échouée.
Le heap, les fils, la RSS de l’arbre de processus, les arrêts pour avertissement
ou pression critique et les délais d’exécution des phases restent inchangés.

## Vérification unifiée des types

Exécuter `pnpm typecheck` à la racine du dépôt. La commande vérifie, dans cet
ordre, TypeScript du frontend, mypy strict sur tout le backend (hors tests),
mypy strict sur tous les fichiers Python publics indexés du pipeline, puis
la syntaxe Python de backend, pipeline, scripts et extensions. Chaque échec
interrompt les étapes suivantes et conserve son code de sortie.

Les commandes racine, CI et pre-PR utilisent `scripts/check_backend_types.py`.
Chaque exécution démarre avec un cache privé vide. De nouveaux processus
séquentiels préparent les imports PyTorch/Transformers installés utilisés par le
module d’écriture manuscrite découvert, puis vérifient ce module ; un nouveau
processus final doit vérifier la cible complète `backend` inchangée. Cela évite
de conserver les AST de dépendances chargés à froid avec tout le backend. Le
module initial conserve l’identité et le répertoire de base de mypy ainsi que la
priorité des stubs ; c’est une optimisation, jamais la couverture de référence.
S’il manque, la cible complète s’exécute quand même. Les modes d’import sensibles
aux racines ou les diagnostics de configuration utilisent uniquement la cible
complète. Toutes les étapes conservent
`--strict`, l’exclusion des tests et les imports normaux. Les erreurs, processus
interrompus et modifications de sources ou configuration (même à taille et dates
identiques) font échouer l’exécution. Les caches partagés existants ne peuvent
pas établir l’acceptation.

Les processus activent le parseur natif verrouillé avec un seul fil de parsing
et aucun processus de travail. Le CPU déclaré change uniquement dans chaque
processus de l’outil. Les cibles Python différentes de l’interpréteur conservent
les diagnostics de syntaxe du parseur original. Le verrou des dépendances, le
plafond RSS de 2 GiB de l’arbre de processus et le délai par phase restent
inchangés. Les régressions CLI comparent diagnostics stricts, imports et versions,
découverte, stubs, cycles, promotion en racines, syntaxe invalide, isolation du
cache, modifications et terminaison des processus ; elles vérifient aussi la
concurrence du parseur avec une demande héritée de travailleurs.

Le pipeline public indexé complet utilise le même exécuteur de cache privé
avec `--strict --explicit-package-bases` et tous les chemins Python indexés
validés, y compris les tests et répertoires ignorés indexés. Son localiseur de
documentation est le module initial sélectionné par la découverte. L’exclusion
backend ne s’applique pas à la cible pipeline ; racine, CI et pre-PR conservent
le point d’entrée pipeline existant.

La commande frontend utilise l’API de la version fixée de TypeScript avec tout
le programme de `tsconfig.json` chargé dans chaque nouveau processus séquentiel.
Elle vérifie d’abord la syntaxe, les options et les diagnostics globaux, puis
tous les fichiers résolus, y compris les imports transitifs et les déclarations,
par lots de 256 fichiers coûteux. Les déclarations couvertes par `skipLibCheck`
sont aussi vérifiées avec cette option sans occuper le quota du lot. Les
diagnostics de déclaration sont exécutés lorsque la configuration les active.
Le projet reste entier, aucun diagnostic n’est supprimé et aucun cache ne vaut
acceptation. Les empreintes de contenu détectent les changements entre processus ;
un résultat absent ou un processus en échec rend la vérification incomplète.
Les limites de mac-idle restent inchangées. Les régressions synthétiques
comparent les diagnostics à `tsc --noEmit`, y compris les globaux entre lots,
les références et les interruptions. La commande n’accepte pas d’arguments
supplémentaires ; utiliser directement `tsc` pour les autres tâches. Elle
n’émet ni code applicatif ni métadonnées incrémentales.

Les projets synthétiques TypeScript ne lient que le compilateur verrouillé.
Les tests de configuration malformée fournissent leur propre paquet de types
ambiants et comparent les diagnostics à la CLI réelle, sans déclarations étrangères
de l’application. Le délai de cinq secondes et les comparaisons complètes restent inchangés.

Les commandes individuelles `typecheck:backend-boundaries` et
`typecheck:pipeline` restent disponibles. Cette vérification statique ne remplace
ni lint, ni tests unitaires, ni builds, ni parcours navigateur, ni validation
du déploiement. Sa réussite ne prouve pas la suppression de toutes les
frontières avec `Any` explicite. La régression vérifie les périmètres complets
et utilise des exécutables simulés isolés sous POSIX pour contrôler l'ordre
et la propagation des erreurs ; elle ne prouve pas l'exécution sous Windows.

## Tests du backend

Pytest couvre les services, les dépendances des routes, la normalisation, le stockage, la sécurité, la concurrence et les régressions. Les tests utilisent des répertoires temporaires de vaults et de données locales. Les fournisseurs externes sont simulés sauf si le test est explicitement marqué live/E2E.

Les suites importantes comprennent:

- Authentification, PAT, amorçage des workspaces, rôles et interfaces publiques.
- Confinement des chemins, écritures sûres, ETags, concurrence, registre et fichiers auxiliaires.
- Formules, rollups, filtres typés, relations, planification de projets et tâches planifiées.
- MIME/CID du courrier, fusion des contacts et vCard, confinement du calendrier et rappels.
- Routage IA, compétences, résilience MCP, confirmations et outils générés.
- Plugins, importations, citations, normalisation du lecteur, XSS et SSRF.

## Tests du frontend

Vitest couvre les composants, hooks, registres, utilitaires de formatage, logique typée des vues et comportement de l'état. ESLint et le build Vite de production sont obligatoires. `check:i18n` vérifie la présence de chaque clé référencée visible par l'utilisateur dans tous les catalogues linguistiques.

La compilation doit se terminer par zéro erreur. Les avertissements existants ne sont pas la permission d'ajouter de nouveaux avertissements sans examen.

Les frontières de propriété sont vérifiées par `gnosi/feature-boundaries`
dans ESLint. L'extension révisée prévoit un manifeste d'entrées publiques exactes
dans `frontend/feature-public-entries.json`, avec une justification par chemin.
Les consommateurs externes à une feature utilisent sa racine/`index` ou une
entrée explicitement révisée ; les fichiers voisins non répertoriés restent
privés. Vérifier imports statiques, réexports, imports différés littéraux et
imports de types TypeScript. Le manifeste ne doit pas créer d'agrégateur chargé
au démarrage ni modifier les frontières de chargement différé.

Les règles `shared` → aucune feature/`app` et features → aucun `app` sont
inconditionnelles, y compris pour les types et les entrées du manifeste.
Les modules internes d'une feature peuvent utiliser des imports locaux.
Les contrats globaux du code résident dans `frontend/tests/contracts/` ;
le guardrail complète le lint AST. Vérifier l'implémentation après le déplacement ;
cette documentation ne prouve pas la réussite de la vérification globale.

Sur les machines aux ressources limitées, exécutez les contrôles de build et de
typage coûteux en CPU séparément de la suite complète utilisant le DOM réel.
Si des traitements parallèles provoquent des dépassements de délai, relancez
la suite concernée isolément, puis la suite complète avec un nombre borné de
workers, par exemple `pnpm --filter @gnosi/frontend exec vitest run
--maxWorkers=2 --minWorkers=2`. Conservez les assertions et les délais des tests ;
la réussite isolée ne prouve pas que toute la suite passe.

## Limites de taille de production

Le build frontend exécute `scripts/check-bundle-size.ts` après Vite. Les limites
fixes en octets JavaScript non compressés sont : fichier d'entrée 1 400 000 ;
plus gros fragment 1 800 000 ; editor vendor 1 550 000 ; tldraw vendor
1 350 000 ; route des paramètres 600 000. L'absence ou la duplication d'un
fragment contrôlé fait échouer la vérification. Les tests couvrent les URL
relatives, à la racine et préfixées, la croissance et les fragments absents.
La taille du fichier d'entrée ne mesure ni le graphe initial complet des
dépendances, ni le transfert compressé, ni le temps de démarrage. L'avertissement
existant de Vite à 1 500 kB reste visible ; ces limites empêchent la croissance
sans prouver que les performances sont optimales.

## Tests de bout en bout et visuels

Le contrôle obligatoire `native-smoke` exécute désormais `scripts/ci/browser_acceptance.py`.
La même acceptation fait partie de la validation locale complète avant une PR.
Elle construit le frontend de production, démarre un aperçu loopback appartenant
au test et le backend de production avec une authentification réelle et des
données temporaires. Elle exécute les projets anonyme, de contrats synthétiques,
authentifié, d'accessibilité et de travail quotidien avec un seul processus et
sans nouvelle tentative. Les rapports vides, en échec, instables ou comportant
des tests ignorés ne prouvent pas l'acceptation. Les captures visuelles macOS
restent un contrôle spécifique à cette plateforme et ne sont pas attribuées au
job Linux.

Le runner conserve tous les cas et vérifie leurs identifiants exacts. L’accessibilité utilise des groupes de six cas ; « disposable-web » vise douze cas par groupe, en conservant chaque fichier complet pour préserver hooks et séries. Un fichier plus grand reste entier et soumis à la même limite mémoire. Les nouvelles tentatives, délais et le processus unique restent inchangés.

La fixture crée des comptes owner/viewer synthétiques, deux vaults et une table
remplie. L'acceptation quotidienne modifie une page dans le véritable éditeur,
la rouvre, contrôle l'isolation des vaults et exige qu'un viewer ne puisse pas
l'écraser. Elle redémarre ensuite le véritable processus backend et vérifie la
persistance du contenu et des métadonnées. Les suites à API simulée prouvent
uniquement le comportement frontend. Les projets critique et de redémarrage
utilisent les véritables routes et la persistance réelle.

Une nouvelle fixture en mode personnel utilise ensuite le véritable sélecteur de vaults pour quitter une page ouverte du premier vault et ouvrir le contenu du second. Les deux modes exigent une authentification et conservent des données et des secrets de signature séparés. Chaque projet de navigateur sélectionné doit exécuter un test réussi.

`GNOSI_VALIDATION_ROOT` borne les données et désactive la lecture des fichiers
d'environnement et du magasin d'identifiants. Le navigateur n'a aucun transport
externe hors des deux ports loopback propres au test. La fixture refuse aussi les sockets
externes et les écritures hors de sa racine. Elle n'emprunte aucun service personnel
ni port occupé. La construction conserve la validation des ressources du lecteur
et les budgets de taille. Le rapport lie le commit, le diff et l'inventaire compilé,
et échoue s'ils changent pendant l'exécution. Une preuve de source et de navigateur
ne certifie pas à elle seule le paquet de bureau installé.

La protection du processus d’acceptation résout les appels à `os.open` relatifs à un descripteur à partir du chemin réel du descripteur de répertoire, avec `F_GETPATH` sur Darwin ou `/proc/self/fd` sur Linux, et vérifie son identité avant d’appliquer la politique de chemins existante. Un contexte d’audit limité fournit le chemin complet omis par l’événement d’ouverture de Python ; l’opération originale relative au descripteur et le comportement de `os.supports_dir_fd` restent intacts. Les descripteurs invérifiables sont refusés. Les régressions couvrent les lectures autorisées de `.gnosi` et le rejet des lectures d’identifiants et des écritures externes via des descripteurs de répertoire.

Exécutez `uv run --frozen --no-sync python scripts/ci/browser_acceptance.py` pour
créer un nouveau répertoire de preuves ignorées, ou indiquez-en un nouveau avec
`--output`. La configuration Playwright habituelle continue à se connecter à des
services existants explicitement choisis. La création et la propriété des services
sont limitées à ce lanceur d'acceptation.

Le lanceur d’acceptation réserve deux ports loopback distincts par exécution.
Utilisez `--frontend-port` et `--backend-port` uniquement pour les fixer explicitement.
Si le port indiqué est occupé, le test échoue sans se connecter au service existant.

Playwright s'exécute comme projet sur l'hôte contre l'application native. Une préparation anonyme couvre le démarrage et le comportement public ; la préparation authentifiée couvre les fonctions du workspace. Les tests des domaines exercent le vault, le tableau de bord, le courrier, le calendrier, les contacts, les dessins, l'automatisation, le chat de l'agent et la navigation.

Les instantanés visuels couvrent des pages représentatives sur ordinateur et mobile. Pour une modification d'interface, inspectez la page réellement rendue, cliquez sur le contrôle modifié, surveillez la console et prenez une capture d'écran. Vérifiez que les fenêtres modales, superpositions, notifications et menus utilisent le système de z-index enregistré et ne bloquent pas les interactions.

## Contrôle bloquant d'accessibilité

Le projet Playwright `accessibility` est un contrôle bloquant WCAG 2.2 AA. Il
exécute axe sur douze itinéraires sélectionnés du produit dans
les thèmes clair et sombre, y compris le contraste des couleurs, les étiquettes,
les régions et les relations ARIA. Le balisage propre à l’application reste
toujours dans l’audit, sans liste permanente d'exceptions aux violations.
Les données de test déterministes activent les modules
optionnels de la matrice d’itinéraires, et chaque itinéraire échoue également
en cas d’erreur de page non gérée dans le navigateur ; une surface défaillante
ne peut pas réussir axe.

Avant l’analyse, chaque cas exige l’URL canonique attendue et une surface
visible propre à la fonctionnalité, sans squelette de chargement ni message
d’extension désactivée. Il ne recharge pas la page pour retenter un démarrage
échoué. Le test du lien d’évitement vérifie sa bordure visible de deux pixels
et son soulignement au clavier ; la navigation vers le graphe suit le lien du
vault. Les captures multimédia et du centre de contrôle conservent les preuves
de contraste clair/sombre. Un résultat positif couvre ces cas et états, pas
toutes les interactions, technologies d’assistance, données personnelles ni
la conformité WCAG complète.

Les assertions d'interaction complètent axe pour les comportements que l'analyse
statique ne prouve pas : navigation d'évitement, focus visible et ordre logique,
utilisation complète au clavier, déplacement du focus entre onglets mobiles,
Échap dans les dialogues annulables, confinement et restauration du focus,
noms accessibles et annonces de changement de route. Les changements du focus
partagé, des modales, de la navigation ou des tokens de couleur doivent réussir
ce projet avant publication.

Le style global du focus utilise l’attribut `data-focus-modality` à la racine
du document. L’activation au pointeur supprime les contours génériques ; au
clavier, des indicateurs contextuels sont appliqués : bordure existante pour
les champs, soulignement pour les liens et contour pour les contrôles sans
bordure. Les titres modifiables du Vault conservent uniquement leur curseur de
saisie. Les tests unitaires couvrent les transitions de modalité et les tests
du navigateur, le focus au pointeur et au clavier dans les thèmes clair et
sombre.

## Tests de déploiement

Le constructeur d'images CI inscrit la révision Git extraite dans
`org.opencontainers.image.revision` et un identifiant unique de l'invocation dans
`io.gnosi.ci.build-id`. Les images cibles existantes doivent être listées et
supprimées avec succès, sans forcer les images utilisées. Après chaque
construction, même avec un code de sortie zéro, l'inspection doit retourner les
deux étiquettes correspondantes. Un échec du client après chargement ne peut
être récupéré qu'avec cette preuve ; une image antérieure du même commit échoue
aussi car son identifiant d'invocation diffère. Les métadonnées absentes ou
malformées et les échecs d'inspection ou de suppression restent des erreurs.
Le test réel de démarrage et de persistance reste obligatoire.

L'image backend utilise désormais `uv` `0.10.0` avec `UV_HTTP_TIMEOUT=120`,
`UV_HTTP_RETRIES=3`, `UV_CONCURRENT_DOWNLOADS=4` et `UV_CONCURRENT_INSTALLS=2`
explicitement sur sa commande d'installation figée. Les variables du workflow
ne sont pas implicitement héritées dans les constructions Docker. Ces valeurs
ne concernent que l'installation, pas l'environnement d'exécution de
l'application. Les tests de régression comparent l'installateur et les limites
avec la CI partagée et rejettent les paramètres absents, modifiés ou dupliqués.
Les dépendances applicatives, les lockfiles, l'affectation des exécuteurs et
l'empaquetage des versions restent inchangés.

La CI Docker valide Compose, construit les deux images et exécute
`scripts/smoke_docker.sh`. Le test vérifie le backend et le frontend en marche,
recrée les conteneurs puis vérifie un marqueur synthétique dans `/data`. Son
nettoyage de sortie ne concerne que son projet Compose au nom unique,
y compris les volumes de test de ce projet.

Le nettoyage final exécute `scripts/ci/prepare_docker_runner.py --cleanup` :
il retire uniquement les étiquettes d'image `gnosi-frontend:ci` et
`gnosi-backend:ci` sans forcer les images utilisées, nettoie le cache de
construction inutilisé et régénérable, puis vérifie au moins 12 Gio libres.
Il ne nettoie jamais globalement les conteneurs, réseaux ou volumes. Une
commande de nettoyage du cache terminée signalant `context deadline exceeded`
peut être répétée jusqu'à trois tentatives au total, espacées de cinq secondes.
Chaque tentative a une limite de processus de 120 secondes ; les étapes de
capacité et de nettoyage final ont des limites de dix minutes. Les autres
erreurs, une limite de processus expirée, les tentatives épuisées ou un espace
insuffisant font toujours échouer le contrôle. Les constructions et le test
de persistance ne sont jamais omis.

La suppression des images dispose d'une récupération limitée distincte : après
l'expiration de sa limite de processus de 60 secondes, une requête réussie doit
confirmer si l'étiquette CI exacte existe encore. Son absence vérifiée termine
la suppression. Si elle existe toujours, une nouvelle tentative est permise
après cinq secondes, avec une nouvelle vérification avant suppression. Une
inspection échouée, une image utilisée ou une seconde expiration avec
l'étiquette toujours présente restent des erreurs. La limite globale de dix
minutes et le contrôle final de 12 Gio restent applicables.

Le job frontend applique le budget révisé de 4 Gio de heap Node à
l'ensemble du job afin que le lint, le contrôle des types, les tests et le build
de production partagent le même contrat de mémoire prévisible.
Les tests de politique de publication desktop vérifient les affectations locales exactes et tout l’environnement de ressources Node/Python. Les tests de mutation rejettent les exécuteurs GitHub, les affectations locales modifiées, les budgets absents et les surcharges par étape. Les changements de CI exigent toute la suite desktop et les contrats de planification Python.

La CI Electron configure les paquets pour macOS arm64/x64, Linux arm64 et
Windows x64. Configurer cette matrice, réussir les tests unitaires desktop
ou vérifier une migration synthétique du profil du navigateur ne valide
ni les installateurs ni le backend figé. Chaque architecture exige des preuves
d'installation, de démarrage, de persistance et de mise à jour depuis 2.x.
Actuellement, macOS utilise des mises à jour manuelles par installateur.
Une exécution locale sous macOS ne valide pas les autres plateformes :
ne pas publier 3.0 avant la réussite de toute la matrice de release.

## Correspondance entre changements et tests

| Changement | Preuve minimale |
| --- | --- |
| Documentation révisée uniquement | Contrôle du générateur, validateur, build documentaire strict, test de bon fonctionnement du portail dans le navigateur. |
| Logique des catalogues générés | Tests unitaires du générateur, déterminisme sur deux exécutions, validateur, build documentaire strict. |
| Comportement du backend | Régression pytest ciblée et suite d'intégration concernée. |
| Comportement du frontend | Vitest lorsque possible, contrôle i18n, build de production, action dans le navigateur et capture d'écran. |
| Accessibilité ou jeton d’interface partagé | Vitest de la primitive, parité des quatre langues, matrice axe en clair et sombre, tests clavier et capture du navigateur. |
| Authentification, sécurité ou chemins | Tests négatifs et tentatives d'accès hors périmètre, pas uniquement le parcours nominal. |
| Déploiement ou dépendances | Vérification native et CI Docker ou des paquets selon le cas. |

## Catalogue des tests

Le [catalogue de tests](../generated/tests.md) généré répertorie les fichiers de tests propres au projet et les repères de navigation. La collecte par les exécuteurs de tests reste la référence pour le nombre de tests exécutables.

## Résultats de types frontend explicitement vérifiés

La paire facultative `GNOSI_TYPECHECK_CACHE` et `GNOSI_TYPECHECK_CACHE_SHA256` lie un manifeste privé appartenant à l'utilisateur, l'assistant fixe `verify-typecheck-cache.py` et l'exécutable Python verrouillé avant toute exécution. Elle vérifie une phase complète de types réellement terminée et toutes les empreintes actuelles des sources, configurations, dépendances, liens symboliques et Node. Seuls des fichiers de qualité non TypeScript explicitement examinés peuvent différer ; la fonction originale complète `typecheck()`, le compilateur, le processus de travail, les racines et les règles restent inchangés. Une validation globale ultérieure en échec reste en échec.

Sans la paire, le vérificateur original s'exécute sans modification. Les liens partiels, mal formés ou périmés échouent sans solution de repli ni nouvelle tentative. La vérification réussie affiche `VERIFIED_CACHED_WHOLE_FRONTEND_TYPES`, sans inventer de lots sémantiques actuels. L'environnement pré-PR expose la paire uniquement à la phase exacte `Frontend types` et retire les deux clés de toutes les autres phases, y compris les tests frontend. Les limites, le nettoyage et les autres obligations de validation restent inchangés.

## Validation interactive explicite sous macOS

Le profil distinct et facultatif `mac-interactive` se sélectionne avec `--resource-profile mac-interactive` lorsque la validation doit coexister avec `Codex` ouvert. Il exige 30 secondes continues de pression non critique dans la même fenêtre préalable de 90 secondes. Le niveau d'avertissement de l'hôte `2` est consigné comme coexistence, y compris les changements de niveau pendant le travail propre ; il n'arrête pas ce profil. Le profil original `mac-idle` et le comportement de `--resource-profile mac-idle` restent inchangés : 30 secondes normales sont requises et un avertissement continu de deux secondes arrête le travail propre. Les résultats interactifs doivent identifier leur profil et ne peuvent pas être présentés comme une acceptation stricte au repos.

Les deux profils s'arrêtent au niveau critique `4`, face aux sondes de pression inconnues ou défaillantes, au RSS propre supérieur à 2 GiB, aux délais ou aux processus enfants orphelins. Ils conservent le plafond Node de 1536 MiB, un processus/fil de travail, nice 10, les limites de 300 secondes pour les contrôles statiques et de 600 pour les compilations, ainsi que les sondes de processus de deux secondes. Le lint complet du frontend dispose de 600 secondes. Les suites complètes Python et frontend disposent respectivement de 2 400 et 1 500 secondes. Les autres suites et régressions disposent de 900 secondes.

La suite Python complète peut écrire du bytecode réutilisable dans le cache temporaire de la validation. L’écriture de bytecode reste désactivée pour les autres phases. La validation supprime ce cache avec le reste de l’environnement temporaire. Avec les profils limités, la suite complète du frontend utilise un seul thread Vitest et conserve l’isolation de chaque fichier de test pour réduire le temps de démarrage des processus.

Le mode interactif change uniquement le traitement des avertissements de pression de fond observés ; il n'ajoute ni nouvelle tentative, repli silencieux, hausse de ressources, ni obligation de fermer les applications. Le nettoyage propre et toutes les autres obligations de validation restent requis.

Les tests des scripts shell réutilisent un exécutable synthétique immuable par suite au moyen de liens physiques propres à chaque test. Cela évite à macOS de réévaluer de nouveaux exécutables au contenu identique. Chaque test conserve ses chemins de commandes, checkout, environnement, entrées et journaux ; supprimer une commande ne touche que ce test. Les scripts réels et toutes les assertions restent exécutés. La couverture complète, l’exécution séquentielle et les limites de ressources et de temps sont conservées.

La mémoire RSS de l’arbre des processus est lue directement dans le système avec psutil, en incluant le groupe propre, les descendants changeant de groupe et les enfants réaffectés déjà suivis. Chaque observation conserve un délai strict de deux secondes. Les données manquantes, les erreurs d’accès et les observations hors délai font échouer la validation ; elles ne valent jamais zéro mémoire et ne sont pas réessayées silencieusement. Les processus terminés peuvent disparaître normalement. Le moniteur évite de lancer sans cesse un `ps` global et son blocage au démarrage sous charge partagée. Les limites de mémoire, de pression, de travailleurs et de phases restent identiques.
