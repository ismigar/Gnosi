---
status: implemented
last_verified: 2026-12-30
source_paths:
  - backend/api/scheduler_routes.py
  - backend/scheduler/manager.py
  - backend/scheduler/contracts.py
  - backend/scheduler/notifications.py
  - backend/platform/notifications.py
  - backend/services/podcast_episode.py
  - backend/services/podcast_briefing.py
  - backend/scheduler/task_handlers.py
  - backend/scheduler/literature_tasks.py
  - backend/models/scheduler.py
  - backend/services/durable_job_worker.py
  - backend/services/literature_service.py
  - frontend/src/features/automations
  - frontend/src/features/control-center
  - pipeline/skills/scheduler
tests:
  - frontend/src/features/automations/SchedulerPage.test.tsx
  - frontend/src/features/control-center/dashboard/Dashboard.test.tsx
  - backend/tests/test_podcast_episode_recovery.py
  - backend/tests/test_audio_summarizer.py
  - backend/tests/test_scheduler_task_handlers_domain_contract.py
  - backend/tests/test_scheduler_maintenance_scope.py
  - backend/tests/test_connection_scheduler_alignment.py
  - backend/tests/test_platform_notifications.py
  - backend/tests/test_planning_scheduler.py
  - backend/tests/test_literature_service.py
  - backend/tests/test_scheduler_literature_tasks.py
  - backend/tests/test_durable_job_worker.py
  - tests/e2e/tests/e2e/automation-scout.spec.ts
---
# Automatisation et planification

## Responsabilité

Le planificateur exécute les tâches récurrentes ou ponctuelles configurées, conserve leur historique et
expose l'état opérationnel de la synchronisation, publication, ingestion,
maintenance et mise à jour de la planification.

La fonctionnalité d'automatisation contient l'écran du planificateur et la
conversion des intervalles. Le centre de contrôle contient le tableau de bord,
l'historique, les membres et les dialogues de directives. Les routes sont
chargées à la demande ; les adaptateurs partagés préservent identifiants, unités,
permissions et payloads. Déplacer un écran n'active aucune tâche ni aucun travail.

Les métadonnées, l'état persistant et la frontière de notification facultative
ont des contrats strictement typés dans des modules dédiés. Le gestionnaire valide les définitions héritées avant de
construire les tâches et respecte la limite de taille du code.

## Modèle de tâche

Chaque définition possède une identité stable, un état activé, une
planification, une opération, une configuration et une politique d'exécution.
L'historique enregistre début, fin, état, message et durée. Les définitions sont
alignées sur les connexions avant l'exécution afin d'éviter une intégration
supprimée ou incorrecte.

## Flux d'exécution

```mermaid
sequenceDiagram
    participant Clock as Horloge du planificateur
    participant Manager as Gestionnaire des tâches
    participant History as Historique des exécutions
    participant Job as Tâche ou compétence du domaine
    Clock->>Manager: Échéance de la tâche
    Manager->>Manager: Vérifier l’activation et la règle de chevauchement
    Manager->>History: Consigner la tentative en cours
    Manager->>Job: Exécuter dans un contexte isolé
    Job-->>Manager: Résultat ou erreur gérée
    Manager->>History: Enregistrer l’état, le message et la durée
```

Les opérations doivent être idempotentes lorsqu'elles peuvent être répétées.
Le gestionnaire contrôle les chevauchements selon la politique de tâche et
utilise de nouveaux contextes de base de données ou de fournisseur. Après un
redémarrage, il réconcilie la configuration persistante.

Le démarrage natif active le planificateur par défaut. Les tests déterministes
et les diagnostics sur des données locales peuvent définir
`GNOSI_DISABLE_SCHEDULER=1` pour vérifier API et interface sans déclencher
d'intégrations en attente. Ce réglage ne modifie pas la configuration enregistrée.

Le gestionnaire conserve cycle de vie, persistance, contrôle des chevauchements
et historique. `task_handlers.py` contient la répartition et les opérations
importantes, dont la maintenance bornée, sans les coupler au cycle de vie du
thread du planificateur. L'exécution des tâches reste réutilisable et strictement typée.

