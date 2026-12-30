---
status: implemented
last_verified: 2026-12-30
source_paths:
  - backend/domains/agent/operation_graph.py
  - backend/agent/behavior/operations/editing/SKILL.md
  - frontend/src/features/vault/editor/articleBold.test.tsx
  - backend/services/workspace_speech.py
  - backend/domains/agent/routes/workspace_speech.py
  - frontend/src/shared/speech
  - frontend/src/shared/api/speech-output.ts
  - backend/tests/test_agent_workspace_speech.py
  - backend/services/agent_workspace_store.py
  - backend/services/agent_workspace_files.py
  - backend/services/agent_workspace_documents.py
  - backend/services/agent_workspace_analysis.py
  - backend/services/agent_workspace_tools.py
  - backend/services/agent_native_bridge.py
  - desktop/agent-workspace.js
  - desktop/electron-builder.yml
  - desktop/scripts/after-pack.cjs
  - desktop/scripts/native-privacy.cjs
  - desktop/assets/native-privacy.json
  - frontend/src/features/agent-workspace
  - frontend/src/shared/api/agent-workspace.ts
  - frontend/src/shared/api/agent-workspace-voice.ts
  - backend/services/mcp_contracts.py
  - backend/services/mcp_tool_contributions.py
  - backend/tests/test_mcp_schema_validation.py
  - backend/tests/test_agent_memory_provenance.py
  - frontend/src/shared/api/resource-processing.ts
  - frontend/src/features/literature/records/process-resource/useProcessResourceController.ts
  - frontend/src/features/literature/records/process-resource/resourceProcessingTasks.ts
  - frontend/src/features/literature/records/process-resource/ProcessResourceModalView.tsx
  - frontend/src/features/literature/records/ResourceProcessingMonitor.test.tsx
  - backend/domains/llm_wiki/reading_identity.py
  - backend/domains/llm_wiki/semantic_map_windows.py
  - backend/domains/llm_wiki/semantic_reading.py
  - backend/domains/llm_wiki/semantic_contracts.py
  - backend/domains/llm_wiki/semantic_context.py
  - backend/domains/llm_wiki/semantic_review.py
  - backend/domains/llm_wiki/semantic_repairs.py
  - backend/domains/llm_wiki/semantic_quote_selection.py
  - backend/domains/llm_wiki/semantic_quote_contracts.py
  - backend/services/reading_semantic_estimate.py
  - backend/services/reading_performance.py
  - backend/services/openai_usage_pricing.py
  - backend/tests/test_reading_performance.py
  - backend/tests/test_semantic_reading.py
  - backend/services/agent_task_cases.py
  - backend/services/agent_task_evaluation_models.py
  - backend/services/agent_task_evaluations.py
  - backend/domains/agent/routes/task_evaluations.py
  - backend/tests/test_agent_task_evaluations.py
  - frontend/src/features/settings/model-comparison/ModelTaskEvaluation.tsx
  - frontend/src/features/settings/model-comparison/ModelTaskEvaluationChooser.tsx
  - frontend/src/features/settings/model-comparison/taskEvidence.ts
  - backend/domains/agent/context_filters.py
  - backend/domains/agent/exact_actions.py
  - backend/services/agent_learning_review.py
  - backend/domains/agent/routes/chat_error_messages.py
  - backend/services/ai_usage_ledger.py
  - backend/services/ai_usage_transport.py
  - backend/services/ai_usage_dashboard.py
  - backend/domains/configuration/ai/usage_routes.py
  - backend/tests/test_ai_consumption.py
  - frontend/src/features/settings/AIConsumptionDashboard.tsx
  - backend/domains/agent/structured_output.py
  - backend/tests/test_agent_structured_output.py
  - backend/domains/configuration/ai/model_metadata_routes.py
  - backend/domains/configuration/ai/model_parameter_routes.py
  - backend/domains/agent/team_help.py
  - backend/services/agent_team_runtime.py
  - backend/services/agent_gauntlet.py
  - backend/services/agent_gauntlet_models.py
  - backend/services/agent_gauntlet_policy.py
  - desktop/scripts/backend_resources.py
  - backend/services/agent_team_continuation.py
  - backend/tests/test_agent_team_efficiency.py
  - backend/tests/test_agent_gauntlet.py
  - backend/tests/test_agent_gauntlet_presentation.py
  - frontend/src/features/agent/model/agentChatGauntlet.test.ts
  - backend/tests/test_agent_team.py
  - backend/services/model_reasoning.py
  - backend/services/agent_execution.py
  - backend/services/principal_agent_migration.py
  - backend/services/plugin_agent_profiles.py
  - backend/tests/test_plugin_agent_profiles.py
  - backend/services/agent_learning_models.py
  - backend/services/agent_learning_capture.py
  - backend/services/agent_learning_generation.py
  - backend/services/agent_learning_packages.py
  - backend/services/agent_learning_projects.py
  - frontend/src/features/agent-learning
  - backend/services/llm_wiki_agent.py
  - frontend/src/shared/ai/assistantProfiles.ts
  - backend/services/feature_ai_contributions.py
  - backend/services/model_parameters.py
  - backend/services/model_parameter_seed.py
  - backend/tests/test_model_parameters.py
  - backend/domains/configuration/llm_wiki.py
  - backend/domains/configuration/plugin_state.py
  - backend/domains/llm_wiki
  - backend/domains/llm_wiki/legacy_ports.py
  - backend/domains/vault/knowledge/config_routes.py
  - backend/services/llm_wiki_lint.py
  - backend/services/llm_wiki_generation.py
  - frontend/src/features/agent/inbox/BrainTools.tsx
  - frontend/src/features/plugin-management/plugins-settings/LlmWikiAgentSettings.tsx
  - backend/domains/llm_wiki/lint_contracts.py
  - backend/services/llm_wiki_assist.py
  - backend/services/llm_wiki_suggestions.py
  - backend/services/llm_wiki_storage.py
  - backend/services/llm_wiki_pdf_annotations.py
  - backend/domains/agent
  - backend/domains/configuration/agent
  - backend/domains/configuration/ai
  - backend/agent
  - backend/agent/memory.py
  - backend/agent/vault_tools.py
  - backend/api/agent_routes.py
  - backend/api/agent_skills_routes.py
  - backend/api/ai_routes.py
  - backend/api/tools_routes.py
  - backend/services/agent_quality_telemetry.py
  - backend/services/plugin_ai_contributions.py
  - backend/services/llm_wiki_actions.py
  - backend/services/reader_analysis.py
  - backend/services/agent_cancellation.py
  - backend/services/provider_health.py
  - backend/services/artificial_analysis.py
  - backend/services/fx_rates.py
  - backend/services/transcription.py
  - backend/services/agent_capability_health.py
  - backend/services/agent_stream_protocol.py
  - backend/services/agent_stream_journal.py
  - backend/services/agent_observability.py
  - backend/services/agent_replay.py
  - backend/services/turn_idempotency.py
  - backend/services/capability_audit.py
  - backend/services/agent_model_strategy.py
  - backend/services/agent_model_decisions.py
  - backend/services/agent_routing_policy.py
  - backend/services/agent_model_evaluations.py
  - backend/services/agent_personal_memory.py
  - backend/services/agent_capability_contract.py
  - backend/services/capability_automations.py
  - backend/agent/provider_resilience.py
  - backend/agent/recovery.py
  - backend/agent/conversation_memory.py
  - backend/agent/context_safety.py
  - backend/mcp/client.py
  - pipeline/ai_client.py
  - pipeline/skills/translate_row
  - frontend/src/features/agent
  - frontend/src/features/settings/AI
  - frontend/src/features/agent-context
tests:
  - backend/tests/test_agent_workspace.py
  - backend/tests/test_agent_native_bridge.py
  - backend/tests/test_agent_workspace_voice.py
  - frontend/src/features/agent-workspace/AgentWorkspacePanel.test.tsx
  - frontend/src/features/agent-workspace/useVoiceConversation.test.tsx
  - frontend/src/features/agent/chat/promptQueue.test.ts
  - desktop/agent-workspace.test.js
  - desktop/native-privacy.test.js
  - backend/tests/test_agent_exact_inventory_filters.py
  - backend/tests/test_agent_exact_actions.py
  - backend/tests/test_agent_learning_review.py
  - backend/tests/test_agent_unavailable_http.py
  - backend/tests/test_agent_reasoning.py
  - backend/tests/test_agent_execution.py
  - backend/tests/test_llm_wiki_agent_selection.py
  - frontend/src/features/vault/views/vault-views-header/HeaderTitle.brain.test.tsx
  - backend/tests/test_agent_learning.py
  - backend/tests/test_agent_learning_api.py
  - frontend/src/features/agent-learning/ConversationLearning.test.tsx
  - frontend/src/features/agent-learning/MemorySettings.test.tsx
  - frontend/src/features/agent-learning/learningIntent.test.ts
  - backend/tests/test_principal_assistant_plugins.py
  - frontend/src/shared/ai/assistantProfiles.test.ts
  - backend/tests/test_feature_agent_tools.py
  - backend/tests/test_feature_tool_catalog.py
  - backend/tests/test_agent_observability_contracts.py
  - backend/tests/test_agent_observability_policy.py
  - frontend/src/features/agent/public-entry.test.ts
  - frontend/src/features/agent/chat/AgentChat.transport.test.tsx
  - frontend/src/features/agent/chat/submitChatTurn.test.ts
  - frontend/src/features/agent/chat/chat-message-actions.test.ts
  - backend/tests/test_capability_automations.py
  - backend/tests/test_llm_wiki_extraction_domains.py
  - backend/tests/test_llm_wiki_lint.py
  - backend/tests/test_llm_wiki_lint_edge_contracts.py
  - backend/tests/test_llm_wiki_pdf_annotations.py
  - backend/tests/test_llm_wiki_processing_domain_contract.py
  - backend/tests/test_llm_wiki_configuration_domain_contract.py
  - backend/tests/test_plugin_ai_contributions.py
  - backend/tests/test_configuration_plugins_facade.py
  - backend/tests/test_plugins_state_race.py
  - backend/tests/test_artificial_analysis.py
  - backend/tests/test_fx_rates.py
  - backend/tests/test_transcription_service.py
  - backend/tests/test_translate_row_skill.py
  - backend/tests/test_agent_turn_contract.py
  - backend/tests/test_pr6_agent_remaining_contract.py
  - backend/tests/test_agent_chat_safety.py
  - backend/tests/test_agent_context_sources.py
  - backend/tests/test_agent_skill_runtime.py
  - backend/tests/test_generated_tool_validator.py
  - backend/tests/test_ai_model_registry_api.py
  - backend/domains/configuration/ai/content_routes.py
  - backend/tests/test_ai_content_routes.py
  - backend/tests/test_pipeline_ai_client.py
  - backend/tests/test_provider_delete.py
  - backend/tests/test_mcp_tool_routing_cache.py
  - backend/tests/test_agent_action_confirmations.py
  - backend/tests/test_agent_quality_telemetry.py
  - backend/tests/test_agent_adaptive_quality.py
  - backend/tests/test_capability_audit.py
  - backend/tests/test_agent_turn_contract.py
  - backend/tests/test_agent_resilience.py
  - backend/tests/test_agent_legacy_memory.py
  - backend/tests/test_vault_tools.py
  - backend/tests/test_agent_read_pdf_containment.py
  - backend/tests/test_agent_create_page_containment.py
  - backend/tests/test_agent_recovery.py
  - backend/tests/test_agent_universal_runtime_phase2.py
  - backend/tests/test_e2e_tables_assets.py
  - backend/tests/test_vault_trash.py
  - tests/e2e/tests/e2e/ai-chat.spec.ts
---

# Agents IA, modèles, outils et compétences

## Responsabilité de la conversation côté frontend

Pour les demandes courantes prises en charge et la mise en forme des pages, l’agent peut compléter une réponse interrompue à partir d’un résultat local vérifié. Il ne répète pas une écriture incertaine et ne rappelle pas le modèle pour récupérer la réponse. Si seule la progression est connue, il indique le travail confirmé. Les index générés du Cerveau numérique numérotent les liens séparément dans chaque section.

`features/agent` gère la composition des conversations, les sessions, les confirmations,
les actions sur les messages et la présentation du flux. Son point d'entrée public
exporte `AgentChat` et le contrat complet de ses propriétés. L'application charge
ce point d'entrée dynamiquement ; les carnets importent le même composant dans
leur module de route optionnel. Aucun appelant n'accède aux modules privés de
conversation ni ne convertit le composant vers un type plus restreint.

Les tableaux de références de contexte restent en lecture seule dans toute
l'interface et ne sont copiés qu'à la construction de la requête HTTP existante.
Cela préserve les métadonnées des sources, le périmètre des carnets, les charges
utiles, la relecture du flux et les clés de persistance. Les adaptateurs HTTP et
NDJSON génériques restent dans `shared/api` ; les tests combinant les retours
utilisateur et le transport appartiennent à la fonctionnalité agent, afin que
le code partagé ne dépende pas des détails internes de l'interface.

## Modèle de capacités

Gnosi distingue les modèles, les agents, les compétences et les outils :

- Modèle : une route vers un fournisseur, avec des capacités, des limites, des
  métadonnées de coût, des informations de fiabilité et des identifiants d'accès.
- Agent : des instructions, une sélection de modèle, une politique de mémoire
  et de points de contrôle, ainsi que des compétences attribuées.
- Compétence : un ensemble documenté de capacités qui fournit des instructions
  et restreint les outils compatibles.
- Outil : une opération appelable, classée selon ses effets et son origine.
- Source de contexte : un Vault, une table, un fichier ou du contenu externe
  sélectionné par l'utilisateur et ajouté à une conversation, avec des règles
  explicites de confinement et de taille.

La boîte à outils de connaissance du Vault conserve les objets LangChain
`StructuredTool` à la frontière d'enregistrement et n'en extrait les fonctions
typées que pour composer les outils en interne. La création de pages s'enregistre
auprès du composant canonique responsable du Vault, la recherche dans le Vault
obtient explicitement son magasin dédié à chargement différé, et la lecture de
chemins et de PDF conserve ses règles de confinement et les plafonds de taille
définis par le serveur.

Le flux Artificial Analysis constitue une interface de comparaison typée côté
serveur. Il garde les identifiants d'API privés, valide chaque réponse paginée,
complète uniquement les métadonnées absentes du catalogue, préserve les métriques
vérifiées en cache et se replie sur un cache périmé ou models.dev en indiquant
explicitement la provenance.

## Démarrage et traitement des requêtes

```mermaid
sequenceDiagram
    participant Start as Cycle de vie de l’application
    participant MCP as Clients MCP
    participant Catalog as Catalogue de compétences et d’outils
    participant Graph as Flux LangGraph
    participant Chat as Point d’accès à la discussion
    participant Model as Modèle sélectionné
    Start->>MCP: Se connecter et découvrir les outils
    Start->>Catalog: Rapprocher les entrées intégrées, personnelles, générées et des extensions
    Catalog->>Graph: Établir les capacités autorisées
    Chat->>Graph: Message, agent, session, pièces jointes et contexte
    Graph->>Model: Acheminer la demande et les appels d’outils
    Graph->>Catalog: Vérifier l’effet de l’outil et la confirmation
    Graph-->>Chat: Événements ordonnés et réponse finale
```

Les imports historiques d'Agent restent disponibles au moyen de façades de
compatibilité ciblées, tandis que le paquet de domaine gère la mise en
correspondance et le stockage du contexte, la répartition des appels aux outils
internes, les contrats de preuves et de citations, l'état du flux, les
confirmations, les sessions et la composition des routes. Les routes du catalogue
et de la gouvernance des agents suivent le même modèle dans le domaine de
configuration, en préservant l'ordre des routes et les identifiants d'opération.

Le routeur de modèles détermine les combinaisons fournisseur/modèle, les limites
de contexte, la prise en charge des outils, les plafonds de dépenses et la
politique de repli. Les identifiants d'accès proviennent du stockage local des
secrets ou de la migration prise en charge depuis l'environnement ; ils ne sont
pas exposés au frontend. Les causes d'échec sont enregistrées séparément des
réponses destinées à l'utilisateur, afin que les opérateurs puissent distinguer
les dépassements de délai, les refus du fournisseur, les identifiants invalides,
les dépassements de contexte et les incompatibilités d'outils.

Le client hybride historique reste disponible pour la rédaction de publications
sociales, de courriels et les anciens analyseurs du pipeline, à travers une
interface de compatibilité strictement typée. Il précise les types des mappings
YAML dynamiques de fournisseurs, exige une URL de fournisseur concrète avant tout
appel réseau, valide les enveloppes de réponse compatibles OpenAI, écrit
atomiquement son cache indexé par hachage des prompts sous le répertoire de
données propre à l'appareil et préserve le comportement établi : fournisseur
principal, puis solution de repli, sans exposer les identifiants d'accès.

La transcription locale Whisper expose un protocole de modèle et une structure
de résultat typés ; l'audio reste sur l'appareil et le cache du modèle, téléchargé
à la demande, se trouve sous `GNOSI_DATA_DIR`, indépendamment du fournisseur.
L'import optionnel non typé de `faster-whisper` est limité à cet adaptateur.
La conversion monétaire précise de même les types du JSON distant et en cache
avant les calculs de budget, conserve les replis sur des taux réels périmés et
des valeurs statiques, et renvoie toujours un taux typé positif exprimé en unités
par USD.

Le routeur normalise les métadonnées inconnues du registre avant de les parcourir,
compare les quotas de jetons et les fenêtres de contexte sous forme d'entiers et
encapsule son registre d'utilisation dans des interfaces typées de résolution de
chemin, de chargement et de sauvegarde atomique. Les plafonds monétaires
distinguent explicitement l'absence de plafond d'un plafond nul, préservant la
politique existante à l'approche du plafond et le repli sur les modèles gratuits,
tout en réinitialisant le registre à vide lorsque les données persistées sont
malformées.

L'observabilité des agents, la relecture, les journaux de flux, les réservations
de tours, la qualité validée, la mémoire personnelle et sémantique, les évaluations
de modèles, l'audit et l'état de santé des capacités constituent un état
opérationnel propre à chaque appareil. Leurs magasins SQLite/JSON résolvent leur
emplacement directement via `GNOSI_DATA_DIR` ; ils ne le déduisent jamais d'un
Vault ni d'un fournisseur cloud. Les tests injectent ce même résolveur canonique,
et les clés de chiffrement des flux restent dans le sous-répertoire `secrets`
du répertoire local de données.

L’éditeur de profils conserve un modèle précis en mode `pinned` tant que le propriétaire n’ajoute pas d’alternatives compatibles en mode `ordered`. Les niveaux de modèle suivent leur propre politique de sélection. Les anciennes options `resilient`, `adaptive` et `decision_engine: jev` n’autorisent aucune voie supplémentaire. Voir `backend/tests/test_agent_model_decisions.py`, `backend/tests/test_agent_provider_priorities.py` et `frontend/src/features/settings/global-settings/AIAgentForm.test.tsx`.

Le client MCP stdio valide les objets aux frontières JSON-RPC, type explicitement
les requêtes asynchrones en attente et achemine les appels d'outils à travers un
cache actualisé uniquement si l'entrée recherchée est absente. Les catalogues
d'outils malformés échouent localement au lieu de laisser des valeurs non vérifiées
se propager dans l'environnement d'exécution de l'agent.

Les paramètres IA conservent les identifiants des fournisseurs, les marqueurs de
suppression de connexion, le registre des modèles et les routes de budget et
d'utilisation dans une façade de compatibilité strictement typée. La génération
et la correction de l'éditeur résident dans le domaine IA de configuration ;
le chargement validé des mappings YAML et les métadonnées explicites des réponses
historiques préservent les structures de réponse typées.

`POST /api/ai/generate` et `POST /api/ai/correct` renvoient HTTP `402 Payment
Required` lorsque le fournisseur sélectionné renvoie 402 pour des raisons de
crédits ou de facturation. Le corps est `{"detail": "Check the AI provider's credits and billing settings."}`.
Les clients peuvent identifier l’erreur de facturation par le code de statut.
La boîte **Modifier avec l’IA** traduit le message et conserve la consigne pour
permettre à l’utilisateur de réessayer.

## Gouvernance des outils

Les descripteurs d'outils déclarent leurs effets : lecture, écriture, effets
externes ou destructifs. Les outils générés passent une validation fondée sur
l'AST et s'exécutent dans un environnement restreint. Le validateur bloque les
capacités dangereuses telles que l'écriture de fichiers sans restriction,
l'accès à l'environnement, le parcours dynamique des attributs à double trait
de soulignement et les imports non sûrs.

Les actions nécessitant une confirmation créent des enregistrements persistants
en attente. La confirmation lie l'utilisateur, la session, l'outil, les arguments,
l'effet et l'expiration ; accepter une action périmée ou modifiée n'autorise pas
une autre invocation. La maintenance fait expirer et supprime les enregistrements
indépendamment du trafic de conversation.

Les types des métadonnées de capacités versionnées sont précisés à partir des
entrées sous forme de modèles ou de mappings avant validation. Les contrats de
version 2 refusent toute exécution tant que les politiques de délai,
d'idempotence, de confidentialité, de sortie réseau et de résultat durable ne
sont pas complètes et valides ; les descripteurs historiques de version 1 restent
compatibles. L'annulation coopérative encapsule tout objet Python pouvant être
attendu dans un futur annulable, afin que les adaptateurs de fournisseurs fondés
sur des coroutines ou des futurs partagent la même sémantique de jeton.

## Compétences et plugins

Les compétences intégrées à l'exécution résident dans `pipeline/skills/`.
Les paquets utilisateur et les plugins sont validés et intégrés au catalogue en
préservant leur origine, leur activation, leur compatibilité et la distinction
entre champs gérés et champs appartenant à l'utilisateur. La réconciliation des
plugins est idempotente : désactiver un plugin suspend sa contribution gérée sans
supprimer les personnalisations de l'utilisateur.

La conversation lit les compétences personnelles attribuées à chaque profil participant
et suit leurs liens `derived_from`. Gnosi télécharge les fichiers nécessaires depuis
le cloud en arrière-plan pendant que la conversation attend. Si un fichier reste
indisponible, la personne peut réessayer.

Les traductions de lignes et pages utilisent l’opération
partagée `translation`. Les boutons sélectionnent le profil du plugin Traduction ;
les actions dans une conversation héritent du profil de l’agent en cours. Ce
profil détermine le modèle, les politiques et les enregistrements d’activité.
Le panneau de traduction renvoie vers ce profil. Les arguments historiques de
DeepL et Softcatalà restent compatibles, mais sont ignorés ; il n’y a plus de
routage par paire de langues ni de traduction de remplacement avec marqueurs.

La réconciliation des plugins peut aussi s'exécuter avant la composition des
routes FastAPI. Elle déduit le répertoire `.gnosi` du contexte canonique du Vault
actif et lit l'état via `backend/domains/configuration/plugin_state.py` ;
elle n'importe jamais une route du Vault pour simplement résoudre des chemins
ou la configuration. Avant la création du magasin partagé par le processus, le
même normaliseur et le même mécanisme d'écriture atomique fonctionnent sous un
verrou d'amorçage ; après la composition, la réconciliation réutilise le magasin
partagé et les verrous de mutation.

La façade historique de mémoire Chroma conserve son chargement différé et son
typage strict pour la compatibilité des imports. Son import crée uniquement le
répertoire de stockage configuré ; il ne charge aucun modèle de plongement
vectoriel. En l'absence de représentations vectorielles, les lectures renvoient
des résultats vides et les écritures échouent explicitement, tandis que la mémoire
personnelle canonique soumise aux règles de gouvernance reste dans le service
SQLite du domaine Agent, avec son périmètre propre.

## Contexte et mémoire

L'état de la conversation est limité à un agent et à une session. L'ordre des
messages dans l'interface repose sur des identifiants stables, et non sur la seule
heure d'arrivée. Les pièces jointes et les sources de contexte font l'objet de
validations des chemins, de la taille, du type de fichier et du périmètre de
l'espace de travail ou du Vault. Les sources externes volumineuses utilisent des
représentations interrogeables au lieu d'injecter du texte brut sans limite dans
chaque tour.

Le point de contrôle durable reste le journal d'audit complet, mais les prompts
envoyés aux fournisseurs utilisent une projection bornée. Les anciens messages
utilisateur et les réponses finales de l'assistant restent dans la mémoire de
conversation, tandis que les groupes historiques d'appels d'outils et les charges
utiles brutes des outils sont omis. Le tour en cours conserve les groupes complets
du protocole appel/résultat, et l'ensemble de la projection conversationnelle
possède un plafond strict de caractères, même lorsque le modèle sélectionné
annonce une fenêtre de contexte bien plus grande.

La mémoire personnelle validée est un magasin local distinct et explicite,
limité au Vault et à l'agent. Dans les paramètres, les utilisateurs peuvent créer,
modifier, désactiver, faire expirer et supprimer des faits ou des préférences
dont les révisions sont suivies. La recherche est lexicale et limitée à cinq
éléments ; le prompt présente le résultat comme des données qui ne peuvent
modifier ni la politique, ni les outils, ni les autorisations. Les points de
contrôle de conversation et les associations de vocabulaire conservent leurs
cycles de vie distincts.

La navigation dans le Vault fournit un contexte de page, de table et de vue active
limité au tour. Le serveur transforme un tableau de bord contenant une seule vue
intégrée en la vue de table canonique, réapplique ses filtres et son tri et expose
une requête exacte et bornée sur les lignes, avec décompte et pagination. Les
lectures exactes de pages et de tables sont des appels d'outils construits par le
serveur ; après un résultat complet, la synthèse s'exécute sans outils associés,
afin qu'un modèle enclin à utiliser des outils ne puisse pas répéter l'appel
jusqu'à la limite de récursion du graphe.

La demande canonique portant sur les ressources dont l'utilisateur est l'auteur
est elle aussi routée par le serveur. Gnosi exécute exactement une fois la vue
enregistrée relative à l'auteur et met en forme son décompte et sa liste bornée
d'enregistrements directement à partir du résultat soumis aux règles de
gouvernance. Ce chemin ne fait aucun appel de modèle après la réussite de l'outil.
Les demandes nécessitant une interprétation ou une génération continuent de
passer par la synthèse normale du modèle.

Le même contrat déterministe s'applique désormais à tout inventaire d'un Vault
joint, plutôt qu'à des sujets ou tables particuliers. Avant de sélectionner les
outils, le serveur classe l'opération comme conversation, recherche, inventaire,
analyse ou action soumise à gouvernance. Les demandes d'inventaire reçoivent un
parcours structuré exhaustif avec un décompte exact, les identifiants canoniques
des enregistrements, la résolution des types à partir du registre actif, le
regroupement par type, certaines métadonnées de provenance et une pagination par
décalage. Le sujet est une donnée de requête : ajouter un sujet ou une table
n'ajoute pas de branche de traitement des intentions. La première page et les
pages suivantes sont mises en forme directement à partir du résultat de l'outil
soumis aux règles de gouvernance, sans appel de modèle.

Le mode de requête empêche aussi la pièce jointe Knowledge par défaut de détourner
le traitement de demandes sans rapport. Le mode conversation ne lit aucune source
et n'associe aucun outil passif. Les demandes explicites concernant le courrier,
le calendrier, les contacts, Reader, la météo, le Web, Notion ou Zotero excluent
les outils du Vault par défaut, sauf si la même demande nomme aussi un objet du
Vault ; la compétence attribuée pertinente reste disponible.

Chaque requête transmet désormais au graphe un plan universel de tour effectivement
appliqué. Ce plan combine le mode d'opération, les domaines de données explicites,
les descripteurs d'exécution actifs, les preuves requises, les autorisations
encadrées, la localité du fournisseur, la stratégie d'exécution et la stratégie
de réponse. Cet état est propre à la requête et remplace les données de points de
contrôle des tours précédents. Le nœud Brain calcule l'intersection de la sélection
normale à l'exécution avec les noms d'outils du plan, de sorte que les métadonnées
affichées à l'utilisateur décrivent les outils réellement accessibles, et non
une classification indicative.

