---
status: implemented
last_verified: 2026-12-30
source_paths:
  - pyproject.toml
  - uv.lock
  - desktop/README.md
  - desktop/scripts/local_install_retention.py
  - desktop/tests/test_local_install_retention.py
  - desktop/profile-startup.js
  - desktop/profile-preservation.js
  - desktop/cookie-migration.js
  - desktop/cookie-rollback.js
  - desktop/scripts/sync-release-version.cjs
  - frontend/vite.config.js
  - frontend/public/word-addin
  - desktop/scripts/release-source-identity.cjs
  - scripts/generate_openapi.py
  - backend/app/desktop_instance.py
  - desktop/backend-process.js
  - desktop/vault-startup.js
  - desktop/ipc-handlers.js
  - desktop/startup-errors.js
  - desktop/build-python.sh
  - desktop/scripts/backend_resources.py
  - .github/workflows/build-release.yml
  - desktop/scripts/release-artifacts.cjs
  - backend/config/validation_runtime.py
  - backend/security/keychain_manager.py
  - .github/workflows/ci.yml
  - backend/config/env_config.py
  - backend/server.py
  - backend/config/startup_errors.py
  - backend/platform/files/coordinated.py
  - desktop/application-menu.js
  - desktop/help-links.json
  - frontend/src/shared/help/helpLinks.ts
  - frontend/src/app/navigation/sidebar/HelpMenu.tsx
  - desktop/backend-launch.js
  - desktop/main.js
  - desktop/usage.js
  - desktop/usage.test.js
  - backend/app/factory.py
  - desktop/backend-proxy.js
  - desktop/preload.js
  - desktop/update-policy.js
  - desktop/sparkle-updater.js
  - desktop/native/sparkle-bridge.m
  - desktop/scripts/sparkle-appcast.cjs
  - desktop/electron-builder.yml
  - desktop/package.json
  - desktop/release.sh
  - desktop/scripts/release-session.py
  - desktop/RELEASING.md
  - desktop/scripts/after-pack.cjs
  - desktop/scripts/packaging-contract.cjs
  - desktop/scripts/smoke-packaged-backend.py
  - desktop/scripts/generate-icons.py
  - desktop/assets/icon.icns
  - pnpm-workspace.yaml
  - frontend/public/favicon.svg
  - frontend/package.json
  - frontend/src/features/control-center/releases/releases.json
  - frontend/src/app/desktop
  - frontend/src/features/control-center/releases
  - extensions/web-clipper
  - extensions/office/libreoffice-cite
  - extensions/office/word-cite
tests:
  - desktop/release-version-sync.test.js
  - desktop/release-candidate-policy.test.js
  - desktop/release-source-identity.test.js
  - backend/tests/test_openapi_generation.py
  - backend/tests/test_desktop_instance.py
  - backend/tests/test_cloud_config_startup.py
  - backend/tests/test_coordinated_files.py
  - desktop/backend-process.test.js
  - desktop/vault-startup.test.js
  - desktop/vault-recovery.test.js
  - backend/tests/test_vault_recovery_identity.py
  - desktop/main-startup.test.js
  - desktop/backend-proxy.test.js
  - desktop/ipc-handlers.test.js
  - desktop/packaging-resources.test.js
  - desktop/tests/test_backend_resources.py
  - desktop/tests/test_genogram_resources.py
  - desktop/release-artifacts.test.js
  - desktop/release-workflow-collection.test.js
  - desktop/tests/test_release_session.py
  - backend/tests/test_packaged_backend_smoke.py
  - backend/tests/test_validation_runtime.py
  - frontend/src/app/desktop/DesktopUpdateNotice.test.tsx
  - frontend/src/app/desktop/desktopMenu.test.ts
  - backend/tests/test_env_config_runtime.py
  - desktop/application-menu.test.js
  - desktop/backend-launch.test.js
  - desktop/packaging-contract.test.js
  - desktop/update-policy.test.js
  - desktop/sparkle-updater.test.js
  - desktop/sparkle-appcast.test.js
  - desktop/main-update.test.js
  - desktop/platform-updaters.test.js
  - extensions/office/libreoffice-cite/tests
---

# Clients de bureau et clients complémentaires

## Statistiques d’utilisation facultatives

Dans l’application de bureau installée, choisissez **Aide → Statistiques d’utilisation** pour participer ou arrêter les envois. Cette option est désactivée par défaut. Avec votre accord, le processus principal transmet un identifiant aléatoire d’installation, le système, la version et le type d’activité lors de la première participation, d’un changement de version ou une fois par jour actif en UTC. Les enregistrements pseudonymes sont conservés 90 jours. Ils ne contiennent ni documents, ni noms de coffres, ni chemins de fichiers. La désactivation arrête les envois et supprime l’identifiant local. Une nouvelle participation crée un autre identifiant.

## Responsabilités et modes de développement

Electron regroupe le frontend React et le backend Python dans une seule
application de bureau. Son processus principal gère le processus enfant du
backend, les fenêtres, le protocole de l’application, l’état des mises à jour
et les actions privilégiées. Le processus de rendu utilise une API de
préchargement limitée, jamais un accès sans restriction à Node.js ou au système
de fichiers.

Le développement natif dans le navigateur et le développement avec Electron
ont des points d’entrée distincts :

| Mode | Frontend | Responsable du backend |
| --- | --- | --- |
| Navigateur natif | Vite sur `http://localhost:5173` | `pnpm dev` depuis la racine démarre Vite et uvicorn |
| Développement avec Electron | Vite démarré séparément sur `http://localhost:5173` | `pnpm desktop:dev` démarre son propre processus enfant uvicorn sur le port 5002 |
| Electron empaqueté | Frontend intégré à `app://gnosi/index.html` | `python/cervell_backend` inclus dans le paquet, ou `cervell_backend.exe` sous Windows |

Ne lancez pas le backend natif en parallèle du développement avec Electron :
le superviseur de bureau n’adoptera pas un autre processus sur le port 5002.
Le mode de développement d’Electron ne démarre pas Vite et ne demande pas le
rechargement d’uvicorn. Lancez-le avec
`uv run --frozen --no-sync pnpm desktop:dev` après avoir synchronisé
l’environnement Python, afin que `python3`, ou `python` sous Windows, soit
résolu dans cet environnement. L’origine de confiance en développement est
HTTP localhost:5173 ; définissez `VITE_DEV_HTTPS=false` pour cette session
Vite. Une session HTTPS du complément Word relève d’une configuration distincte
et ne constitue pas une origine interchangeable pour le client de bureau.