Les notifications opérationnelles et utilisateur passent par une frontière de
plateforme indépendante du fournisseur (`backend/platform/notifications.py`) avec
préférences par appareil, heures silencieuses, interrupteurs par catégorie et
déduplication (`notification_settings.py`), ainsi qu'un flux Server-Sent Events
par espace de travail (`GET /api/system/notifications/events`,
`backend/domains/system/notification_routes.py`, révision de schéma `mgmt_0008`).
La persistance en base de données et en Markdown par appareil reste disponible
sur tous les hôtes ; dans Electron Desktop, le processus principal
(`desktop/native-notifications.js`) s'abonne directement au flux SSE local pour
délivrer des notifications natives sur macOS, Windows (`AppUserModelId`) et Linux
avec ouverture directe au clic et maintien optionnel dans la zone de notification
Windows/Linux (`tray_on_close`), tandis que les sessions navigateur utilisent la
cloche de notifications de la barre latérale avec repli optionnel vers les
notifications web. `task_reminders` analyse les pages indexées du Vault dotées
d'échéances ou de rappels aux côtés de `meeting_reminders`, des alertes
localisées de fin ou d'erreur du planificateur, des tours ou approbations longs
de l'agent IA et des alertes optionnelles de messagerie IMAP IDLE. Les journaux
Markdown résident sous `GNOSI_DATA_DIR`, jamais dans un Vault synchronisé dans
le cloud, et l'échec d'un canal ne bloque pas les autres. L'ancien chemin de la
compétence de notification est une façade compatible.

## Synchronisation académique et mise à jour des revues

`academic_repository_sync` est un travail persistant et reprenable pour les index
OAI locaux. Curseur, compteurs, erreur, annulation et dernière synchronisation
réussie sont conservés hors de la requête. Un administrateur lance la première
collecte ; ensuite, la tâche incrémentale quotidienne reprend au dernier point
complet et applique les marqueurs de suppression OAI.

Les stratégies enregistrées peuvent planifier `academic_review_update`. Chaque
exécution rejoue la stratégie versionnée, enregistre activité et erreurs
partielles par source et n'ajoute que les candidats ayant une identité nouvelle
pour cette revue. La prochaine exécution est enregistrée avec sa configuration.

La file ouvre SQLite dans le répertoire `LOCAL_DATA` de l’appareil même si
la configuration du Vault est en attente de téléchargement. Les adaptateurs valident les payloads avant leur
répartition et refusent les inscriptions sans fonction exécutable. La
synchronisation des contacts transmet explicitement base de données, workspace
et intégration pour ne pas confondre les arguments.

Les travaux académiques résolvent le Vault actif avant d'accéder à la littérature.
Sans vault configuré au premier lancement, ils enregistrent une opération
ignorée structurée avec un statut de réussite et zéro tâche mise en file au lieu
de construire `Path(None)`. La récupération de la file du Reader vérifie
l'existence du document géré par le fournisseur avant de prendre une tâche ;
les entrées orphelines sont rejetées une seule fois et ne créent jamais de
threads voués à échouer.

## Automatisations du Vault

Les règles combinent déclencheurs, conditions et actions. Les formules et
rollups sont évalués de manière déterministe, pas comme du code arbitraire. Les
actions externes ou destructrices gardent les mêmes limites d'autorisation et
de confirmation que les actions interactives.

## Travail autonome de qualité

Les tâches planifiées peuvent diagnostiquer, produire des rapports ou appliquer
des changements dans leur périmètre. La planification n'élargit pas leurs droits
sur les fichiers, secrets, Git ou publications.

## Périmètre de maintenance par appareil

`system_maintenance` vide le cache mémoire de l'application et tronque uniquement
le fichier ordinaire `logs/gnosi.log`, avec un seul lien physique, sous le
`GNOSI_DATA_DIR` canonique, seulement s'il s'agit du `LOG_FILE` configuré.
Il conserve l'inode pour le logger actif. Ni les
répertoires ni le fichier ne peuvent être des liens symboliques. Si le chemin est
invalide ou si la plateforme ne propose pas d'opérations sûres relatives à un
répertoire, le nettoyage du disque est omis.

Il ne nettoie ni code source, bytecode, journaux configurés ailleurs, boîtes
privées du workspace, bases de données, secrets, documents du Vault, ni dossiers
synchronisés. Les anciens compteurs de boîte, fichiers temporaires et bytecode
restent présents avec la valeur zéro. Retirer d'anciens checkouts est une
opération distincte et revue du workspace, pas une tâche de l'application.