La confidentialité est elle aussi définie pour chaque requête. Le plan distingue
le traitement local, les preuves privées traitées par le modèle distant configuré,
les lectures externes et la conversation ordinaire. Les données du Vault joint
ne sont pas comptées comme utilisées lorsqu'une demande explicite portant sur
Mail, Reader, Notion, le Web ou un autre domaine exclut ses outils. L'interface
n'indique que ce régime de confidentialité et le nombre de sources ; le contenu
des sources, les prompts, les secrets et le raisonnement caché ne figurent jamais
dans les métadonnées de transparence.

Les réponses finales du modèle passent par un vérificateur déterministe. Celui-ci
contrôle uniquement les résultats d'outils du tour en cours et la politique des
effets, bloque toute affirmation selon laquelle une action soumise à gouvernance
a abouti sans résultat d'outil réussi, bloque les réponses dépendant de sources
qui omettent les preuves obligatoires, consigne les échecs d'outils comme des
limites et fournit les nombres de preuves et d'outils. Les réponses d'inventaire
utilisent le même vérificateur, même si leur texte est produit par le serveur.
La vérification ne fait jamais appel à un second modèle.

Les réponses dépendant de sources comportent aussi des citations étayant les
affirmations, validées par le serveur. Les résultats des outils définissent les
seuls identifiants de source valides pour le tour en cours. Les inventaires
déterministes associent chaque ligne de la liste à son enregistrement canonique
du Vault et les affirmations sur le décompte global, le regroupement, la pagination
et la méthode au manifeste exact du résultat de l'outil. La synthèse par modèle
peut émettre des marqueurs `[[cite:SOURCE_ID]]` ; le vérificateur retire les
marqueurs valides du texte visible, rejette les identifiants absents des preuves
du tour en cours et signale comme limite tout étayage incomplet. La conversation
affiche une correspondance bornée entre affirmations et sources, avec des liens
sûrs vers Vault, Reader ou HTTP(S), et ne persiste jamais d'extraits ni de chemins
du système de fichiers dans les métadonnées de citation.
Chaque source citée porte aussi une courte empreinte de version dérivée de sa
révision, de son etag, de son horodatage de mise à jour ou du manifeste exact de
l'outil pour le tour en cours. L'interface distingue les versions exactes des
versions fondées uniquement sur l'identité, sans exposer le contenu des sources
ni les secrets des connecteurs.

La recherche dans le Vault utilise un classement hybride déterministe :
expansion lexicale multilingue, priorité aux titres exacts, priorité selon le
rôle d'index et score vectoriel reconstructible. Les résultats sont brièvement
mis en cache selon Brain/query/k uniquement ; le cache est borné et ne conserve
ni prompts ni contenus de sources sans limite de taille. Les extraits renvoyés
sont délimités en tant que preuves non fiables et les instructions ressemblant
à des injections sont signalées ; le prompt de Brain traite chaque source,
connecteur, pièce jointe et résultat Web comme des données et non comme des
instructions.

Les inventaires exhaustifs réutilisent les index de documents analysés et de
liens persistés localement. Les identifiants de relation sont enrichis avec les
titres indexés de leurs cibles, de sorte qu'un enregistrement lié à un projet ou
à une source correspondant à la recherche reste découvrable sans rouvrir chaque
document synchronisé dans le cloud. Les écritures ordinaires de Gnosi mettent
ces index à jour ; leur maintenance périodique réconcilie les modifications
externes. Les enregistrements absents du cache font l'objet d'une lecture directe
bornée. La recherche sémantique des k meilleurs résultats reste la voie de
découverte des preuves pour les recherches et analyses, et n'est jamais présentée
comme un inventaire complet.

Les charges utiles d'inventaire indiquent aussi l'âge de construction de l'index
de liens, la couverture du cache, les lectures directes de repli et l'état des
données périmées servies pendant leur revalidation. Un index périmé ou absent
déclenche une demande de réconciliation encadrée en arrière-plan sans retarder la
réponse ; le message conserve cette limite au lieu de laisser entendre que
l'index vient d'être reconstruit.

L'analyse de l'ensemble d'une collection Reader est admise comme opération en
arrière-plan via la façade des tâches de capacités, indépendante du fournisseur.
Le serveur construit l'appel d'outil de tâche de manière déterministe, renvoie
un identifiant de tâche dans l'espace de noms `reader:` et expose l'état, la
disponibilité du résultat, la reprise après échec ou interruption et l'annulation
coopérative dans les détails du message. Cette même façade reste extensible
à d'autres fournisseurs de traitement durable propres aux sources ; les demandes
non prises en charge restent au premier plan et ne sont jamais présentées comme
un travail durable.

Les outils Reader de l'agent exigent un Vault actif concret avant toute analyse
ou persistance de page, exposent des charges utiles de périmètre typées et ne
conservent un décorateur identité que pour les environnements allégés sans
LangChain. Les lectures et mutations d'articles précisent les types des
descripteurs ORM historiques à une frontière unique, tout en préservant les
noms des outils, leurs effets et les réponses sérialisées.
Les outils de contexte Reader joint appliquent la même protection et réutilisent
un seul Vault résolu pour l'autorisation d'accès à l'état et la récupération des
résultats, empêchant toute dérive de contexte entre Vaults au sein d'un appel
d'outil. L'encapsulation des contenus non fiables et les limites de sortie
restent inchangées.
Les fournisseurs et les répartiteurs de file enregistrent des contrats versionnés
déclarant le type de tâche, l'idempotence, le bail, les budgets de tentatives et
d'appels de modèle, les résultats, la reprise et l'annulation. Les types de
tâches inconnus échouent de façon visible au lieu d'entrer dans une branche de
traitement codée en dur.

Les tâches Reader persistent une politique de récupération bornée à côté de leurs
points de contrôle. Un dépassement de délai transitoire, une panne temporaire du
réseau ou du service, ou une limitation de débit entraîne un état d'attente
annulable avant nouvelle tentative, avec temporisation exponentielle plafonnée.
Les tentatives et les appels de modèle consomment des budgets persistés distincts
avant tout nouvel appel. Un minuteur démon gère les nouvelles tentatives normales
au sein du processus ; la réconciliation des listes et états de tâches déclenche
une tentative en retard après un redémarrage du backend. Les échecs permanents,
les annulations, les données malformées et les budgets épuisés restent des états
terminaux visibles. La reprise manuelle utilise les mêmes budgets et ne peut
donc pas contourner la limite de la boucle.

Les autres tours en lecture seule disposent d'un budget indépendant de trois
résultats : si le modèle continue à demander des outils, l'invocation suivante de
Brain reçoit les preuves accumulées sans outils associés et doit synthétiser la
réponse. Le plafond de récursion du graphe reste ainsi un dernier filet de
sécurité plutôt qu'un mécanisme ordinaire de contrôle du déroulement.

Le plan universel contient aussi un budget opérationnel immuable pour chaque
tour : délai HTTP, nombres maximaux d'appels de modèle, d'appels d'outils et de
résultats de lecture. Les tours de conversation reçoivent un budget court sans
outil ; les tours de recherche et d'inventaire, des budgets de lecture bornés ;
les analyses et actions soumises à gouvernance, un budget plus important mais
fini. Le graphe applique ces valeurs avant l'invocation suivante d'un fournisseur
ou d'un outil, et le flux expose les mêmes valeurs ainsi que l'atteinte éventuelle
d'une limite. Un budget d'outils nul est une déclaration de mode, pas un
contournement d'autorisation : les lectures de contexte obligatoires construites
par le serveur suivent toujours leur chemin explicite. Les outils de contexte
dynamiques ne sont pas sélectionnés pour une question générale, sauf si
l'utilisateur a effectivement fourni une source de contexte.

Les automatisations de capacités persistent leur périmètre, leur révision, leur
planification et leurs budgets par exécution dans leur propre base SQLite migrée,
sous le répertoire local de données canonique. La réservation des exécutions est
transactionnelle, refuse les travaux qui se chevauchent ou dépassent le budget,
récupère les baux périmés et enregistre un état terminal même si l'exécution de
l'agent échoue. Une configuration de données absente ou un échec de vérification
par écriture puis relecture provoque un arrêt explicite, au lieu de signaler une
automatisation qui n'a pas été enregistrée.

Le ToolNode conserve l'ensemble de l'environnement d'exécution des compétences
actives pour l'exécution et les contrôles de politique, tandis que chaque
invocation de modèle n'associe que les outils de lecture passifs et les outils
protégés explicitement autorisés par la requête en cours. Les profils automatiques
historiques restreignent aussi les lectures passives aux correspondances
multilingues entre requête et domaines, ainsi qu'à l'opération exacte requise pour
le contexte, avec un maximum borné ; les compétences au périmètre explicite
conservent leur ensemble déjà restreint de lectures attribuées. Les lectures
obligatoires de contexte n'associent que l'outil source requis pour leur première
étape. Cette association propre à chaque tour est dérivée de l'état de la requête
et n'est jamais réutilisée comme autorisation en cache.

La conversation mesure chaque réponse depuis l'envoi de la requête jusqu'à la fin
du flux. Un compteur en secondes entières actualisé en direct est remplacé par la
durée enregistrée sur la réponse terminée. Le flux indique aussi les durées de
préparation du serveur, de routage, d'outils, de modèle, la durée résiduelle et la
durée totale, ainsi que les nombres d'appels de modèle et d'outils et de jetons ;
les détails du message conservent cette ventilation diagnostique bornée. Chaque
message visible permet aussi de revenir en arrière dans la conversation : après
confirmation, le serveur tronque le point de contrôle canonique du périmètre
concerné à la frontière d'un tour complet et renvoie sa projection publique.
Le retour en arrière ne modifie que la mémoire de conversation ; les
confirmations achevées et les effets externes ne sont jamais présentés comme
annulés.

Pendant l'exécution, le flux émet un marqueur de phase borné pour le routage, la
génération du modèle ou l'exécution d'outils. La conversation affiche la phase
active à côté du compteur de secondes écoulées et la réinitialise à la fin du
tour. Des codes stables d'échec transitoire (`agent_loop_exhausted`, dépassement
de délai, service indisponible et variantes de limitation de débit) comprennent
des métadonnées indicatives de récupération. Le client propose une nouvelle
tentative délibérée de la requête initiale après examen par l'utilisateur ;
le serveur ne réexécute jamais automatiquement un tour ayant échoué, car une
action soumise à gouvernance peut déjà avoir été préparée. Les erreurs permanentes
de configuration ou d'autorisation invitent plutôt à modifier la requête ou les
paramètres d'exécution.

Le flux possède un jeton d'annulation opaque. L'action explicite Annuler appelle
un endpoint authentifié propre au flux et atteint le pont d'annulation asynchrone
du fournisseur. Une déconnexion accidentelle du navigateur ou d'un proxy n'annule
pas le tour accepté et borné : un producteur indépendant continue, et ses
événements restent disponibles pour une reprise. Les graphes de traitement en
cache ne capturent pas les événements propres à la requête, et les jetons sont
libérés après la fin du producteur. Les défaillances des fournisseurs utilisent
un disjoncteur borné, local au processus et indexé par fournisseur/modèle, tandis
que les erreurs d'authentification et de politique restent terminales. Les
descripteurs d'outils exposent aussi un état de santé peu coûteux à obtenir
(opérationnel, indisponible ou temporairement en quarantaine), afin que les
identifiants, noms ou gestionnaires manquants et les adaptateurs échouant à
répétition ne puissent pas être annoncés comme capacités exécutables. Deux échecs
dans la fenêtre de santé bornée placent brièvement un outil en quarantaine ;
un appel ultérieur réussi efface l'historique des échecs consécutifs.

Le transport délimité par des sauts de ligne est encapsulé dans la version 1 du
protocole. Chaque événement porte un identifiant opaque de flux, un identifiant
d'événement, un numéro de séquence monotone, un identifiant de trace et un
identifiant de tour optionnel. Une opération de fournisseur en attente reste
active pendant l'émission d'un signal périodique de présence, afin qu'un
fournisseur lent mais opérationnel ne soit pas annulé par le maintien de la
connexion de transport. Le client ignore les numéros de séquence en double.
Les événements sont chiffrés dans un journal local lié au périmètre pendant au
plus une heure, et le navigateur reprend à partir de son dernier numéro de
séquence pendant toute la durée maximale du tour. La relecture ne répète aucun
appel de modèle ou d'outil, ni aucune action soumise à gouvernance ; elle
réapplique uniquement l'enveloppe de l'événement original.

Les prompts longs conservent le point de contrôle complet comme journal d'audit,
mais ajoutent à la projection destinée au fournisseur un condensé déterministe
borné des tours utilisateur/assistant omis. Ce condensé ne contient que de courts
extraits et des hachages opaques ; les charges utiles brutes des outils et les
contenus de sources sans limite de taille ne sont jamais reportés.

Chaque tour diffusé en continu reçoit un `trace_id` opaque propagé dans la
planification, la sélection du modèle, l'état de santé de l'exécution, les
messages, les erreurs, les métriques et les événements de fin. Les journaux
distribués et l'interface disposent ainsi d'une clé de corrélation commune, sans
persistance des prompts, des identifiants d'accès ni du texte des sources.
La disponibilité MCP est brièvement mise en cache par serveur, et des instantanés
des fournisseurs et connecteurs sont inclus dans le compte rendu d'exécution.

La recherche de Brain combine le score vectoriel reconstructible avec une
expansion lexicale multilingue normalisant les accents, des priorités de titre
et d'index, un cache borné et des preuves signalant les injections. Les tests HTTP
réels de tables et de corbeille nécessitent une activation explicite et s'exécutent
en CI sur un Vault jetable et un port distinct ; la suite hermétique pointe
toujours vers un port fermé, afin de ne pas modifier accidentellement le backend
natif d'un développeur.

Les entrées modifiables du registre des modèles sont complétées à partir du
catalogue canonique avant d'atteindre les paramètres ou le routage à l'exécution.
Les mises à jour partielles de budget et de paramètres fusionnent avec les
métadonnées existantes de capacités, de fenêtre de contexte, de coût et de qualité.
Les changements de fournisseur ou de modèle invalident les graphes en cache,
afin que la prise en charge des outils et les identifiants d'accès prennent effet
au tour suivant. L'en-tête de conversation indique le modèle sélectionné, le
nombre exact d'outils et les raisons de toute dégradation de l'exécution,
permettant d'y remédier.

Les détails du message fournissent une explication opérationnelle bornée : mode,
route, exécution au premier ou à l'arrière-plan, outils effectivement utilisés,
nombre de preuves, régime de confidentialité, état du vérificateur, fraîcheur de
l'index, état de la tâche durable le cas échéant et durées. Il s'agit d'un compte
rendu d'exécution, et non d'une chaîne de pensée.