Le [README de l’application de bureau](https://github.com/ismigar/Gnosi/blob/main/desktop/README.md)
contient les instructions de configuration et de récupération. Les liaisons
des menus avec React et l’avis de mise à jour relèvent de
`frontend/src/app/desktop/` ; la présentation des notes de version relève de
la fonctionnalité du centre de contrôle. Une réorganisation de ces
responsabilités internes ne doit modifier ni les noms IPC, ni les actions de
mise à jour, ni les destinations de téléchargement.

## Démarrage, fenêtres et IPC

Avant d’ouvrir Chromium ou de démarrer les services, `profile-startup.js`
obtient le verrou d’instance unique et prépare le profil existant. Un conflit
ou un état de récupération ambigu interrompt le démarrage ; cela n’autorise
pas la suppression de fichiers.

Chaque lancement du backend fournit une nouvelle valeur de
`GNOSI_DESKTOP_INSTANCE`. Le superviseur exige que son propre processus enfant
soit actif et que la réponse de santé soit complète, de taille limitée et
réussie, avec l’en-tête `x-gnosi-desktop-instance` correspondant. Cet en-tête
permet de relier la réponse au processus ; il n’authentifie pas l’utilisateur
et ne modifie pas le JSON public de santé. Les délais dépassés, redirections,
réponses mal formées, arrêts prématurés et réponses HTTP 200 d’un autre processus
font échouer le démarrage et entraînent l’arrêt et la récupération du processus
enfant géré par le superviseur. Si l’exécutable empaqueté manque, le Python du
système n’est jamais utilisé comme solution de repli.

Une configuration du coffre indisponible dans le cloud bloque le démarrage sans
hériter de valeurs par défaut ni enregistrer sur des métadonnées non lues. Le
backend communique uniquement un code fixe de démarrage et le jeton du processus,
avec le statut de sortie 74. Après avoir arrêté et récupéré ce processus enfant,
Electron propose une boîte de dialogue native traduite permettant de réessayer
ou de quitter. Elle recommande de vérifier le fournisseur cloud ou de télécharger
la configuration pour une utilisation hors connexion. La nouvelle tentative
conserve le coffre et le profil, y compris un dossier choisi qui n’a pas encore
été enregistré. Seul un démarrage prêt permet d’enregistrer la sélection et
d’ouvrir l’interface ; annuler ou quitter ne peut pas relancer un processus ni
afficher une fenêtre tardive. Les autres erreurs conservent la récupération
d’installation existante. Chaque tentative conserve le délai maximal de
démarrage et la récupération du processus. Pendant le démarrage, quitter arrête
et récupère aussi les helpers d’hydratation gérés par Gnosi, même si leur création
est simultanée ; le fournisseur cloud reste actif. Après le démarrage, Uvicorn
retrouve son gestionnaire habituel des signaux.

Nouvelle fenêtre, Paramètres, l’activation depuis le Dock et l’affichage différé
des fenêtres ne peuvent contourner l’attente du backend ni l’arrêt de
l’application. Fermer la dernière fenêtre macOS ne quitte pas l’application ;
quitter l’application arrête son backend. Sur les autres plateformes, fermer
toutes les fenêtres quitte l’application. Les messages d’échec au démarrage
sont disponibles en anglais, catalan, espagnol et français avant le chargement
de React ; les détails techniques restent dans les journaux.

Les fenêtres principales utilisent `contextIsolation: true`, `sandbox: true`
et `nodeIntegration: false`. Seul le cadre principal actuel d’une fenêtre
enregistrée, sur l’origine de confiance du développement ou du paquet, peut
invoquer des opérations IPC privilégiées. La navigation et les redirections ne
peuvent conserver ce pont sur une autre origine. Les liens HTTP(S) demandés
dans une nouvelle fenêtre s’ouvrent à l’extérieur de l’application.

Le remplissage de formulaire n’accepte qu’une URL initiale HTTPS sans
identifiants et fixe son origine exacte avant le chargement. Les contrôles de
navigation et de redirection sont installés avant le début du chargement ; les
destinations en clair ou d’une autre origine sont bloquées. L’URL finale de
`webContents` est vérifiée à nouveau juste avant chaque injection du profil
synthétique, afin qu’un contenu redirigé ne reçoive aucun octet du profil.

Le protocole du paquet sert les ressources du frontend et relaie `/api/` vers
le backend local. Il valide le composant d’autorité de l’URL de l’application,
empêche de sortir des répertoires autorisés et utilise le magasin de cookies de
la session au lieu de transmettre les en-têtes bruts de cookies du processus
de rendu. Préservez ce comportement lors de la modification du routage ou des
adaptateurs de diffusion en continu.

Le module empaqueté `backend-proxy.js` limite les requêtes individuelles
`GET /pages/:pageId/preview` à 15 secondes, y compris les en-têtes de réponse et
le corps JSON complet. Un aperçu bloqué d’un fichier dans le cloud renvoie
HTTP `504` et libère sa connexion HTTP : les aperçus de la galerie ne peuvent
donc pas laisser l’enregistrement des vues indéfiniment en attente de connexions
occupées. Ce délai n’interrompt pas une lecture bloquée du système de fichiers
dans le backend et ne garantit pas la disponibilité des fichiers dans le cloud.

L’annulation inclut la fermeture du corps après réception des en-têtes. Le
proxy annule la requête au backend quand le consommateur ferme le corps et
maintient la propagation de l’annulation jusqu’à la fin du flux. Les flux
d’événements de Courrier abandonnés doivent libérer les connexions HTTP avant
le démarrage de la page suivante.

L’annulation par le processus de rendu se propage aux requêtes vers le backend.
Les autres réponses de l’API, y compris les flux des agents et les écritures,
conservent leur durée et leur comportement de diffusion habituels. Le contrat
d’empaquetage exige le module proxy ; les tests de régression couvrent six
aperçus bloqués simultanés, les corps bloqués, l’annulation et les flux.

Les huit gestionnaires extraits disposent de contrats de requête et de réponse
vérifiés. Le remplissage de formulaires réside dans `ipc-handlers.js`, déjà inclus
dans le paquet ; le processus principal fournit la fabrique native de fenêtres
et le journal. La validation de l'émetteur précède toujours l'accès au payload
et l'ouverture d'une fenêtre distincte isolée sans pont de préchargement.
La validation des URL, l'ordre des événements, la sérialisation du profil et le
programme injecté restent inchangés et sont couverts par des tests différentiels
synthétiques. Le programme contenu dans la chaîne n'est pas vérifié statiquement.
Cela ne prouve ni le comportement sur des sites réels, ni le typage complet du
processus principal, ni l'acceptation des installateurs, ni l'autorisation de
destinations arbitraires de formulaires.
Les abonnements de préchargement renvoient des
fonctions de désinscription idempotentes ; les méthodes de suppression
compatibles restent disponibles pour les anciens processus de rendu.

## Données locales et récupération du profil

Le backend empaqueté sélectionne la première valeur non vide dans cet ordre :
`GNOSI_DATA_DIR`, `GNOSI_LOCAL_DATA`, `LOCAL_DATA_DIR`, puis le répertoire
`userData` existant d’Electron. Il définit la variable canonique et préserve
tout alias de compatibilité existant. La solution de repli de l’application de
bureau ne correspond pas nécessairement au chemin par défaut de Python natif
sur la plateforme et ne déplace pas une ancienne installation. Utilisez des
chemins absolus pour les réglages explicites et préservez à la fois le profil
Electron et tout répertoire de données distinct du backend avant une mise à jour.

Le nom de paquet avec espace de noms `@gnosi/desktop` est de nouveau associé
au nom historique d’exécution `gnosi` ; les emplacements explicites du profil
et de la session restent utilisés. L’identifiant du paquet reste
`com.gnosi.cervell-digital`.

La protection des profils préserve les répertoires obsolètes `databases` sous
forme d’octets opaques dans
`.<profile-name>.gnosi-electron-recovery/databases.saved`, à côté de chaque
profil. Les déplacements atomiques sans remplacement et les journaux
d’opérations empêchent l’écrasement d’une destination existante. Les profils
distincts de données utilisateur et de session sont vérifiés. Des primitives
du système de fichiers non prises en charge, des modules natifs manquants,
des chemins de données qui se chevauchent ou des journaux ambigus interrompent
le démarrage. Cela préserve les octets, pas la fonctionnalité WebSQL supprimée.
Ne restaurez pas cette arborescence sous son ancien nom pendant l’exécution
d’une version plus récente d’Electron et ne supprimez pas les journaux pour
forcer le démarrage.

Pour les schémas de cookies connus 19–22, la migration prépare uniquement la
base de cookies, vérifie son intégrité, son schéma, son nombre de lignes et une
empreinte des données projetées qui respecte leur représentation en octets,
puis active le schéma 23 avant que Chromium ne l’ouvre. L’original exact est
conservé dans `.Cookies.gnosi-cookie-recovery/original.sqlite`, à côté de
`Cookies`. Si le magasin est inconnu, corrompu, conflictuel ou doté d’un
chiffrement personnalisé, l’opération est bloquée par sécurité. Aucun profil
complet n’est copié, aucune clé de déchiffrement n’est devinée et aucun repli
en texte clair n’est utilisé.

Le retour arrière explicite des cookies exige que les clients soient arrêtés
et que la migration initiale soit terminée. Il préserve les cookies les plus
récents dans `rollback.current.sqlite`, restaure un original vérifié à l’aide
de son propre journal d’opérations et empêche une nouvelle migration
automatique. Conservez tous les fichiers de récupération jusqu’à l’acceptation ;
ne forcez jamais les numéros de version du schéma et ne supprimez jamais les
bases de cookies. Le README décrit la récupération après interruption et les
tests isolés de la séquence ancienne → cible → cible. La réussite de tests sur
des données synthétiques ne prouve pas la migration réelle du profil, du
magasin de secrets du système d’exploitation ou de la base de données de
l’application sur une autre machine.

## Mises à jour et actions de l’utilisateur

En production, les versions sont vérifiées après le démarrage et toutes les six
heures lorsque la mise à jour est inactive. Le développement désactive ces contrôles ;
`autoDownload` et `autoInstallOnAppQuit` restent à false. Le bouton compact affiche
le pourcentage téléchargé. Un clic autorise le téléchargement, le remplacement
vérifié et le redémarrage. Le processus principal gère la séquence, refuse les
actions répétées et arrête le backend avant l’installation.

macOS utilise le pont Sparkle inclus et des signatures ad-hoc, sans abonnement
Apple Developer. La clé publique fixée vérifie le flux signé et le ZIP avant
l’extraction. Le repli vers un flux non signé est désactivé. `update-policy.js`
conserve le DMG adapté à l’architecture pour les anciennes installations ad-hoc
sans le pont. La première version avec Sparkle s’installe manuellement ; Apple
peut encore demander une autorisation pour ouvrir une application non notariée.
Une vérification réussie avec `codesign` ne valide pas une mise à jour complète.

Windows utilise le remplacement NSIS avec redémarrage automatique. Linux prend
en charge le remplacement AppImage et l’installation DEB par le gestionnaire de
paquets, qui peut demander des droits administrateur. Les installateurs Windows
non signés peuvent rencontrer des avertissements ou blocages. Les protections du
système d’exploitation restent actives.

Le test réel isolé sur macOS remplace et relance une application temporaire ;
une archive modifiée est rejetée avant l’installation. Les tests Windows et Linux
vérifient le comportement avec une exécution de processus simulée. Les vrais
installateurs, profils existants et migrations de données 2.x restent à valider.

Le lien de version du centre de contrôle ouvre l’historique public localisé sur
https://ismigar.github.io/changelog.html, avec une ancre pour la version choisie.
Les contrôles en arrière-plan ne l’ouvrent jamais. Seules les versions publiées y figurent.

## Chaîne d’outils et limites de l’empaquetage

L’espace de travail fixe Node 22.22.2 et pnpm 11.19.0. Les dépendances de
l’application de bureau fixent actuellement Electron 43.4.1,
electron-builder 26.15.3 et ASAR 4.3.0. L’environnement Node intégré à Electron
est distinct de celui utilisé pour la compilation de l’espace de travail.
La commande explicite `install:runtime` installe son binaire ; n’activez pas
tous les scripts d’installation des dépendances pour remédier à l’absence de
cet environnement d’exécution.

Compilez le frontend avant d’empaqueter l’application de bureau.
`build-python.sh` exige exactement Python 3.11, accepte `GNOSI_PYTHON_CMD`
lorsqu’il est configuré explicitement et crée un environnement temporaire unique
à partir du `uv.lock` figé de la racine et du groupe de dépendances `desktop`.
Il génère une spécification PyInstaller, valide l’analyse et le paquet, copie
le résultat vérifié dans `desktop/dist-python/` et exécute le test de bon
fonctionnement isolé du backend empaqueté. Il n’utilise ni fichier de
dépendances distinct ni environnement existant du développeur.

La politique de ressources lit le code source sans importer l’application.
Elle préserve les ressources Alembic, les instructions de l’agent, les skills
de traduction dynamique, les plugins d’exemple et les styles bibliographiques.
Elle rejette les ressources manquantes, modifiées, non examinées ou dangereuses
au lieu d’inclure récursivement les vaults, bases de données, configurations,
secrets ou outils générés. Le hook `afterPack` vérifie l’ASAR réel et les
ressources Python avant la signature. L’analyse à froid complète reste fail-closed
et dispose d’un délai de processus de dix minutes afin que les paquets Windows
nouvellement copiés ne soient pas arrêtés pendant la première inspection. Les ressources graphiques se trouvent
dans `desktop/assets/` ; les paquets générés, dans `desktop/dist/` et
`desktop/dist-python/`.

Les schémas de génogrammes chargent
`backend/domains/genograms/option_labels.json` au démarrage. Le plan explicite
de ressources inclut ce JSON examiné à côté de son module. Un test avec le plan
déplacé crée les schémas de personnes et de relations dans les quatre langues
sans accès au code source original ; l’exécutable empaqueté réel doit également
réussir le test de démarrage sur chaque plateforme.

Le projet racine déclare les `required-environments` d’uv pour macOS arm64 et
x64, Linux arm64 et Windows x64. Régénérez `uv.lock` avec uv afin que les
marqueurs de résolution puissent sélectionner des versions de dépendances
différentes et compatibles avec les wheels de chaque cible ; ne modifiez jamais
le lock manuellement. Chaque dépendance binaire sélectionnée doit publier un
wheel pour sa cible avant le début de l’empaquetage.

PyInstaller signale les paquets d’espace de noms implicites avec la source `-`.
La politique de ressources n’accepte cette sentinelle que pour les racines
tierces. Un espace de noms inconnu sous les racines propres `backend`, `pipeline`,
`config`, `frontend` ou `extensions` échoue toujours de manière fermée, tandis
qu’un espace de noms de dépendance tel que `jaraco` n’est pas classé à tort
comme code du dépôt.

Le vérificateur de plugins empaqueté importe la racine publique de confiance
immuable depuis `backend/security/plugin_trust_root.py`. Les outils de release de
la marketplace réutilisent cette constante, mais le chargeur de clé privée reste
hors du plan de ressources desktop. L’analyse PyInstaller doit échouer si le module
de signature de la marketplace entre dans le paquet d’exécution.

| Cible configurée | Architecture de l’exécuteur | Installateurs et artefacts de mise à jour |
| --- | --- | --- |
| macOS arm64 | macOS ARM64 sur infrastructure propre | `Gnosi-<version>-arm64.dmg`, ZIP, `latest-mac.yml`, `appcast-arm64.xml` |
| macOS x64 | macOS X64 sur infrastructure propre | `Gnosi-<version>-x64.dmg`, ZIP, `latest-mac.yml`, `appcast-x64.xml` |
| Linux arm64 | Linux ARM64 sur infrastructure propre | AppImage, DEB, `latest-linux-arm64.yml` |
| Windows x64 | Windows X64 sur infrastructure propre | `Gnosi-<version>-Setup.exe`, `latest.yml` |

L’architecture du backend gelé doit correspondre à celle de la cible. Les
cibles macOS ne doivent pas empaqueter silencieusement les deux architectures
avec un seul backend natif de la machine de compilation. Linux passe
`--arm64` ; Windows utilise NSIS x64. Ces jobs ne fixent pas de version de
macOS et ne couvrent ni Linux x64 ni Windows arm64. Les deux jobs macOS
s’exécutent en série ; Windows attend macOS, tandis que Linux peut s’exécuter
en parallèle. La concurrence est limitée par référence Git, et non par un
verrou global garantissant la capacité de la machine hôte.

Windows bénéficie d’une dérogation à la politique d’exécution de PowerShell
limitée au job et prépare Git avant l’extraction du code si nécessaire ;
n’affaiblissez pas la politique de l’ensemble de la machine. La compilation du
backend passe les arguments de l’interpréteur entre guillemets, utilise des
structures d’environnements virtuels temporaires propres à chaque plateforme
et tente de les nettoyer dans la mesure du possible. Le manifeste Python
limite actuellement `cryptography` à la série 48.x sur macOS x86_64 ;
l’invocation actuelle d’uv n’impose pas une installation exclusivement binaire.
Vérifiez la provenance des paquets wheel et leur ABI sur l’exécuteur réel,
sans supposer que cette restriction est appliquée ni remplacer son Python/OpenSSL.

Tous les scripts de compilation de l’application de bureau, y compris les
alias racine `package:desktop` et `build:desktop`, désactivent la publication
par electron-builder avec `--publish never`. Ils préparent des artefacts
locaux ; ils ne certifient ni ne publient une version.

## Préparation des versions et distribution limitée aux candidats

L’historique intégré à l’application se trouve dans
`frontend/src/features/control-center/releases/releases.json`.
Les manifestes de la racine, du frontend et de l’application de bureau, les
métadonnées Python, les fichiers de verrouillage, les notes localisées et le
journal des modifications doivent concorder avant la sortie.
`sync-release-version.cjs` prépare les quatre entrées avant de modifier
uniquement leurs champs de version. Les entrées illisibles, les affectations
non prises en charge et les doublons ambigus échouent avant toute écriture.
Les versions imbriquées dans les objets JSON, les commentaires et les fins
de ligne sont conservés ; une version identique ne réécrit aucun fichier.
Le localisateur TOML accepte `[project].version` entre guillemets sur une seule
ligne, mais ne valide pas l’ensemble du TOML. L’actualisation du fichier de
verrouillage doit encore valider le projet Python. Les écritures séparées ne
forment pas une transaction résistante aux interruptions : une erreur
d’entrée/sortie ou une interruption peut laisser des modifications partielles.
Examinez les différences avec la base enregistrée de la branche de préparation
avant de réessayer. La validation du catalogue et du journal des modifications
ainsi que la révision des fichiers de verrouillage actualisés restent requises.
Lorsqu’une montée de version (comme `4.0.0`) met à jour `[project].version` dans
`pyproject.toml`, `uv.lock` doit être synchronisé afin que `gnosi-runtime`
corresponde à la nouvelle version tout en gardant toutes les dépendances tierces
gelées.

`desktop/release.sh` propose les modes explicites `prepare`, `package` et
`promote`. La préparation exige un arbre propre, ne modifie que la version
revue et les métadonnées en attente, génère le journal de façon transactionnelle
et laisse les verrous inchangés. L’empaquetage exige un arbre propre et validé,
consomme les verrous pnpm et uv figés hors ligne et ne peut modifier ni versions,
ni verrous, ni catalogue, ni journal. Préchargez les caches en dehors de cette
étape immuable. La promotion est un commit de métadonnées postérieur à la
publication : elle exige le tag local correspondant, les quatre groupes
d’artefacts vérifiés et l’URL exacte de la release publiée avant de la marquer
stable et d’ajouter son lien. Le paquet tagué n’annonce donc jamais une release
stable inexistante.

`desktop/release-version.js` constitue la frontière partagée de version de
publication pour le programme de mise à jour et le collecteur d’artefacts. Il
utilise l’implémentation SemVer figée avec `electron-updater`, accepte les
métadonnées de build canoniques et rejette les espaces adjacents, les préfixes
`v` ainsi que les versions invalides ou non canoniques. La politique de mise à
jour et l’empaquetage ne doivent pas introduire un second analyseur.

`Build Release Candidate` est un workflow facultatif, uniquement manuel. La
publication d’un tag de version ne démarre jamais les Actions hébergées. Lorsqu’il
est lancé explicitement, il vérifie que le tag demandé existe et que sa résolution
jusqu’au commit correspond exactement au `github.sha` extrait.
Une entrée mal formée, un tag manquant, une cible qui n’est pas un commit ou
une divergence interrompt le processus avant l’installation des dépendances.
L’outil de vérification d’identité utilise Git local et ne déplace pas de
références ni n’en récupère de lui-même. La protection des tags distants reste
une exigence distincte.
Le chemin de publication sans budget hébergé construit et vérifie localement les
quatre groupes de plateformes, puis publie uniquement ces artefacts exacts ; ne
lancez pas le workflow hébergé facultatif sans approbation explicite du budget.
Le dépôt étant public, chaque job CI partagé n'autorise l'exécution sur
l'infrastructure propre que lorsque la branche d'une PR appartient au dépôt
canonique. Les PR issues de forks ne peuvent pas atteindre les machines du
propriétaire ; un mainteneur doit les examiner et reproduire le changement sur
une branche interne de confiance avant d'exécuter les contrôles protégés.
Le même contrôle préliminaire exige aussi que la version du tag corresponde
aux manifestes de la racine, du frontend, de l’application de bureau et de
Python avant de lancer la CI ou toute compilation d’architecture.

Le workflow appelle ensuite la CI existante sur le même commit sans hériter
des secrets. Les compilations par architecture exigent sa réussite. La CI
comprend la documentation, le frontend, le backend, les tests de bon
fonctionnement natifs et les compilations d’images Docker. La documentation
des PR est vérifiée par rapport à leur base exacte ; les candidats vérifient
les catalogues actuels et tous les portails linguistiques en mode strict à
leur propre SHA, et non au moyen d’une revue fictive de l’impact d’une PR.

La collecte ne télécharge que les quatre artefacts d’architecture nommément
désignés, en excluant les candidats précédents lors des nouvelles tentatives.
Elle installe les dépendances verrouillées du collecteur avec les scripts de
cycle de vie désactivés, vérifie la version, les références et les empreintes
SHA-512, rejette les fichiers manquants ou en conflit et fusionne les deux
manifestes de mise à jour macOS. La génération des index, le rendu des notes
de version et le dépôt du candidat suivent la validation.
La génération de la place de marché est obligatoire et échoue de manière
fermée : la clé de signature doit correspondre à la clé publique
`gnosi-official` intégrée. Un vérificateur indépendant avant le dépôt contrôle
les deux signatures détachées des index, toutes les signatures et empreintes
SHA-256 des paquets, l’ensemble exact des ZIP annoncés et des notes de version
non vides.

L’artefact Actions final est `candidate-<tag>-<sha>-<attempt>`, conservé pendant
cinq jours. Il contient les installateurs, les métadonnées de mise à jour, les
index et les notes de version. Ce n’est pas un stockage confidentiel et il ne
doit jamais contenir de données utilisateur ni de secrets. Le workflow dispose
de permissions en lecture seule sur le dépôt et ne crée pas de brouillons
GitHub, ne publie pas de versions et ne modifie ni les artefacts publics
existants ni les canaux de mise à jour.

Le workflow des candidats ne publie jamais. La procédure locale distincte
`desktop/release.sh session` fixe le code étiqueté et les verrous, réutilise les
artefacts importés inchangés et assemble le candidat avec les validateurs de
signatures existants. La commande explicite `publish` exige huit reçus conservés
d’acceptation de l’opérateur et les cinq jobs CI au commit exact ; les envois
vers le brouillon reprennent sans écraser les artefacts en conflit. `finalize`
vérifie les empreintes publiques, l’étiquette distante, la promotion fusionnée
qui ne modifie que les métadonnées et ses cinq contrôles réussis avant de
supprimer uniquement le répertoire temporaire appartenant à la session. Les
preuves d’installation, les manifestes et les reçus restent en dehors de ce
répertoire. Toute vérification manquante, modification du contenu ou chemin
inattendu arrête le nettoyage. La procédure détaillée figure dans
`desktop/RELEASING.md` ; les tests d’installation par plateforme et la revue de
la promotion restent des étapes explicites de l’opérateur.

La CI Python installe les dépendances JavaScript de bureau fixées par les
verrous, sans scripts d’installation, avant pytest. Le test composé de release
utilise le collecteur réel et les analyseurs fixés du système de mise à jour ;
il ne doit ni dépendre de paquets laissés par un autre job ni omettre
l’assemblage sur un runner propre.

## Clients web et bureautiques

L’extension de capture web envoie `POST /api/public/clip` avec un jeton d’accès
personnel et lit la configuration des champs demandés et de la destination depuis
`GET /api/public/clip/config`. Le backend choisit le vault de destination ;
l’extension n’obtient pas d’accès arbitraire au système de fichiers. Son jeton
et l’URL du backend sont conservés dans le stockage local de l’extension.
L’empaquetage pour les navigateurs et l’acceptation dans leurs boutiques sont
distincts de l’acceptation de l’installateur de bureau.

Le volet de tâches Word se trouve dans `frontend/public/word-addin/` et utilise
Office.js. Ses appels API utilisent l’origine du volet et un jeton bearer
configuré explicitement ; une réponse correcte d’un point d’accès public ne
prouve pas que l’accès aux citations est autorisé. L’origine HTTPS du manifeste
et le certificat de confiance doivent correspondre au déploiement. Les outils
dans `extensions/office/word-cite/` modifient des références du document ou du
paquet, ou le modèle Word de l’utilisateur, pour permettre la persistance
facultative du volet. Ce sont des modifications explicites de documents ou de
configuration, pas une action normale du démarrage de Gnosi.

Le client LibreOffice est un gestionnaire de protocole Python/UNO qui utilise
`urllib` de la bibliothèque standard. Il lit `api_token` dans sa propre
configuration ou dans `GNOSI_API_TOKEN` ; ne supposez pas qu’il partage la
session du navigateur. Les deux clients utilisent les points d’accès de mise
en forme des citations du vault et le traitement Pandoc/CSL du backend.
La mise en forme sensible au contexte exige les clés du document dans l’ordre,
y compris les citations répétées. L’actualisation de Writer parcourt les
tableaux imbriqués ; les en-têtes et pieds de page contribuent aux clés
bibliographiques, mais ne sont pas réécrits par l’actualisation ordonnée.
Le comportement de l’application bureautique hôte doit être testé dans
l’application réellement prise en charge, et non déduit de tests de parcours
sur des données synthétiques.

## Acceptation et dépannage

Le test de bon fonctionnement du backend empaqueté exige une réponse de santé
HTTP 200 de taille limitée avec `status: ok`, `mode: FastAPI` et sa nouvelle
identité de test dans `gnosi_mode`. Il utilise des chemins de données et de
vaults jetables, désactive l’automatisation opérationnelle et récupère son
processus enfant en cas de réussite comme d’échec. `GNOSI_VALIDATION_ROOT`
valide tous les sélecteurs et bloque les fichiers d’environnement locaux et
partagés ainsi que l’accès au magasin d’identifiants. La génération OpenAPI
utilise le même isolement. Ne définissez jamais cette option pour le
développement normal ou les applications installées.

Les contrats vérifiés dans le code source, les environnements hôtes simulés
et une exécution de FastAPI depuis les sources ne prouvent pas le bon
fonctionnement d’un installateur intégrant le backend gelé ni d’une mise à
niveau réelle. Avant toute distribution publique, vérifiez sur chaque cible
réelle l’installation, le premier lancement, les IPC, la préservation des
cookies et du profil, l’intégrité de la base de données, la voie de mise à jour
et la récupération, ainsi que les parcours authentifiés dans le navigateur et
le démarrage et la persistance de Docker. Une réussite locale sur macOS ne
peut pas certifier une autre cible.

| Symptôme | Points à examiner ensuite | À ne pas faire |
| --- | --- | --- |
| Electron reste vide en développement | Origine HTTP de Vite, PATH de l’environnement Python figé et journal de démarrage du backend propre à Electron | Démarrer un second backend sur le port 5002 |
| La protection du profil interrompt le démarrage | Erreur exacte, chemins d’origine et de récupération, clients arrêtés | Supprimer les journaux d’opérations, les cookies ou les anciennes données |
| Le backend empaqueté manque | Résultat de PyInstaller et politique des ressources finales | Se rabattre sur le Python du système |
| macOS propose un DMG | Pont Sparkle absent ou ancienne installation ; architecture | Considérer la vérification de signature comme une validation de la mise à jour automatique |
| Office accède au point de santé, mais les citations échouent | Jeton bearer, origine de l’API et réponse réelle de la ressource protégée | Désactiver l’authentification pour masquer un échec du client |

Exécutez les tests de contrats de bureau du dépôt, la vérification stricte des
IPC, la validation documentaire et les commandes pertinentes de tests de bon
fonctionnement isolés. Examinez le résultat dans le navigateur et l’application
de bureau, ainsi que les journaux, et pas seulement les codes de sortie.
Distinguez les preuves obtenues sur les plateformes cibles des tests synthétiques.

## Correction de l’installation après 3.0.0

Electron empaqueté choisit un port local libre. Python accepte `BACKEND_PORT`
avec une `GNOSI_DESKTOP_INSTANCE` valide, écoute sur `127.0.0.1` et désactive le
rechargement. Les services natifs conservent leurs ports. Le test de démarrage
fournit une configuration contradictoire pour vérifier que le port du parent
prévaut et exige toujours l’identité du processus enfant. Un second lancement
recrée la fenêtre principale lorsqu’elle a été fermée.

Les tracés du favicon, indépendants des polices, génèrent les icônes dans
`desktop/assets`. Le DMG utilise un fond uni et une fenêtre de 540 × 320. Le
disque du bureau disparaît après éjection ; ce n’est pas un raccourci. La
signature locale gratuite reste utilisée et ne vaut pas notarisation Apple.
Les instructions d’installation figurent dans `desktop/README.md`.

La release `3.0.1` prépare la correction intégrée de l’installation de bureau pour de nouveaux paquets natifs sur les quatre plateformes. La préparation garde le catalogue non publié, conserve les deux fichiers de dépendances verrouillées et ne remplace aucun fichier de `3.0.0`. La distribution gratuite avec signature locale macOS est maintenue.

La version du backend et le contrat OpenAPI généré doivent correspondre aux manifestes préparés ; la validation de la release vérifie leur égalité avant de générer les paquets.

## Aide aux utilisateurs

Le menu Aide latéral ouvre le centre, les premiers pas, la section actuelle et
la documentation technique dans le navigateur externe. Le menu natif propose le
centre, les premiers pas et la documentation utilisateur. La langue facultative de
`set-application-menu` préserve la compatibilité ; le processus principal valide
son type et normalise les variantes régionales et les langues indisponibles. Les
deux clients utilisent `desktop/help-links.json` pour les destinations fixes et
les sujets disponibles. Les URL ne contiennent ni identifiants de fiches, ni noms
de Vaults, ni contenu privé. Les sections inconnues ouvrent l’accueil. Catalan,
espagnol et français ont leurs chemins ; l’anglais sert de repli. Le menu participe
à la pile de clavier modale pour qu’Échap ferme l’aide avant la barre latérale mobile.

La section `websites` ouvre `publishing-media` avec ou sans préfixe d’espace de travail. Le guide de lecture renvoie à `resource-processing` pour gérer la file et reprendre le travail. Chaque section porte le même identifiant dans les quatre langues. Lors d’un changement de langue, le sélecteur retrouve le titre qui contient l’ancien signet localisé et conserve les paramètres de la requête.

Les guides sont maintenus dans `docs/learn/` et construits séparément de la
documentation technique. Publier et vérifier le portail avant de distribuer une
version avec les nouveaux liens. Le site redirige `/learn/` vers `/Gnosi/learn/`.

L’aide ouverte depuis la barre latérale reçoit la préférence d’apparence de Gnosi. Le portail respecte les modes clair, sombre et système et conserve la préférence entre articles et langues. Les liens du site public s’ouvrent dans un contexte de navigateur séparé.

La version 3.0.2 inclut le centre d’aide multilingue, les menus d’aide contextuelle et les liens qui conservent l’apparence. Les versions du bureau, de l’interface et du backend restent synchronisées ; le catalogue reste en attente jusqu’à la publication des installateurs vérifiés.

## Premier démarrage sans bibliothèque

Le processus principal empaqueté lit `vault_configured` dans la réponse de
santé validée de son service. Si cette valeur est fausse, `vault-startup.js`
arrête ce processus et ouvre le sélecteur natif de dossiers avant de démarrer
l’interface ou les mises à jour. L’utilisateur peut choisir une bibliothèque
existante ou créer un dossier. Annuler ferme l’application ; la rouvrir propose
à nouveau la configuration. Après un redémarrage réussi avec
`DIGITAL_BRAIN_VAULT_PATH`, seul le choix est enregistré dans
`GNOSI_DATA_DIR/desktop-vault.json`. Les variables explicites de bibliothèque
restent prioritaires ; un dossier enregistré absent n’est jamais recréé seul.

Les tests ciblés couvrent le choix, l’annulation, l’arrêt des processus, le
redémarrage, les traductions et la persistance. L’acceptation de la version doit
aussi installer le DMG candidat avec un profil vide et sans bibliothèque
injectée, parcourir le sélecteur visible puis un second démarrage, et tester la
mise à jour depuis 3.0.1 avec des données synthétiques. Préparer la bibliothèque
avant le lancement ne valide pas le premier démarrage.

Un choix natif réussi enregistre aussi un `selectionId` opaque. Le preload isolé
l’applique avant les requêtes de l’interface : il efface uniquement l’ID, le slug,
le nom, le catalogue et le cookie de l’ancienne bibliothèque active. Les autres
préférences et cookies sont conservés. Le marqueur est appliqué une seule fois
par profil ; les changements normaux de bibliothèque survivent aux nouvelles
fenêtres et aux redémarrages. Les anciens fichiers sans marqueur restent valides.
Annuler la récupération conserve le choix précédent. Choisir un autre dossier
ne réécrit pas les identités enregistrées. Répéter l’acceptation du DMG pour le
déplacement et la mise à jour au même emplacement, et reconstruire le backend figé.

Le candidat `3.0.4` comprend la correction de préservation de l’enregistrement automatique intégrée dans la PR 96. Il remplace le candidat non publié `3.0.3` sans déplacer son tag ni réutiliser ses validations d’acceptation. Les quatre champs de version sont synchronisés, les fichiers de dépendances verrouillées restent inchangés et le catalogue reste non publié jusqu’à la validation des nouveaux installateurs.

La constante du backend `GNOSI_VERSION` indique également `3.2.0` ; le test du contrat de l’API de santé la compare aux quatre manifestes de version.

Il faut régénérer le document OpenAPI enregistré et son SHA-256 après modification de la version du backend. Pour ce candidat, la différence vérifiée du schéma se limite à la version de l’application ; les routes et les données restent inchangées.

La CI Docker réessaie le nettoyage des conteneurs de test et le répète dans une étape indépendante toujours exécutée avant de supprimer les images CI, afin qu’un nettoyage échoué ne bloque pas la construction suivante.

La liste des ressources vérifiées de l’application de bureau inclut `personal_memory_0002`, afin que les versions installées conservent les souvenirs existants tout en ajoutant les portées de mémoire et les projets privés d’apprentissage.

## Accélération limitée de CI

Les archives compressées de paquets Python restent désactivées : compresser tout l’environnement avait retardé les vérifications obligatoires. CI réutilise désormais le cache natif des paquets uv de chaque runner, séparé par dépôt, système d’exploitation, architecture et version de Python. uv gère les accès concurrents ; la préparation ne supprime jamais ce cache. Chaque job conserve un nouvel environnement virtuel avec des fichiers copiés et des dépendances figées. Sans configuration du cache du runner, les téléchargements utilisent un cache propre au job. pnpm réutilise déjà son stockage local ; les transferts de caches distants restent désactivés. Docker retire les étiquettes des images CI après le nettoyage des conteneurs de test, mais conserve les couches tant qu’au moins 12 GiB restent libres ; un manque d’espace déclenche le nettoyage ciblé existant. La première exécution de chaque runner télécharge les dépendances et les suivantes seulement les artifacts manquants. Les durées sur les runners restent à mesurer. La restauration et la création d’archives compressées restent désactivées.

Si Docker ne dispose toujours pas de 12 GiB après le nettoyage des couches et des anciennes archives, uv libère les roues précompilées téléchargées du cache de paquets dédié ; les roues compilées depuis les sources restent en cache. Cette récupération utilise la commande de cache uv, refuse les répertoires symboliques ou étrangers et s’arrête dès que la capacité suffit. Un petit runner peut donc télécharger à nouveau des paquets après un manque d’espace ; la réutilisation ne remplace pas une capacité disque suffisante.

ESLint utilise un cache basé sur le contenu et mypy conserve l'analyse
incrémentale entre jobs ; les changements de plateforme, de dépendances et de
configuration invalident le cache. Les tests du frontend utilisent deux processus.
La comparaison locale de 27 tests représentatifs a réussi avec un et deux
processus ; le temps et la mémoire de la suite complète restent à évaluer sur le
runner. L'ordre des jobs lourds reste inchangé.

Seules les demandes de changement de confiance modifiant exclusivement le
Markdown des quatre portails d'ingénierie peuvent omettre les étapes d'exécution.
Les cinq noms de contrôle obligatoires restent visibles et le job de documentation
valide toutes les langues. Les diffs vides ou inconnus, les déplacements de code
et les changements de code, de configuration ou de dépendances exigent la
validation complète. Les envois de commits et les validations de versions
conservent toujours tous les contrôles d'exécution.

L'analyse du frontend utilisant les types TypeScript, tout changement des sources ou règles locales du frontend invalide son cache entier, y compris les résultats des fichiers importateurs inchangés. Les changements limités au backend peuvent le réutiliser. Un état des sources inconnu impose une nouvelle analyse.

La composition des annotations PDF exécute les 57 contrats dans chacun de deux ordres d'importation isolés. Chaque groupe dispose d'un délai limité à 300 secondes couvrant le chargement initial du backend et tous les contrôles. La progression détaillée, les durées des tests les plus lents et la pile après 60 secondes de blocage d'un test individuel distinguent un démarrage lent d'un test bloqué. Un dépassement du délai du groupe ou une assertion du processus enfant reste fatal, avec sa sortie partielle dans le diagnostic.

La validation locale avant PR et CI invoquent le même point d’entrée `pnpm lint:frontend`. Le lanceur partagé vérifie toujours tout le frontend sans autoriser d’avertissements ; il ajoute les options de cache de contenu uniquement lorsque `GNOSI_ESLINT_CACHE` est défini. Les chemins du cache sont transmis comme arguments littéraux sans interpréteur de commandes et les erreurs d’analyse restent fatales. Le test de parité avant PR rejette toujours toute validation CI absente du plan local complet.

La version candidate `3.1.0` regroupe l’assistant principal commun, la sélection de modèles selon la tâche, la mémoire à portée définie, l’apprentissage réutilisable et la lecture contextuelle des sources. Les données existantes sont préservées par les migrations révisées. Tous les manifestes et `GNOSI_VERSION` concordent ; le contrat OpenAPI régénéré ne change que sa version par rapport au code préparé. Les deux fichiers de dépendances verrouillées restent inchangés. Le catalogue reste non publié jusqu’à ce que les installateurs issus du même code réussissent les tests d’installation initiale, de persistance et de mise à niveau sur les quatre cibles.

## Avis de mise à jour

L’application de bureau recherche périodiquement les nouvelles versions. Sur Mac, si la première installation échoue après le téléchargement, vous pouvez réessayer depuis l’avis. La vérification en arrière-plan et l’action de l’utilisateur ne peuvent pas s’exécuter simultanément.

La candidate `3.2.0` ajoute des équipes d’assistants et des rôles spécialisés, la comparaison des modèles par fournisseur et des modèles multilingues d’espaces de travail. Les versions de la racine, du frontend, du bureau, de Python et du backend en exécution concordent. OpenAPI est régénéré avec la nouvelle version ; les deux fichiers de dépendances verrouillées restent inchangés. Le catalogue reste non publié jusqu’à ce que les installateurs issus du même code réussissent les tests d’installation initiale, de persistance et de mise à niveau sur les quatre cibles prises en charge.

## Configuration du premier démarrage empaqueté

Avant la sélection d’un vault, le service empaqueté enregistre la configuration et les migrations de références des fournisseurs dans `GNOSI_DATA_DIR/config/params.yaml`. Les ressources signées de l’application restent en lecture seule ; les requêtes suivantes continuent à enregistrer dans le fichier `.gnosi/params.yaml` du vault actif. Les tests du premier démarrage et du redémarrage doivent vérifier la signature de l’installation après la fermeture de l’app, car un démarrage réussi ne détecte pas à lui seul les écritures dans le paquet.

L’image Docker du frontend inclut le vérificateur partagé des ressources PDF importé par Vite et vérifie son chargement pendant la construction. Cela évite qu’une image construite correctement échoue au démarrage du serveur parce que le vérificateur manque.

Les installations locales de composants se terminent avec `desktop/scripts/local_install_retention.py finalize`. Le plan doit être examiné avant application sous le verrou partagé de l’installateur. Le reçu `install/native-verification.json`, lié à la source et au manifeste, ne peut attester que des vérifications réelles de signature, d’inventaire des composants et de démarrage natif propre. Une installation terminée conserve une archive compressée de récupération vérifiée et retire les éléments dérivés reconnus ; les exécutions incomplètes ou historiques inconnues, les sources, les preuves et les données restent protégées.

Si le processus d’affichage s’arrête de façon inattendue, le backend reste actif. Une boîte de dialogue native traduite permet de rouvrir l’écran et enregistre uniquement le motif, le code de sortie et la date dans `renderer-exits.jsonl`. La récupération vérifie que la fenêtre reste ouverte ; les événements dupliqués partagent une seule boîte de dialogue.

La finalisation locale accepte tout ensemble non vide de composants connus et déclarés. La sauvegarde de signature peut aussi contenir le fichier `Info.plist` original même si `app.asar` n’a pas été remplacé ; chaque fichier doit correspondre exactement à l’inventaire enregistré.