## Génération audio quotidienne

Le service de podcast du Reader utilise des contrats typés pour choisir modèle
et langue, limite les travailleurs TTS par phrase et remplace le MP3 atomiquement.
Il capture le Vault sélectionné avant de commencer et refuse de démarrer sans
Vault actif, afin que la sortie ne puisse pas aboutir à un chemin local ambigu.

Le planificateur, **Exécuter maintenant** et le Reader partagent un épisode
quotidien par Vault et périmètre autorisé. Gnosi enregistre sur l’appareil
l’épisode et la fin de la fenêtre de 24 heures avant de charger les fichiers
cloud. Un fichier en attente suspend l’épisode. Le planificateur recherche les
travaux à reprendre au démarrage et à chaque cycle. Le tableau de bord et le
Reader peuvent afficher le fichier, le fournisseur, la cause et l’heure de la
prochaine tentative.

À la reprise, l’épisode réutilise les entrées, les résumés partiels, le script
et l’enregistrement déjà sauvegardés. Avant de publier le MP3 daté, Gnosi
consigne l’intention de publication et l’empreinte du contenu. Si le processus
redémarre après le renommage, il vérifie le MP3 et termine le même épisode.

## Invariants

- Les tâches désactivées ou invalides ne s'exécutent pas.
- Chaque exécution possède un résultat persistant dans l'historique.
- Les nouvelles tentatives ne dupliquent pas les effets sans stratégie d'idempotence.
- Supprimer ou réaffecter une connexion met à jour les planifications dépendantes.
- Les fuseaux horaires ont une sémantique explicite.
- Les exceptions n'interrompent pas la boucle du planificateur.
- Les travaux ne réutilisent pas les sessions de base de données d'une requête.
- Annuler une collecte OAI conserve son curseur pour la reprendre.
- Répéter une revue ne duplique pas les résultats déjà identifiés.

## Vérification

Vérifiez la robustesse de la configuration, l'alignement des connexions,
les planifications de projets, l'historique, les chevauchements,
fuseaux horaires, nouvelles tentatives, reprise et annulation OAI, marqueurs de
suppression, détection des nouveaux résultats et confinement de la maintenance.
Exécutez aussi les tests Playwright d'automatisation et une intégration
représentative de bout en bout sur des données synthétiques ou un compte de test.

## Centre d’activité unifié

Le tableau de bord regroupe planifications, historique des exécutions et approbations
en attente. Il distingue les automatisations personnelles de compétences des services
de maintenance et d’intégration du système. Les réglages conservent modèles, agents,
compétences et outils ; les anciens onglets d’opérations redirigent vers le tableau
de bord. L’adresse indépendante du planificateur redirige vers les services planifiés.

Les planifications personnelles acceptent intervalles, heures locales quotidiennes
et jours sélectionnés, avec un fuseau IANA explicite. Une heure inexistante au
printemps est décalée selon le saut horaire ; une heure ambiguë en automne ne
s’exécute qu’à sa première occurrence. Modifier d’autres champs préserve la prochaine
exécution. La migration additive `automations_0002` conserve les intervalles existants
et ajoute une réponse finale de taille limitée à l’historique.

L’historique joint définitions et exécutions dans le Vault, l’espace et l’utilisateur
courants. Pagination et limitation des filtres aux pages chargées sont visibles.
Historique système, tâches de fond et exécutions personnelles ont des origines
distinctes. Le répartiteur interne reste masqué jusqu’à l’activation de l’activité
technique. Les détails traduisent les messages génériques sans affirmer qu’un travail
a été effectué si le journal ne le confirme pas. Le lien de planification ouvre le
service précis ; références et messages d’origine sont repliés, étiquetés et copiables.
Les erreurs se distinguent des résultats vides. Supprimer une automatisation conserve
les lignes stockées mais les retire de cette consultation personnelle jointe ; il
s’agit d’un historique opérationnel, pas d’une archive d’audit permanente.

### Envoi des notifications natives sous macOS

Electron effectue la première tentative. Si le système signale un échec, la passerelle de bureau tente une seule fois une autre méthode de macOS. Elle passe le texte en arguments, respecte le mode silencieux et conserve la notification initiale dans le journal de Gnosi. Cette méthode ne permet pas d’ouvrir directement l’élément. Le serveur limite toujours l’envoi à l’espace de travail concerné.