Ce même compte rendu comprend une interprétation sémantique expurgée (opération,
confiance, concepts et stratégie de recherche), la décision du courtier de
capacités (nombres d'outils candidats et protégés) et le périmètre du point de
contrôle. Les condensés de requêtes, le contenu des sources, les charges utiles
historiques d'outils, les prompts et le raisonnement caché sont exclus des
métadonnées envoyées au client.

Les métriques du tour comprennent une estimation en USD fondée sur le catalogue
du fournisseur, en plus des nombres de jetons et des mesures de latence.
Le registre persistant des dépenses reste la source de vérité ; l'estimation
est une métadonnée d'affichage bornée et n'est jamais utilisée seule comme
autorisation. La suite d'évaluation déterministe vérifie aussi que chaque plan
respecte le plafond de latence de 120 secondes.

Le corpus déterministe situé sous `backend/agent/evals/` couvre tous les modes
de requête, les quatre langues de l'interface, le confinement par domaine, le
traitement privé local et distant, les actions soumises à gouvernance et
l'admission de tâches Reader durables. Il s'exécute avant la suite de tests backend
pour les demandes de fusion concernées, ainsi que quotidiennement ; tout cas en
échec produit un code de sortie non nul, sans appeler de fournisseur ni consommer
de jetons.

Les erreurs en production et les évaluations par pouce des réponses de l'assistant
alimentent une boucle locale et authentifiée d'amélioration de la qualité.
`POST /api/chat/feedback` n'accepte que des métadonnées opérationnelles bornées
et rejette explicitement le contenu des réponses. Les erreurs de flux sont
enregistrées par le serveur avec des codes stables. Le magasin SQLite local
conserve des identités de tour, de session et d'agent hachées, les champs du plan
et du vérificateur, les noms d'outils et des tranches de durée ; il ne possède
aucune colonne de prompt, réponse, source, titre, chemin, URL, extrait, pièce
jointe ou charge utile brute d'outil. Les retours négatifs et les erreurs créent
ou mettent à jour de façon déterministe des cas candidats d'évaluation
synthétiques, sans doublons. Les administrateurs peuvent les lister, les accepter,
les rejeter, les rouvrir et les exécuter via `/api/ai/evals/candidates*`.
Les cas locaux acceptés restent distincts du corpus CI versionné tant qu'un
responsable ne décide pas explicitement de les y intégrer.

Les administrateurs peuvent aussi lancer explicitement une évaluation payante
avec le modèle réel principal attribué à un agent. Elle utilise trois prompts
synthétiques couvrant le multilinguisme et les schémas, et ne stocke que l'identité
de la route, le score, la latence, les nombres de jetons et des codes d'échec stables.
Les prompts et les réponses ne sont jamais persistés. Les scores validés peuvent
influencer l'ordre de sélection `adaptive`, mais ne peuvent ajouter ni modèle
autorisé ni capacité.

## Qualité adaptative et découverte des capacités

L'état de santé des outils survit aux redémarrages du backend dans un magasin
SQLite local borné. Chaque capacité conserve des compteurs de réussites et
d'échecs, une fenêtre d'échecs consécutifs, un état de quarantaine temporaire et
une latence d'invocation agrégée. La construction du catalogue d'exécution lit
ces entrées en un seul instantané de cache de courte durée, au lieu d'ouvrir la
base de données pour chaque outil. Une invocation ultérieure réussie lève la
quarantaine tout en conservant des totaux bornés à l'échelle du service pour les
diagnostics.

La recherche d'inventaire dans le Vault combine expressions exactes, unités
lexicales normalisées, similarité prudente entre caractères, métadonnées, contenu
textuel en cache et relations canoniques, tout en conservant un parcours exhaustif
du périmètre autorisé. Les utilisateurs peuvent ajouter ou supprimer des
associations de vocabulaire validées via `/api/ai/semantic-associations`.
Le magasin local hache le périmètre du Vault et ne contient que des paires de
termes bornées et une identité d'auteur hachée ; il ne stocke jamais de prompts,
de réponses, de contenus de sources, de chemins, d'identifiants d'accès ni de
texte exécutable.

Le vérificateur déterministe final publie désormais un score de qualité de réponse
portant sur la sortie visible, les preuves requises, la réussite des outils, les
affirmations étayées d'achèvement, les citations, la pagination de l'inventaire et
la gestion des contradictions. Des faits structurés portant sur le même
enregistrement et le même champ, mais avec des valeurs incompatibles dans le
tour en cours, produisent un compte rendu de conflit borné contenant les noms
de provenance, mais pas les valeurs privées. La réponse visible reçoit un
avertissement localisé au lieu de fusionner silencieusement les faits. Un corpus
de réponses sans fournisseur complète le corpus de routage et exerce ces
contrats de réponse finale en CI.

Les preuves provenant des outils et des pièces jointes sont analysées pour
détecter les tentatives de remplacement des instructions, d'usurpation d'autorité,
de contrainte sur les outils et d'exfiltration de secrets. Seules des catégories
bornées de contamination atteignent les métadonnées de réponse ; le texte source
reste une donnée non fiable, et le compte rendu indique toujours que
l'autorisation n'a pas changé. Le corpus de réponses adversariales vérifie cette
frontière.

Chaque plan expose un seuil souple de passage à la synthèse avant le délai maximal
strict du tour. Une fois la réserve atteinte et les preuves requises disponibles,
Brain retire les outils associés et synthétise le résultat le mieux étayé ;
le flux émet une étape de proximité de l'échéance, afin que le client puisse
montrer cette transition. Si des preuves requises manquent encore, leur exigence
reste prioritaire et aucune réponse non étayée n'est produite.

La découverte des capacités fait partie du plan de tour effectivement appliqué.
Pour chaque domaine explicite, elle signale une capacité utilisable, une capacité
attribuée mais protégée, ou une connexion ou compétence manquante. La découverte
ne peut ni installer de logiciel, ni accorder une permission, ni autoriser une
action protégée. Paramètres → IA → Qualité affiche, uniquement sous forme de
métadonnées, les nombres de tours, les tranches de latence, les résultats de
vérification, les erreurs, les cas candidats d'évaluation, l'état persistant de
santé des capacités et l'éditeur réversible de vocabulaire, via
`/api/ai/quality/dashboard`.

Les contrats de capacités peuvent opter pour la version 2 du schéma au moyen des
métadonnées du descripteur. La version 2 refuse toute exécution tant que le délai,
l'idempotence, la confidentialité, la sortie réseau et le comportement des
résultats durables ne sont pas valides. Les outils et compétences historiques de
version 1 restent visibles comme historiques ou partiels dans les paramètres
pendant leur migration ; les métadonnées de conformité ne rendent jamais un
gestionnaire exécutable.

## Configuration de LLM Wiki

Connaissances utilise son profil de plugin. Le paramètre historique `agent_id` est conservé mais ne remplace pas le profil du plugin. L’ancien profil géré `llm-wiki` reste retiré ; le nouveau profil conserve les instructions complémentaires de Connaissances migrées. Les paramètres renvoient au profil du plugin et à ses compétences.

Activer Connaissances crée deux assistants modifiables. Connaissances lit la ressource entière et vérifie ses brouillons avec GPT-5.6 Luna comme modèle initial. Le Réviseur de lecture utilise GPT-6.2 Sol avec un raisonnement moyen pour examiner un échantillon de chaque section et les passages signalés pendant la lecture. Il peut ajouter des idées omises en citant le texte original et rédige la synthèse finale. Les deux assistants partagent le plafond de dépense de la ressource. Chaque vérification est enregistrée pour permettre la reprise.

Si Gnosi rejette l’interprétation d’un passage, le Réviseur de lecture reçoit l’original, les passages voisins, le brouillon et le motif du rejet. Il doit résoudre le problème et citer l’original pour que Gnosi puisse valider le fragment. À la reprise, Gnosi peut réutiliser les autres brouillons et les corrections enregistrées. Les passages corrigés font aussi partie de la révision finale.

Lorsque Gnosi ne peut pas surligner une citation entière du PDF, le Réviseur de lecture peut choisir des extraits littéraux plus courts dont Gnosi a vérifié la position sur la même page. Il voit la phrase originale complète. Avant d’enregistrer la correction, Gnosi vérifie la source de chaque extrait retenu et sa position dans le PDF. À la reprise, le réviseur corrige également les citations des brouillons enregistrés qui échouent à cette vérification. Une révision ordinaire peut conserver un extrait court vérifié lorsqu’elle modifie la note.

Si aucun des extraits proposés ne peut être surligné, le passage reste visible pour donner le contexte. Toute affirmation qui demande encore une preuve reste en attente. À la reprise, le réviseur reçoit le motif de la dernière révision de ce passage si la fenêtre de contexte du modèle le permet. Gnosi réutilise les corrections déjà validées.

Lors d’une révision indépendante, le réviseur choisit un extrait numéroté du passage principal pour étayer son analyse. Gnosi restitue le texte exact, y compris les espaces issus de la reconnaissance optique. Le réviseur peut préciser dans son analyse ce qu’apportent les pages voisines. Si les extraits numérotés dépassent la capacité d’entrée du modèle, le réviseur cite directement le passage principal.

Lorsqu’un second examen est nécessaire, le réviseur peut conserver les notes proposées et répondre à chaque objection en justifiant sa décision par un extrait du texte original. Si une citation du PDF échoue au contrôle, Gnosi peut proposer des extraits repérés sur la même page de la source. Le réviseur peut également reprendre toute son analyse. Gnosi vérifie les notes et les citations obtenues avant de valider le passage. Le livre reste en attente tant qu’une objection demeure ouverte.

Lorsqu’un passage examiné ou l’une de ses sources citées atteint un saut de page du PDF, Gnosi fournit les passages des deux pages dans l’ordre de lecture. Le réviseur vérifie si le raisonnement se poursuit et peut citer chaque page séparément. Les deux passages proviennent du même fichier, même si plusieurs pièces jointes portent le même titre. Chaque passage supplémentaire est envoyé une seule fois par requête. À la reprise, Gnosi réutilise une révision payée lorsqu’il peut vérifier les originaux cités par les notes. Si une citation identique dans deux fichiers rend un ancien enregistrement ambigu, Gnosi consulte les décisions enregistrées et demande une nouvelle révision lorsque l’attribution reste incertaine ou que la source citée a changé. Les en-têtes et pieds de page répétés restent disponibles comme originaux. Gnosi relie les passages du corps du texte de part et d’autre et conserve leurs emplacements. Lorsque l’extraction fusionne une marge imprimée vérifiée avec le corps du texte, Gnosi peut proposer l’extrait exact du corps et ses positions initiales. Une page physique manquante empêche de confirmer la suite.

Lorsque la première interprétation doit être reconstruite, le réviseur peut traiter une observation générale antérieure en citant les passages originaux complets dans leur ordre. La preuve doit inclure le passage principal et la suite fournie. Le titre peut citer un extrait exact du corps reconstruit. La correction conserve les citations déjà vérifiées et rattache chaque remplacement à la note désignée dans la modification. La révision finale et les vérifications des assertions précises restent obligatoires.

Si un passage reste en attente de révision, Gnosi conserve son emplacement, le motif et le brouillon du lecteur. La lecture se poursuit sur les autres passages dans la même limite de dépenses. À la reprise, Gnosi réutilise le travail déjà validé. La synthèse complète exige la validation de tous les passages. Une synthèse partielle peut couvrir uniquement les notes vérifiées.

Lorsque Gnosi regroupe des brouillons avant la révision, il conserve le titre de la note principale, les textes originaux dans l’ordre de la source et leurs citations. Les brouillons restent séparés si l’un d’eux attend une révision ou si le texte Markdown combiné dépasserait 1 250 caractères. Cette limite inclut les titres internes, les séparateurs et les retraits.

Lors du regroupement de fragments, le lecteur peut conserver deux notes distinctes liées à la source si la reformulation risque de faire perdre une idée citée. Il vérifie les brouillons originaux et leurs citations sans interroger de modèle. En lecture réelle, il conserve les contrôles habituels des affirmations contestées. Les comparaisons bilingues se limitent aux essais hors ligne. La présence du même terme technique ne suffit pas à prouver que la traduction conserve les nuances du contexte.

L’inventaire éditorial hors ligne et les décisions de révision simulées restent distincts du point de reprise de la lecture réelle. Les tests manuels permettent de retraiter hors ligne les réponses archivées pour vérifier les attributions et les corrections proposées. Ces tests ne publient aucune note.

La publication avec avertissements réutilise les révisions, les décisions éditoriales et la synthèse enregistrées sans appeler le fournisseur d’IA. Les notes en attente conservent le motif et la source. Les vérifications inachevées et le surlignage du PDF restent en attente.

Le menu secondaire Outils du Cerveau se trouve dans l’en-tête de sa table,
y compris les tables intégrées aux pages. Il propose une vérification
déterministe avec un rapport dans la même vue et des propositions de connexion
par IA qui actualisent et ouvrent la boîte existante. La maintenance ne figure
plus dans les paramètres du plugin.

Après la publication, la recherche du Cerveau intègre les notes écrites et
Gnosi met à jour les index de la ressource et des dimensions concernées sans
relire les autres notes. Si un fichier nécessaire est indisponible ou qu’une
vérification globale est en cours, les mises à jour en attente sont
enregistrées localement sans faire échouer la publication. Une mise à jour
partielle conserve les anciennes entrées de recherche qui n’ont pas pu être
vérifiées. **Outils du Cerveau → Vérifier le Cerveau** et la maintenance
planifiée relancent d’abord les index en attente, sans republier les notes ni
demander de vérification par IA.

Modifier une note de lecture conserve sa section actuelle sans la rechercher à
nouveau. Une section temporairement indisponible ne bloque donc pas
l’enregistrement automatique. Pour choisir une autre section, celle-ci doit
appartenir à la même source.

`backend/domains/configuration/llm_wiki.py` valide la table Brain, les tables
sources, les dimensions catégorielles, les champs de fichier et d'URL, les valeurs
fixes et les cibles des relations avant toute mutation du schéma. Il met ensuite
en place les rôles canoniques et les relations de sources, revalide les champs
d'index admissibles, persiste atomiquement et actualise les pages système par
des ports de façade à résolution tardive.
La façade de configuration par Vault précise les types des mappings de
propriétés, de sources et de dimensions sous forme d'objets typés, tout en
conservant délibérément les fonctions de chemins et de tables de référence de
`vault_routes`, résolues tardivement ; les tests sur Vaults jetables et les
intégrations existantes peuvent ainsi remplacer ces points de substitution
historiques sans dupliquer leur état mutable.
Sa frontière HTTP précise une seule fois le type du routeur historique à
résolution tardive comme `APIRouter`, afin que les endpoints de désignation de
Brain et de configuration de LLM Wiki restent strictement typés, sans modifier
les permissions, les schémas de charges utiles, l'ordre des routes ni la sortie
OpenAPI.
L'adaptateur de routes importe directement les services canoniques de
configuration, de schéma et d'enregistrements, évitant la consultation de façades
partiellement initialisées lors du démarrage autonome d'Agent. Les opérations du
Vault remplaçables à l'exécution restent des ports explicites, notamment le port
typé `VaultActionsPort` utilisé par les actions de traitement de Brain.
La frontière de traitement utilise le même routeur typé pour l'ingestion durable,
l'interrogation périodique, les preuves, la maintenance, les diagnostics, l'examen
des suggestions, la dictée et l'apprentissage du glossaire ; les services à
résolution tardive et les erreurs HTTP récupérables restent inchangés.
La planification de Brain relance les appels après des erreurs transitoires du
fournisseur, notamment HTTP 429, dans la limite de cinq tentatives par fragment,
de 120 secondes d’attente cumulée et de 360 secondes au total par appel. Chaque
requête reçoit le délai restant, plafonné à 240 secondes. L’attente exponentielle
comprend une variation aléatoire et respecte `Retry-After` en secondes, les dates
HTTP et `retry-after-ms` ; un délai supérieur au budget disponible met fin à la
tentative au lieu de relancer l’appel trop tôt. Les erreurs d’authentification,
de validation et les quotas de facturation explicitement épuisés ne déclenchent
pas de nouvel essai, et aucun changement automatique de fournisseur n’a lieu.
Les erreurs de connexion et de délai sont reconnues par leurs types du SDK,
y compris les enveloppes LangChain des fournisseurs compatibles avec OpenAI
utilisant `httpx2`. Chaque tentative réserve son coût dans le budget de lecture
existant ; les frais antérieurs inconnus restent réservés. Les délais du SDK
utilisent le message traduit signalant que le fournisseur n’a pas répondu.
La tâche durable expose `phase: retrying` pendant les attentes. La boîte de
dialogue de traitement continue d’interroger l’état, explique les limites de
requêtes et propose de réessayer lorsque la tâche s’arrête.
Les plans de fragments terminés sont enregistrés comme points de reprise avec
le hachage exact du prompt et le fragment source. Un nouvel essai non forcé d’une
tâche en erreur ou partielle ne réutilise que les plans correspondants, les copie
dans la nouvelle tâche et poursuit le traitement des fragments restants. Les
modifications des preuves sources ou des entrées de planification invalident les
fragments enregistrés ; un traitement explicitement forcé ignore tous les points
de reprise précédents. Les tâches interrompues conservent leur progression réelle
et les notes sources ne sont écrites qu’une fois la planification terminée.
Chaque appel d’ingestion sélectionne explicitement l’`agent_id` configuré. Une réponse du fournisseur avec `x-ratelimit-limit-req-minute: 0`
arrête les nouvelles tentatives automatiques, car attendre ne peut pas
reconstituer une limite de zéro requête ; une capacité restante nulle avec une
limite positive conserve les tentatives habituelles. Après un redémarrage du
serveur, la consultation de l’état lit le travail enregistré par son identifiant
exact et vérifie la table source lorsqu’elle est fournie. Les travaux en cours
interrompus passent à `phase: partial` et conservent le nombre de fragments
terminés. Le dialogue autorise une seule requête d’état à la fois, ignore les
réponses annulées et affiche la progression par fragments ; `phase: idle` pour
un travail suivi arrête les consultations avec une erreur récupérable.

Le chargement de la configuration autorise jusqu’à 45 secondes pour une réponse
locale lente. Les réponses HTTP en échec sont rejetées avant d’entrer dans le
cache partagé de configuration, afin qu’une nouvelle tentative puisse atteindre
le serveur rétabli. Les erreurs du serveur sans détail utilisent le message
traduit de configuration avec un bouton de nouvelle tentative séparé. Charger
ces paramètres ne nécessite pas de fournisseur de modèles disponible.

`backend/domains/configuration/llm_wiki_schema.py` gère séparément la réparation
idempotente des champs de Brain et la consolidation d'une relation source
canonique unique, y compris les alias historiques, les métadonnées de page et les
vues contextuelles intégrées.
`backend/domains/configuration/llm_wiki_records.py` normalise les notes gérées
existantes, les libellés des sources et les titres localisés des index de
ressources, sans gérer de routes HTTP.
L'extraction des sources est répartie entre
`backend/domains/llm_wiki/documents.py`, pour les adaptateurs typés de documents
et de médias, et `origins.py`, pour l'identité déterministe des preuves, la
déduplication et le découpage. Le service historique reste une façade de
compatibilité compacte, afin que les contrats des carnets et plugins conservent
leurs symboles actuels.
Les entrées des extracteurs portent désormais des mappings explicites de
métadonnées et de configuration, et passent par les utilitaires historiques de
pièces jointes et de données locales sous forme de valeurs `Path` concrètes.
L'import optionnel de `yt-dlp` est le seul adaptateur tiers non typé, isolé
localement ; les vérifications d'URL publiques, les empreintes, l'ordre des
sources et la provenance restent stables.
Le traitement est également réparti entre `planning.py` pour les prompts,
l'analyse syntaxique et les plans étayés, `dimensions.py` pour la correspondance
des champs fixes, issus de sources ou de l'IA, `ingestion.py` pour le traitement
bloquant et `writing.py` pour la persistance idempotente.
`index_rendering.py` gère les pages de ressources, de dimensions et les pages
générales sous gestion automatique, tandis que `search_index.py` gère les index
JSON, FTS5 et vectoriels reconstructibles. `backend/services/llm_wiki.py` et
`backend/services/llm_wiki_indices.py` restent des façades de compatibilité à
résolution tardive, afin que les imports existants et les points de substitution
des tests et plugins continuent à être résolus au moment de l'appel.
`backend/domains/llm_wiki/legacy_ports.py` précise les types des composants
collaborateurs chargés des chemins, des tables, de l'analyse des pages et de la
persistance, sans introduire d'imports immédiats de routes. Le mécanisme
d'écriture JSON reste exposé par la façade, car il constitue un point de
substitution historique ; les chemins de reconstruction et d'ajout ou mise à jour
incrémentale conservent leur comportement d'invalidation du cache.
Le même port de chemins à résolution tardive gère la résolution du Vault, de
`.gnosi` et des données locales pour le glossaire personnel de dictée, la file
de connexions, les tâches durables de Brain, les instantanés, les manifestes et
les fichiers auxiliaires synchronisés des pages. Les parcours de file et de
diagnostic utilisent le port de pages de tables à résolution tardive, préservant
les substitutions existantes à l'exécution.
Ce port d'entrée renvoie encore des pages typées dynamiquement ; son contrat de
métadonnées reste une dette de typage distincte.
La façade d'ingestion utilise les mêmes ports à résolution tardive pour énumérer
les pages Brain, rechercher les tables et mettre à jour l'état de traitement.
Le remplacement par des plugins à l'exécution est préservé, mais les annotations
larges `Any` de ces ports ne prouvent pas que le typage est complet.

Le diagnostic déterministe de Brain est réparti en contrôles bornés : notes
orphelines, révisions périmées, renvois manquants, clés de provenance dupliquées,
notes gérées conservées, citations de preuves rompues, retraitement et dérive des
index de ressources. La structure du rapport et les limites du nombre de constats
restent stables et ne nécessitent aucun fournisseur de modèle.

`backend/domains/llm_wiki/lint_contracts.py` définit la projection normalisée des
notes, les huit catégories de constats, les décomptes et le rapport complet au
niveau de leur producteur. Ce sont des dictionnaires ordinaires dotés de types
statiques précis, et non des modèles d'exécution ni des schémas supposés valides
sur des métadonnées stockées arbitraires. La route HTTP peut ajouter des totaux
optionnels de suggestions ; le diagnostic pur n'en émet pas. L'ordre de sortie,
le traitement des dates, le décodage des citations et la troncature restent
inchangés. La frontière historique d'entrée des pages et la composition des
routes nécessitent encore un travail de typage distinct.

Les citations PDF étayées utilisent une frontière de persistance déterministe
distincte. Elle résout la géométrie des citations en utilisant un seul accès au
document, conservé en cache par pièce jointe, ajoute ou met à jour des surlignages
gérés stables dans une transaction unique, préserve les annotations manuelles et
ne supprime que les entrées obsolètes gérées par Gnosi.

## Invariants de gestion des échecs et de sécurité

- Une défaillance de fournisseur ne redirige pas silencieusement vers un modèle
  plus coûteux ou moins protecteur de la vie privée hors de la politique configurée.
- Un outil indisponible pour le modèle ou la compétence sélectionnés ne peut pas
  être invoqué par son seul nom.
- Les effets destructifs ou externes exigent le respect de leur politique déclarée.
- Le code généré ne peut accéder ni aux secrets ni au système de fichiers sans
  restriction.
- L'échec d'un serveur MCP ne retire pas les serveurs opérationnels du catalogue.
- Une sortie partielle du modèle n'est pas présentée comme une action confirmée
  achevée.
- Une sortie dépendant de sources ne peut passer la vérification sans preuves
  issues de sources du tour en cours.
- Les identifiants de citation ne peuvent être résolus que si le même tour a
  renvoyé cette source exacte.
- Les métadonnées de transparence ne peuvent contenir ni contenus de sources,
  ni prompts, ni charges utiles brutes d'outils.
- La récupération automatique et manuelle de tâches ne peut dépasser les budgets
  persistés de tentatives ou d'appels de modèle.
- La télémétrie de qualité ne peut accepter ni conserver le contenu des prompts
  ou des réponses.
- Les preuves issues d'index périmés sont signalées et actualisées hors du tour
  exécuté au premier plan.
- Les messages restent isolés par agent et par session au fil des rechargements.
- Le routage adaptatif ne peut sortir de la liste de modèles explicitement
  autorisés de l'agent sélectionné ni de sa frontière de confiance locale/distante.
- La contamination des preuves et la mémoire personnelle ne peuvent accorder
  d'outils ni modifier les autorisations.

## Points à vérifier

Exécuter les vérifications du routage des modèles, de la suppression des
fournisseurs, de la fiabilité, des délais, des nouvelles tentatives et de la
résilience MCP, du catalogue, de l'exécution et de l'API des compétences, de la
validation des outils générés, du confinement du contexte, des accès concurrents
et de l'expiration des confirmations, de l'ordre des messages et des parcours
de conversation dans le navigateur.

## Environnement universel d'exécution des agents

Gnosi fait passer chaque tour par un contrat borné indépendant du fournisseur.
Avant la sélection des capacités, l'interpréteur sémantique normalise l'intention
multilingue, enregistre un score de confiance et peut s'abstenir lorsqu'une
demande n'a pas de sujet. Le résultat est inclus dans le plan du tour sans
stocker le prompt original.

Les capacités en arrière-plan utilisent la file durable SQLite locale. Une tâche
possède une clé d'idempotence, un budget de tentatives, un bail et un signal
périodique de présence ; un bail expiré peut être repris après le redémarrage
d'un processus ou lorsqu'un second processus de traitement est actif. L'analyse
Reader conserve ses instantanés JSON et ses points de contrôle par lot, tandis
que la file fait autorité pour l'orchestration.

Chaque opération de modèle ou d'outil émet un segment de trace borné corrélé au
`trace_id` du tour. Les noms d'attributs de ces segments sont soumis à une liste
autorisée ; les appelants ne doivent pas placer de prompts, de sources, d'arguments
ni de sorties brutes du fournisseur sous ces noms autorisés. Ce filtre ne
recherche pas de secrets dans un texte arbitraire. Les appels d'outils passent
aussi par la validation de la taille des arguments, les délais des descripteurs,
les limites de sortie et la politique existante de rôles et de confirmation.

La recherche de Brain conserve son cache de compatibilité JSON ainsi qu'un
index auxiliaire FTS5. Cet index réduit les candidats lexicaux avant le classement
hybride vectoriel déterministe et expose des métadonnées de fraîcheur pour les
diagnostics. Si l'index auxiliaire est indisponible, le cache JSON reste une
solution de repli sûre.

Les identifiants explicites de tour sont réservés durablement dans le périmètre
espace de travail/utilisateur/session. Une requête en double est rejetée au lieu
d'exécuter deux fois la même action ou tâche en arrière-plan. Le flux NDJSON émet
des événements `progress` contenant le nœud, la phase, le temps écoulé et des
compteurs d'appels bornés, afin que les clients puissent afficher une progression
réactive sans lire les prompts internes.

Les frontières de sécurité restent prudentes : les outils générés sont revalidés
au chargement, les URL des connecteurs peuvent utiliser la politique de sortie
réseau vers les hôtes publics, et les identifiants d'accès courants sont masqués
avant la persistance des diagnostics ou des messages d'outils. Le registre des
outils générés ne déclare son chemin SQLite local qu'à travers une interface
d'initialisation idempotente ; les migrations et la création des répertoires
parents s'achèvent avant qu'une requête de recherche, d'approbation, de rejet ou
de statistiques puisse ouvrir la base de données. Les fichiers sources
synchronisés dans le cloud restent séparés de cet état local. La protection du
mode simulation préserve les signatures des fonctions encapsulées, génère des
identifiants d'attente résistants aux collisions et n'invoque jamais de fonction
d'écriture externe avant confirmation. Confirmer et annuler ne consomment que
l'enregistrement en attente visé ; les opérations sans effet externe conservent
leur exécution normale.

L'environnement d'exécution des outils générés conserve aussi des frontières
typées depuis les enregistrements du registre jusqu'aux caches de chargement,
aux schémas JSON dynamiques, aux résultats de la boucle d'apprentissage et aux
fonctions de rappel liées aux ressources du bac à sable. Les types des charges
utiles de schéma non fiables sont précisés avant la création des modèles
Pydantic ; ces annotations documentent le contrat de sous-processus existant
sans affaiblir la validation ni déplacer l'exécution dans le processus de
l'application.
Le fournisseur du registre d'approbation construit directement des instances
validées de `ToolDescriptor` et expose une fonction à chargement différé qui
préserve la signature, afin que la politique du catalogue et le chargement
à l'exécution partagent une même frontière d'enregistrement typée. Les
gestionnaires d'approbation et de rejet valident également leurs réponses de
mutation avec Pydantic, tout en conservant les structures historiques des
dictionnaires et d'OpenAPI.
Les contributions de plugins tiers utilisent le même contrat de descripteur après
avoir précisé les types des schémas de manifeste et résolu le Vault actif via
l'adaptateur de domaine typé. Leurs gestionnaires restent des fonctions
exécutables dans un bac à sable Node, avec exactement le sous-ensemble déclaré
de permissions ; le typage n'importe pas le Python des plugins dans FastAPI.
La prise en charge des outils natifs de Gnosi précise de même les types des ports
de façade historiques restants pour l'analyse du frontmatter, la gestion des
versions de pages, l'actualisation des index et les révisions des vues de tables.
Ces adaptateurs conservent le typage des instantanés de confirmation et des
contrôles de concurrence optimiste sans modifier leurs formats persistés.
Les outils d'administration du Vault utilisent ces ports au moyen de signatures
d'appel explicites pour le registre, les lignes de tables, l'actualisation des
métadonnées et l'index de pages. La découverte de tables, les vues enregistrées
par auteur, le filtrage déterministe et le déplacement de pages dans le périmètre
autorisé conservent ainsi leur contrat JSON d'outil existant sous typage strict.
Les outils de contacts lient chaque opération à une session de gestion typée et
à un `ContactsService` limité à l'espace de travail. La détection des doublons,
les mises à jour bornées et les fusions destructives ferment toujours la session
de façon déterministe, tandis que l'absence de l'enregistrement principal après
une mise à jour concurrente suit désormais le chemin existant de résultat
d'erreur.
Les outils de tâches indépendants du fournisseur résolvent un Vault actif concret
avant de lister, d'estimer, de lire, de reprendre ou d'annuler des travaux
durables. Un contexte de requête absent provoque un échec à cette frontière
d'adaptation, tandis que les identifiants de tâches avec espace de noms et
toutes les charges utiles de résultats persistées restent inchangés.
La construction des outils MCP précise les types de chaque descripteur tiers et
schéma JSON avant de créer son modèle dynamique d'arguments Pydantic. Les champs
obligatoires et optionnels préservent leur sémantique d'appel antérieure, les
entrées malformées restent isolées et le routage qualifié par serveur continue
de passer par le client MCP existant.
Les outils de courrier utilisent directement le contrat d'outils LangChain
installé et typent la frontière bornée de sérialisation des messages exacts, des
fils de discussion et des dossiers. Les comportements distants de lecture, de
marquage par étoile, de réponse et de traitement par lot, le confinement au
compte et les effets de confirmation restent inchangés.
Les adaptateurs restants soumis à gouvernance pour la traduction, le contexte
Web public, le calendrier, la publication sociale, le clonage Notion et la
planification de projets utilisent des signatures d'outils concrètes et les
routes canoniques des domaines. Les récupérations Web rendent aussi explicite
l'état sans réponse, autrement inaccessible, après le traitement borné des
redirections ; les contrôles SSRF, les limites de charge utile, la politique de
compte et les effets de confirmation restent inchangés.
Les sources de contexte de l'agent exposent désormais un protocole typé de source
interrogeable pour le BOE et exigent des chemins concrets de Vault actif avant
d'ouvrir l'état de Reader ou de planification. L'état des plugins est lu via le
domaine canonique de configuration du Vault, tandis que le petit graphe de
compatibilité LangGraph utilise un type de clé d'API portant un secret sans
modifier ses réponses de repli.
Les composants de support à l'exécution typent désormais les jetons de contexte
de confirmation et exigent que le répertoire local de données soit configuré
avant d'ouvrir leur base d'audit. La mémoire et la recherche dans le Vault
utilisent leurs accesseurs explicites de magasins à chargement différé, tandis
que les types du JSON du catalogue de modèles, des identifiants de modèles, du
classement de fiabilité et des métadonnées d'évaluation sont précisés à leurs
frontières d'entrée sans modifier les éléments justifiant le routage.
Les frontières de l'intégration Notion typent désormais les réponses MCP hébergées,
les arbres Markdown, les fonctions de rappel de localisation des pièces jointes
et la configuration de vérification des clones. Une primitive atomique et
idempotente de suppression des clés d'intégration retire les identifiants OAuth
irrémédiablement expirés au lieu de réessayer sans cesse un jeton inutilisable ;
les schémas des clones, les contenus des pages, les vues et les marqueurs de
pièces jointes conservent leurs formats.
Les contributions aux traitements IA fondamentaux utilisent une spécification
interne typée pour l'identité, l'activation, les exigences de sources, les outils
et les instructions. La création de descripteurs ne peut donc pas confondre des
champs textuels avec des séquences de sources ou d'outils, tandis que le schéma
et l'ordre du catalogue publié restent inchangés.
Les lecteurs de contexte joint préservent désormais directement les contrats
concrets de chaînes des enveloppes d'URL, de sources externes et d'enregistrements
internes. Aucune conversion dynamique ne masque une incompatibilité de
fournisseur à ces frontières de contenu non fiable.
Les lecteurs de cache d'inventaire conservent les points historiques de
substitution dynamique du Vault via un adaptateur typé ciblé. Cela préserve la
compatibilité des plugins et des tests sans laisser des fonctions réexportées
dynamiquement se propager dans le domaine de l'agent.
Les répartiteurs de pages et de tables confirmées appliquent la même règle aux
points de substitution des mutations du Vault : le type de chaque gestionnaire
réexporté dynamiquement est précisé au site d'appel, tandis que la détection des
conflits, le signalement des résultats partiels, le retour arrière et le nettoyage
en arrière-plan conservent leur comportement historique.
Le stockage de contexte et le catalogue intégré de LLM Wiki précisent aussi
localement les types de leurs lecteurs historiques du Vault. La vérification
du cycle de vie des plugins associe un Vault actif concret, y compris dans les
tests isolés, avant de résoudre la configuration stockée dans le système de
fichiers.
Les outils MCP admissibles sont matérialisés en instances validées de
`ToolDescriptor` à la frontière de contribution, avec une origine MCP explicite
et un schéma d'entrée normalisé. Les annotations de lecture seule et de
destruction déterminent toujours l'admission exactement comme auparavant.
Les preuves de référence exigent un Vault actif concret avant la résolution ou
la lecture des chemins, et le type du point de substitution des pages de tables
est précisé localement. Les enveloppes de preuves des carnets renvoient
directement leurs chaînes typées de contenu non fiable pour les opérations de
recherche, de lecture exacte et d'analyse complète.
L'enregistrement du catalogue intégré sépare les variables de descripteurs
d'outils et de compétences, afin que la validation statique ne puisse propager
un type d'outil dans la boucle suivante des compétences ; l'ordre d'enregistrement
et la révision du catalogue qui en résulte restent stables.

Le répartiteur d'exécution réveille désormais la file durable au démarrage de
l'application, afin de récupérer les travaux Reader sans requête d'état. Les
mises à jour FTS de Brain sont incrémentales et portent un marqueur explicite de
péremption. Les outils générés approuvés sont chargés sous forme de mandataires
adossés à des sous-processus avec des limites de ressources ; les schémas JSON
des descripteurs sont vérifiés avant et après l'exécution, avec d'éventuelles
opérations de compensation validées pour les échecs partiels. Un endpoint de
relecture limité aux métadonnées expose des événements bornés de plan, d'erreur,
de durée et de vérification par identifiant de trace. Les demandes ambiguës
s'arrêtent à l'interpréteur sémantique, qui demande le sujet manquant dans la
langue de la requête au lieu de deviner une capacité.

La vérification utilise le corpus déterministe de tours universels, les tests
ciblés de la deuxième phase, la suite complète `backend/tests` et le contrôle
de conformité documentaire.

## Contrats des segments de trace des diagnostics locaux

`agent_observability.py` accepte des valeurs d'attribut arbitraires et un
conteneur de contexte mutable. Le `SpanRecord` qu'il produit associe des clés
textuelles aux primitives `SpanValue` : chaînes, entiers, flottants et booléens.
Ce contrat n'est pas un schéma d'événement rigide : les attributs autorisés
peuvent remplacer le statut et la durée. Le typage préserve les conversions de
valeurs existantes, le comportement des exceptions et l'identité partagée des
enregistrements.

Le service examine les 32 premières entrées avant le filtrage par `SAFE_KEYS`.
Les espaces des chaînes sont normalisés et celles-ci sont limitées à
240 caractères ; les booléens et les valeurs numériques conservent leur
représentation existante. Les clés inconnues sont ignorées. Le filtrage par nom
ne masque pas le contenu : ne dissimulez jamais de contenu privé sous une clé
autorisée de fournisseur, de modèle ou de statut.

Le tampon en mémoire contient au plus 2 000 segments de trace ; une requête en
renvoie au plus 200 et partage les dictionnaires stockés. Cela ne constitue pas
une limite de taille ou de rétention du fichier `agent_spans.jsonl`, alimenté
uniquement par ajout. Une `OSError` lors de l'ajout ne bloque pas l'opération
et ne supprime pas l'enregistrement en mémoire ; les autres exceptions conservent
leur propagation normale. Les erreurs du gestionnaire de contexte enregistrent
la classe de l'exception, pas son message.

Les tests utilisent des journaux jetables, des horloges contrôlées et des threads
qui leur appartiennent. L'enveloppe réelle de politique est exercée avec un
modèle inerte pour vérifier l'identité des réponses et des exceptions ainsi que
l'absence du contenu synthétique des prompts et des erreurs dans les diagnostics.
Ces vérifications ne nécessitent aucun appel de fournisseur ni aucun journal
réel d'utilisateur.

## Catalogue des ressources et personnalisation

Les noms des outils correspondent à chaque opération précise, sans regrouper des
opérations différentes sous un verbe et un domaine génériques. Les descriptions
traduites utilisent le texte original en repli. Les instructions montrent le contenu
réel enregistré. Les identifiants techniques et schémas sont dépliables ; la sélection
inclut descriptions, origine, effets, disponibilité et filtres de recherche.

Les compétences fournies restent immuables. Personnaliser ouvre un brouillon modifiable
sans écriture avant Enregistrer. Le serveur vérifie la révision source et conserve
l’identité, la version, les instructions et les outils d’origine dans `derived_from`.
Les modifications ultérieures préservent cette provenance ; les mises à jour du
catalogue sont comparées sans écraser la version personnelle.

Appliquer une compétence personnelle à des agents et automatisations est explicite.
Les affectations utilisent des révisions fraîchement lues et conservent les compétences
obligatoires. Les agents reçoivent la compétence avant la mise à jour des automatisations
sélectionnées ; les changements réussis sont conservés et les erreurs signalées.
L’original reste affecté si une autre automatisation l’utilise encore. Annuler le
brouillon ne modifie ni le catalogue ni les affectations.

## Comparaison des modèles et paramètres vérifiés

La comparaison présente d’abord le modèle et ses évaluations par rôle, puis coût mensuel estimé et fabricant, suivis d’intelligence, contexte, prix d’entrée/sortie, modes, paramètres, vitesse, latence et scores spécialisés. Les titres compacts conservent unités et infobulles complètes ; les filtres sont alignés, Modes se ferme en cliquant ailleurs et les tokens mensuels regroupent les milliers. Le pied reste dégagé de la barre horizontale.

Les paramètres sont exprimés en milliards, avec distinction entre paramètres totaux et actifs des modèles MoE. Les filtres proposent les états connu/non publié/en attente et des limites de taille totale. Les modes utilisent explicitement AND par défaut ou OR. Les métadonnées statiques vérifiées restent disponibles si le serveur ne fournit pas de données enrichies.

`backend/services/model_parameters.py` enrichit les réponses depuis un cache local, sans requêtes réseau pendant l’affichage. La tâche `refresh_model_parameters` apparaît une seule fois dans le centre de contrôle, activée toutes les 1440 minutes et conditionnée par `ai-platform`. Chaque exécution vérifie au plus 40 identités distinctes avec un budget de 120 secondes contrôlé entre modèles ; chaque requête a un délai maximal. Un curseur persistant reprend les lots suivants.

Seules les organisations officielles autorisées de Hugging Face, les identités sans ambiguïté et les champs explicites de paramètres sont acceptés. Les données vérifiées conservent source et date. Une source indisponible ou sans correspondance préserve les valeurs antérieures ; l’absence ne devient jamais automatiquement « Non publiés ». Les modèles ambigus ou non pris en charge restent en attente de vérification manuelle. Le remplacement du cache est atomique. Les tests couvrent extraction, ambiguïté, conservation des données, lots, inscription de la tâche, métadonnées distantes et filtres.

Les colonnes monétaires, le filtre de prix maximal en entrée et le plafond mensuel utilisent la devise configurée. Les prix comparés et les dépenses enregistrées proviennent de USD et utilisent le taux de change fourni avant le filtrage ou la vérification du budget. Le filtre des modèles incomplets utilise le commutateur partagé de l’application.

## Couverture des outils par fonctionnalité

La revue de septembre 2026 ajoute 29 outils attribuables aux compétences et aux
agents, via les services et validations existants. Quatre compétences regroupent
carnets, recherche bibliographique, galerie et activité ; cinq outils complètent
la planification. Ils ne sont pas attribués automatiquement aux agents existants.

| Domaine | Couverture |
| --- | --- |
| Vault, tables, étiquettes, commentaires, liens et corbeille | Outils existants pour les consultations et modifications avec autorisations. |
| Courrier, contacts et calendriers | Outils existants limités aux comptes configurés, avec confirmation des modifications externes. |
| Lecteur et travaux d’analyse | Outils existants pour les sources, l’extraction, l’analyse, le suivi, l’annulation et la reprise. |
| Carnets | 10 outils pour consulter les carnets et sources, chercher et citer une révision précise, créer des carnets privés, ajouter des Ressources, renommer et actualiser ou annuler l’indexation. Le contexte joint conserve sa sélection de sources. |
| Recherche bibliographique et Ressources | 8 outils pour lister sources et recherches, lancer une recherche limitée, lire les résultats, importer un résultat avec dédoublonnage et consulter les revues systématiques. Les outils de tables donnent déjà accès aux Ressources. |
| Galerie | 3 outils pour lister les emplacements, rechercher par nom/type/étiquettes et modifier les étiquettes et descriptions. |
| Centre de contrôle | 3 outils pour consulter ses automatisations, leurs résultats et les services planifiés dans l’espace personnel. |
| Planification | 5 outils pour lister les références, créer/modifier calendriers de travail, ressources et affectations, ou supprimer un élément après confirmation et vérification des dépendances. Les outils de calendrier, charge, écarts, travail réel et récurrences restent disponibles. |
| Cerveau, mémoire, publication sociale, traduction et Notion | Couverts par les contributions internes et les plugins existants. |
| Réunions, documents et graphe | Les lecteurs de sources internes, pages/PDF et opérations sur les liens couvrent les informations enregistrées. Capture en direct, appareils et disposition visuelle du graphe restent dans l’interface. |

Les outils vérifient l’identité, l’espace, le rôle et le Vault de la conversation.
Les lectures nécessitent un rôle lecteur ; les modifications, un rôle éditeur et
la politique de confirmation correspondante. Les carnets conservent leurs contrôles
de propriété et révision. Désactiver un plugin rend ses outils indisponibles tout
en les laissant visibles, y compris dans les compétences personnalisées.

Les recherches académiques exigent des sources précises, activées et disponibles ;
une sélection incorrecte n’étend jamais la recherche à toutes les sources. Le
catalogue omet les identifiants secrets et la configuration de transport.
L’importation et la consultation des revues nécessitent le Vault principal personnel,
car les services existants y résolvent les Ressources ; les autres Vaults sont refusés
avant l’accès. Il faut consulter la progression pour confirmer la fin des recherches
et de l’indexation.

Noms et descriptions sont traduits dans les quatre langues. Identifiants secrets,
attribution des droits, approbations, installation des plugins et accès aux appareils
restent dans l’interface. Les tests utilisent des données simulées sans recherches
externes ni appels aux fournisseurs.

## Assistant principal et profils facultatifs

Les noms des compétences attribuées renvoient à leurs fiches déployées dans le catalogue. Ouvrir une compétence conserve l’éditeur de l’assistant et les valeurs non enregistrées du formulaire ; revenir à l’onglet Assistant reprend le même brouillon. Suivre le lien ne modifie pas l’attribution de la compétence. Les affectations utilisent les interrupteurs accessibles partagés ; les compétences obligatoires restent verrouillées et les affectations indisponibles peuvent être retirées.

Les lectures simultanées du catalogue attendent la fin de l’enregistrement des extensions intégrées. Les lectures récursives du même fil restent autorisées pour éviter les cycles d’importation ; les autres fils ne peuvent pas recevoir un catalogue partiel sans les compétences du Cerveau.

## Apprentissage des conversations et mémoire modifiable

Le panneau d’apprentissage du dialogue privé regroupe les instructions du projet, les sources sélectionnées et les références de résultats. Les demandes explicites comme « Retiens que… » créent des souvenirs dont l’origine est identifiable ; les citations et références ambiguës ne le font pas. Les souvenirs sont isolés par espace de connaissances, assistant et utilisateur, avec des portées supplémentaires par projet ou compétence. Paramètres → IA → Mémoire permet de rechercher, filtrer, modifier, activer, définir une expiration et supprimer. Les modifications refusent les révisions périmées. Supprimer un projet dissocie ses conversations et désactive ses souvenirs.

L’extraction de compétences utilise la conversation privée enregistrée et le modèle configuré de l’assistant sélectionné. L’utilisateur examine la procédure, les critères, les exemples synthétiques et les modèles de texte avant leur enregistrement dans le catalogue existant. L’affectation reste une action explicite d’administration. L’essai avec un second cas n’exécute aucun outil : une évaluation distincte du modèle fournit des preuves pour chaque critère et l’utilisateur décide de conserver l’exemple. Il ne certifie ni les actions externes ni l’exactitude des résultats.

Les paquets JSON `gnosi-skill-v1` comprennent les instructions, dépendances, critères, exemples et ressources textuelles. L’importation valide la taille et les noms avant examen ; elle n’enregistre ni n’affecte automatiquement. L’exportation exclut les souvenirs personnels et l’historique des conversations. L’exécution incorpore les critères et ressources sans élargir les permissions. La migration additive `personal_memory_0002` conserve les souvenirs et crée les liens privés entre projets et conversations.

Validation : `backend/tests/test_agent_learning.py` vérifie la capture, la propriété, les portées, l’expiration, les révisions, les paquets et les échecs des essais. Les tests de l’interface vérifient la lecture seule, la conservation de la portée, les demandes d’apprentissage et les notifications sans doublons.

## Lecture contextuelle des sources

Le bouton de la source et le chat utilisent le même traitement persistant et la skill attribuée `plugin.llm-wiki.process-source`. Le traitement fixe le profil sélectionné, le modèle et les instructions effectives. L’absence de skill ou un profil désactivé provoque un échec explicite. La skill dirige l’interprétation, l’attribution, les demandes de preuves et la révision ; l’application contrôle les budgets, les citations, l’enregistrement et les index.

La lecture utilise des fragments structurels avec leur contexte voisin, des cartes de section et une carte globale hiérarchique. L’extraction et la révision peuvent demander des passages originaux distants. Le traitement de chaque fragment principal est justifié et les notes proposées sont révisées avec une vue d’ensemble avant leur enregistrement. La couverture et les citations exactes établissent la provenance sans garantir la justesse sémantique. Les points de reprise sont réutilisés uniquement lorsque la source et les entrées d’exécution correspondent ; les anciens plans non révisés sont invalidés. Le dialogue affiche la progression et les observations de lecture.

## Langue des instructions

Les instructions sont enregistrées et exécutées exactement comme rédigées, dans toute langue. Le catalogue affiche le texte original. Traduisez avec un outil externe si nécessaire et vérifiez le texte avant de le coller dans l’éditeur.

La configuration affiche la dernière version personnelle et ses affectations dans la même carte. Restaurer l’original demande confirmation et rétablit les instructions, outils et activation d’origine avant l’enregistrement automatique. Valider vérifie la définition et la disponibilité des outils; il n’exécute pas la compétence et n’évalue pas la qualité du résultat.


## Exécution de l’Agent principal

L’IA fonctionnelle utilise un exécuteur partagé avec des profils explicites. Les boutons et programmations des plugins résolvent le profil du plugin ; les conversations utilisent le profil choisi. Les compétences, la mémoire délimitée, le suivi de consommation, la réparation de format bornée et les points de reprise restent partagés.

L’Activité présente les identifiants d’exécution, l’annulation et les reprises compatibles. La migration versionnée sauvegarde la configuration, retire uniquement le profil Brain géré, préserve les profils personnels et déplace les instructions de Connaissances vers une compétence complémentaire. Les anciennes URL et celles de Connaissances partagent les mêmes traitements et autorisations ; Notion reste facultatif.


## Profils et conversations

Créez des profils dans **Profils supplémentaires (avancé)**. Dans le chat, ouvrez le sélecteur du nom de l’assistant et choisissez le **Profil de la conversation**. Ce changement s’applique aux demandes suivantes et conserve l’historique. Chaque conversation mémorise son profil. **Utiliser par défaut**, dans les paramètres, choisit le profil des nouvelles conversations, sans modifier les conversations existantes.

Un profil peut comporter jusqu’à huit alternatives compatibles après le modèle principal. L’éditeur sépare les modèles locaux et distants et vérifie la prise en charge des outils et de la vision. L’exécution ignore les options indisponibles ou dont la fenêtre de contexte est insuffisante. Un manque de capacité ou de crédit ou une erreur temporaire de connexion peut déclencher l’essai de l’option autorisée suivante. Chaque tentative compte dans les limites de l’opération et peut être facturée. Une annulation, un budget épuisé, un refus explicite ou une erreur d’authentification ou d’accès arrêtent la séquence. Les lectures à modèle fixe n’héritent pas des alternatives. Avant de retirer le profil par défaut, désignez-en un autre.


L’identité de l’historique reste dans `agent_id` et `session_id`. Le champ facultatif `profile_id` choisit le profil d’exécution, enregistré par le navigateur comme `profileId` pour chaque conversation. Changer de profil conserve les messages, pièces jointes, reprise du flux et retour arrière dans le même historique. Les arguments de confirmation enregistrés par le serveur conservent le profil original. Les nouvelles conversations utilisent le profil par défaut actuel ; les compétences planifiées utilisent le profil de leur plugin. Un profil absent ou désactivé provoque une erreur explicite.

## Profils des plugins

Chaque plugin d’IA possède un profil modifiable dans la même liste que les profils personnels, avec le nom du plugin qui l’utilise. Vous pouvez modifier son modèle, ses instructions, ses sources et ses compétences, et le choisir explicitement comme principal. Cela ne change pas le profil utilisé par les actions du plugin. Désactiver le plugin suspend son bot et conserve la configuration. Si le modèle ou une compétence manque, l’action le signale sans remplacer le profil. Les exécutions en cours gardent la configuration avec laquelle elles ont commencé.


## Évaluation indicative — weighted_catalog_v1

Orientation, pas certification : au moins 60/100 et 60 % de données, avec des exigences par rôle. Intelligence, code et capacités agentiques sont classés dans le catalogue actuel ; contexte et vitesse saturent à 200 000 tokens et 100 tokens/s. Latence et prix utilisent 1/(1+x/2). Le prix suppose 4 tokens d’entrée pour 1 de sortie ; ce n’est pas le coût réel d’une tâche. Le contexte ne prouve ni la fidélité des citations, ni le catalan, ni la fiabilité.


Les poids sont définis dans `backend/services/model_role_suitability.py`. Les benchmarks sont classés dans le catalogue non filtré, avec égalité pour les ex æquo et 0,5 pour un modèle unique ; ce ne sont pas des probabilités de qualité. Il faut intelligence, capacité agentique et outils pour le directeur ; intelligence et outils pour le généraliste ; intelligence et contexte pour le documentaliste (minimum 100k) ; intelligence pour l’expert ; intelligence et outils ou sortie structurée pour l’administratif ; texte, prix et vitesse pour l’exécutant. Les données absentes réduisent la couverture et les exigences absentes empêchent une recommandation. Les limitations explicites priment sur le score. La taille ne sert pas d’indicateur de capacité. L’ancien profil reste compatible. Le rechargement recalcule aussi les données en cache.


La colonne Usage affiche uniquement le rôle sélectionné et son pourcentage ; le tri compare ce score, avec les valeurs inconnues à la fin. Coût estimé et Fabricant suivent. Sans filtre de rôle, Usage trie selon le meilleur score disponible de chaque modèle.

Le panneau Tests des rôles et stratégies de la comparaison permet de choisir des agents activés et d’autoriser chaque exécution avec consommation réelle. Les tests par rôle utilisent 2–3 cas synthétiques avec des validateurs déterministes. La comparaison applique les trois mêmes cas à Polyvalent, Directeur toujours actif et Directeur avec routage direct ; elle inclut deux routes connues et une résolution de sources contradictoires avec dépendances. Elle compare réussite, appels, interventions évitables et coût ; les données absentes ne deviennent pas zéro. Ce laboratoire isolé réutilise la sélection économique sans outils métier. Il ne certifie pas entièrement la langue, la récupération en contexte long ni l’utilisation réelle d’outils.

Chaque résultat conserve version, date, modèle, fournisseur et contrôles par cas dans le périmètre de l’utilisateur et du Vault d’origine. Les évaluations disposant de données suffisantes combinent 50% catalogue et 50% tests synthétiques ; les limites générales restent visibles. Actualisez la comparaison après consultation des résultats. La limite globale est de 24 appels, chacun limité à 512 tokens de sortie ; la comparaison des trois stratégies effectue 17 appels. Ces tests conservent uniquement des traces de métadonnées. Annulez depuis Activité. Les modèles attribués ne changent pas.

Les propositions de conservation affichent les compétences réutilisables, les différences de couverture et de modèle avec les agents existants et les exécutions terminées. Terminer ne certifie pas tous les critères particuliers. Les instructions permanentes proviennent d’un modèle de compétences enregistrées sans copier la mission ; l’utilisateur peut les réviser. L’acceptation permet aussi d’ajouter le profil personnel à l’équipe. Une configuration équivalente existante évite une proposition en double. Le rejet empêche de répéter la même proposition.

Implémentation: `backend/services/agent_role_evaluations.py` · `backend/services/agent_team_retention.py` · `frontend/src/features/settings/AI/AgentEvaluationLab.tsx`

Pour résoudre une taille inconnue, sélectionnez **À vérifier** dans la colonne Paramètres. **Consulter la source officielle** recherche une correspondance de version exacte dans les fiches des fabricants pris en charge. Si la source est indisponible ou sans correspondance, la donnée reste à vérifier. Vous pouvez aussi enregistrer les milliards totaux et actifs, ou une absence de publication vérifiée, avec une source HTTPS et la confirmation explicite du modèle exact. Les données vérifiées manuellement conservent leur provenance et leur date ; ne pas trouver de chiffre ne prouve pas son absence de publication. Le serveur ne consulte pas les liens saisis.

Sélectionner un profil trie par adéquation estimée. Les candidats aux données insuffisantes apparaissent uniquement si Inclure les incomplets est activé ; la recherche et les autres filtres n’activent pas cette option. Comparer tous les candidats active explicitement les incomplets tout en conservant le profil et le volume de tokens. Aucun test n’est nécessaire pour choisir un modèle.

Les prix par fournisseur sont indépendants du prix du benchmark. Le fournisseur sélectionné détermine l’estimation mensuelle, les colonnes de prix d’entrée/sortie, le filtre de prix et le tri. Avec tous les fournisseurs, chaque paire distincte de fournisseur et tarif apparaît par coût mensuel croissant des tokens ; les coûts inconnus sont en dernier. Les routes de comparaison en cache sont actualisées avec le catalogue courant. Les tarifs absents et les anciens zéros non vérifiés sont inconnus, pas gratuits. Le coût local des tokens exclut matériel et énergie ; les estimations excluent frais fixes et taxes. La vitesse et l’adéquation restent des données générales du modèle.

La correspondance des modèles préserve la variante plus et ne supprime pas les suffixes de taille tels que mini ou small pour trouver une route fournisseur.

L’activation rejette les tarifs inconnus avant d’activer le fournisseur ou d’enregistrer le registre ; actualiser le catalogue peut résoudre les prix absents.


Le contexte et les capacités sont affichés par fournisseur, avec les modalités d’entrée et de sortie, les outils et le raisonnement. Les déclarations absentes restent inconnues, y compris les anciennes valeurs de contexte par défaut. Les filtres de fournisseur, le tri du contexte et les filtres combinés de prix, contexte et modes utilisent les données de l’offre ; une même offre doit satisfaire toutes les conditions. Le contexte est trié par fenêtre maximale connue du fournisseur sélectionné, les inconnus en dernier. Les benchmarks et les évaluations des rôles restent des éléments généraux du modèle.

La correspondance du registre utilise les routes exactes fournisseur/modèle, jamais des noms ou fragments. Le filtre d’activation et les alias respectent le fournisseur sélectionné. Les filtres Directeur et Polyvalent excluent les routes déclarant ne pas prendre en charge les outils. L’activation conserve chaque offre fournisseur/modèle et vérifie la route sélectionnée. Les modifications sont enregistrées en série et relisent le registre persistant avant l’enregistrement, préservant les changements intermédiaires de modèles et de budget. La restauration des métriques en cache recalcule les évaluations des rôles avec les données restaurées.

Les enregistrements de la comparaison incluent une révision optimiste du registre : un enregistrement obsolète reçoit HTTP 409 au lieu d’écraser les changements d’une autre fenêtre. Actualiser contourne les caches des benchmarks et des fournisseurs, en conservant la provenance de secours en cas d’échec. Les variantes partageant une route exécutable sont des vues informatives d’une offre unique : activation et alias concernent l’offre partagée, et le formulaire précise qu’il ne configure pas le raisonnement ni ne reproduit les conditions des évaluations. Sans score signifie qu’aucun rôle n’a de score numérique ; limites et scores insuffisants ont des libellés distincts. L’aperçu compact montre le contexte maximal et le prix minimal de chaque colonne, conformément au tri. Les en-têtes exposent aria-sort, le nombre filtré est annoncé et l’inspection des paramètres remplit les données existantes sans signaler un enregistrement.


## Configuration des assistants et participation à l’équipe

Chaque profil possède une seule fiche toujours visible avec sa configuration, le choix explicite du principal et sa participation à l’équipe. Le principal coordonne ; les autres profils reçoivent des tâches, demandent de l’aide, combinent les deux fonctions ou travaillent seuls. Changer le principal transfère l’état de l’équipe et retire le nouveau principal des attributions d’exécution. Cela ne crée aucun agent et ne réactive pas une collaboration désactivée.

Les sélections complètes de participation, d’attributions et de permissions temporaires sont enregistrées automatiquement. Les changements incomplets restent dans le formulaire, indiquent ce qui manque et ne remplacent pas la dernière configuration complète. Retirer le dernier destinataire désactive la collaboration et les permissions de demander de l’aide. Les interrupteurs nommés permettent plusieurs sélections de modèles, compétences et destinataires ; les listes vides expliquent comment en ajouter. La coordination n’est ajoutée qu’en activant l’équipe. La modification d’un profil incorpore l’état récent de l’équipe pour préserver les changements simultanés de participation.

La zone de lecture des paramètres accepte le focus du clavier. Les touches de défilement fonctionnent depuis le texte et les interrupteurs individuels ; les champs éditables, listes et contrôles composites conservent leurs interactions.

## Recommandations de modèles et cycle de vie des plugins

Chaque fiche visible recommande un rôle de modèle selon le principal, les opérations du plugin, les compétences connues et leurs copies, les spécialités et les routes. Le rôle le plus exigeant l’emporte ; les tâches inconnues reçoivent une orientation Polyvalent. Il s’agit d’un conseil, pas d’un score du modèle ni d’un changement de route ou de permissions.

Après un changement de plugin, les caches de configuration sont invalidés et le chat et le formulaire sont notifiés. Seuls les champs de cycle de vie et les nouveaux profils sont fusionnés, en préservant les modifications locales. Les profils suspendus sont masqués et ne peuvent pas exécuter de tâches ; ils sont retirés des destinataires et routes actifs. La collaboration s’arrête si le principal ou le dernier destinataire est suspendu. Le principal n’est pas remplacé automatiquement. Les réponses tardives après fermeture des paramètres ou changement de vault sont ignorées.

## Niveau de raisonnement

Les profils enregistrent `reasoning_effort` facultatif. L’éditeur consulte les niveaux de chaque modèle OpenAI ou OpenRouter via `GET /api/ai/model-reasoning`. Avec OpenAI en accès direct, GPT-6.1 Sol et GPT-6.2 Sol prennent en charge `low`, `medium`, `high`, `xhigh` et `max`. Lorsqu’un niveau est choisi, Gnosi le transmet à l’API Responses avec `store=false`.

Chez OpenRouter, des métadonnées absentes ne proposent aucun choix, null explicite accepte les niveaux de la passerelle et le raisonnement obligatoire exclut `none`. Le cache est conservé hors du vault, avec une valeur vérifiée de Luna pour une première utilisation hors ligne. L’enregistrement refuse les choix incompatibles. Les fabriques du modèle par défaut et du workflow transmettent le niveau uniquement si le fournisseur et le modèle correspondent au profil. Le raisonnement explicite OpenRouter et le raisonnement par défaut de Luna utilisent Responses sans état, `store=false`, l’historique complet et le raisonnement chiffré entre appels d’outils. Les valeurs par défaut des autres modèles restent inchangées.

## Aide facultative de l’équipe

La permission de collaboration n’intercepte plus tous les flux. Le modèle du profil sélectionné, y compris son niveau de raisonnement, est résolu en premier ; `request_team_help` devient ensuite un appel de contrôle facultatif dans le chat et les opérations structurées. Les outils natifs et le transport JSON validé partagent le même contrat. Le travail courant n’ajoute aucun appel de routage. La délégation doit être le seul appel et précéder toute exécution d’outil ; la correction de format ne peut pas demander d’aide. Le coordinateur conserve la demande du tour actuel, les configurations figées, les confirmations, l’annulation et le plafond global d’appels. Les exécutants ne peuvent pas enchaîner les délégations ni renvoyer la tâche au demandeur. Le catalogue du plan comprend les spécialités des membres. La correction et la reprise utilisent l’équipe seulement si une demande d’aide ou un plan est enregistré ; sinon elles conservent l’assistant initial. La migration n’active aucune permission d’équipe.

Les métadonnées de raisonnement en lecture seule se trouvent dans `backend/domains/configuration/ai/model_metadata_routes.py` ; le routeur des réglages IA les inclut sous `/api/ai/model-reasoning`, avec le même contrat public. Cette séparation respecte la limite de taille des fichiers du projet.

## Progression des ressources en arrière-plan

Fermer la boîte de dialogue laisse une carte compacte et non modale dans le coin inférieur droit. Elle affiche le titre, la phase, les fragments et la progression disponible, et permet de rouvrir les détails sans lancer une autre tâche. Le magasin global conserve les démarrages en attente et les requêtes de suivi sans chevauchement, depuis une ligne de tableau ou une ressource ouverte, même lors de la navigation. Les résultats terminés ou interrompus restent visibles jusqu’à leur fermeture ; réessayer reprend le travail enregistré. Le suivi se réinitialise lors d’un changement de Vault ou de compte et ignore les réponses obsolètes. Cet état de session de l’interface ne persiste pas lors du rechargement de l’application.

## Format des opérations structurées

Les opérations structurées OpenRouter transmettent leur contrat de sortie au fournisseur, en mode schéma strict pour les contrats détaillés et en mode objet JSON pour les objets génériques. Le routage exige la prise en charge des paramètres et conserve les préférences du fournisseur et le raisonnement. Les outils natifs facultatifs utilisent des contrats de fonction stricts ; les outils JSON de remplacement contraignent leur enveloppe et valident localement la réponse extraite. OpenAI direct reçoit aussi le schéma de sortie complet, sans paramètres de routage OpenRouter, avec Chat Completions et Responses. Les contrats dynamiques utilisent le mode objet JSON ; la validation locale reste obligatoire pour tous les fournisseurs. Les autres fournisseurs conservent la validation locale. La lecture dirigée des sources transmet son schéma d’actions, avec le type explicite de l’action.

L’acceptation de la requête par le fournisseur ne prouve pas sa conformité : les validations locales du schéma et du contenu restent obligatoires, avec la tentative de réparation limitée existante. Un objet ou une liste JSON complet suivi uniquement d’un délimiteur final répété peut être récupéré sans modifier aucun champ ; les valeurs supplémentaires, la prose, les fermetures incohérentes et le contenu incomplet sont rejetés. La vérification des citations, la couverture des sources et la validation des notes sont conservées. La validité structurelle ne garantit ni l’exactitude factuelle ni une rédaction identique entre les exécutions.

Si le planificateur d’une équipe facultative refuse le contexte avant tout appel au modèle ou toute tâche, l’opération structurée peut continuer avec le modèle initial dans les mêmes limites de temps et d’appels. La requête complète et la réponse à la demande d’aide sont conservées ; le transfert refusé reste traçable et ne redirige pas la reprise vers la phase échouée de l’équipe. Les erreurs de permissions, les annulations et les erreurs survenant après la création d’un plan arrêtent toujours l’exécution. La reprise du traitement interrompu depuis la barre de la page utilise la progression sauvegardée, y compris après un redémarrage de l’application, sans imposer une nouvelle exécution.

La planification et la replanification des équipes valident les exécutants, l’ordre des dépendances et la tâche de résultat avant de terminer la phase ou de lancer les tâches. Les erreurs de cohérence entrent dans le processus habituel de réparation, avec au maximum deux appels de planification dans le budget total existant. Une seconde réponse invalide fait échouer la phase sans exécuter ses tâches. Les plans terminés récupérés du cache sont également validés avant réutilisation.

La lecture dirigée contraint les champs de chaque action, y compris les notes, la couverture et les citations. Elle valide les références à la source, la couverture complète et les citations exactes avant d’accepter ou de mettre en cache une action, afin que la réparation limitée conserve ensemble les preuves originales et la réponse rejetée. La validation préalable ne modifie pas l’état de lecture. Chaque étape contient les identifiants exacts des fragments et le nombre de passages principaux ; une identité d’étape empêche de réutiliser une réponse identique entre des itérations différentes.

Les phases de l’équipe héritent du délai d’attente de l’opération principale tout en restant limitées par son échéance existante. Une réparation déléguée reçoit l’entrée et les données originales avec la réponse rejetée et l’erreur de validation, afin de vérifier les preuves en corrigeant la réponse.

La validation de lecture signale ensemble les erreurs indépendantes de couverture et de citation, en indiquant la position des notes et citations sans reproduire le texte source. La seule tentative de réparation autorisée peut ainsi corriger toutes les incohérences connues à partir des preuves originales, au lieu de découvrir uniquement l’erreur suivante après chaque tentative. Les plans invalides ne font pas avancer l’état de lecture.

Les réparations de références de la lecture dirigée renvoient des modifications limitées par un schéma pour les notes rejetées et la couverture. La demande originale, la mémoire globale, les notes concernées et les passages originaux de référence restent disponibles. Seuls les champs de référence énumérés peuvent changer ; les titres, corps, ordre et champs non concernés des notes sont copiés sans modification depuis le brouillon. Les chemins dupliqués, absents ou non autorisés sont rejetés localement. Le profil original effectue cette réparation dans la limite de trois appels au modèle par étape de lecture et son échéance initiale, sans délégation supplémentaire. L’action reconstruite doit respecter le schéma original et la validation complète des preuves avant toute mise en cache ou sauvegarde.

Avant tout début de délégation, les demandes d’aide invalides ou répétées d’une opération structurée sont rejetées ensemble. Les appels sont enregistrés comme non exécutés, et l’assistant initial peut répondre directement avec la demande complète dans les limites de correction et de temps existantes. Aucune mission ni aucun appel combiné à un outil ne sont exécutés. Chaque étape de lecture indique également si chaque fragment répertorié a été lu et si son plan a été enregistré, y compris après une reprise, afin que les totaux ne masquent pas les plans encore en attente.

La lecture de sources longues conserve le délai étendu mais borné lors du choix des actions suivantes, de la révision des plans récupérés et de la reprise, même si la demande actuelle est courte. La taille de la source détermine le temps disponible ; les limites de contexte, le budget fini de nouvelles tentatives, l’annulation et la validation restent inchangés.

Chaque étape de lecture dirigée expose les indicateurs de révision et le nombre de notes des plans enregistrés, ainsi que l’action et le fragment ayant produit le dernier résultat. Ces faits de progression enregistrés prévalent sur les affirmations contradictoires de la mémoire de travail du modèle ; la mémoire reste intacte et indique son étape d’enregistrement lorsqu’elle est disponible. L’indicateur de révision consigne la déclaration du lecteur, sans garantir la justesse sémantique. Les anciens points de reprise restent compatibles. Chaque étape autorise au maximum trois appels au modèle pour qu’une correction de syntaxe JSON puisse être suivie d’une seule réparation des références, sans prolonger le délai de l’opération ni autoriser une nouvelle délégation. Si cette réparation échoue, elle peut utiliser l’appel restant avec le même contrat immuable de modifications et la même échéance ; leur épuisement arrête l’étape sans enregistrer le plan invalide.

Les règles des propriétés des notes de lecture restent dans la configuration du plugin Cerveau : copier un champ de la ressource, utiliser une valeur fixe, déduire avec l’IA ou laisser vide. La skill classe chaque note uniquement parmi les étiquettes existantes fournies. Chaque champ configuré pour l’IA figure explicitement dans le schéma de réponse et doit apparaître dans chaque note ; les deux parcours de lecture rejettent les omissions, les champs inconnus, les valeurs inventées et plusieurs valeurs dans un champ à valeur unique avant l’enregistrement. Une liste explicitement vide reste valide lorsque les preuves ne justifient aucune catégorie. L’application résout les étiquettes et applique les règles de copie et de valeur fixe. Installer cette correction ne reclasse pas les notes existantes. Les Tags configurés ignorent l’ancienne liste d’étiquettes libres, y compris lorsque la classification s’abstient explicitement ou que la valeur copiée de la ressource est vide.

## Inventaires exacts, essais vérifiables et résultats d’erreur

Les prédicats exacts des champs conservent la valeur demandée dans `property_filters` ; les mots de la commande ne servent pas de recherche en texte libre. Les relations sont résolues dans les tables de destination autorisées par ID ou titre exact unique. Les titres ambigus, destinations inaccessibles et inventaires incomplets ne peuvent pas produire une modification partielle avec `bulk_update_rows`. Les affectations valident la définition réelle du champ et les options permises, en conservant le zéro numérique et le booléen faux. Cette voie conserve les contrôles habituels de confirmation et de permissions.

Les essais d’apprentissage conservent le critère original et son ordre. Chaque extrait retourné doit figurer dans l’entrée ou la sortie fournies ; les contrôles mal formés et les extraits inventés sont rejetés. Les données manquantes pour l’essai restent visibles à côté du résultat. Ces contrôles attestent la provenance des extraits et la validité du contrat, sans prouver que le jugement du modèle est correct.

Les erreurs traduites du chat conservent un code stable et `content_language` ; les détails privés des exceptions ne sont pas présentés comme une réponse. Un service indisponible avant le workflow se termine avec `has_response=false` et `message_count=0`. L’interface conserve la langue et le délai effectif du backend. La reprise reste une action manuelle explicite, sans nouvelle tentative automatique. Une seule tâche productrice possède la source pendant tout son cycle afin de conserver le contexte d’exécution et le nettoyage d’annulation pendant les heartbeats.
La configuration affiche une seule personnalisation actuelle par compétence originale, choisie selon la modification la plus récente du paquet. Les modifications sont enregistrées dans le même paquet ; créer une seconde personnalisation de la même source renvoie un conflit au lieu de la dupliquer. Restaurer l’original demande confirmation avant de remplacer instructions, outils et activation ; la même compétence personnelle est mise à jour et ses affectations sont conservées.

## Consommation multifournisseur et dépenses du mois en cours

Configuration → Plugins → IA → Consommation affiche uniquement l'utilisation de Gnosi avec tous les fournisseurs configurés et sélectionne initialement les sept derniers jours. Les périodes, regroupements et filtres couvrent fournisseur, modèle, agent, activité, origine et profil de modèle. Graphiques, totaux, requêtes paginées et export CSV partagent les filtres. L'identité d'un modèle comprend le fournisseur et son identifiant ; le total d'un agent additionne ses appels entre les routes.

`backend/services/ai_usage_ledger.py` stocke les métadonnées des requêtes dans SQLite sans prompts ni réponses. `backend/services/ai_usage_transport.py` capture la consommation avant la validation ou la transformation des réponses dans les transports SDK, callbacks et streaming. Chaque appel conserve la route réelle, l'attribution, les tokens, la durée, l'état et les tarifs du moment ; les changements ultérieurs de configuration ne réécrivent pas les coûts historiques. Le coût communiqué par le fournisseur est prioritaire, y compris un zéro explicite ; à défaut, le tarif de la route sert à estimer le coût. Les tarifs inconnus restent inconnus et les modèles locaux ont un coût monétaire de tokens nul. Les identifiants d'appel empêchent les doublons, y compris les tentatives échouées et les flux avec consommation partielle.

`backend/services/ai_usage_dashboard.py` fournit `/api/ai/usage/dashboard`, `/api/ai/usage/requests` et `/api/ai/usage/export` avec les permissions existantes de l'espace de travail. Les montants décimaux en USD sont convertis dans la devise de Settings avec la provenance du taux de change. La consommation inconnue, partielle et estimée se distingue de zéro et des erreurs de chargement. Les anciens totaux mensuels JSON sont sauvegardés et importés une fois, en conservant fournisseur, modèle et montant sans inventer de dates de requêtes ni d'agents. Ils apparaissent uniquement dans les périodes couvrant leur mois complet ; le détail des requêtes commence à l'activation du registre.

Le contrôle des dépenses du mois en cours utilise le même registre et additionne tous les fournisseurs indépendamment des dates et filtres du dashboard. Il affiche le plafond configuré, le montant consommé et le budget restant dans la devise de Settings. Un plafond nul ou vide signifie sans limite. Les contrôles des agents et équipes refusent les nouveaux appels au plafond uniquement lorsque le blocage est activé. Lorsque le blocage est désactivé, les modèles payants et les requêtes facultatives de sélection de modèle restent admissibles au-delà du plafond. Les routes automatiques, adaptatives, résilientes et manuelles partagent cette politique ; un plafond nul ou absent ne bloque aucun sélecteur. La disponibilité, les quotas de tokens, les limites de contexte et les budgets individuels de lecture restent applicables. `backend/tests/test_ai_consumption.py` couvre la séparation des fournisseurs, la qualité des coûts, le streaming, l'idempotence, la migration, la devise et la cohérence du mois en cours avec les filtres ; les tests des agents et équipes couvrent le blocage activé et désactivé.


Les filtres d’égalité entre guillemets préservent le titre littéral de la ressource en catalan, espagnol, anglais et français, y compris `donde` et `où`. Les affectations explicites comme `set estat to "En revisió"` ou `définis estat sur "En revisió"` utilisent l’inventaire complet vérifié et exigent une confirmation avant toute écriture. Les instructions négatives ou explicatives n’autorisent aucune modification. Ces flux déterministes ne valident pas l’aptitude du modèle.

Une demande explicite de ne pas utiliser d’outils est appliquée au tour actuel en catalan, espagnol, anglais et français. Elle retire les lectures de contexte obligatoires, les outils d’écriture autorisés et l’aide de l’équipe du plan effectif et des outils du modèle, y compris pour les profils dirigés. Le contenu cité n’impose pas cette restriction. Les réponses du modèle nécessitent toujours une vérification factuelle indépendante.

Les demandes pour lister les propriétés ou les champs d’une table consultent son schéma autorisé, avec types, options et relations, sans rechercher des enregistrements. Les tables vides sont également prises en charge.

## Lecture des livres avec limites et réparation des références

La lecture dirigée limite chaque fragment de travail à 4 096 tokens estimés. Le budget d’entrée inclut l’enveloppe de l’opération, le schéma de sortie répété, les messages sérialisés et les instructions système. La limite d’actions par défaut augmente jusqu’à au moins quatre actions par fragment plus seize ; les limites explicites inférieures sont conservées. La division préserve tous les passages originaux, le contexte voisin, la recherche et le rappel entre fragments, ainsi que la mémoire globale enregistrée du lecteur.

Chaque `knowledge.process-source.phase` renvoie une action avec son exécutant fixé. L’application valide, exécute et enregistre cette action avant d’en demander une autre. Cette opération ne propose pas l’outil d’aide d’équipe et n’augmente pas la limite d’appels pour les équipes ; les autres opérations conservent la coordination facultative et toutes maintiennent les autorisations, la validation des preuves et les traces centralisées.

La réparation des références associe chaque chemin autorisé au schéma de son champ : identifiant de source, citations ou couverture. La validation locale impose la même association lorsque les grandes énumérations de chemins sont omises. Les modifications invalides peuvent être redemandées dans la limite existante de trois appels au modèle et de l’échéance initiale, en conservant le brouillon, les preuves et les chemins autorisés. Les titres, corps, ordre et champs non concernés restent inchangés. Seule une action respectant le schéma original et toute la validation des preuves peut augmenter le nombre de plans enregistrés ; les points de reprise compatibles préservent les plans terminés et la mémoire de lecture.

L’application livre automatiquement le prochain original non traité, supprimant un appel au modèle qui servait uniquement à demander sa lecture. Les actions explicites de lecture, recherche, rappel et index restent disponibles. Chaque requête contient au maximum huit entrées proches de l’index, avec leur position et le total ; l’action d’index récupère d’autres plages. Le schéma d’actions n’est pas répété comme un second contrat de sortie dans la requête de lecture.

Chaque plan enregistré contient une mémoire globale mise à jour et bornée, couvrant l’argument accumulé, ses nuances, contradictions et liens entre fragments. La mémoire et les plans avancent uniquement après validation du schéma et des preuves. Les anciens points de reprise contenant des plans mais une mémoire vide reconstruisent la synthèse à partir de toutes les notes enregistrées, par groupes bornés, avant de continuer ; les notes originales restent intactes. La reprise depuis la ligne du tableau envoie force=false pour les tâches interrompues, et une date de traitement antérieure ne bloque pas la récupération du point de reprise. Le retraitement explicite d’une tâche terminée utilise toujours force=true.

Lors de la reprise, les points interrompus antérieurs de la même ressource sont comparés à l’identité exacte des sources et de l’exécuteur et le jeu de plans compatible le plus avancé est retenu. Un redémarrage explicite crée une limite de lignée que les reprises suivantes ne peuvent franchir.

La reconstruction de mémoire globale ancienne utilise le budget de mémoire globale (au plus 8 000 tokens estimés et un huitième du contexte d’entrée), plutôt que le budget plus court du résumé d’un passage. La demande de synthèse et la validation utilisent les mêmes unités de tokens estimés.

Chaque opération de lecture dirigée réserve au plus 16 384 tokens de sortie pour son unique résultat limité, y compris les réparations de format et de preuves. Les autres opérations conservent les réglages du fournisseur. Cela évite de réserver les 65 536 tokens par défaut pour chaque passage ou synthèse de mémoire, sans changer l’identité du point de reprise.

Le suivi OpenRouter conserve séparément l’identifiant de génération et l’estimation initiale. Lorsque le transport omet le coût facturé, une requête GET limitée de métadonnées en arrière-plan récupère total_cost et actualise la même ligne comme reported, sans ajouter d’appels ni de compteurs de tokens. Les montants absents, invalides ou indisponibles gardent leur étiquette estimée ou inconnue ; un échec de consultation ne fabrique pas un coût nul et n’interrompt pas le modèle. Le tableau de consommation, le budget et le CSV lisent le montant rapproché.

La lecture dirigée accepte `plan.memory_updates` avec des modifications exactes `old`/`new`, comme alternative compatible au renvoi complet de `plan.memory`. Un `old` vide ajoute du texte ; une autre ancre doit correspondre exactement une fois. La mémoire non mentionnée est conservée localement. Les modifications sont atomiques : ancres absentes ou ambiguës, mémoire vide, limites de contexte ou citations/couverture invalides empêchent la sauvegarde du plan et la progression. Chaque étape reçoit toujours la mémoire globale complète. Les requêtes ne répètent plus les descriptions des actions déjà présentes dans le schéma. Les checkpoints et plans précédents conservent leur identité et leur contenu.


Par défaut, le traitement d’un livre a un plafond cumulé de 5 USD. La fenêtre de confirmation accepte un montant inférieur. Les appels de lecture, les corrections, les lots de révision et la synthèse partagent ce plafond. Gnosi réserve le coût maximal estimé avant chaque appel. Les frais confirmés par le fournisseur (`reported` ou `local`) soldent les réservations ; pour les fournisseurs directs (hors OpenRouter), les appels terminés avec tarif estimé affinent la réservation retenue jusqu’à `reservation_bound_usd` ou `cost * 1.10` tout en conservant `reported_usd` non soldé tant qu’aucune facture faisant foi n’est disponible. Un nouveau traitement de la même ressource dans le même coffre tient compte des frais enregistrés lors des tentatives précédentes. Un livre dont les frais dépassent déjà le plafond reste en attente et conserve le travail enregistré.

Le réviseur peut corriger jusqu’à quatre passages en un appel. Gnosi vérifie chaque décision dans le passage source et enregistre les corrections acceptées. Les passages dont la révision reste ouverte sont examinés individuellement avant la synthèse. Si une note proposée ne cite pas son propre passage, le réviseur peut corriger cette note et conserver les autres modifications. Si un doute de transcription peut être localisé sans ambiguïté dans le PDF, le réviseur peut consulter une image de cet extrait. À la reprise, Gnosi réutilise les réponses validées et conserve les questions en suspens. Pour un PDF, un réviseur qui accepte les images peut consulter les paragraphes originaux et les deux côtés d’un saut de page cité dès la première demande de correction. Si la réponse est interrompue, Gnosi vérifie chaque décision complète, conserve les questions en suspens et réduit la taille du lot suivant. Lorsqu’une objection enregistrée désigne un passage original ou une citation par son numéro, Gnosi conserve la numérotation initiale et la relie aux sources disponibles dans la requête suivante. Les références ambiguës restent sans correspondance. Lors de la révision d’un seul passage avec l’image du PDF, le réviseur peut désigner une longue citation par sa source et ses premiers et derniers mots. Gnosi en restitue le texte exact et vérifie la citation avant de l’accepter. Lors de la reprise, le résultat enregistré doit correspondre au même extrait du PDF.

Gnosi situe le surlignage à partir du texte normalisé de la page PDF entière. Si deux occurrences d’une citation ne diffèrent que par un trait d’union conditionnel, le passage qui les entoure doit permettre d’en distinguer une. Lorsque le décodeur renvoie un caractère inconnu, une extraction indépendante doit confirmer sa restitution avant que Gnosi place le surlignage. Pour retrouver une citation répétée, le numéro du paragraphe enregistré et son texte intégral doivent correspondre à l’extraction. Gnosi peut alors utiliser un contexte unique si sa position concorde avec le texte natif depuis le début ou jusqu’à la fin de la page. Lorsqu’une citation contient un trait d’union conditionnel, Gnosi vérifie sa position dans le paragraphe original et les caractères natifs du PDF.

Avec l’accord du propriétaire, un opérateur local peut accorder une exception à un livre dont le traitement a déjà commencé. La commande `python -m backend.services.reading_budget_grant --source-table TABLE --resource BOOK --expected-job JOB --total-usd TOTAL --additional-usd EXTRA` fixe un plafond cumulé et un plafond pour les nouveaux appels. Le registre conserve les identifiants des appels antérieurs. La reprise, le règlement d’une ancienne réservation ou la répétition de la commande préserve le plafond supplémentaire initial. Une augmentation autorisée ultérieurement utilise `--previous-total-usd OLD` à la place de `--additional-usd EXTRA`. Gnosi ajoute uniquement la différence entre les plafonds et conserve les réservations antérieures.

Le réviseur reçoit jusqu’à huit passages sélectionnés par lot. Chaque passage conserve son original, ses sources complémentaires, les notes provisoires, la justification de sa couverture et les citations. Pour chaque décision, le réviseur explique son appréciation et cite le passage principal. Les omissions, les doutes sur l’attribution et les citations invérifiables font l’objet d’une révision individuelle ; les artefacts d’OCR/transcription, l’absence de fac-similé ou les extraits incomplets de la source sont signalés dans `assessment` (et marqués `source_limitation` lors de la résolution d’anomalies antérieures) plutôt que répétés dans `unresolved_issues` lorsque les notes reflètent et citent fidèlement le texte fourni, préservant ainsi les clés de cache des `independent_reviews` déjà acceptés. Pendant la révision indépendante des passages, la progression de `reviewing` avance de `73%` à `83%` au fil de la boucle. Lorsqu’un traitement s’arrête sur `PendingPassagesRemaining`, `backend/services/llm_wiki.py` relance automatiquement jusqu’à `MAX_PENDING_PASSAGE_RETRIES` (10) passes supplémentaires dans le même traitement tant que le nombre en attente diminue strictement et que le budget le permet ; si une passe ne progresse pas, le traitement se met en pause en `partial`. Dans `backend/domains/llm_wiki/passage_repair.py`, les instructions de correction demandent au réviseur de n’indiquer que les thèses substantives retenues ou les motifs fondés sur la source, sans mention de coupure ou de troncature déclenchant `validate_boundary_coverage`, et les rejets mécaniques de citation ou de format tentent d’abord une réparation par le lecteur avant d’escalader au réviseur. Le budget de pré-vérification s’adapte à la profondeur de lecture sans plafond fixe en USD, et la lecture en binôme active le cache automatique de préfixe avec une capacité de fragment doublée et un échantillonnage de révision proportionnel à la profondeur. Gnosi enregistre les décisions validées. Le livre reste en attente jusqu’à la résolution de toutes les anomalies et à l’achèvement de la synthèse. Lors d’une première lecture, le lecteur peut aussi choisir des citations plus courtes que Gnosi a localisées sur la page du PDF.

Si des réserves subsistent sur un brouillon enregistré, le spécialiste peut rédiger la correction dans la langue demandée. Gnosi vérifie les citations, la conservation des éléments de preuve et les propriétés, puis enregistre la proposition. Une seconde lecture confronte cette version précise aux originaux. Chaque réserve exige de désigner les mots concernés et une citation de la note. Les limites de la source figurent dans la couverture et les avertissements. Tout défaut restant maintient le passage en attente. Une proposition déjà payée peut être réutilisée pour le même contexte autorisé, les mêmes originaux et les mêmes réserves. Les deux opérations partagent le budget du livre.

Si la révision d’un passage dépasse le solde disponible, Gnosi attend la fin des requêtes en cours puis examine les autres passages en attente un par un. Chaque nouvel appel nécessite une réservation sur le même budget du livre. Les passages en attente peuvent être repris ultérieurement.

Le plafond du livre compte aussi la consommation du fournisseur via une clé personnelle OpenRouter, y compris les crédits promotionnels, en plus des frais OpenRouter. Si le financement de la génération ou sa consommation en amont reste inconnu, la réservation est conservée jusqu’à confirmation par les métadonnées de la génération correspondante. Le registre du portefeuille OpenRouter conserve séparément ses propres frais.

Un contrôle préalable en lecture seule estime le traitement complet : passages originaux, instructions et schémas répétés, mémoire globale, reconstruction de mémoire ancienne, notes, révision finale et marge bornée de correction. Il affiche la route choisie, le nombre exact de plans compatibles, les appels prévus et les bornes conservatrices de tokens. L’estimation n’est pas une facture fixe : recherches supplémentaires, notes plus longues ou changements de tarif peuvent affecter la consommation. Une demande avec l’identifiant d’estimation revérifie source, exécution, prix, taille des lots et progression ; une estimation périmée ne démarre pas de traitement payant.

La livraison automatique groupe jusqu’à quatre fragments existants, réduisant les appels répétés sans changer leur identité. La limite de contexte peut réduire le lot. Chaque lot renvoie un plan distinct par fragment et une mise à jour de mémoire globale. Identifiants, classification, couverture complète et citations littérales sont validés avant tout enregistrement. La correction des références ne modifie que les champs permis du plan défaillant ; les autres plans et tous les corps de notes restent intacts. Lecture individuelle, recherche et récupération des plans restent disponibles. La régression hors ligne de 191 fragments reprend 166 plans originaux avec sept lots et une action finale, préservant les originaux ; elle ne démontre ni la qualité sémantique ni la facturation réelle d’un livre.


Le contrôle préalable indique également les fragments enregistrés incompatibles avec la source ou les réglages actuels. Les deux dialogues et les demandes avec identifiant d’estimation bloquent cette reprise, conservant les checkpoints au lieu de payer silencieusement une nouvelle lecture. Un nouveau traitement explicite reste distinct de la reprise.

## Tests des fonctions du bot et preuves réutilisables

Le sélecteur déduit les fonctions des compétences affectées et obligatoires, de leur ascendance canonique, des opérations et des routes explicites de l’équipe. Les compétences personnelles inconnues restent non classées. La vue de décision lit les résultats enregistrés sans appel au fournisseur ; capacités et tarifs de l’offre exacte et seuils modifiables du catalogue restent des exigences. Les exemples vérifiés et évalués sont prioritaires, puis le coût. Les scores du catalogue sont des références générales, pas des mesures de réussite de la tâche.

Les candidats inactifs proposent Configurer pour tester, qui ouvre la configuration de leur offre exacte. Après activation, le panneau de tests s’ouvre automatiquement avec les étapes pour vérifier le plafond de dépense et autoriser les appels. Les candidats actifs proposent Tester le modèle. Ouvrir le panneau ou activer le modèle ne lance pas les exemples et ne l’affecte pas au bot. La suite par défaut contient des cas originaux pour les douze fonctions : lots de courriels, extraction de factures, essai avec changement de thèse et preuves contradictoires, recherche de passages, diagnostic de code, planification des dépendances, analyse fondée, traduction avec éléments protégés, rédaction, modifications de calendrier, sélection bibliographique et synthèse de réunions. Source, tâche et données attendues sont consultables avant toute dépense. Ce sont des cas représentatifs rédigés pour le test, sans documents personnels ni exécution du bot en production. La suite basique antérieure reste accessible par API. Aucune suite n’exécute d’outils métier ou de code arbitraire généré et ne valide la compréhension d’un livre entier.

Une autorisation explicite et un budget positif sont requis (0,05 USD par défaut, convertis dans la devise configurée ; maximum 1 USD). L’aperçu réserve un maximum prudent pour les cas manquants. Les exemples utilisent le raisonnement par défaut et au plus 1024 tokens de sortie ; les tests basiques conservent 512. Transport audité, réservations durables et absence de nouvelles tentatives automatiques du SDK sont maintenus. Chaque cas enregistre résultat, verdict automatique, date originale, durée et coût déclaré, estimé ou inconnu. Erreurs de transport, annulation, frais inconnus et sortie tronquée arrêtent les appels suivants sans assimiler un résultat non concluant à une mauvaise qualité.

Les contrôles automatiques vérifient données et structure, sans évaluer la qualité du texte. Les résultats ouverts exigent une acceptation ou un rejet humain après examen de fidélité, couverture, clarté et utilité par rapport à la source. Commentaires et dates sont enregistrés dans le même rapport, sans appel au modèle. Une évaluation en attente ne compte pas comme preuve complète. Un rejet exclut l’offre pour les fonctions concernées. L’acceptation humaine ne peut annuler des erreurs factuelles. L’accès propriétaire ou administrateur est requis ; les preuves d’autres utilisateurs et les rapports en cours ne peuvent être modifiés.

La réutilisation exige les mêmes utilisateur, espace, vault, fournisseur/modèle exact, version de suite et mode d’inférence. La version comprend une empreinte des instructions, données attendues et exigences d’évaluation ; un jeu modifié ne peut emprunter d’anciennes preuves. Les résultats restent conservés et réutilisables sans répétition automatique de tests payants. Après 30 jours, les réussites ne donnent plus le statut actuel de vérification ni la priorité dans les recommandations ; ce seuil est indicatif et ne mesure pas la validité. Les dates originales sont conservées. Le fournisseur peut réviser silencieusement le modèle ; l’avertissement permet de décider un nouveau test explicite. Seuls les cas manquants s’exécutent sauf demande de répétition. Résultats et évaluations sont réutilisables entre bots aux fonctions communes. Tests et évaluations n’affectent ni n’activent de modèles. Les tests simultanés de la même offre sont rejetés.

```text
GET  /api/agent/runs/task-evaluation-suite
GET  /api/agent/runs/task-evaluations
POST /api/agent/runs/task-evaluations/preview
POST /api/agent/runs/task-evaluations
POST /api/agent/runs/task-evaluations/{report_id}/review
version: hash of work samples; bot_tasks_v1 for basic
mode: work_default_1024; diagnostic_default_512 for basic
request: agent_id, provider, model, tasks, budget_usd, authorize_model_calls, retest, suite
storage: agent_team_artifacts / task_evaluation
```


## Banque publique partagée d’exemples de travail

La banque réside dans `ismigar/ismigar.github.io`, sous `data/model-evaluations/`, et sera publiée à `https://gnosi.temenosismael.org/data/model-evaluations/index.json` après fusion de la PR du site. Elle commence vide. Gnosi la consulte sans identifiants, cookies, contexte privé ou appels aux modèles ; aucun envoi automatique ni intégration au Worker privé du growth-dashboard. L’app revalide la suite originale complète, les champs autorisés, hashes, paramètres bornés, dates et verdicts automatiques. Redirections HTTP et proxies d’environnement sont désactivés ; réponse et cache sont limités à 4 MB, les mises à jour sont espacées et une copie validée reste disponible hors ligne. Une banque invalide ou indisponible ne bloque pas les tests locaux.

La réutilisation compare modèle/fournisseur exacts, version de suite, mode, révisions du client et validateur, endpoint canonique, version du SDK LangChain OpenAI, raisonnement par défaut et plafond de sortie. Elle couvre initialement les endpoints standards OpenRouter, OpenAI, DeepSeek et Mistral ; endpoints personnalisés et anciennes exécutions sans paramètres enregistrés restent locaux. Le fournisseur désigne la passerelle configurée sans certifier cryptographiquement son déploiement interne. Chaque cas exige les dernières observations concordantes d’au moins deux personnes différentes de GitHub, évaluées via attestations de PR du dépôt. Les textes ouverts exigent également une évaluation humaine acceptée et l’approbation du mainteneur. Les répétitions d’un même compte ne sont pas indépendantes. Désaccords et incidents non concluants exigent un contrôle local sans exclusion automatique du modèle. Les preuves locales sont prioritaires. Provenance et nombre d’observations sont affichés ; réutilisation désactivable et répétition explicite disponibles. L’ancienneté est signalée sans expiration ; le cas représentatif est la plus ancienne des dernières observations participantes pour qu’une nouvelle contribution ne masque pas un appui ancien.

Le résumé distingue réussites automatiques, échecs et incidents non concluants et affiche source du coût et médiane/plage de coût et durée. Il ne remplace pas les tarifs actuels et ne valide ni quota utilisateur, compréhension d’un livre complet ou outils de production. Les copies partagées enregistrées sont confrontées à la banque actuelle et ne comptent pas comme nouvelles exécutions locales ; retrait ou perte de consensus invalide la réutilisation lorsque la banque actualisée arrive.

L’export est en lecture seule et limité au propriétaire/administrateur : inspecter les champs autorisés, télécharger localement puis décider de contribuer par PR. Seuls les nouveaux résultats d’exemples originaux avec paramètres enregistrés sont exportés. Identités de bot/exécution, chemins de vault, identifiants, notes d’évaluation, sources personnelles et cas réutilisés sont omis. Réponses publiques, modèle/fournisseur/réglages, dates, coûts et leur source, verdicts sont inclus ; l’interface exige inspection et explique leur caractère public après publication. Les mainteneurs associent la contribution à l’auteur de PR, évaluent les textes ouverts, exécutent le validateur portable et régénèrent l’index. L’app ne lance aucun modèle et ne publie rien extérieurement pendant l’export.

## Raisonnement de lecture limité et coûts des réponses tronquées

Les phases de lecture conservent leur plafond de sortie de 16 384 tokens. Quand le bot ne définit pas explicitement un niveau de raisonnement, elles demandent un effort faible uniquement si le modèle OpenRouter exact le déclare compatible. Les préférences explicites du profil ou du transport restent prioritaires ; les capacités inconnues et les autres fournisseurs restent inchangés. La requête conserve la route sélectionnée, le schéma de sortie et les exigences du fournisseur, et figure dans la trace. Aucun réglage enregistré du bot ne change et les plans de fragments validés restent valides. Cela réduit le risque de consacrer toute la sortie au raisonnement sans garantir la lecture complète dans le budget.

Si l’analyse d’une réponse structurée échoue à cause du plafond de sortie, la comptabilité lit la consommation dans la réponse contenue dans l’exception avant d’enregistrer l’appel échoué. Le coût communiqué solde la réservation de cet appel, raisonnement facturé compris ; un coût absent reste inconnu et réservé. Aucun nouvel essai caché ni aucune hausse du budget ne sont ajoutés. Le dialogue distingue l’épuisement par raisonnement d’une réponse tronquée, conserve la progression et propose des détails techniques repliables avec retour à la ligne. Les réservations historiques sans preuve de facturation ne sont pas libérées silencieusement.

## Réparation des références de tout le lot

Avant de valider les preuves, le lecteur peut restaurer une empreinte omise dans un identifiant de segment uniquement lorsque le préfixe exact d’origine et de séquence correspond sans ambiguïté aux segments fournis et déjà lus. Il ne devine pas les identifiants étrangers, ne remplace pas une empreinte erronée et ne modifie ni citations, ni texte des notes, ni classification, ni mémoire globale. Les références canoniques sont enregistrées avec le nombre de normalisations dans la trace. La couverture, la correspondance littérale des citations et l’attribution primaire restent contrôlées sans modification ; cette correction de transport préserve les identités des points de reprise existants.

Un lot recueille désormais les erreurs de références de tous les plans avant de demander leur réparation limitée. Le contrat de corrections désigne chaque plan et champ concerné ; la restauration locale impose les chemins autorisés et les types de chaque plan même lorsqu’une grammaire volumineuse du fournisseur omet les énumérations. Chaque plan rejeté inclut ses originaux primaires, même lorsque l’identifiant et la citation sont tous deux erronés. Les notes valides et la mémoire partagée restent immuables, et le lot est enregistré uniquement lorsque tous les plans sont validés. Les réparations conservent la limite de trois appels, le délai et le budget ; elles n’ajoutent ni redémarrage automatique ni tentatives illimitées. Le dialogue de la ressource résume le rejet des preuves dans la langue configurée et place les diagnostics dans les détails techniques dépliables.

Lorsqu’une action de lecture possède une structure complète mais contient des valeurs de classification invalides, le réparateur vérifie également les citations et la couverture au même passage. Une copie privée utilise des valeurs vides uniquement pour détecter d’autres erreurs ; elle n’est jamais enregistrée ni renvoyée. Un seul correctif doit fournir tous les champs de classification rejetés et les corrections de références. Les classifications valides, le texte et l’ordre des notes ainsi que la mémoire globale restent inchangés, et l’action restaurée complète passe les contrôles originaux du schéma et des preuves. Un JSON incomplet ou d’autres erreurs de structure utilisent toujours la réparation limitée de la réponse complète. Une correction de syntaxe suivie d’erreurs de classification et de citations peut ainsi tenir dans la même limite de trois appels, sans augmenter le délai ni le budget.

La même réparation limitée recueille également les mises à jour invalides ou mal placées de la mémoire globale. Un lot peut proposer des modifications de mémoire dans chaque plan alors que le contrat exige une seule mise à jour partagée ; ces modifications restent visibles dans le brouillon rejeté et nécessitent un correctif explicite de mémoire consolidée. Une copie privée conserve la mémoire actuelle uniquement pour détecter ensemble toutes les erreurs de classification, de couverture et de citations. Elle n’est jamais enregistrée. Le correctif restauré doit choisir une synthèse complète ou des modifications séquentielles exactes, jamais les deux ; les textes de remplacement absents ou ambigus restent des erreurs. Les autres notes et champs valides restent intacts. La limite d’appels, le budget, le délai et l’identité du point de reprise restent inchangés. Le dialogue traduit l’erreur de modification de mémoire et conserve le diagnostic dans les détails dépliables.


### Récupération limitée des lots et temps d’attente mesuré

Lorsque le fournisseur tronque un lot livré automatiquement après avoir émis des tokens de réponse, le lecteur divise par deux la livraison restante, au maximum de quatre à deux puis à un. L’épuisement uniquement dû au raisonnement, les lectures explicites, les preuves invalides et les erreurs de budget ne déclenchent pas cette récupération. Un échec sur un seul fragment arrête le traitement. Le maximum réduit est enregistré dans le checkpoint et respecté après un redémarrage, y compris à la reprise d’un échec antérieur pour limite de sortie. L’estimation préalable utilise et explique ce même maximum réduit. Chaque appel tenté continue de réserver sur le budget durable initial ; aucun plafond n’augmente. Les fragments immuables, citations exactes, plans enregistrés et mémoire globale sont conservés. La livraison par lots est adaptée sans changer les identités ni raccourcir les notes. Les tests locaux couvrent récupération, redémarrage, réduction manuelle, estimation sans plans enregistrés, préservation de toutes les preuves et arrêt budgétaire pendant la récupération ; ils ne prouvent pas qu’un livre réel sera terminé.

Les diagnostics de réparation structurée identifient le champ et la contrainte incorrects sans répéter tout le schéma JSON ni le document rejeté dans le diagnostic. Pour les actions du lecteur, les arguments de l’action choisie sont validés, évitant un message trompeur issu d’une autre alternative. Les instructions de livraison automatique distinguent explicitement les passages déjà fournis des lectures suivantes. La validation, les contrôles de preuves et la limite de réparations sont conservés.

Les recommandations affichent le temps récent mesuré des exemples et, pour les tâches de livre, les durées et échecs disponibles des étapes de lecture réelle sur la même route fournisseur/modèle. Le temps par étape inclut les corrections, ne mélange pas les traitements parents ou d’autres opérations et n’est pas extrapolé à la durée du livre car lots et contextes varient. Seule l’activité récente renvoyée par l’API est représentée. Parmi les candidats ayant réussi tous les tests des tâches choisies, l’option équilibrée minimise le coût estimé multiplié par le temps moyen d’exemple uniquement si tous les candidats vérifiés disposent de mesures positives et récentes pour le même jeu actuel, mode et cas demandés. Sinon, elle conserve l’ordre par coût et indique les mesures absentes. L’option la moins chère reste classée par coût. Les anciennes preuves de qualité restent réutilisables, mais ne constituent pas des mesures actuelles de vitesse. Les mesures sont indicatives et peuvent provenir d’exemples partagés ; les charges de travail et du fournisseur peuvent varier.

## Lecture des sources dirigée par l’application

Pour mettre à jour le total des jetons et des appels au modèle d’une tâche de lecture, `agent_execution_store.aggregate` parcourt l’index des relations parent-enfant et recherche chaque descendant par sa clé primaire. Cette méthode évite de parcourir tout l’historique pendant le verrouillage en écriture de SQLite. La transaction ne compte que les phases du même utilisateur, du même espace de travail et du même Vault. Elle exclut les totaux de la tâche principale et des tâches imbriquées pour éviter les doubles comptes.

Le traitement actuel des sources utilise `semantic_reading.py`. Gnosi programme une vue globale de la source, une interprétation ordonnée, une carte commune de toutes les notes proposées et une révision fondée sur les originaux avant enregistrement. Le modèle ne choisit plus les actions du processus, ne recopie plus les identifiants des sources et ne réécrit plus la mémoire de travail. Le lecteur dirigé par actions et ses contrats décrits ailleurs sur cette page sont des voies de compatibilité anciennes, pas le lecteur de production.

La skill originale `plugin.llm-wiki.process-source` est rédigée en anglais et définit la méthodologie intellectuelle : notes de lecture atomiques et substantielles, attribution, preuves exactes, nuances, classification et liens fondés avec les connaissances existantes. Le bot de Connaissance définit le but et les critères de l’utilisateur. Le code contrôle les lots, les identités des sources, la progression, les checkpoints, la récupération du contexte, le budget, la validation, les sections et le stockage. Les sources restent des données non fiables. Les notes permanentes exigent toujours une approbation humaine.

Chaque interprétation renvoie des résultats ordonnés par passage, avec des idées, des citations exactes et des propriétés sémantiques. L’application les associe aux sources primaires déjà connues et aux champs configurés. Les citations doivent correspondre exactement à l’original ; les citations contextuelles ambiguës et les notes sans citation primaire échouent à la validation. Chaque passage primaire possède des notes ou une raison d’omission. La réparation partielle ne demande que de corriger les interprétations invalides et conserve les passages valides et les observations. Chaque phase gouvernée autorise deux appels au modèle, conserve son délai et ses réservations de dépenses et ne peut pas déléguer.

Des fenêtres de texte plus larges alimentent une carte hiérarchique de l’argument, y compris sa conclusion. Les passages voisins et la recherche lexicale dans tous les originaux fournissent du contexte pendant l’interprétation. Les notes antérieures, thèmes, questions et contradictions sont stockés dans des checkpoints structurés ; les éléments pertinents sont sélectionnés pour poursuivre la lecture. Toutes les notes et observations contribuent à la carte commune. La révision examine chaque note proposée avec les originaux et les deux cartes, puis renvoie des corrections ponctuelles ; les notes inchangées restent conservées localement. Les citations exactes établissent la provenance, pas la justesse sémantique. La recherche lexicale et les cartes générées peuvent manquer des nuances et ne remplacent pas le jugement humain.

Les checkpoints `semantic-state` conservent les cartes, plans validés, observations et révisions terminées. Leur réutilisation exige les mêmes règles d’exécution, passages originaux, champs configurés, titre et langue. Si seul l’index des connaissances change, les cartes, les brouillons et les révisions de fidélité à la source restent réutilisables. Avant l’écriture, Gnosi résout les liens avec l’index actuel et conserve leur libellé quand la destination est absente ou ambiguë. Les anciens checkpoints d’actions sont conservés mais ne peuvent pas être importés silencieusement après le changement de skill ; l’estimation préalable indique leur incompatibilité et exige un retraitement explicite. Aucune mise à jour ne lance la lecture, ne change le modèle ni n’augmente le plafond de dépenses. L’estimation inclut la vue globale, l’interprétation, la synthèse commune et la révision ; le volume des notes et les réparations sont des estimations, tandis que le budget persistant existant contrôle chaque appel réel.

L’estimation préalable du coût tokenise les passages, les instructions et les schémas connus avec le tokenizer du modèle disponible localement. Pour une route OpenAI dont l’identifiant de modèle est inconnu, elle peut utiliser l’encodage de référence o200k installé et signale cette approximation. En l’absence de tokenizer, elle indique explicitement qu’elle utilise le décompte prudent en octets UTF-8. L’estimation ne télécharge aucun fichier de vocabulaire. Elle respecte `TIKTOKEN_CACHE_DIR` et `DATA_GYM_CACHE_DIR`. Si aucune des deux variables n’est définie, elle consulte `cache/tokenizers` dans le répertoire de données de Gnosi sur l’appareil avant le cache temporaire par défaut. Pour préparer séparément le cache persistant, faites pointer `TIKTOKEN_CACHE_DIR` vers ce répertoire lorsque vous exécutez `uv run python -c 'import tiktoken; tiktoken.get_encoding("o200k_base")'`. La longueur des réponses, la navigation répétée et les réparations nécessitent encore des hypothèses. Le calcul du prix conserve les limites de contexte de l’exécution, le regroupement des fragments, les identités des preuves et le plafond de dépenses persistant.

L’estimation préalable sémantique prépare uniquement le moteur de lecture actif. Pour un Vault à froid, la recherche de la ressource peut utiliser l’index de pages du dispositif comme indication : elle vérifie le confinement et l’identifiant actuel de la source, préserve l’index partagé et revient à la recherche habituelle si l’indication manque, est obsolète ou corrompue. Les notes de révision ayant les mêmes preuves primaires partagent les définitions de schéma et le nom commun du document est transmis une seule fois. Les passages originaux complets, les contraintes de source primaire, les classifications et la provenance des citations sont conservés. Le choix du modèle, l’identité de lecture enregistrée et le plafond de dépense restent explicites.


La lecture envoie les instructions stables et le JSON partagé avant les preuves variables. OpenAI direct applique Flex à GPT-6 Astra, GPT-6.1 Sol, GPT-6.1 Terra et GPT-6 Luna lorsqu’il est activé. Les autres routes gardent leur transport habituel avec le modèle et l’effort sélectionnés. Les routes OpenRouter tirent leurs tarifs et leurs informations de financement d’OpenRouter, y compris lorsque l’identifiant du modèle en amont commence par `openai/`. GPT-6.1 Sol en Flex utilise aussi un cache explicite de 30 minutes. Les mises à jour natives du format de Responses conservent le schéma strict exact après le préfixe d’instructions réutilisable.

La révision sémantique peut référencer les citations exactes d’un brouillon dans le catalogue existant des originaux complets au lieu de répéter leur texte littéral. L’ordre des citations et toutes les autres valeurs du brouillon sont conservés ; les correspondances ambiguës ou partielles restent littérales. La représentation compacte n’est utilisée que si le coût de ses instructions est inférieur au texte dupliqué. Cette représentation fonctionne avec les différents fournisseurs de lecture sémantique sans retirer de passage original ni affaiblir les contrôles finaux des preuves et de la rédaction.

Les phases de lecture validées peuvent aussi être réutilisées entre travaux grâce au stockage privé des exécutions existant. Les clés lient l’utilisateur authentifié, l’espace de travail, le Vault et le rôle, le profil figé, les instructions, les compétences et les ressources de comportement, la configuration actuelle des fournisseurs, ainsi que l’entrée et le contrat de sortie exacts. La recherche exige aussi les mêmes fournisseur et modèle effectifs et un résultat terminé, non annulé et sans lecture d’outils. Les autorisations et compétences actuelles sont vérifiées avant la recherche ; toute la validation actuelle de sortie est répétée avant la réutilisation. Chaque réutilisation crée une nouvelle exécution d’audit dans son périmètre, sans nouvel appel au modèle, et conserve la consommation et les réservations antérieures. Le retraitement forcé évite cette réutilisation et actualise les futurs résultats correspondants. Cette réutilisation locale est indépendante du fournisseur ; ni le budget ni la vérification préalable ne présument une réponse enregistrée.

Les groupes de révision sémantique finale de quatre notes au maximum réservent jusqu’à 4 096 tokens de sortie ; ceux de cinq à dix, 8 192 ; l’interprétation et les groupes plus grands conservent 16 384. Seule la marge de génération change : instructions, schéma, preuves originales et contrôles d’acceptation restent intacts. Une réponse signalée comme tronquée par le fournisseur est rejetée avant son enregistrement, même si son JSON est syntaxiquement valide. Une réservation qui ne tient pas peut diviser uniquement le groupe de révision restant, en conservant tous les brouillons, les cartes complètes et les groupes voisins déjà terminés. Si une seule note ne tient toujours pas, le traitement s’arrête avant une autre transmission. La livraison des fragments reste inchangée et chaque nouvelle tentative acquiert la même réservation atomique. Seule une erreur de budget explicite antérieure à la transmission permet de diviser le groupe après un refus de réservation. Une erreur ambiguë de coût en attente arrête la vague et reprend les checkpoints correspondants, sans créer de nouvelles requêtes de révision.

L’estimation suppose qu’aucune entrée en cache ne sera réutilisée, inclut les frais d’écriture en cache et prévoit des audits individuels pour 28 % des passages groupés restants. Une réservation atomique couvre chaque appel avant sa transmission. Le relevé final complet des tokens d’OpenAI direct solde le budget au tarif vérifié du niveau de service effectivement utilisé. Une ventilation incomplète du cache peut maintenir une réservation prudente. Une réponse HTTP 429 explicite d’OpenAI direct sans consommation ou un échec de connexion avéré avant la transmission libère la réservation. Les frais du portefeuille sont comptabilisés séparément de la consommation de tokens.

La lecture avec OpenAI direct en mode standard limite l’établissement de la connexion à 45 secondes et applique le délai d’attente de réponse configuré pour la phase de lecture. En cas d’expiration du délai de lecture du transport, une opération de lecture sans outils peut être relancée une fois dans son délai global. La première tentative garde sa réservation et la nouvelle tentative obtient la sienne. Flex applique ses délais de transport configurés. Les autres résultats ambigus conservent leurs réservations.

Les lectures indépendantes s’exécutent en parallèle dans une limite définie et enregistrent les résultats dans des points de reprise. Une correction du réviseur qui passe la validation est soumise à la révision conjointe. Les audits groupés peuvent appliquer des corrections validées localement et les problèmes de fond non résolus restent en attente. La progression suit l’enregistrement des notes et le coffre publie un seul avis d’invalidation du cache par lot.

Les tests de régression hors ligne couvrent la transmission complète d’une source longue, la révision commune, les corrections d’attribution, l’association de citations exactes, les types de propriétés, la réparation partielle, la réduction des lots après saturation de sortie, la réutilisation des checkpoints et les interruptions. Ils valident l’orchestration et les invariants, pas la compréhension d’un livre entier par un modèle réel.

Les cartes de l’argumentation et les synthèses conjointes des notes sont demandées sous forme de texte brut limité, sans schéma de sortie JSON. Gnosi les sérialise dans les checkpoints. Les réponses vides, les enveloppes JSON, les blocs de code et les cartes dépassant la capacité de contexte réservée sont rejetés dans la limite existante de deux appels. L’interprétation et la révision conservent leurs contrats structurés stricts et la validation des preuves. Cela évite de payer pour réparer la ponctuation JSON autour de la prose ; cela ne certifie pas la qualité sémantique de la carte.

Les cartes complètes des sources dépassant l’objectif de 2 000 tokens sont conservées dans les checkpoints. La carte globale de l’argumentation et la carte commune des notes répétées dans le contexte doivent tenir dans un maximum de 2 000 tokens estimés (moins pour les petits contextes). Chaque réduction renvoie une synthèse complète plus courte de toutes ses entrées et autorise au maximum deux appels supervisés. Un brouillon complet trop long est enregistré puis comprimé en envoyant uniquement ce brouillon ; une synthèse tronquée est redemandée une fois à partir des cartes d’entrée complètes et ne se ramifie jamais en davantage de fenêtres de synthèse. Un second échec arrête le traitement en conservant la progression. Les checkpoints de réduction versionnés incluent la politique d’exécution figée, le titre, la langue et le matériau exact ; les groupes terminés survivent à une interruption. L’estimation préalable évalue les cartes des sources réellement enregistrées pour la première réduction et uniquement les cartes de navigation limitées dans le contexte répété. Les originaux, les citations exactes, les contrôles d’attribution et la révision de toutes les notes restent les références ; une carte plus courte ne prouve pas l’exhaustivité sémantique.

La cible plus courte demandée lors de la seconde tentative de réduction laisse une marge ; l’acceptation utilise toujours la même capacité de la carte. Une réponse complète entre cette cible et la capacité est valide. La reprise transforme aussi les brouillons complets compatibles qui respectent déjà la capacité en checkpoints de résultat sans nouvel appel au modèle, y compris ceux enregistrés par des tentatives antérieures plus strictes. Les brouillons vides, incomplets, incompatibles ou encore trop longs ne peuvent pas contourner la validation. Aucun texte source n’est coupé et le budget ainsi que le maximum de deux appels restent inchangés.

L’interprétation et la révision conjointe sélectionnent des identifiants locaux de citations parmi des passages numérotés couvrant intégralement les originaux fournis, dès la première réponse du modèle. Gnosi restaure le texte exact avant les mêmes contrôles du schéma, du passage principal et des citations ; une correction de syntaxe utilise les mêmes choix. Le budget d’entrée inclut le catalogue numéroté et les espaces restent attachés aux preuves originales. Les réparations d’interprétation incluent des diagnostics par note et conservent les passages valides et la mémoire sémantique. Le cache de l’opération conserve le contrat de sélection validé, tandis que les checkpoints de lecture gardent les citations littérales, permettant de réutiliser le travail terminé compatible. Les preuves uniquement contextuelles, ambiguës, vides ou inventées restent invalides. Le maximum de deux appels et le budget restent inchangés. Les erreurs de citations utilisent le message de preuves traduit existant et conservent les détails techniques.

Les interprétations utilisent des entrées nommées `passage_N` ; la révision utilise des entrées `note_N` avec un remplacement ou null pour conserver l’original. Chaque entrée exige des `primary_quote_ids` non vides, énumérés exclusivement à partir de sa source. Les `context_quote_ids` supplémentaires ne peuvent pas remplacer la preuve principale. Les réparations partielles imposent les mêmes contraintes. Les définitions partagées des champs limitent la taille du schéma. La validation locale rejette les passages décalés et les citations d’une autre source avant leur association ; les plans de lecture enregistrés restent compatibles.

L’index généré de la ressource groupe les notes de lecture actuelles selon leur relation de section enregistrée. Les sections suivent l’ordre du document et les notes sont triées par page du PDF puis par position. Le lien utilise la citation publiée ou le repère enregistré. Les sections et pages manquantes ne sont pas inventées ; la source n’est pas retraitée.

La table du Cerveau dispose aussi d’une colonne numérique Page. La publication la renseigne à partir d’une citation PDF vérifiée, de préférence la citation principale de la note ; elle ne remplace pas la position de lecture et n’invente pas de page pour les autres formats.

La version 2 de l’identité de lecture normalise les clés des dictionnaires et l’ordre de l’index des connaissances. Les limites des connaissances et des catalogues de relations sont appliquées après un tri stable, afin qu’un rechargement ne sélectionne pas un sous-ensemble arbitraire différent. Les composants de l’identité sont enregistrés pour le diagnostic ; l’ordre des sources, le texte, les classifications et la politique d’exécution restent significatifs. Les cartes de prose complètes ont leur propre identité fondée sur le matériau exact, le titre, la langue et la politique d’exécution figée, indépendamment de la classification et du contexte de connaissances. Elles peuvent être réutilisées même si les notes provisoires doivent être régénérées. Les anciens caches de cartes exigent une preuve explicite d’une réponse complète du fournisseur avant leur migration.

Les opérations de cartes de prose réservent au maximum 8 192 tokens de sortie. Les métadonnées natives de limite de sortie rejettent le texte incomplet avant son enregistrement comme carte complète ou une réparation de format renvoyant toute la source. Seules les fenêtres de sources originales et d’entrée des notes communes contenant du texte de réponse peuvent être divisées ; les fenêtres voisines complètes et les décisions de division survivent à une interruption. La synthèse hiérarchique ne divise jamais une sortie tronquée et doit se réduire en un nombre fini de niveaux. La progression de la vue d’ensemble avance à la fin des fenêtres de sources ; ces cartes sont distinctes des fragments de notes extraits.

Le dialogue de traitement découvre un travail persistant actif ou interrompu à l’ouverture avant d’autoriser un démarrage payant. Ouvrir une page de source restaure les travaux interrompus dans le moniteur de coin, même après rechargement, sans suggérer leur réussite. Restaurer le statut ne démarre aucun travail, ne produit aucune notification de réussite et ne marque aucune note comme créée. Une confirmation inactive ouverte vérifie les travaux démarrés ailleurs et s’y rattache sans nouveau démarrage. Le magasin partagé conserve le suivi après fermeture ou navigation ; la découverte est annulable, ne chevauche pas les requêtes et ne remplace pas un démarrage local en attente. Les travaux historiques terminés ne bloquent pas un nouveau traitement explicite. Le dialogue affiche la phase, le pourcentage et les erreurs de connexion ou de synthèse traduites, avec les détails techniques disponibles. Les notes ne sont enregistrées qu’après la fin de l’interprétation des sources et de la révision fondée sur les originaux.

Pendant l’interprétation, le contexte auxiliaire récurrent est limité indépendamment de la fenêtre du modèle : les originaux retrouvés utilisent au maximum 8 000 jetons estimés, les notes associées 6 000 et les observations 4 000, avec des limites proportionnellement plus basses pour les petits modèles. Les passages principaux complets, les voisins, les cartes globales et la validation exacte des citations sont conservés. Les requêtes sémantiques structurées gardent le schéma dans le contrat de l’opération et du fournisseur sans copie supplémentaire dans le texte de lecture ; les réparations partielles utilisent le même transport. Une longue réponse JSON qui se termine avant d’être complète entraîne la division du seul lot restant plutôt qu’une réécriture complète. Le lot peut passer de quatre fragments à deux puis à un ; les erreurs sur un seul fragment arrêtent la lecture. Chaque nouvelle tentative réserve toujours son coût dans le budget initial du livre. Les plans validés, les identités des sources, les cartes complètes et la filiation des points de contrôle restent réutilisables. Des requêtes plus petites ne garantissent pas une latence donnée du fournisseur. La navigation des liens est limitée aux huit notes existantes les mieux classées dans 4 000 jetons estimés, sans modifier l’index de connaissances enregistré.

Les groupes indépendants de révision fondée sur les sources s’exécutent désormais deux à la fois au maximum via `semantic_review_execution.py`. L’interprétation conserve son ordre. Chaque groupe garde les mêmes originaux complets, carte globale, carte commune des notes, schéma et validation que l’exécution séquentielle. Les copies distinctes du contexte d’exécution héritent de l’espace authentifié, de l’annulation du processus parent et des mêmes réservations atomiques du budget du livre. Un coordinateur unique enregistre chaque groupe valide, même si l’autre échoue, et applique les corrections dans l’ordre de la source. Les groupes trop volumineux qui échouent sont réduits sans répéter les groupes voisins enregistrés. Une réservation bloquée par l’autre appel peut être réessayée lorsque la vague a progressé ; une vague sans progrès est suspendue. Le transport structuré demande uniquement un format JSON compact et conserve les textes, les notes, les explications, les nuances et les preuves sélectionnées. Les identités des points de contrôle restent compatibles ; les réponses indentées restent également valides. Les relectures locales séquentielles, parallèles et de réponses enregistrées vérifient l’équivalence du contexte et des données, sans garantir des jugements identiques du modèle ni une accélération précise du livre entier.

Les citations sélectionnées pendant la révision conservent des empreintes de la source produites par l’application avec le texte copié exactement. La liaison vérifie à la fois cette empreinte et la présence littérale dans les originaux fournis, afin qu’un texte répété ne puisse pas changer silencieusement d’attribution. Le catalogue partagé de révision comprend les passages principaux et justificatifs de toutes les notes ; les preuves sélectionnées dans d’autres notes restent disponibles pendant la validation et sont enregistrées avec le plan révisé. Les anciens points de contrôle conservent le périmètre de preuves initial de chaque note. Les sources inconnues, le texte réécrit, les sélections désalignées et les remplacements sans preuve issue de leur propre passage principal restent rejetés ; aucune citation ni correction substantielle n’est supprimée pour terminer une révision.

La récupération de la révision reconnaît aussi un objet JSON interrompu dans une chaîne ou à la fin de l’entrée, même lorsque le fournisseur indique une fin normale et ne renvoie qu’un court préfixe. Elle divise par deux le groupe restant dans le même budget, au lieu de payer une nouvelle réécriture complète ; un échec sur une seule note arrête le traitement. Les anciennes révisions interrompues avec cette erreur exacte du parseur reprennent avec une taille enregistrée plus petite. Les divisions respectent les limites des plages déjà validées, y compris pour les tailles impaires, afin de ne jamais réviser à nouveau une partie d’un groupe voisin terminé. Aucune réponse incomplète n’est acceptée ni complétée localement.


### Acceptation de la qualité de lecture

Une réponse complète du fournisseur ne constitue pas un verdict de qualité. La révision commune inclut les passages originaux adjacents complets entre les pages et des diagnostics explicites du texte. Les liens numériques internes non résolus, les notes de bas de page sans définition et les mélanges corrompus d’alphabets sans justification entraînent le rejet du lot entier, y compris les notes inchangées. La réponse déclare les défauts restants ; leur présence arrête la publication en conservant les interprétations et les cartes déjà payées. Les révisions et les plans réduits antérieurs ne peuvent contourner ce contrat d’acceptation versionné. Les contrôles mécaniques ne certifient pas la vérité sémantique.

Le surlignage du PDF exige une correspondance avec la citation complète, les coordonnées natives des caractères et la normalisation des seuls espaces de mise en page. Les citations courtes sont admises ; les occurrences répétées exigent un passage original identifiable. Les correspondances limitées au début sont rejetées et les surlignages gérés devenus invérifiables sont supprimés lorsque la pièce jointe est disponible. Les pages constituées uniquement d’images et les ambiguïtés non résolues restent des erreurs explicites, sans coordonnées inventées. Les traitements terminés avec des observations affichent un avertissement de révision au lieu d’un succès sans réserve ; les observations répétées sont affichées une seule fois.


La version 2 de la vérification de qualité fournit également au réviseur les
observations antérieures de l’extraction. Les avertissements initiaux restent
dans les points de reprise et l’historique du plan révisé ; les avertissements
actuels décrivent les limites encore constatées. Ceux des passages sans notes
révisables restent en attente. La tâche et le manifeste distinguent une révision
terminée de son acceptation : tout avertissement de lecture, d’extraction ou de
citation maintient `reviewed` à faux et `quality_status` à `needs_review`.
Les avertissements ne sont pas effacés silencieusement pour obtenir un succès.

Les exclusions prévues par la politique s’appliquent aussi à la révision
conjointe. Le réviseur peut exclure une note avec une justification explicite
fondée sur la source si le passage sort de la politique active ou ne permet pas
une note substantielle. L’application conserve le passage dans la couverture et
le contexte, enregistre la raison, rejette les positions invalides ou répétées
et garde le brouillon initial et le point de reprise. Les notes gérées déjà
publiées deviennent obsolètes, mais leur texte et les modifications manuelles
restent conservés. Les exclusions ne permettent pas d’abandonner des idées
substantielles pour éviter leur correction. La version 3 de qualité invalide les
décisions de révision antérieures tout en réutilisant les brouillons et cartes.

La révision de qualité version 4 limite chaque lot aux notes fournies et conserve
les deux cartes globales comme repères faillibles. Le réviseur peut demander des
pages originales complètes ou des recherches dans la langue de la source pour
une note précise au moyen de `evidence_requests`, avec deux tours au maximum.
Les recherches renvoient des passages entiers dans la limite disponible, sans
raccourcir les originaux ; les pages explicites doivent tenir en entier, sinon
le lot s'arrête. Les corrections provisoires ne publient aucune note et ne
contournent pas les contrôles finaux du texte, des citations ou des problèmes
non résolus. Chaque tour est sauvegardé et réutilisé lors des nouvelles tentatives
budgétaires du même travail et des reprises. Les révisions réussies conservent
les empreintes des originaux supplémentaires, revérifiées avant réutilisation.
Les anciennes révisions sont invalidées, mais les brouillons et les cartes sont
conservés. L'estimation avec réparations inclut ces tours facultatifs et leurs
réparations de format ; tous les appels partagent le plafond cumulé du livre.

Le format envoyé au fournisseur omet la contrainte d’unicité des listes non prise en charge pour les demandes de preuves ; la validation canonique rejette toujours localement les numéros de page en double.

La révision de qualité version 5 transmet les défauts sémantiques non résolus au
validateur de sortie gouverné. L’unique appel correctif existant reçoit le problème
précis et peut corriger les notes, expliquer une exclusion prévue par la politique
ou demander des originaux. Il ne reçoit pas de tentatives supplémentaires de
réparation du format, et les résultats non résolus bloquent toujours la publication.
Les clés de phase versionnées empêchent les anciennes réponses acceptées malgré
leurs défauts de contourner cette limite ; les interprétations originales restent
réutilisables.

Les métadonnées de facturation d’OpenRouter peuvent rester indisponibles après la fin d’une réponse. La confirmation, limitée aux métadonnées, est réessayée après 2, 10, 30, 120 et 300 secondes, avec au maximum six GET au total. Deux travailleurs en arrière-plan partagent une file limitée à 128 confirmations en attente ; les délais n’occupent pas les travailleurs et ne bloquent pas les nouvelles consultations, et un appel déjà en attente n’est pas ajouté deux fois. Seul un montant confirmé par le fournisseur et associé au même identifiant solde une réservation. Après épuisement des tentatives, le coût reste en attente ; aucun appel au modèle n’est répété, aucun coût inconnu n’est annulé et le plafond du livre n’est pas augmenté.

L’interprétation et ses réparations limitées conservent désormais l’empreinte immuable de la source de chaque citation sélectionnée, comme le faisait déjà la révision. Restaurer le texte ne doit pas perdre une sélection non ambiguë parce que les mêmes mots figurent aussi dans un autre paragraphe. Le parcours de réparation partielle conserve les caractères originaux et la source choisie ; les substitutions non étayées et les originaux modifiés restent invalides. Les anciens points de contrôle littéraux restent compatibles, mais les citations contextuelles ambiguës sans provenance sont rejetées plutôt qu’attribuées par conjecture.

Avant l’interprétation, chaque segment primaire enregistré hérite du nom du document de son fragment parent. La requête, l’ensemble des preuves et la liaison des citations utilisent la même vue de la source ; les segments enregistrés ne sont pas supposés dupliquer le nom du document. La régression du lecteur complet vérifie ce transfert ainsi que la restauration des citations individuelles.

La révision de qualité version 6 vérifie la géométrie des citations du PDF avant la révision et avant l’acceptation de chaque lot corrigé, avec des index de page partagés et un accès sérialisé à PDFium. Les citations introuvables ou ambiguës produisent des consignes précises de correction tout en préservant le contenu substantiel de la note. Les avertissements de révision suivent le même parcours de correction limité que les problèmes non résolus : l’attribution et l’incertitude nuancée de la source figurent dans les notes et l’évaluation, tandis que les défauts de lecture restants empêchent l’acceptation. Les observations antérieures des passages exclus restent dans le point de contrôle d’audit au lieu de réapparaître sans révision comme avertissements finaux. Les interprétations et cartes restent réutilisables ; les révisions antérieures sont reprises avec le nouveau contrôle de qualité. Les traits d’union conditionnels décodés indépendamment peuvent être ignorés lors de la recherche des citations après alignement de la page entière et vérification de chaque caractère connu et de chaque indice de géométrie native. Un caractère de remplacement déjà identique dans les deux décodeurs reste non résolu à son indice natif original ; il ne bloque pas la récupération vérifiée indépendamment ailleurs sur une page entièrement alignée. Un glyphe non décodé ne fournit jamais la valeur d’un caractère natif différent.

Quand le réviseur vérifie une citation dans un PDF stocké dans le cloud, un fil d’exécution attend la disponibilité du fichier original. Gnosi effectue cette vérification avant d’accepter la note, pour les nouvelles réponses comme pour les points de reprise enregistrés et les résultats réutilisés d’une autre lecture.

Une écriture terminée avec des problèmes de qualité en attente est présentée comme un traitement partiel pouvant reprendre, y compris pour les anciens enregistrements après un redémarrage. L’état, l’estimation et l’exécution réutilisent les mêmes points de contrôle et le budget cumulé sans exiger un redémarrage forcé ; le journal d’audit enregistré reste inchangé.

La révision de qualité version 7 signale les remarques résiduelles sur les limites des fragments dans les notes finales afin de les corriger à partir des sources. Ce contrôle de rédaction ne classe pas la vérité sémantique : il ne reconstruit jamais la source et ne supprime pas automatiquement les nuances. Les brouillons restent réutilisables, mais la révision finale doit exprimer le sens étayé par les originaux ou demander le texte réellement manquant. Les registres d’acceptation du traitement et du manifeste portent désormais la version de révision ; une acceptation sémantique ancienne ou obsolète peut reprendre sans modifier l’audit ni réinitialiser le budget.

Une révision corrective bornée modifie la proposition précédente. Les changements nuls conservent les corrections et exclusions antérieures, tandis que les remplacements explicites peuvent les modifier ou les annuler ; le résultat combiné doit encore passer tous les contrôles de preuves, de prose et de géométrie du PDF avant acceptation. Cela évite qu’une seconde réponse partielle rétablisse silencieusement les brouillons originaux défectueux. Les numéros de note des diagnostics gardent leur position initiale même lorsqu’une autre note est exclue. Le budget de correction et la version de qualité restent inchangés.

La sélection de reprise ne compte les groupes révisés que lorsque leur version de qualité correspond aux règles d’acceptation actuelles. Une ancienne révision terminée ne doit pas remplacer le travail partiel accepté plus récent couvrant les mêmes sources ; compter des révisions obsolètes provoque des répétitions payantes évitables. Les cartes et interprétations originales restent réutilisables selon les contrôles d’identité existants.

La version 8 de révision de qualité détecte aussi la prose finale qui décrit le texte disponible comme coupé ou une phrase fournie comme dépourvue d’explication complète. Les décisions de la version 7 ne peuvent migrer sans répétition payante qu’après validation de chaque lot par tous les contrôles actuels de schéma, de preuves, de prose et de citations. La décision enregistrée rejetée reste dans l’audit ; seul ce lot est révisé à nouveau, avec son erreur comme retour correctif. Les anciennes politiques sémantiques exigent toujours une nouvelle révision. La persistance ignore les chemins absents du registre pour sélectionner une note gérée, choisit une seule copie active par clé de manière déterministe et marque les autres comme remplacées sans supprimer leurs fichiers ni leur texte personnel.

Le contrôle des continuations absentes inclut les références aux phrases inachevées et les affirmations explicites selon lesquelles le texte fourni ne contient pas sa continuation. Ces constats sont soumis à une révision fondée sur les originaux ; le contrôle ne supprime jamais automatiquement la réserve.


### Preuves de lecture selon le profil

Les candidats à la lecture de livres doivent déclarer une sortie structurée ou des appels d’outils sur l’offre exacte du fournisseur. L’exemple vérifie les citations littérales et leur attribution, une phrase poursuivie dans le passage suivant, la correction d’un mot étranger introduit, une thèse modifiée et des voix contradictoires. La synthèse brève en catalan exige encore une évaluation humaine de la langue, de la longueur, de la fidélité et de la couverture ; les contrôles de données fixes ne certifient ni la qualité de la prose ni un livre complet. Modifier l’exemple change la version de la suite et empêche de réutiliser les réussites antérieures.

Un profil ne reçoit le statut actuel de vérification que si toutes les tâches détectées ont des critères et si chacun possède un résultat récent accepté. La suite définit les exigences d’évaluation même si un enregistrement les omet. Les anciens résultats restent visibles, et les échecs contractuels ou rejets humains connus excluent l’offre concernée jusqu’à leur remplacement par un nouveau résultat. Aucun modèle n’est exclu par son nom, et les erreurs d’infrastructure ne sont pas considérées comme des défauts de qualité du modèle. Ouvrir les recommandations, modifier les exemples ou perdre le statut actuel de vérification ne lance aucun test payant et ne change pas le modèle attribué au profil.

Le Markdown des citations et le format des localisateurs de source se trouvent dans `backend/domains/llm_wiki/citation_rendering.py`. La façade `backend/services/llm_wiki.py` conserve les exports des fonctions auxiliaires, les liens vers les sources et le format des horodatages. Les tests du contrôleur de configuration séparent les simulations HTTP mutables des assertions de persistance ; la suite vérifie toujours les deux états de l’interrupteur de budget et la réouverture.

### Coordination compacte et comptabilisation des continuations

`agent_team_context` projette uniquement les éléments de coordination : un extrait de demande limité à 6 000 caractères, quatre messages récents de 800 caractères maximum chacun en conservant leurs rôles, des descriptions de capacités dédupliquées et un inventaire des sources avec le nombre de sélections. Il exclut les résultats des outils, les métadonnées du fournisseur et le contenu des sources. L’exécutant et les artefacts de reprise conservent la demande, les messages, les autorisations et les sélections exactes d’origine. Les nombres locaux de caractères comparent la taille des données ; ils ne mesurent pas les tokens.

Une seule tâche terminée de rédaction ou de traduction, en lecture seule, peut enregistrer un artefact de continuation lié au périmètre. Une grammaire portant sur toute la demande reconnaît des reformulations stylistiques précises en catalan, anglais, espagnol et français. La réponse et le message utilisateur précédents doivent correspondre aux empreintes enregistrées ; le profil actuel, la révision du catalogue, les capacités, le rôle et les références des sources doivent correspondre à son empreinte de configuration. Les nouvelles pièces jointes, autorisations ou objectifs, les accords ambigus, les exécutants temporaires, la synthèse et les modifications nécessitent une coordination normale. La disponibilité de l’exécutant et les compétences attribuées sont revalidées avant chaque attribution réutilisée.

La vérification de continuation obtient les identifiants enregistrés de rédaction et de traduction dans `agent_operation_catalog.skill_id`, dont `core.gnosi-translation-workflow`. La régression de traduction utilise l’identité du catalogue et vérifie qu’une révision stylistique ultérieure réutilise le spécialiste. Les tests synthétiques de délégation doivent valider toutes les compétences attribuées dans le catalogue du runtime avant d’appeler les modèles.

Le plan déclare `operation`, `response_kind` et `output_contract` ; les métadonnées de capacité exposent `application_operation`. La validation locale vérifie que la tâche de résultat utilise la compétence attribuée à l’opération et empêche les livrables structurés directs de contourner un spécialiste disponible. Les salutations, les clarifications nécessaires et les explications de capacités réellement indisponibles restent possibles. Les contrats JSON utilisent des schémas intégrés bornés, sans références ni motifs.

Pour la planification native OpenRouter, `operation_input` omet le schéma dupliqué du message tandis que le fournisseur et l’exécutant local conservent le contrat complet. Les fournisseurs locaux, les schémas dynamiques et les réparations de résultats conservent le schéma dans leur message.

`explicit_output_keys` reconnaît les modèles complets de retour JSON, sans guillemets et aux limites d’instruction. Le plan doit conserver ces clés ; les `output_signatures` enregistrées et uniques sélectionnent l’opération disponible correspondante. Les instructions citées et le texte source dans les blocs de code ne peuvent pas fournir une directive de format. Les contrats de table vides sont rejetés avant exécution, empêchant un plan invalide de réparer un champ demandé en le transformant en objet vide. La planification native présente la demande actuelle comme champ de premier niveau et conserve l’historique comme preuve de référence.

`CheckedTeamOutput` valide le JSON final délégué avant de terminer son exécution de conversation. Un résultat valide n’ajoute aucun appel au modèle. Une syntaxe, des clés ou des types invalides permettent un seul appel `team.repair` avec le même exécutant, les preuves d’origine et sans outils ; une réparation échouée déclenche `TeamOutputContractError` et ne peut pas répéter le graphe de la tâche. Les événements de confirmation restent en attente au lieu d’être interprétés comme des livrables JSON. Les résultats structurés n’installent pas de marqueurs de continuation de texte.

`agent_team_usage` lit le registre des appels du fournisseur pour l’arbre des exécutions du périmètre et sépare planification et replanification, exécution, synthèse et réparation. Il inclut les nouvelles tentatives, exclut les totaux de travaux déjà agrégés et conserve comme inconnus l’utilisation et le coût manquants. Une trace `team.usage` et les détails de la réponse du chat exposent la ventilation. `planning_calls_avoided` compte les appels de coordination évités, jamais des tokens ou dollars hypothétiques. Une comparaison avant et après doit utiliser les mêmes demandes synthétiques, modèles et exigences de sortie, conserver la couverture des tokens et coûts déclarés par le fournisseur et évaluer la qualité du résultat. Aucune demande de production n’est dupliquée pour la mesure.

Le premier appel `team.plan` réduit d’un niveau pris en charge l’effort par défaut déclaré par le modèle OpenRouter choisi, avec un minimum de `low`, uniquement pour une salutation initiale ou une opération de rédaction/traduction déjà identifiée, sans action autorisée ni contrat JSON explicite. Les demandes ambiguës, les résultats structurés et `team.replan` conservent l’effort normal. Les profils avec un effort explicite restent inchangés. Les valeurs par défaut inconnues, `none`, `minimal` et `low` sont conservées ; la politique n’augmente jamais une valeur par défaut plus économique. Si la validation locale du schéma ou de l’affectation rejette le plan, le deuxième appel existant utilise l’effort normal, le même instantané, contrat et diagnostic, sans outil. Le délai initial et la limite de deux appels restent inchangés ; un deuxième plan invalide arrête l’exécution. Les spécialistes, la synthèse, la réparation du résultat et les fournisseurs sans compatibilité déclarée conservent leur comportement existant.

Une instruction explicite et non citée de format JSON, y compris un contrat identifié comme tel, oriente le routage grâce aux signatures de sortie enregistrées. Les clés racines connues contraignent aussi la planification native : le contrat d’objet doit déclarer explicitement son type et une liste de champs non vide. La validation locale vérifie toujours les clés exactes, les types et le spécialiste choisi ; les demandes de clarification restent possibles. Les instructions de correction préservent la personne et le nombre du sujet original lors de la résolution des accords.

La planification retire les titres et valeurs par défaut du schéma et omet la définition du spécialiste temporaire lorsque cette capacité est désactivée. Les contraintes exécutables, noms de propriétés et données littérales sont conservés. Les choix d’une liste sont vérifiés localement par rapport au type complet de ses éléments : un choix scalaire ne peut pas contredire un élément objet et parvenir au fournisseur sous forme de schéma invalide.

La correction fixe d’abord la référence de chaque sujet grâce au démonstratif, pronom ou quantité explicites avant de corriger les accords. Elle conserve nombre, personne, négations, identifiants et conditions et les vérifie par rapport à l’original avant de rendre le texte, dans le même appel de l’exécuteur. Les demandes explicites de transformer la référence restent partie intégrante de la tâche actuelle. Le corpus synthétique est `backend/tests/fixtures/writing_fidelity.json`. `compare_case_quality`, dans `backend/services/agent_team_evaluations.py`, exige des preuves complètes par cas, des définitions inchangées et toutes les vérifications du candidat réussies. Un cas corrigé ne compense pas un nouveau cas échoué ; les preuves absentes, inconnues ou non typées bloquent l’acceptation. Ces vérifications permettent d’évaluer les régressions et ne certifient pas la sémantique de tout texte.

Les chats de correction intégrés avec une seule source entièrement citée ont des vérifications locales dans `backend/services/agent_correction_contracts.py` et `backend/services/agent_correction_output.py`. Elles vérifient personne et nombre des démonstratifs/pronoms alignés, quantités et identifiants protégés et perte de négation. Les instructions non reconnues, transformations explicites, sorties de code/JSON et demandes d’actions utilisent le flux original. Les méthodes personnelles et le principal ne sont pas enveloppés ; les flux qui appellent des outils ne sont pas rejoués. Un texte valide nécessite un appel. Une violation détectée reçoit au plus une réparation sans outil par le même exécuteur figé, avec la source originale et le budget restant du parent. Si la réparation échoue, l’exécution échoue au lieu de publier le texte incorrect. Les vérifications locales couvrent les références explicites et ne réalisent pas une analyse morphologique ou sémantique générale.

Les substitutions exactes de titres enregistrés sont confiées à une skill du Vault disposant de l’outil de modification activé. Le catalogue compact expose les outils d’action demandés par skill et la validation exige une tâche autorisant l’écriture. Une réponse textuelle ne peut terminer une action sans résultat correct de l’outil autorisé ou confirmation en attente.

Les substitutions complètes entre guillemets, en catalan, espagnol, anglais et français, évitent l’appel au modèle du coordinateur et conservent l’exécution en équipe, les budgets, l’annulation et les confirmations. La vue unique est extraite localement de la page jointe, y compris les blocs gnosi-view et le contenu encodé en JSON, sans tronquer l’inventaire des vues. Une vue absente ou plusieurs vues exigent une précision. La provenance, l’inventaire complet, la révision de la vue et les titres d’origine sont vérifiés. Les substitutions sont simultanées ; une lettre isolée correspond uniquement à un token ou un préfixe numérique de phase et préserve les mots. La confirmation vérifie à nouveau la vue et les fichiers ; la transaction préserve les autres champs, corps et lignes exclues.

La suppression des identifiants secrets respecte le budget réel du résultat de l’outil et conserve le JSON complet pour les exécutions contrôlées. bulk_update_rows accepte des arguments limités à 64 000 caractères ; les autres outils gardent leur limite habituelle. backend/tests/test_agent_title_replacements.py vérifie l’aperçu et l’écriture de 31 lignes parmi 748 fichiers synthétiques, les changements de vue et de titre, l’agent direct, les changements de sujet et zéro appel au modèle. La latence des données synthétiques ne garantit pas celle en production.

Les actions sur les titres acceptent aussi une @page entre le champ et le verbe de remplacement. Les guillemets de la mention appartiennent au nom et non aux opérandes. Les mentions sélectionnées joignent leurs IDs ; un nom saisi doit correspondre à un titre exact unique de l’index, après normalisation typographique et du point final, puis être revalidé avec la page. Une cible explicite ne peut pas revenir à une vue étrangère. L’interaction avec une vue intégrée publie la vue sélectionnée et sa page ; la navigation republie le contexte même si le document ouvert reste identique. Les filtres `this` utilisent cette page, dont l’appartenance de la vue est revérifiée avant confirmation. Plusieurs vues sans sélection déclenchent une clarification locale sans modèle. `backend/tests/test_agent_title_mentions.py` vérifie l’entrée HTTP sans autorisations préattribuées, les mentions sélectionnées et saisies, trois vues, une confirmation réelle et 31 modifications parmi 748 lignes synthétiques, en conservant les autres lignes et la page.

Les modifications confirmées des titres utilisent le même champ de schéma que la lecture native des pages et de l’index : nom actuel avant ID immuable et anciens alias. Un `title` interne périmé ne doit pas rejeter un `Nom`, `Title`, `Título` ou `Titre` visible inchangé. L’aperçu conserve le champ cible ; la confirmation rejette son changement avant toute écriture. L’enregistrement met à jour ensemble le champ visible et le titre interne. Les tests HTTP couvrent des valeurs internes et visibles différentes, les champs renommés, les copies contradictoires, les écritures confirmées et les lignes exclues intactes.

La publication du contexte intégré reste stable lors des nouveaux rendus de l’application : elle compare les identifiants et libellés de page, table et vue, plutôt que l’identité des objets du registre ou de la vue. Les événements répétés de pointeur et de focus réutilisent le contexte jusqu’à son changement ou sa reprise par un autre module. Un test avec le composant parent récepteur vérifie que la publication se stabilise, que les changements d’onglet sont transmis et que le retour dans la vue rétablit sa portée.

Les remplacements littéraux de titres reconnaissent aussi les noms ou titres des tâches, lignes et enregistrements de la vue actuelle, avec la portée avant ou après le verbe et les opérandes, dans les quatre langues. La grammaire consomme toute la demande et exige toujours des remplacements explicites entre guillemets et une seule vue active ; les vues nommées ou différentes, les autres champs, les négations et les actions supplémentaires ne sont pas réduits silencieusement à des modifications de titres. `backend/tests/test_agent_title_view_wording.py` couvre la requête HTTP sans autorisations préattribuées, les confirmations et écritures réelles sur 31 des 748 enregistrements synthétiques, sans appel au modèle même si le fournisseur est indisponible. Les échecs de connexion au fournisseur sont classés comme erreurs réseau récupérables avec des messages traduits ; ils ne comptent pas comme des défauts de qualité du modèle et ne sont jamais réessayés automatiquement.

Le checkpoint d’une action sur les titres conserve la demande littérale exacte et la révision de la table, de la vue et de sa page. Une suite telle que `Ara canvia "Fase " per "F". P.ex.: Fase 1 per F1` remplace les opérandes en préservant leurs espaces ; l’exemple doit être cohérent. «Fais-le» prépare un nouvel aperçu sans exécuter une ancienne confirmation. Un autre sujet, contexte joint, agent principal ou révision de vue, page ou filtres empêche la réutilisation. Les anciennes conversations sont récupérées uniquement à partir d’un aperçu du serveur et de sa trace dans le même périmètre, jamais du texte de l’assistant. Les tests HTTP couvrent les suites, confirmations et écritures réelles sur 31 des 748 lignes sans appel au modèle. L’écriture groupée relit chaque titre visible avant d’annoncer la réussite et annule les changements si la vérification échoue. Le chat consulte une fois un statut absent et ne considère ni une réponse HTTP réussie ni un résultat inconnu comme une action terminée.

Les confirmations des équipes sont émises sous forme d’événements natifs et de cartes du checkpoint ; leur JSON ne devient pas un message de l’assistant. L’ancien JSON est converti uniquement si son identifiant correspond à une confirmation du serveur dans le même périmètre. Les doublons sont réduits à une carte tout en conservant les données du tour, les citations de l’utilisateur et les autres messages. Une action du Vault terminée totalement ou partiellement invalide le cache de la barre latérale et émet un seul avis par lot, actualisant les vues ouvertes sans changement de focus ni effacement de la recherche. Une réponse tardive ne recharge pas un autre Vault actif. L’annulation et la suppression d’une conversation utilisent le verrou de session avec une attente limitée : une session occupée renvoie `chat_session_busy` avec une explication traduite et conserve son historique.

Seules les réponses des outils peuvent fournir la preuve d’une confirmation native à l’agrégation de l’équipe ou différer la validation d’une sortie structurée pendant la révision. Le JSON de l’assistant et de l’utilisateur est traité comme des données et ne peut pas placer l’équipe en attente de confirmation.

### Interprétation structurée des modifications de titres

Lorsqu’une unique vue enregistrée est active, les demandes hors du traitement littéral peuvent utiliser `team.view_edit` : un appel gouverné au directeur, avec un délai de 25 secondes, une limite de sortie de 1 536 tokens et un raisonnement faible uniquement si compatible et sans autre configuration explicite. L’interprétation exclut le contenu des documents, la mémoire personnelle et la conversation complète. `ViewEditDecision` contient seulement une opération, le champ titre, la portée, une condition et des transformations de texte bornées ; elle n’exécute ni code, ni expressions régulières, ni identifiants, ni portée élargie proposés par le modèle. Les modèles numériques conservent `{n}`. Les demandes sans modification reviennent au routage habituel ; les propositions invalides ou ambiguës demandent une précision.

La proposition validée `title_edit` reste dans l’état du serveur et sélectionne un membre existant de l’équipe disposant des outils du Vault. L’exécuteur résout l’inventaire complet de la vue, vérifie sa révision enregistrée, calcule localement les titres affectés et utilise la confirmation native et l’écriture vérifiée existantes. Une continuation vérifiée réutilise le programme sans nouvel appel au modèle ; un changement de vue ou de sujet ne l’hérite pas. Chaque nouveau message efface l’état d’une proposition précédente. Les essais avec le fournisseur réel utilisent des données inventées ; les tests HTTP synthétiques vérifient également les lignes affectées, exclues et l’absence de modification des fichiers avant confirmation.

## Revue automatique de qualité du travail coordonné

Le coordinateur classe la tâche initiale avant son exécution. Les recherches approfondies, les synthèses et les livrables substantiels reçoivent des critères d'acceptation fixes et observables. Les transformations du chat avec une sortie structurée et les opérations de l'application passent par la planification même si une route directe existe ; les contrats JSON demandés sont validés pendant l'exécution et la correction. Les nouvelles demandes, y compris les transformations courtes du texte inclus, reçoivent un appel de planification du directeur pour classer la tâche complète ; le travail courant n’ajoute aucun appel de revue Gauntlet. Seules les demandes de style délimitées et vérifiées sur un résultat courant peuvent réutiliser le spécialiste précédent sans planification. Les résultats approfondis et les anciens marqueurs de continuation ne déclenchent pas ce raccourci.

Les destinataires configurés pour l’opération sont conservés après la classification, avec une sélection économique dans la route assignée. Un recours temporaire ou un résultat enregistré ne peut pas élargir cette route ; les autres capacités des tâches conservent la sélection existante de l’équipe. Les continuations courantes enregistrent l’exécuteur du travail terminé et le vérifient dans l’artefact de la tâche du même périmètre avant sa réutilisation.

Le manifeste de données revu du backend empaqueté inclut les deux prompts Gauntlet. La vérification des sources et du paquet conserve le rejet des ressources inattendues.

Les clés entre guillemets sont conservées comme des propriétés JSON littérales. Les modèles JSON explicites, y compris le code en ligne ou en blocs après une instruction de sortie, préservent le type racine, les propriétés imbriquées obligatoires et les types des éléments des listes. Les valeurs d’exemple définissent la structure et non les valeurs autorisées ; les listes vides ne précisent pas le type de leurs éléments. Un plan incompatible ou une liste explicite de clés ambiguë arrête l’exécution avant de construire le résultat et ne permet pas de valider un contrat différent. Le même schéma validé gouverne la réparation de la sortie et la correction Gauntlet.

Les revues Gauntlet utilisent un contexte neuf contenant la demande initiale, les critères fixes, le résultat candidat et les preuves des sources dans le périmètre autorisé, sans outils ni délégation. Les preuves absentes ou omises entraînent une vérification incomplète. Un appel de correction séparé préserve le schéma de sortie, puis reçoit une nouvelle revue. La boucle partage les limites d'appels et de temps de la tâche principale, s'arrête après acceptation ou deux corrections consécutives sans amélioration mesurable et propage l'annulation et la révocation des permissions. Les corrections ne répètent aucune action ; une revue interrompue reprend comme incomplète.

Le texte des critiques, les demandes et les instantanés des phases internes ne sont jamais enregistrés de façon durable. Les enregistrements des phases ne conservent que des métadonnées opérationnelles et un résultat vide. Les artefacts privés de reprise conservent le candidat, les critères et les métadonnées des phases selon la rétention existante des exécutions. Les détails du chat, la reprise du flux et les conversations enregistrées n'exposent que l'état d'acceptation, le nombre de revues et de constats non résolus et un motif d'arrêt fini.

## Capacités MCP gouvernées et sources de mémoire des réponses

Les schémas des outils MCP sont conservés intégralement dans le contrat d’arguments de LangChain. L’hôte valide les valeurs exactes des arguments avec JSON Schema avant leur envoi au connecteur et avant la création d’une confirmation gouvernée, y compris les objets imbriqués, les tableaux, les énumérations et les références locales. Les arguments facultatifs restent absents lorsqu’ils sont omis. L’adaptateur de liaison fournit directement les dictionnaires de fonctions MCP et conserve les références récursives locales, au lieu de laisser LangChain les résoudre avec des contraintes affaiblies. Les cibles des références locales sont vérifiées avant l’admission au catalogue ; les références sans cible ou distantes entraînent uniquement le rejet de la capacité malformée. La validation ne récupère jamais de schéma depuis une URL fournie par le connecteur.

`backend/config/mcp_config.py` définit `MCP_TOOL_POLICIES`, dont la clé est la paire exacte `(server_name, tool_name)`. Chaque entrée de confiance déclare `effects`, `minimum_role` et `confirmation`. Les définitions inconnues, y compris celles qui annoncent uniquement `readOnlyHint`, restent indisponibles. Les outils ayant des conséquences exigent au minimum un accès d’éditeur ; les écritures externes et les actions destructrices exigent une confirmation `always` via le flux existant de confirmation à usage unique lié au périmètre. Les annotations du serveur et les champs de politique intégrés ne peuvent pas accorder d’autorisation. L’ancienne liste de noms autorisés du profil ne peut pas accorder d’accès MCP ; les connecteurs doivent être affectés explicitement via le catalogue gouverné des compétences.

Les messages de l’assistant incluent `memory_provenance` dans les événements du flux et l’historique de session. Chaque entrée enregistre l’identifiant de la mémoire, sa révision, son agent propriétaire, son texte, sa catégorie, son périmètre, son état d’activation et son expiration tels qu’ils sont capturés dans le prompt du flux de travail. Les entrées de mémoire sont ajoutées de manière atomique après l’allocation du budget d’instructions et de contexte, avec des identifiants et des révisions explicites ; les entrées qui ne tiennent pas dans le budget sont absentes du prompt comme des sources. La provenance est enregistrée au moment de l’inclusion et n’est jamais déduite de fragments de texte. Ces sources décrivent le contexte sélectionné pour le prompt, sans affirmer que le modèle s’est appuyé causalement sur une mémoire. La correction utilise l’API existante de mise à jour de mémoire dans le périmètre concerné et sa vérification `expected_revision` ; la suppression respecte les mêmes limites d’agent, d’utilisateur et de Vault. La provenance historique conserve la révision initiale après des modifications ultérieures de la mémoire.

## Atelier de la conversation

L’espace de travail dépliable de l’agent dans le chat regroupe les fichiers, l’édition de documents, l’analyse Python, la navigation native et la voix pour la conversation en cours. L’activité des outils et les cartes de confirmation existantes continuent d’afficher la progression. Les reçus de l’atelier sont enregistrés dans `system/agent_workspace.sqlite`, avec un périmètre défini par l’utilisateur authentifié, l’espace de travail, le Vault, l’agent et la conversation. Les changements de périmètre réinitialisent le panneau, annulent les requêtes en attente et révoquent les capacités natives. La file persistante de prompts du navigateur conserve des instructions et des pièces jointes modifiables et réordonnables pour le prochain tour ; un Web Lock sérialise les écritures et la livraison de la file entre les onglets. Les livraisons incertaines sont suspendues pour examen au lieu de rejouer automatiquement une instruction ayant des conséquences.

La sortie de l’assistant utilise le moteur de rendu Markdown partagé, conserve les citations et peut être enregistrée dans une page du Vault puis ouverte depuis le chat. Les sources de mémoire des réponses exposent les révisions exactes enregistrées et utilisent les commandes existantes de correction et d’oubli.

L’accès aux dossiers commence par le sélecteur natif de l’application de bureau. Une attestation signée de courte durée lie le répertoire sélectionné à l’ensemble du périmètre authentifié de l’atelier ; les appelants ne peuvent pas autoriser un chemin arbitraire. Les parcours hors du répertoire par des chemins relatifs, les liens symboliques et les fichiers non réguliers sont rejetés, y compris les FIFO sans bloquer le lecteur. Les transferts exigent une taille en octets et un SHA-256 concordants, n’écrasent jamais un fichier existant et conservent des reçus idempotents. Les autorisations peuvent être révoquées depuis le panneau.

Les sessions de documents capturent la page source et son etag. L’interface affiche un aperçu des différences avant un enregistrement explicite ; leur application vérifie l’etag capturée via l’API existante de modification du Vault. Une page modifiée produit un conflit au lieu d’être écrasée. Les sessions et les reçus d’opérations enregistrés peuvent être rouverts ; un enregistrement incertain conserve la même identité de requête lors d’une nouvelle tentative.

L’analyse Python exige Docker et une image locale déjà installée (par défaut, `python:3.11-slim`). Elle ne se rabat jamais sur l’exécution de code généré sur l’hôte et ne télécharge pas d’image automatiquement. Chaque exécution désactive l’accès au réseau, supprime les capacités et utilise une racine en lecture seule, des limites de ressources, un tmpfs inscriptible borné et un délai de 30 secondes. Seuls les artefacts antérieurs explicitement sélectionnés et dont le hachage a été vérifié sont montés comme entrées en lecture seule. Les utilisateurs peuvent importer des fichiers d’entrée locaux, réutiliser les artefacts conservés, télécharger les résultats vérifiés et arrêter un conteneur en cours d’exécution. Les reçus interrompus restent incertains et ne sont pas exécutés à nouveau automatiquement.

Le pont Electron expose un contrat IPC restreint pour les émetteurs de confiance. Le travail natif est limité à la fenêtre propriétaire et à la conversation authentifiée. Les fenêtres du navigateur disposent d’un bac à sable, de sessions isolées, d’aucun accès à Node ni au preload, de fenêtres surgissantes et de permissions refusées, ainsi que d’une navigation de même origine. Chaque clic ou saisie de texte proposés nécessitent un consentement natif ; la consultation du DOM est en lecture seule et les générations des capacités sont revérifiées avant l’envoi d’entrées natives bornées. Prendre le contrôle, arrêter, révoquer ou remplacer le navigateur invalide les observations et les entrées en attente. La sélection d’une application macOS n’autorise que l’application choisie ; la saisie de texte vérifie le focus et utilise un exécuteur natif annulable. L’action facultative Messages ouvre un brouillon pour examen humain. Les applications empaquetées incluent des descriptions localisées de la finalité de l’automatisation et du microphone sous macOS ; ces descriptions n’accordent pas de permissions du système d’exploitation. Les requêtes de l’agent utilisent une file persistante avec réservation et bail et ne rejouent jamais une action réservée après une déconnexion.

La voix démarre uniquement depuis le bouton explicite du microphone de la conversation. Dans Electron, elle utilise le service local gouverné de transcription Whisper, même si Chromium expose un constructeur de reconnaissance du navigateur. En dehors d’Electron, elle utilise la reconnaissance du navigateur lorsqu’elle est disponible ; sinon, des blocs audio complets et de taille limitée sont envoyés au service local. Le microphone se met en pause pendant le travail de l’agent ou la lecture vocale, et l’enregistrement, les requêtes et la lecture s’arrêtent à la sortie ou lors d’un changement de périmètre. La transcription locale peut télécharger son modèle configuré lors de la première utilisation explicite. La reconnaissance vocale du navigateur utilise le service configuré dans le navigateur. Les instructions vocales rejoignent la même file du prochain tour limitée au périmètre, sans remplacer le brouillon saisi dans la zone de rédaction.

### Voix de sortie partagée

Réglages → IA → Voix enregistre une seule préférence `ai.speech_output` pour le Vault actif. Le chat, les podcasts du lecteur, les fichiers audio de l’agent et l’outil RSS utilisent les mêmes moteur, voix, langue et vitesse dans `backend/services/workspace_speech.py`. La synthèse peut être locale avec les voix installées de macOS ou neuronale d’OpenAI, sélectionnée explicitement. La clé API reste dans le magasin d’identifiants du serveur ; le choix d’OpenAI indique l’envoi du texte et le coût possible. Aucun repli externe automatique n’est effectué. Le moteur local est actuellement disponible uniquement sur macOS.

L’essai de voix utilise un échantillon traduit fixe. La préparation et la lecture ont des états distincts. La coordination audio suspend le microphone pendant la parole de l’app ou la lecture d’un épisode. Arrêter, changer de contexte ou de configuration annule les requêtes et libère les ressources. Les anciens fichiers conservent leur voix jusqu’à leur régénération ; le nouveau cache identifie la configuration effective. La prose est lue sans réciter la syntaxe Markdown ni les blocs de code. La naturalité et la qualité dans chaque langue nécessitent des essais d’écoute ; les tests simulés ne démontrent pas une équivalence avec ChatGPT.

### Réduction du résumé automatique

Le rédacteur du podcast quotidien conserve la composition structurée exacte rejetée entre les étapes bornées de longueur. Il privilégie les résumés originaux ou digests complets avec cette composition. Si seuls cette composition, le registre complet des sujets, les clés des groupes et tous les identifiants des parties originales tiennent, `shorten_composition` effectue uniquement une réduction, sans corps de preuves ni anciens commentaires sémantiques. La requête inclut les comptes actuels et proportionnels et `composition_sha256` : SHA-256 du résultat précédent du modèle encodé en JSON UTF-8 compact, à clés triées et Unicode non échappé. Cela relie la modification au résultat structuré réel précédent, exclusions comprises ; cela ne certifie pas la couverture sémantique. Les textes trop courts sont développés avec les preuves. Toute longueur validée est ensuite soumise aux contrôles de fidélité et de couverture sur tous les résumés originaux ainsi qu’au contrôle du registre de l’épisode complet ; les révisions sémantiques retrouvent les preuves originales. En cas de dépassement du contexte, le repli borné existant demeure ; un refus du fournisseur arrête immédiatement le processus. Les limites d’étapes, d’appels, de routage, de durée, de sortie et de publication restent inchangées.

Les délais de révision dépassés utilisent la même récupération bornée par partitions que l’épuisement de sortie : la détection divise les résumés des sources ou le registre complet des sujets, et la confirmation divise les constats proposés. Chaque enfant conserve la narration actuelle complète et toutes les preuves applicables ; chaque obligation initiale doit recevoir une révision réussie. Chaque partition est strictement plus petite et un échec indivisible reste fatal. L’annulation, le filtrage du fournisseur et les preuves invalides ne déclenchent pas cette récupération. Les délais par opération, les limites de sortie, la concurrence et les exigences de publication restent inchangés.

Les résumés des sources signalent ensemble toutes les citations non littérales. Dans la limite initiale de deux appels et de 300 secondes, une réparation limitée aux citations reçoit les passages concernés sans modification. Les thèmes, résumés et autres citations valides restent immuables. Avant de sauvegarder le point de reprise, les identifiants exacts du correctif, le schéma complet et la présence littérale de chaque citation dans son original sont vérifiés à nouveau ; une réparation invalide arrête le processus. Aucun article, exigence de preuve ou contrôle de publication n’est omis.

La configuration du bot permet de lier `openrouter_route` (`model`, `provider`) à un modèle OpenRouter précis. Un champ vide conserve le routage automatique. Un fournisseur fixe conserve les contraintes de confidentialité, capacités, prix et exclusions, définit `order`, désactive les fournisseurs de remplacement et exige la prise en charge des paramètres. Les refus restent définitifs. La reprise d’un podcast peut actualiser uniquement ce fournisseur explicite pour le même bot et modèle figé ; les sources, instructions et compétences restent figées. Le changement possède sa propre révision et son événement de trace pour ne pas réutiliser les étapes d’une autre route.

### Vérification des originaux et reprise après saturation

Les contrôles locaux de fidélité et de couverture reçoivent chaque passage original complet dans `briefs[].source_text` ; les notes compactes servent à la planification et ne constituent pas l’autorité factuelle finale. Chaque contrôle et confirmation conserve ses originaux et toute la narration courante. Des originaux manquants empêchent toute approbation. Les citations doivent figurer littéralement dans le texte ou le titre original cité, même lorsqu’une note a perdu une conclusion ou condition. Les constats confirmés sur les originaux alimentent la réécriture automatique existante ; la cible globale de mots prononcés et les contrôles de publication restent inchangés.

Les opérations de couverture du podcast peuvent réessayer un HTTP 429 temporaire dans la limite des appels et du délai initiaux restants. L’exécuteur respecte `Retry-After` et `Retry-After-Ms`, conserve la requête exacte et le fournisseur sélectionné et consigne `operation.provider_retry`. Il ne raccourcit pas l’attente du fournisseur et ne crée pas de nouveau délai. La reprise après saturation et les réparations de sortie partagent la même limite d’appels ; limites épuisées, quotas permanents, limites de requêtes nulles et filtrage restent terminaux. Les autres opérations conservent leur gestion des erreurs.

Les requêtes non continues de Chat Completions vers OpenRouter valident les réponses HTTP 200 déjà reçues avant l'analyse structurée du SDK. Une liste de réponses absente, nulle ou vide peut être traitée comme une erreur de protocole de la passerelle dans la limite des nouvelles tentatives déjà configurée dans le SDK, avec le même corps de requête et le même fournisseur. La trace conserve le statut HTTP original, l'identifiant de génération, l'indice de tentative et le statut normalisé pour le SDK. Les erreurs définitives, les refus, les réponses invalides avec consommation, une interdiction explicite de réessayer et les délais hors de la plage prise en charge par le SDK restent des erreurs typées. Aucune réponse invalide ne devient du contenu accepté ; les flux continus et les autres endpoints sont exclus. Les limites d'appels logiques de l'agent et les échéances restent inchangées ; les nouvelles tentatives du SDK peuvent produire des tentatives supplémentaires chez le fournisseur dans leur limite préexistante.

Une `LengthFinishReasonError` du SDK conserve la réponse partielle dans la trace privée existante `model.error`, explicitement marquée comme non acceptée. L’exception originale continue de se propager ; le contenu partiel ne devient jamais une réponse réussie ni une narration. Les règles existantes de masquage des secrets, de portée, de conservation et de suppression du contenu en mode métadonnées seules s’appliquent. La télémétrie opérationnelle reste limitée aux métadonnées. Aucun appel, nouvel essai, budget de sortie ou délai n’est ajouté.

Lorsqu’une opération utilise le client réel avec échéance (`max_retries=0`), le podcast ne peut récupérer une erreur 5xx transitoire ou une réponse invalide normalisée qu’avec un appel logique encore disponible dans le délai original. Une erreur après le dernier appel reste une erreur typée avec les points de contrôle conservés ; elle ne crée jamais d’appel supplémentaire ni de narration de remplacement.

Le raccourcissement automatique éligible en mode bref utilise désormais `composition_length_stream_v1` dès le premier appel de longueur. Le serveur conserve l’objet exact rejeté du modèle et son SHA-256 canonique, fixe les ancrages de tous les groupes éditoriaux originaux et les exclusions, puis fournit les groupes originaux décodés une seule fois avec leurs clés et marqueurs ordonnés. Le modèle renvoie seulement `replacement_tokens` : une liste de mots bornée globalement avec des marqueurs structurels. Il ne retransmet pas les textes originaux et ne choisit pas les exclusions. L’intervalle partagé couvre tout l’épisode, sans plafond par groupe. La restauration vérifie chaque marqueur et groupe, refuse les marqueurs internes narrés et les groupes éditoriaux vides, puis revalide atomiquement le schéma initial des modifications et l’épisode complet avant les audits factuels et thématiques obligatoires. La réparation ordinaire utilise le même flux et la même base immuable dans les deux appels et 300 secondes existants ; routage, raisonnement et budgets de contexte, de sortie et de mots restent inchangés. Les anciens formats de modifications littérales et les transports complets ou plus longs restent disponibles. Les tests locaux établissent le protocole et la préservation ; les performances du fournisseur, l’audio et la couverture matérielle nécessitent encore le parcours réel installé.

Pour les anciennes propositions `composition_length_edits_v1` dont le seul échec concerne le nombre global de mots, la réparation existante peut encore fixer des ancrages valides, disjoints et délimités par des espaces et utiliser un flux global de remplacement. Son intervalle soustrait les mots inchangés mesurés. Une capacité impossible, des ancrages invalides ou chevauchants et les erreurs composées conservent la réparation ordinaire. La validation complète du schéma, de la prose éditoriale et de tout l’épisode reste obligatoire.

Les schémas de révision à plusieurs types de constat imposent les mêmes nombres de citations de narration par constat : omission 0, distorsion/production 1 et doublon 2, avec le même maximum de 32 constats. Une définition partagée des références évite de répéter toute la portée des identifiants de source. Avant de sélectionner une réparation par identifiants de citations littérales, Gnosi vérifie tous les champs fixes de la liste ; une faute que cette réparation ne peut corriger utilise la réparation ordinaire existante dans la même étape de deux appels et 300 secondes. Les réparations de citations préservent les constats, types, détails et identifiants de source ; la validation finale du schéma et des preuves littérales reste obligatoire. Les comptes seuls ne prouvent pas la couverture matérielle.

Le format borné de mots s’applique aussi bien au raccourcissement qu’au développement des textes trop courts. Le développement reçoit toujours les notes originales ou des synthèses complètes et n’utilise jamais le mode de révision réduit sans preuve ; les limites globales de mots, les appels, les délais et les contrôles sémantiques avant publication restent inchangés.

Les confirmations de révision sélectionnent des identifiants de constats attribués par l’application dans une réponse contrainte distincte. L’application retrouve les objets originaux du modèle et valide à nouveau les citations littérales. Les sélections inconnues, dupliquées ou réécrites ne valent jamais approbation ; le découpage conserve les originaux et le script actuels. Les contrats de rédaction et les limites existantes restent inchangés.

Les contrôles de fidélité et de couverture des sources originales exigent au moins un identifiant valide de fragment source par constat dans le schéma de réponse du modèle, conformément à la règle de validation existante. Les contrôles du registre global et les vérifications génériques de la narration conservent leurs formats sans référence source ; la confirmation peut toujours rejeter tous les candidats avec une sélection vide. Les passages originaux, les citations littérales, les tentatives bornées et les contrôles sémantiques avant publication restent obligatoires.

Les contrôles automatiques du podcast utilisent aussi la valeur par défaut de raisonnement optionnel existante pour la planification et la rédaction : OpenRouter désactive le raisonnement uniquement lorsque le modèle exact déclare cette capacité et qu’aucun choix explicite ne figure dans le profil ou le transport natif. Le raisonnement obligatoire ou inconnu et les autres fournisseurs conservent leur comportement. Cela couvre la fidélité, la couverture, la confirmation des constats et le registre de l’épisode complet ; aucun contrôle, passage original, contrôle de citation littérale ou condition de publication n’est supprimé. Le modèle, la route, le plafond de sortie, les appels et les délais restent inchangés. Aucun réglage enregistré du bot n’est modifié ; la réduction du délai et l’audio quotidien complet doivent encore être vérifiés avec le fournisseur réellement configuré. Les points de contrôle validés conservent leurs clés existantes de révision figée et de requête exacte ; cette valeur par défaut ne s’applique que lorsqu’un nouvel appel au modèle est nécessaire.

Lorsqu’une fiche source renvoie des citations non littérales, la réparation bornée existante sélectionne désormais des identifiants attribués par l’application. Chaque identifiant correspond à un seul extrait contigu et inchangé du titre ou du corps original, de 160 caractères au maximum ; tous les caractères non blancs du corps restent disponibles parmi les options, avec l’original complet inchangé. Le schéma du fournisseur limite chaque fragment source concerné à ses propres identifiants admissibles. La restauration ne change que les citations rejetées puis répète le schéma complet et les contrôles de citation littérale ; les thèmes, synthèses et citations déjà valides restent immuables. Les sélections inconnues, issues d’une autre source ou incomplètes échouent dans la limite initiale de deux appels et 300 secondes. Aucun article, contrôle sémantique ou critère de publication n’est supprimé.

La reprise d’un audit divisé conserve la partition liée à la révision figée et à la requête exacte. Elle reconnaît aussi les sous-groupes enregistrés par les versions précédentes : les résultats et confirmations existants sont revalidés, et seuls les sous-groupes manquants sont exécutés. Un résultat vide du groupe parent ne supprime pas les constats confirmés dans les enfants ; leur union est conservée sans doublons. Modifier le texte, les originaux ou la révision crée des clés différentes. Des points de reprise malformés ou des preuves invalides arrêtent toujours le traitement.

Les opérations de couverture du podcast peuvent aussi réessayer un échec de connexion du SDK, y compris via LangChain, lorsqu’il reste un appel logique et assez de temps pour l’attente existante de cinq secondes et la réponse. La requête, le modèle/fournisseur et le délai initial sont conservés ; l’annulation interrompt l’attente. La panne de transport enregistre son type sans inventer de statut HTTP. Un budget d’appels ou de temps épuisé arrête toujours le traitement en conservant le travail validé ; les autres opérations gardent leur comportement.

Les réponses structurées acceptent un objet ou tableau JSON complet suivi uniquement d’une fermeture racine répétée ou des fragments finaux vides `<function` et `<function=`. Le document entier est conservé et reste soumis aux validations du schéma et de l’opération. Un second document JSON, de la prose, un appel d’outil nommé, un document incomplet et les nombres non finis restent rejetés. Le texte non structuré ne change pas. Cela traite le défaut de format observé du fournisseur sans perdre de conclusions ni consommer un autre appel au modèle ; les autres réponses invalides conservent la réparation bornée existante.

Les réglages vocaux enregistrent automatiquement les modifications, regroupent les changements rapides et terminent l’enregistrement à la fermeture du panneau. Les écritures en attente ou en échec désactivent l’aperçu ; une action permet de réessayer. Changer de Vault n’enregistre pas le brouillon du Vault précédent dans le nouveau Vault.

## Réglages de voix partagés et enregistrement automatique

Le chat, les podcasts du Lecteur et l’audio généré partagent la configuration vocale enregistrée dans le Vault actif. Le formulaire modifiable enregistre automatiquement les changements de fournisseur, de voix et de langue avec le gestionnaire partagé de brouillons et affiche leur état. Toute modification arrête l’essai en cours ; un essai nécessite une configuration enregistrée et disponible. Un changement de Vault empêche le formulaire qui se ferme d’enregistrer avec le contexte du nouveau Vault. La disponibilité de la voix locale et les identifiants du fournisseur neuronal restent des prérequis indépendants.

## Couverture dans le corps des notes

La révision de lecture vérifie aussi la couverture conceptuelle dans le corps des notes : les étapes argumentatives, les conditions et le caractère provisoire des prémisses doivent rester expliqués. Une citation littérale ou un marqueur de couverture ne suffisent pas à établir cette couverture. La politique de révision 9 invalide les anciens lots de révision tout en conservant les interprétations payées, les cartes et les originaux complets ; le critère sémantique renforcé exige une nouvelle révision par le modèle. Les contrôles mécaniques de citations et de prose restent obligatoires et ne certifient pas à eux seuls la qualité sémantique.

## Routage par rôle préféré des compétences et classification des demandes

En mode de routage de modèles `adaptive`, `backend/services/agent_model_strategy.py` résout `preferred_role_from_runtime` à partir des compétences actives dans le `resolved_runtime` du profil selon l’ordre de priorité `expert`, `director`, `documentalist`, `administrative`, `allrounder`, `worker`. `backend/agent/model_router.py` (`classify_request`, `route_model`) combine cet indice `preferred_role` avec une classification des demandes renforcée (tokenisation avec `_TOKEN_RE`, détection de blocs de code délimités, détection de questions ou lignes à plusieurs étapes et critères plus stricts pour les requêtes simples) tout en maintenant l’autorité des contraintes strictes de routage (`backend/services/agent_routing_policy.py`). `backend/services/agent_operation_catalog.py` expose les métadonnées d’opération des compétences afin que les opérations pilotées par le catalogue participent au même routage sensible aux capacités.

## Application groupée de modèles avec confirmation

Une demande peut déclencher une proposition d’écriture. L’agent doit disposer du résultat d’un outil pour annoncer la réussite. Pour `bulk_apply_template`, l’index limite la recherche. Gnosi vérifie les lignes sélectionnées dans les fichiers actuels et lie la confirmation aux versions du modèle et des lignes, y compris les indicateurs des métadonnées annexes.

Les versions sont vérifiées à nouveau lors de l’exécution. Le service compare le modèle lu et vérifie chaque ligne sous verrou d’écriture avec `expected_etags`. Une modification du modèle arrête l’opération. Une modification concurrente reste intacte et donne lieu à un conflit. Les autres lignes peuvent être mises à jour. Vérifiez les résultats et actualisez la sélection avant de réessayer.

### Mise en gras dans un article

Le profil Editor peut utiliser une liste ordonnée de modèles. Pour la mise en gras, le modèle choisit des identifiants de passages de l’article. L’éditeur présente la sélection dans l’ordre du texte original et applique la mise en forme à ce texte. La cible de 15 à 20 % guide la sélection. Vérifiez que les passages en gras expriment des idées complètes et que le texte reste intact.
