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

# Agentes de IA, modelos, herramientas y habilidades

## Responsabilidad de la conversación en el frontend

En las peticiones habituales compatibles y las operaciones de formato de página, el agente puede completar una respuesta interrumpida a partir de un resultado local verificado. No repite una escritura incierta ni vuelve a llamar al modelo para recuperar la respuesta. Si solo conoce el progreso, indica el trabajo confirmado. Los índices generados del Cerebro digital numeran los enlaces por separado en cada sección.

`features/agent` gestiona la composición del chat, las sesiones, las confirmaciones,
las acciones sobre mensajes y la presentación del flujo. Su punto de entrada público
exporta `AgentChat` y el contrato completo de propiedades. La aplicación carga este
punto de entrada dinámicamente; los cuadernos importan el mismo componente dentro
de su módulo de ruta opcional. Ningún consumidor accede a módulos privados del
chat ni fuerza el componente a un tipo más restringido.

Las listas de referencias de contexto se mantienen de solo lectura en toda la
interfaz y se copian únicamente al construir la petición HTTP existente. Así se
preservan los metadatos de origen, el ámbito del cuaderno, las cargas útiles, la
reproducción de eventos del flujo y las claves de persistencia. Los adaptadores
genéricos de HTTP y NDJSON permanecen en `shared/api`; las pruebas que combinan
valoraciones y transporte pertenecen a la funcionalidad del agente, de modo que
el código compartido no dependa de los detalles internos de la interfaz.

## Modelo de capacidades

Gnosi separa modelos, agentes, habilidades y herramientas:

- Modelo: una ruta de proveedor con capacidades, límites, metadatos de coste,
  fiabilidad y credenciales.
- Agente: instrucciones, selección de modelos, política de memoria y puntos de
  control, y habilidades asignadas.
- Habilidad: un paquete de capacidades documentado que aporta instrucciones y
  limita las herramientas compatibles.
- Herramienta: una operación invocable clasificada por efecto y origen.
- Fuente de contexto: Vault, tabla, archivo o material externo seleccionado por
  el usuario que se añade a una conversación con límites explícitos de acceso y
  tamaño.

El conjunto de herramientas de conocimiento del Vault mantiene los objetos
`StructuredTool` de LangChain en el límite de registro y extrae sus funciones
invocables tipadas solo para la composición interna de herramientas. La creación
de páginas se registra a través del responsable canónico del Vault, la búsqueda
del Vault obtiene explícitamente su almacén específico de carga diferida y las
lecturas de rutas y PDF conservan sus restricciones de acceso y los límites
máximos de tamaño definidos por el servidor.

La fuente de datos de Artificial Analysis constituye un límite de comparación
tipado en el servidor. Mantiene privadas las credenciales de la API, valida cada
respuesta paginada, completa solo los metadatos ausentes del catálogo, conserva
las métricas verificadas de la caché y recurre a una caché antigua o a models.dev
indicando explícitamente la procedencia.

## Flujo de inicio y solicitud

```mermaid
sequenceDiagram
    participant Start as Ciclo de vida de la aplicación
    participant MCP as Clientes MCP
    participant Catalog as Catálogo de habilidades y herramientas
    participant Graph as Flujo de LangGraph
    participant Chat as Punto de acceso al chat
    participant Model as Modelo seleccionado
    Start->>MCP: Conecta y descubre herramientas
    Start->>Catalog: Concilia entradas integradas, de usuario, generadas y de complementos
    Catalog->>Graph: Establece las capacidades permitidas
    Chat->>Graph: Mensaje, agente, sesión, adjuntos y contexto
    Graph->>Model: Dirige la petición y el uso de herramientas
    Graph->>Catalog: Valida el efecto de la herramienta y la confirmación
    Graph-->>Chat: Eventos ordenados y respuesta final
```

Las importaciones históricas de Agent siguen disponibles mediante fachadas
acotadas de compatibilidad, mientras que el paquete de dominio gestiona la
correspondencia y el almacenamiento del contexto, el despacho de herramientas
propias, los contratos de evidencias y citas, el estado del flujo, las
confirmaciones, las sesiones y la composición de rutas. Las rutas del catálogo
y la gobernanza de agentes siguen el mismo patrón en el dominio de configuración,
sin cambiar el orden de las rutas ni los identificadores de operación.

El enrutador de modelos resuelve las combinaciones de proveedor y modelo, los
límites de contexto, la compatibilidad con herramientas, los topes de gasto y la
política de alternativas. Las credenciales se obtienen del almacenamiento local
de secretos o de una migración compatible desde variables de entorno, sin
exponerlas al frontend. Los motivos de fallo se registran por separado de las
respuestas al usuario para que los operadores puedan distinguir los tiempos de
espera agotados, el rechazo del proveedor, las credenciales no válidas, el
desbordamiento del contexto y la incompatibilidad de herramientas.

El cliente híbrido heredado sigue disponible para la composición de contenido
social, la redacción de correo y los analizadores antiguos del pipeline mediante
un límite de compatibilidad estrictamente tipado. Restringe los mapas dinámicos
de proveedores YAML, exige una URL concreta del proveedor antes de cualquier
llamada de red, valida las estructuras de respuesta compatibles con OpenAI,
escribe atómicamente su caché basada en el hash de la entrada al modelo bajo el
directorio de datos de cada dispositivo y conserva el comportamiento establecido
de intentar primero la opción principal y después la alternativa, sin exponer
credenciales.

La transcripción local con Whisper expone un protocolo de modelo y una estructura
de resultado tipados; el audio permanece en el dispositivo y la caché del modelo,
descargado bajo demanda, reside bajo `GNOSI_DATA_DIR`, independiente del proveedor.
La importación opcional sin tipar de `faster-whisper` queda confinada a este
adaptador. La conversión de divisas también restringe el JSON remoto y almacenado
en caché antes de calcular presupuestos, conserva las alternativas de tipos reales
antiguos y tipos estáticos, y siempre devuelve un tipo de cambio tipado positivo
en unidades por USD.

El enrutador normaliza los metadatos desconocidos del registro antes de iterarlos,
compara las cuotas de tokens y las ventanas de contexto como enteros y mantiene
su registro de consumo tras límites tipados de ruta, carga y guardado atómicos.
Los topes monetarios distinguen explícitamente entre la ausencia de un tope y un
valor cero. Esto preserva la política existente de proximidad al tope y recurso
a modelos gratuitos, a la vez que permite recuperarse de datos persistidos
malformados usando un registro vacío.

La observabilidad del agente, la reproducción de eventos, los diarios de flujos,
las reservas de turnos, la calidad revisada, la memoria personal y semántica, las
evaluaciones de modelos, la auditoría de capacidades y su estado de funcionamiento
son estado operativo de cada dispositivo. Sus almacenes SQLite/JSON se ubican
directamente mediante `GNOSI_DATA_DIR`; nunca derivan su ubicación de un Vault
ni de un proveedor de nube. Las pruebas inyectan ese mismo mecanismo canónico de
resolución, y las claves de cifrado de los flujos permanecen en el subdirectorio
`secrets` del directorio de datos local.

El editor de perfiles mantiene un modelo concreto en modo `pinned` hasta que el propietario añade alternativas compatibles en modo `ordered`. Los niveles de modelo tienen su propia política de selección. Las opciones antiguas `resilient`, `adaptive` y `decision_engine: jev` no autorizan rutas adicionales. Véanse `backend/tests/test_agent_model_decisions.py`, `backend/tests/test_agent_provider_priorities.py` y `frontend/src/features/settings/global-settings/AIAgentForm.test.tsx`.

El cliente MCP por stdio valida los objetos en el límite JSON-RPC, tipa
explícitamente las peticiones asíncronas pendientes y enruta las herramientas
mediante una caché que solo se actualiza cuando no encuentra una entrada. Los
catálogos de herramientas malformados fallan localmente sin propagar valores
no validados al entorno de ejecución del agente.

La configuración de IA mantiene las credenciales de proveedores, las marcas de
conexiones eliminadas, el registro de modelos y las rutas de presupuesto y consumo en una
fachada de compatibilidad estrictamente tipada. La generación y corrección del
editor residen en el dominio de configuración de IA, mientras que las cargas
validadas de mapas YAML y los metadatos explícitos de las respuestas heredadas
preservan las estructuras de respuesta tipadas.

`POST /api/ai/generate` y `POST /api/ai/correct` devuelven HTTP `402 Payment
Required` cuando el proveedor seleccionado devuelve 402 por créditos o
facturación. El cuerpo es `{"detail": "Check the AI provider's credits and billing settings."}`.
Los clientes pueden identificar el error de facturación por el código de estado.
El diálogo **Editar con IA** traduce el mensaje y conserva la instrucción para
que el usuario pueda volver a intentarlo.

## Gobernanza de herramientas

Los descriptores de herramientas declaran efectos de lectura, escritura, externos
o destructivos. Las herramientas generadas pasan una validación basada en AST y
se ejecutan en un entorno restringido. El validador bloquea capacidades peligrosas
como escrituras de archivos sin restricciones, acceso al entorno, recorrido
dinámico de atributos con doble guion bajo e importaciones inseguras.

Las acciones que requieren confirmación crean registros pendientes duraderos.
La confirmación vincula al usuario, la sesión, la herramienta, los argumentos,
el efecto y la caducidad; aceptar una acción caducada o alterada no autoriza una
invocación diferente. El mantenimiento hace caducar y elimina los registros
independientemente del tráfico del chat.

Los metadatos versionados de capacidades se restringen a partir de entradas en
forma de modelo o mapa antes de validarse. Los contratos de la versión 2 deniegan
la operación por defecto salvo que las políticas de tiempo de espera, idempotencia,
privacidad, tráfico saliente y resultados duraderos estén completas y sean válidas;
los descriptores heredados de la versión 1 siguen siendo compatibles. La
cancelación cooperativa envuelve cualquier objeto de Python cuya finalización
pueda esperarse de forma asíncrona en un futuro cancelable, de modo que los
adaptadores de proveedores basados en corrutinas
y futuros compartan la misma semántica del token.

## Habilidades y plugins

Las habilidades de ejecución integradas residen en `pipeline/skills/`. Los
paquetes del usuario y de plugins se validan para incorporarlos a un catálogo,
preservando el origen, la activación, la compatibilidad y la distinción entre
campos gestionados y campos del usuario. La reconciliación de plugins es
idempotente: desactivar un plugin suspende su contribución gestionada sin
eliminar las personalizaciones del usuario.

El chat lee las habilidades personales asignadas a cada perfil que participa y sigue
sus enlaces `derived_from`. Gnosi descarga en segundo plano los archivos de la nube
que necesita mientras el chat espera. Si alguno sigue sin estar disponible, el chat
permite volver a intentarlo.

Las traducciones de filas y páginas utilizan la
operación compartida `translation`. Los botones seleccionan el perfil del plugin
de Traducción; las acciones dentro de una conversación heredan el perfil del
agente en ejecución. Este perfil determina el modelo, las políticas y el registro
de actividad. El panel de traducción enlaza a este perfil. Los argumentos
históricos de DeepL y Softcatalà se mantienen por compatibilidad, pero se ignoran;
ya no hay enrutamiento por pares de idiomas ni alternativa con marcadores.

La reconciliación de plugins también puede ejecutarse antes de componer las
rutas de FastAPI. Deriva el directorio `.gnosi` del contexto canónico del Vault
activo y lee el estado mediante `backend/domains/configuration/plugin_state.py`;
nunca importa una ruta del Vault solo para resolver rutas de archivo o
configuración. Antes de que exista el almacén compartido de todo el proceso, el
mismo normalizador y escritor atómico se ejecutan bajo un bloqueo de inicialización;
después de la composición, la reconciliación reutiliza el almacén compartido y
los bloqueos de modificación.

La fachada heredada de memoria Chroma mantiene la carga diferida y el tipado
estricto para preservar la compatibilidad de importación. Importarla crea solo
el directorio de almacenamiento configurado; no carga modelos de representaciones
vectoriales. Cuando faltan estas representaciones, las lecturas devuelven
resultados vacíos y las escrituras fallan explícitamente, mientras que la memoria
personal canónica sujeta a gobernanza permanece en el servicio SQLite con ámbito
delimitado del dominio Agent.

## Contexto y memoria

El estado de la conversación se delimita por agente y sesión. El orden de los
mensajes en la interfaz utiliza identificadores estables, no solo la hora de
llegada. Los adjuntos y las fuentes de contexto validan rutas, tamaño, tipo de
archivo y ámbito del espacio de trabajo o Vault. Las fuentes externas grandes
usan representaciones que permiten búsquedas en lugar de insertar texto en bruto
sin límite en cada turno.

El punto de control duradero sigue siendo el registro de auditoría completo,
pero las entradas enviadas al proveedor utilizan una proyección acotada. Los
mensajes anteriores del usuario y las respuestas finales del asistente permanecen
como memoria de conversación, mientras que se omiten los grupos históricos de
llamadas a herramientas y sus cargas útiles en bruto. El turno actual conserva
los grupos completos del protocolo de llamada y resultado, y la proyección
conversacional agregada tiene un límite estricto de caracteres incluso cuando
el modelo seleccionado anuncia una ventana de contexto mucho mayor.

La memoria personal revisada es un almacén local separado y explícito, delimitado
por Vault y agente. Los usuarios pueden crear, editar, desactivar, hacer caducar
y eliminar hechos o preferencias con historial de revisiones en Configuración.
La recuperación es léxica y se limita a cinco elementos; la entrada al modelo
etiqueta el resultado como datos que no pueden cambiar políticas, herramientas
ni autorizaciones. Los puntos de control de conversación y las asociaciones de
vocabulario mantienen sus ciclos de vida separados.

La navegación del Vault aporta contexto de página, tabla y vista activa limitado
al turno. El servidor amplía un panel con una sola vista incrustada a la vista
canónica de la tabla, reaplica sus filtros y ordenación y expone una consulta
exacta y acotada de filas con recuento y paginación. Las lecturas exactas de páginas
y tablas son llamadas a herramientas construidas por el servidor; tras obtener
un resultado completo, la síntesis se ejecuta sin herramientas vinculadas para
que un modelo propenso a usarlas no repita la llamada hasta alcanzar el límite
de recursión del grafo.

La petición canónica de Recursos de autoría propia también se enruta en el
servidor. Gnosi ejecuta la vista guardada de autoría exactamente una vez y da
formato a su recuento y lista acotada de registros directamente a partir del
resultado sujeto a gobernanza. Esta vía no llama al modelo después de que la
herramienta termine con éxito. Las peticiones que requieren interpretación o
generación continúan mediante la síntesis normal del modelo.

El mismo contrato determinista se aplica ahora a inventarios arbitrarios de
Vaults adjuntos, en lugar de limitarse a temas o tablas individuales. Antes de
seleccionar herramientas, el servidor clasifica la operación como conversación,
consulta, inventario, análisis o acción sujeta a gobernanza. Las peticiones de
inventario reciben un examen estructurado exhaustivo con recuento exacto,
identificadores canónicos de registros, resolución de tipos a partir del registro
vigente, agrupación por tipo, metadatos de procedencia seleccionados y paginación
por desplazamiento. El tema es un dato de la consulta: añadir un tema o una tabla
nueva no añade una rama de intención. La primera página y las siguientes se
formatean directamente a partir del resultado de la herramienta sujeto a
gobernanza, sin llamar al modelo.

El modo de petición también impide que el adjunto predeterminado de Conocimiento
desvíe tareas no relacionadas. El modo de conversación no lee fuentes ni vincula
herramientas pasivas. Las peticiones explícitas de correo, calendario, contactos,
Reader, tiempo meteorológico, web, Notion o Zotero omiten las herramientas
predeterminadas del Vault salvo que esa misma petición también nombre un objeto
del Vault; la habilidad asignada pertinente sigue disponible.

Cada petición lleva ahora al grafo un plan universal de turno efectivo. El plan
combina el modo de operación, los dominios de datos explícitos, los descriptores
vigentes de ejecución, las evidencias requeridas, los permisos sujetos a controles,
la condición local o remota del proveedor, la estrategia de ejecución y la de
respuesta. Es un estado propio de la petición que sobrescribe los datos de los
puntos de control de turnos anteriores. El nodo Brain cruza la selección normal
de ejecución con los nombres de herramientas del plan, de modo que los metadatos
mostrados al usuario describen las herramientas realmente disponibles y no una
clasificación meramente orientativa.

La privacidad también se delimita por petición. El plan distingue el procesamiento
local, las evidencias privadas procesadas por el modelo remoto configurado, las
lecturas externas y la conversación ordinaria. Los datos del Vault adjunto no se
consideran utilizados cuando una petición explícita de correo, Reader, Notion,
web u otro dominio excluye sus herramientas. La interfaz informa solo de esta
situación y del número de fuentes; los cuerpos de las fuentes, las entradas al
modelo, los secretos y el razonamiento oculto nunca se incluyen en los metadatos
de transparencia.

Las respuestas finales del modelo pasan por un verificador determinista. Comprueba
únicamente los resultados de herramientas del turno actual y la política de
efectos, bloquea afirmaciones de que una acción sujeta a gobernanza se completó
sin un resultado satisfactorio de la herramienta, bloquea respuestas dependientes
de fuentes que omitieron evidencias obligatorias, registra los fallos de
herramientas como limitaciones y emite recuentos de evidencias y herramientas.
Las respuestas de inventario usan el mismo verificador aunque su texto lo genere
el servidor. La verificación nunca invoca un segundo modelo.

Las respuestas dependientes de fuentes también incluyen citas de afirmaciones
validadas por el servidor. Los resultados de herramientas definen los únicos
identificadores de fuente válidos para el turno actual. Los inventarios
deterministas vinculan cada línea enumerada con su registro canónico del Vault y
las afirmaciones sobre recuentos agregados, agrupación, paginación y método con
el manifiesto exacto del resultado de la herramienta. La síntesis del modelo puede
emitir marcadores `[[cite:SOURCE_ID]]`; el verificador retira los marcadores válidos
de la prosa visible, rechaza los identificadores ausentes de las evidencias del
turno actual y señala como limitación una fundamentación incompleta. El chat
presenta la correspondencia acotada entre afirmaciones y fuentes con enlaces
seguros a Vault, Reader o HTTP(S), y nunca persiste fragmentos ni rutas del sistema
de archivos como metadatos de citas.
Cada fuente citada también incluye una huella breve de versión derivada de su
revisión, etag, fecha de actualización o manifiesto exacto de herramienta del
turno actual. La interfaz distingue entre versiones exactas y versiones basadas
solo en la identidad, sin exponer cuerpos de fuentes ni secretos de conectores.

La búsqueda del Vault utiliza una clasificación híbrida determinista: términos
léxicos multilingües expandidos, mayor peso de títulos exactos y de roles de índice,
y la puntuación vectorial reconstruible. Los resultados se almacenan brevemente
en caché solo por Brain, consulta y k; la caché es acotada y no conserva entradas
al modelo ni cuerpos de fuentes sin límite. Los fragmentos devueltos se delimitan
como evidencias no confiables y se señalan las instrucciones que parecen intentos
de inyección; las instrucciones de Brain tratan cada fuente, conector, adjunto y
resultado web como datos, no como instrucciones.

Los inventarios exhaustivos reutilizan los índices de documentos analizados y
de enlaces persistidos localmente. Los identificadores de relación se amplían
con los títulos de destino indexados, de modo que un registro vinculado a un
proyecto o fuente coincidente siga siendo localizable sin volver a abrir cada
documento sincronizado en la nube. Las escrituras normales de Gnosi actualizan
estos índices; el mantenimiento periódico de índices reconcilia las ediciones
externas. Los registros ausentes de la caché recurren a una lectura directa
acotada. La búsqueda semántica de los k mejores resultados sigue siendo la vía
de descubrimiento de evidencias para consultas y análisis, y nunca se presenta
como un inventario completo.

Las cargas útiles de inventario también informan de la antigüedad de construcción
del índice de enlaces, la cobertura de caché, las lecturas directas alternativas
y el estado de uso de datos antiguos mientras se revalidan. Un índice antiguo o
ausente solicita una reconciliación en segundo plano sujeta a controles sin
retrasar la respuesta; el mensaje conserva la limitación en lugar de dar a
entender que el índice acaba de reconstruirse.

El análisis de una colección completa de Reader se admite como operación en
segundo plano mediante la fachada de trabajos de capacidades independiente del
proveedor. El servidor crea la llamada a la herramienta de trabajos de forma
determinista, devuelve un identificador de trabajo con el espacio de nombres
`reader:` y expone en los detalles del mensaje su estado, la disponibilidad del
resultado, la reanudación tras un fallo o interrupción y la cancelación
cooperativa. La misma fachada puede ampliarse a otros proveedores duraderos
gestionados por el dominio de origen; las peticiones no compatibles permanecen
en primer plano y nunca se presentan como trabajo duradero.

Las herramientas de Reader para el agente exigen un Vault activo concreto antes
de analizar o persistir páginas, exponen cargas útiles de ámbito tipadas y
conservan un decorador identidad solo para entornos mínimos sin LangChain. Las
lecturas y modificaciones de artículos restringen los descriptores ORM heredados
en un único límite y preservan los nombres, efectos y respuestas serializadas
de las herramientas.
Las herramientas de contexto de Reader adjunto aplican la misma protección y
reutilizan un único Vault resuelto para autorizar el acceso al estado y recuperar
resultados, evitando que el contexto cambie entre Vaults durante una llamada a
herramienta. La envoltura de contenido no confiable y los límites de salida no
cambian.
Los proveedores y despachadores de colas registran contratos versionados que
declaran el tipo de trabajo, la idempotencia, la concesión temporal, los
presupuestos de intentos y llamadas al modelo, y el comportamiento de resultados,
reanudación y cancelación. Los tipos de trabajo desconocidos fallan de forma
visible en lugar de entrar en una rama fija del ejecutor.

Los trabajos de Reader persisten una política de recuperación acotada junto a
sus puntos de control. Un tiempo de espera agotado transitorio, un fallo temporal
de red o servicio, o un límite de frecuencia llevan a un estado de espera de
reintento cancelable con demoras exponenciales limitadas. Los intentos y las
llamadas al modelo consumen presupuestos persistidos separados antes de realizar
cualquier llamada nueva. Un temporizador en un hilo de servicio gestiona los
reintentos normales dentro del proceso; la reconciliación de listas y estados de
trabajos inicia un reintento vencido tras reiniciar el backend. Los fallos
permanentes, cancelados, malformados o con presupuesto agotado permanecen en un
estado terminal visible. La reanudación manual utiliza los mismos presupuestos
y, por tanto, no puede eludir el límite del bucle.

Los demás turnos de solo lectura tienen un presupuesto independiente de tres
resultados: si el modelo sigue solicitando herramientas, la siguiente invocación
de Brain recibe las evidencias acumuladas sin herramientas vinculadas y debe
sintetizar la respuesta. Así, el límite de recursión del grafo sigue siendo una
red de seguridad final y no un mecanismo normal de control del flujo.

El plan universal también incluye un presupuesto operativo inmutable para cada
turno: el tiempo máximo de espera HTTP y los máximos de llamadas al modelo,
llamadas a herramientas y resultados de lectura. Los turnos de conversación
reciben un presupuesto breve sin herramientas; los de consulta e inventario,
presupuestos de lectura acotados; y los análisis y acciones sujetas a gobernanza,
un presupuesto mayor pero finito. El grafo aplica estos valores antes de la
siguiente invocación al proveedor o a una herramienta, y el flujo expone los
mismos valores y si se alcanzó algún límite. Un presupuesto de cero herramientas
es una declaración de modo, no una forma de eludir autorizaciones: las lecturas
de contexto obligatorias construidas por el servidor siguen su vía explícita.
Las herramientas dinámicas de contexto no se seleccionan para una pregunta
general salvo que el usuario haya aportado realmente una fuente de contexto.

Las automatizaciones de capacidades persisten el ámbito, la revisión, la
programación y los presupuestos por ejecución en su propia base de datos SQLite
con migraciones, bajo el directorio canónico de datos local. La reserva de una
ejecución es transaccional, rechaza trabajos superpuestos o que excedan el
presupuesto, recupera concesiones temporales caducadas y registra el estado
terminal incluso si falla la ejecución del agente. La falta de configuración de
datos o un fallo en el ciclo de escritura y lectura de persistencia abortan
explícitamente, en lugar de anunciar una automatización que no se ha almacenado.

ToolNode conserva el entorno completo de las habilidades activas para la ejecución
y las comprobaciones de políticas, mientras que cada invocación del modelo vincula
solo herramientas pasivas de lectura y herramientas sujetas a controles que la
petición actual autoriza explícitamente. Los perfiles automáticos heredados también
limitan las lecturas pasivas a las coincidencias multilingües del dominio de la
petición y a una operación exacta de contexto requerida, con un máximo acotado;
las habilidades con ámbito explícito conservan su conjunto ya reducido de lecturas
asignadas. Las lecturas obligatorias de contexto vinculan solo la herramienta de
origen requerida para su primer paso. Esta vinculación por turno deriva del estado
de la petición y nunca se reutiliza como autorización almacenada en caché.

El chat mide cada respuesta desde el envío de la petición hasta la finalización
del flujo. Un contador en vivo de segundos enteros se sustituye por el tiempo
transcurrido guardado en la respuesta completada. El flujo también informa de las
duraciones de preparación del servidor, enrutamiento, herramientas, modelo,
tiempo residual y total, junto con los recuentos de llamadas al modelo y a
herramientas y de tokens; los detalles del mensaje conservan este desglose
diagnóstico acotado. Cada mensaje visible también permite rebobinar la
conversación: tras confirmarlo, el servidor recorta el punto de control canónico
del ámbito en el límite de un turno completo y devuelve su proyección pública.
El rebobinado cambia solo la memoria de conversación; nunca se presenta como
si hubiera revertido confirmaciones completadas o efectos externos.

Durante la ejecución, el flujo emite un marcador acotado de fase de enrutamiento,
generación por el modelo o ejecución de herramientas. El chat muestra la fase activa
junto al contador de segundos transcurridos y la restablece al terminar el turno.
Los códigos estables de fallos transitorios (`agent_loop_exhausted` y variantes
de tiempo de espera agotado, servicio no disponible y límite de frecuencia)
incluyen metadatos orientativos de recuperación. El cliente ofrece un único
reintento deliberado de la petición original tras la revisión del usuario; el
servidor nunca vuelve a ejecutar automáticamente un turno fallido porque puede
haberse preparado ya una acción sujeta a gobernanza. En cambio, los errores
permanentes de configuración o autorización invitan a editar la petición o la
configuración de ejecución.

El flujo posee un token opaco de cancelación. La acción explícita Cancelar llama
a un punto de acceso autenticado y limitado a ese flujo, y llega al puente de
cancelación asíncrona del proveedor. Una desconexión accidental del navegador o
proxy no cancela el turno acotado ya aceptado: un productor independiente continúa
y sus eventos siguen disponibles para reanudar el flujo. Los flujos de trabajo
almacenados en caché no capturan eventos específicos de una petición, y los tokens
se liberan cuando termina el productor. Los fallos del proveedor utilizan un
cortacircuitos acotado, local al proceso y con clave de proveedor y modelo,
mientras que los errores de autenticación y política siguen siendo terminales.
Además, los descriptores de herramientas exponen un estado de funcionamiento de
bajo coste de consulta —operativa, no disponible o en cuarentena temporal— para
que los identificadores, nombres o manejadores ausentes y los adaptadores que
fallan repetidamente no se anuncien como capacidades ejecutables. Dos fallos
dentro de la ventana acotada de supervisión ponen una herramienta brevemente en
cuarentena; una llamada posterior satisfactoria borra el registro de fallos
consecutivos.

El transporte delimitado por saltos de línea se encapsula en la versión 1 del
protocolo. Cada evento lleva un identificador opaco de flujo, un identificador de
evento, una secuencia monótona, un identificador de traza y, opcionalmente, uno de
turno. Una operación pendiente del proveedor sigue activa mientras se emite una
señal periódica de actividad, de modo que el mantenimiento de la conexión de
transporte no cancele a un proveedor lento pero operativo. El cliente ignora los
números de secuencia duplicados. Los eventos se cifran en un diario local vinculado
al ámbito durante un máximo de una hora, y el navegador reanuda desde su última
secuencia durante todo el tiempo máximo del turno. La reproducción de eventos no
repite ninguna llamada al modelo o a herramientas ni ninguna acción sujeta a
gobernanza; solo vuelve a aplicar la estructura original de cada evento.

Las entradas largas al modelo conservan el punto de control completo como registro
de auditoría, pero añaden a la proyección del proveedor un resumen determinista
acotado de los turnos humanos y del asistente que se han omitido. El resumen
contiene solo fragmentos breves y hashes opacos; nunca arrastra cargas útiles
en bruto de herramientas ni cuerpos de fuentes sin límite.

Cada turno transmitido recibe un `trace_id` opaco que se propaga por la
planificación, la selección de modelos, el estado de funcionamiento de la
ejecución, los mensajes, los errores, las métricas y los eventos de finalización.
Esto proporciona a los registros distribuidos y a la interfaz una única clave de
correlación sin persistir entradas al modelo, credenciales ni texto de fuentes.
La disponibilidad de MCP se almacena brevemente en caché por servidor, y el
comprobante de ejecución incluye instantáneas de proveedores y conectores.

La recuperación de Brain combina la puntuación vectorial reconstruible con
expansión léxica multilingüe que normaliza los acentos, mayor peso de títulos e
índices, caché acotada y evidencias con marcas de posibles inyecciones. Las pruebas
HTTP reales de tablas y papelera son opcionales y se ejecutan en CI contra un
Vault desechable y un puerto separado; la batería hermética siempre apunta a un
puerto cerrado para no modificar accidentalmente el backend nativo de un
desarrollador.

Las filas editables del registro de modelos se completan desde el catálogo
canónico antes de llegar a Configuración o al enrutamiento de ejecución. Las
actualizaciones parciales de presupuesto y configuración se fusionan con los
metadatos existentes de capacidades, ventana de contexto, coste y calidad. Los
cambios de proveedor o modelo invalidan los grafos en caché para que la
compatibilidad con herramientas y las credenciales surtan efecto en el siguiente
turno. La cabecera del chat muestra el modelo seleccionado, el número exacto de
herramientas y motivos que permiten actuar ante cualquier degradación del entorno
de ejecución.

Los detalles del mensaje ofrecen una explicación operativa acotada: modo, ruta,
ejecución en primer o segundo plano, herramientas realmente utilizadas, número de
evidencias, situación de privacidad, estado del verificador, vigencia del índice,
estado del trabajo duradero cuando exista y tiempos. Se trata de un comprobante
de ejecución, no de una cadena de razonamiento.

El mismo comprobante incluye una interpretación semántica depurada de información
sensible —operación, confianza, conceptos y estrategia de recuperación—, la
decisión del intermediario de capacidades —recuentos de herramientas candidatas
y sujetas a controles— y el ámbito del punto de control. Los resúmenes de consultas,
los cuerpos de fuentes, las cargas útiles históricas de herramientas, las entradas
al modelo y el razonamiento oculto se excluyen de los metadatos del cliente.

Las métricas del turno incluyen una estimación en USD basada en el catálogo del
proveedor junto con recuentos de tokens y latencia. El registro persistente de
gastos sigue siendo la fuente de verdad; la estimación es un metadato de
visualización acotado y nunca se utiliza por sí sola como autorización. La batería
de evaluación determinista también comprueba que cada plan respete el límite de
latencia de 120 segundos.

El corpus determinista de `backend/agent/evals/` cubre todos los modos de petición,
los cuatro idiomas de la interfaz, los límites de acceso por dominio, el
procesamiento privado local y remoto, las acciones sujetas a gobernanza y la
admisión de trabajos duraderos de Reader. Se ejecuta antes de la batería de pruebas
del backend en las solicitudes de incorporación pertinentes y todos los días;
cualquier caso fallido termina con un código distinto de cero sin llamar a
proveedores ni gastar tokens.

Los errores de producción y las valoraciones positivas o negativas de las
respuestas del asistente alimentan un ciclo local y autenticado de mejora de
calidad. `POST /api/chat/feedback` acepta solo metadatos operativos acotados y
rechaza explícitamente el contenido de las respuestas. El servidor registra los
errores del flujo con códigos estables. El almacén SQLite local conserva las
identidades de turno, sesión y agente transformadas en hashes, los campos del
plan y del verificador, los nombres de herramientas y los intervalos de tiempo;
no tiene columnas para entradas al modelo, respuestas, fuentes, títulos, rutas,
URL, fragmentos, adjuntos ni cargas útiles en bruto de herramientas. Las
valoraciones negativas y los errores crean o actualizan de forma determinista
candidatos de evaluación sintéticos sin duplicados. Los administradores enumeran,
aceptan, rechazan, reabren y ejecutan estos candidatos mediante
`/api/ai/evals/candidates*`. Los casos locales aceptados permanecen separados del
corpus versionado de CI hasta que un mantenedor los incorpore deliberadamente.

Los administradores también pueden ejecutar una evaluación explícita, con coste,
del modelo real principal asignado a un agente. Utiliza tres entradas sintéticas
multilingües y de esquema, y almacena solo la identidad de la ruta, la puntuación,
la latencia, los recuentos de tokens y los códigos estables de fallo. Las entradas
al modelo y las respuestas nunca se persisten. Las puntuaciones revisadas pueden
influir en el orden de `adaptive`, pero no pueden añadir un modelo permitido ni
una capacidad.

## Calidad adaptativa y descubrimiento de capacidades

El estado de funcionamiento de las herramientas sobrevive a los reinicios del
backend en un almacén SQLite local acotado. Cada capacidad conserva contadores de
éxitos y fallos, una ventana de fallos consecutivos, un estado de cuarentena
temporal y la latencia agregada de invocaciones. La construcción del catálogo de
ejecución lee estas filas en una única instantánea de caché de corta duración,
en lugar de abrir la base de datos por cada herramienta. Una invocación posterior
satisfactoria retira la cuarentena, pero conserva totales acotados del servicio
para el diagnóstico.

La recuperación de inventarios del Vault combina frases exactas, tokens léxicos
normalizados, similitud conservadora de caracteres, metadatos, texto de cuerpos
en caché y relaciones canónicas, manteniendo un examen exhaustivo del ámbito
autorizado. Los usuarios pueden añadir o eliminar asociaciones de vocabulario
revisadas mediante `/api/ai/semantic-associations`. El almacén local transforma
en hash el ámbito del Vault y contiene solo pares de términos acotados y una
identidad del autor transformada en hash; nunca almacena entradas al modelo,
respuestas, cuerpos de fuentes, rutas, credenciales ni texto ejecutable.

El verificador determinista final publica ahora una puntuación de calidad de
respuesta basada en la salida visible, las evidencias requeridas, el éxito de las
herramientas, las afirmaciones fundamentadas de finalización, las citas, la
paginación de inventarios y el tratamiento de contradicciones. Los hechos
estructurados con el mismo registro y campo, pero valores incompatibles en el
turno actual, producen un comprobante de conflicto acotado que contiene nombres
de procedencia, pero no los valores privados. La respuesta visible recibe una
advertencia localizada en lugar de fusionar silenciosamente los hechos. Un corpus
de respuestas que no utiliza proveedores complementa al corpus de enrutamiento
y comprueba estos contratos de respuesta final en CI.

Las evidencias de herramientas y adjuntos se examinan en busca de marcadores de
sustitución de instrucciones, suplantación de autoridad, coacción para usar
herramientas y exfiltración de secretos. Solo categorías acotadas de contaminación
llegan a los metadatos de respuesta; el texto de las fuentes sigue siendo un dato
no confiable y el comprobante siempre registra que la autorización no ha cambiado.
El corpus de respuestas adversariales comprueba este límite.

Cada plan expone un umbral flexible de síntesis anterior al tiempo máximo estricto
del turno. Cuando se alcanza el margen reservado y las evidencias requeridas están
disponibles, Brain retira las herramientas vinculadas y sintetiza el resultado
mejor fundamentado; el flujo emite una fase de plazo límite para que el cliente
pueda mostrar esa transición. Si todavía faltan evidencias requeridas, el requisito
de evidencias sigue prevaleciendo y no se produce una respuesta sin fundamento.

El descubrimiento de capacidades forma parte del plan de turno que se aplica
efectivamente. Para cada dominio explícito informa de una capacidad utilizable,
una capacidad asignada pero sujeta a controles, o una conexión o habilidad
ausente. El descubrimiento no puede instalar programas, conceder permisos ni
autorizar una acción sujeta a controles. Configuración → IA → Calidad muestra,
solo mediante metadatos, recuentos de turnos, intervalos de latencia, resultados
de verificación, errores, candidatos de evaluación, estado persistente de
funcionamiento de capacidades y el editor reversible de vocabulario a través de
`/api/ai/quality/dashboard`.

Los contratos de capacidades pueden optar por la versión 2 del esquema mediante
los metadatos del descriptor. La versión 2 deniega la operación por defecto salvo
que el tiempo de espera, la idempotencia, la privacidad, el tráfico saliente y
el comportamiento de resultados duraderos sean válidos. Las herramientas y
habilidades heredadas de la versión 1 siguen visibles como heredadas o parciales
en Configuración durante su migración; los metadatos de conformidad nunca hacen
que un manejador sea ejecutable.

## Configuración de LLM Wiki

Conocimiento utiliza su perfil de plugin. El parámetro histórico `agent_id` se conserva pero no sustituye el perfil del plugin. El antiguo perfil gestionado `llm-wiki` sigue retirado; el perfil nuevo conserva las instrucciones complementarias de Conocimiento migradas. La configuración enlaza al perfil del plugin y sus habilidades.

Al activar Conocimiento, Gnosi crea dos bots editables. Conocimiento lee todo el recurso y comprueba los borradores con GPT-5.6 Luna como modelo inicial. El Revisor de lectura utiliza GPT-6.2 Sol con razonamiento medio para contrastar una muestra de cada sección y los pasajes que han planteado dudas. Puede añadir ideas omitidas con una cita del original y elabora la síntesis final. Ambos comparten el límite de gasto del recurso. Gnosi guarda cada revisión para poder reanudarla.

Si Gnosi rechaza la interpretación de un pasaje, el Revisor de lectura recibe el original, los pasajes contiguos, el borrador y el motivo del rechazo. Debe resolver el problema y citar el original para que Gnosi dé el fragmento por completado. Al reanudar la lectura, Gnosi puede reutilizar los demás borradores y las correcciones guardadas. Los pasajes corregidos también forman parte de la revisión final.

Cuando Gnosi no puede resaltar una cita completa del PDF, el Revisor de lectura puede elegir citas literales más cortas que Gnosi ha localizado en la misma página. El revisor ve la frase original completa. Antes de guardar la corrección, Gnosi comprueba que cada cita conserva su fuente y se puede resaltar en el PDF. Al reanudar la lectura, el revisor también corrige las citas de los borradores guardados que no superan esta comprobación. Una revisión ordinaria puede conservar la cita corta verificada al modificar la nota.

Cuando ninguno de los fragmentos propuestos se puede resaltar, el pasaje sigue visible como contexto. Las afirmaciones que aún necesitan una cita quedan pendientes. En el siguiente intento, el revisor recibe el motivo de la revisión anterior de ese pasaje si cabe en el contexto del modelo. Gnosi reutiliza las correcciones que ya han superado la validación.

En una revisión independiente, el revisor elige un extracto numerado del pasaje principal para fundamentar su valoración. Gnosi recupera el texto exacto, incluidos los espacios del OCR. El revisor puede explicar en la valoración qué aportan las páginas contiguas. Si los extractos numerados superan el límite de entrada del modelo, el revisor cita directamente el pasaje principal.

Cuando hace falta un segundo intento, el revisor puede conservar las notas propuestas y responder a cada objeción con un motivo y una evidencia del original. Si falla una cita del PDF, Gnosi puede ofrecer extractos que ha localizado en la misma página de la fuente. El revisor también puede rehacer toda la valoración. Gnosi comprueba las notas y las citas resultantes antes de aceptar el pasaje. El libro queda pendiente mientras haya una objeción abierta.

Cuando un pasaje en revisión o una de las fuentes que cita llega a un salto de página del PDF, Gnosi facilita los pasajes de ambas páginas en orden de lectura. El revisor comprueba si el argumento continúa y puede citar cada página por separado. Ambos pasajes proceden del mismo archivo, incluso cuando hay adjuntos con el mismo título. Cada pasaje adicional se envía una sola vez por petición. Al reanudar la lectura, Gnosi reutiliza una revisión pagada cuando puede verificar los originales que citaban las notas. Si una cita idéntica en dos archivos hace ambiguo un registro antiguo, Gnosi consulta las decisiones guardadas y solicita una nueva revisión si no puede establecer la atribución o ha cambiado el original citado. Los encabezados y pies repetidos siguen disponibles como originales. Gnosi vincula los pasajes del cuerpo a ambos lados y conserva sus localizadores. Cuando la extracción fusiona un margen impreso verificado con el cuerpo, Gnosi puede ofrecer el fragmento exacto del cuerpo con sus posiciones originales. Si falta una página física, la continuación queda por verificar.

Cuando hay que rehacer una primera interpretación, el revisor puede resolver una observación general previa con los pasajes originales completos y en orden. La prueba debe incluir el pasaje principal y la continuación facilitada. El título puede citar un fragmento exacto del cuerpo reconstruido. La reparación conserva las citas previas comprobadas y vincula cada sustitución a la nota indicada en la enmienda. Siguen siendo obligatorias la revisión final y las comprobaciones de afirmaciones concretas.

Si el revisor deja un pasaje pendiente, Gnosi guarda su ubicación, el motivo y el borrador del lector. La lectura continúa con otros pasajes dentro del mismo límite de gasto. Al reanudarla, Gnosi aprovecha el trabajo ya validado. La síntesis completa requiere que todos los pasajes superen la revisión. Una síntesis parcial puede cubrir solo las notas verificadas.

Al agrupar borradores antes de la revisión, Gnosi conserva el título de la nota principal, los textos originales en el orden de la fuente y las citas. Los borradores se mantienen separados si alguno está pendiente de revisión o si el texto Markdown combinado superaría los 1.250 caracteres. El límite incluye los títulos internos, los separadores y la sangría.

Al combinar fragmentos, el lector puede conservar dos notas distintas vinculadas a la fuente si la reescritura supondría perder una idea citada. Para comprobarlo, utiliza los borradores originales y las citas sin consultar a ningún modelo. En una lectura real, el lector mantiene las comprobaciones habituales de las afirmaciones dudosas. Las comparaciones bilingües solo se ejecutan en pruebas sin conexión. La coincidencia de un término técnico por sí sola no demuestra que la traducción conserve los matices del contexto.

El inventario editorial sin conexión y las decisiones de revisión simuladas se mantienen separados del punto de control de la lectura real. Las pruebas manuales permiten volver a procesar respuestas archivadas sin conexión para comprobar las atribuciones y las correcciones propuestas. Estas pruebas no publican notas.

Publicar con avisos aprovecha las revisiones, las decisiones editoriales y la síntesis guardadas sin llamar al proveedor de IA. Las notas pendientes conservan el motivo y la fuente. Las comprobaciones inacabadas y los resaltados del PDF quedan pendientes.

El menú secundario Herramientas del Cerebro está en la cabecera de su tabla,
incluidas las tablas dentro de páginas. Ofrece la revisión determinista con
el resumen en la misma vista y propuestas de conexión con IA que actualizan
y abren la bandeja existente. El mantenimiento ya no aparece en los ajustes.

Tras la publicación, la búsqueda del Cerebro incorpora las notas escritas y
Gnosi actualiza los índices del recurso y de las dimensiones afectadas sin
releer las demás notas. Si un archivo necesario no está disponible o hay una
revisión completa en curso, las actualizaciones pendientes se guardan
localmente sin dar por fallida la publicación. Una actualización parcial
conserva las entradas de búsqueda anteriores que no se han podido comprobar.
**Herramientas del Cerebro → Revisar Cerebro** y el mantenimiento programado
reintentan primero los índices pendientes, sin volver a publicar las notas ni
solicitar una revisión con IA.

Al editar una nota de lectura se conserva su apartado sin volver a buscarlo.
Si el apartado no está disponible temporalmente, el guardado automático no se
bloquea. Para asignar otro apartado, este debe pertenecer a la misma fuente.

`backend/domains/configuration/llm_wiki.py` valida la tabla Brain, las tablas de
origen, las dimensiones categóricas, los campos de archivo o URL, los valores
fijos y los destinos de relaciones antes de modificar el esquema. Después crea
los roles canónicos y las relaciones de origen, revalida los campos aptos para
índice, persiste atómicamente y actualiza las páginas del sistema mediante
puertos de fachada de resolución tardía.
La fachada de configuración por Vault restringe los mapas de propiedades, fuentes
y dimensiones a objetos tipados, conservando deliberadamente las funciones
invocables de resolución tardía de rutas y tablas de referencia de `vault_routes`;
así, las pruebas con Vaults desechables y las integraciones existentes pueden
sustituir esos puntos históricos de conexión sin duplicar su estado mutable.
Su límite HTTP restringe una sola vez el enrutador heredado de resolución tardía
a `APIRouter`, de modo que los puntos de acceso de designación de Brain y
configuración de LLM Wiki mantengan un tipado estricto sin alterar permisos,
esquemas de cargas útiles, orden de rutas ni salida OpenAPI.
El adaptador de rutas importa directamente los servicios canónicos de
configuración, esquema y registros, evitando consultas a fachadas parcialmente
inicializadas durante el arranque independiente de Agent. Las operaciones de
Vault sustituibles en ejecución siguen siendo puertos explícitos, incluido el
puerto tipado `VaultActionsPort` que utilizan las acciones de procesamiento de Brain.
El límite de procesamiento utiliza el mismo enrutador tipado para la ingesta
duradera, la consulta periódica de estado, las evidencias, el mantenimiento, el
diagnóstico de coherencia, la revisión de sugerencias, el dictado y el aprendizaje del
glosario; los servicios de resolución tardía y los errores HTTP recuperables no
cambian.
La planificación de Brain reintenta los fallos transitorios del proveedor,
incluido HTTP 429, con un máximo de cinco intentos por fragmento, 120 segundos de
espera acumulada y un límite total de 360 segundos por llamada. Cada petición
recibe el tiempo límite restante (como máximo 240 segundos). La espera
exponencial incorpora una variación aleatoria y respeta `Retry-After` en segundos,
las fechas HTTP y `retry-after-ms`; si el período de espera supera el límite
disponible, el intento se detiene en lugar de reintentar antes de tiempo. No se
reintentan los errores de autenticación, de validación ni las cuotas de
facturación explícitamente agotadas, y no se cambia de proveedor automáticamente.
Los errores de conexión y tiempo de espera se reconocen por sus tipos del SDK,
incluidos los envoltorios de LangChain para proveedores compatibles con OpenAI
que usan `httpx2`. Cada reintento reserva su coste dentro del presupuesto de
lectura existente; los cargos anteriores desconocidos siguen reservados. Los
tiempos de espera del SDK usan el mensaje traducido del proveedor que no responde.
El trabajo duradero expone `phase: retrying` durante las esperas. El diálogo de
procesamiento sigue consultando el estado, explica los límites de peticiones y
ofrece un nuevo intento cuando el trabajo se detiene.
Los planes de fragmentos completados se guardan como puntos de recuperación con
el hash exacto del prompt y el fragmento de origen. Un nuevo intento no forzado de
un trabajo con error o parcial reutiliza solo los planes coincidentes, los copia
al nuevo trabajo y continúa con los fragmentos pendientes. Los cambios en la
evidencia de origen o las entradas de planificación invalidan los fragmentos
guardados; el procesamiento forzado explícitamente ignora todos los puntos de
recuperación anteriores. Los trabajos interrumpidos conservan su progreso real y
las notas de origen solo se escriben cuando se completa la planificación.
Cada llamada de ingesta selecciona explícitamente el `agent_id` configurado. Una respuesta del proveedor con `x-ratelimit-limit-req-minute: 0`
detiene los reintentos automáticos, porque esperar no puede reponer un límite de
cero peticiones; la capacidad restante nula con un límite positivo sigue
recibiendo los reintentos habituales. Tras reiniciar el servidor, la consulta de
estado lee el trabajo guardado por su identificador exacto y comprueba la tabla
de origen cuando se indica. Los trabajos en ejecución interrumpidos pasan a
`phase: partial` y conservan el recuento de fragmentos completados. El diálogo
permite una sola petición de estado a la vez, ignora respuestas canceladas y
muestra el progreso por fragmentos; `phase: idle` para un trabajo seguido
detiene las consultas con un error recuperable.

La carga de configuración permite hasta 45 segundos para una respuesta local
lenta. Las respuestas HTTP fallidas se rechazan antes de entrar en la caché
compartida de configuración, de modo que un reintento puede llegar al servidor
recuperado. Los errores del servidor sin detalle utilizan el mensaje traducido
de configuración con un botón de reintento separado. Cargar estos ajustes no
requiere un proveedor de modelos disponible.

`backend/domains/configuration/llm_wiki_schema.py` gestiona por separado la
reparación idempotente de campos de Brain y la consolidación de una relación
canónica de origen, incluidos los alias heredados, los metadatos de páginas y las
vistas contextuales incrustadas.
`backend/domains/configuration/llm_wiki_records.py` normaliza las notas gestionadas
existentes, las etiquetas de origen y los títulos localizados de índices de
recursos, sin gestionar rutas HTTP.
La extracción de fuentes se divide entre `backend/domains/llm_wiki/documents.py`,
para adaptadores tipados de documentos y multimedia, y `origins.py`, para la
identidad determinista de evidencias, la deduplicación y la división en fragmentos.
El servicio histórico sigue siendo una fachada compacta de compatibilidad para
que los contratos de cuadernos y plugins conserven sus símbolos actuales.
Las entradas de los extractores incluyen ahora mapas explícitos de metadatos y
configuración, y atraviesan los auxiliares heredados de adjuntos y datos locales
como valores concretos de `Path`. La importación opcional de `yt-dlp` es el único
adaptador de terceros sin tipar, confinado a un punto; las comprobaciones de URL
públicas, las huellas, el orden de fuentes y la procedencia permanecen estables.
El procesamiento se divide además en `planning.py`, para entradas al modelo,
análisis y planes fundamentados; `dimensions.py`, para la correspondencia de
campos fijos, de origen o por IA; `ingestion.py`, para el flujo bloqueante; y
`writing.py`, para la persistencia idempotente. `index_rendering.py` se encarga de
las páginas gestionadas de recursos, dimensiones y generales, mientras que `search_index.py`
gestiona los índices reconstruibles JSON, FTS5 y vectoriales.
`backend/services/llm_wiki.py` y `backend/services/llm_wiki_indices.py` siguen
siendo fachadas de compatibilidad de resolución tardía, de modo que las
importaciones existentes y los puntos de sustitución dinámica de pruebas o plugins
continúen resolviéndose en el momento de la llamada.
`backend/domains/llm_wiki/legacy_ports.py` restringe los colaboradores de rutas,
tablas, análisis de páginas y persistencia sin introducir importaciones inmediatas
de rutas HTTP. El escritor JSON sigue expuesto por la fachada porque es un punto
histórico sustituible; las vías de reconstrucción y de inserción o actualización
incremental conservan su comportamiento de invalidación de caché.
El mismo puerto de rutas de resolución tardía gestiona la resolución del Vault,
de `.gnosi` y de los datos locales para el glosario personal de dictado, la cola de
conexiones y los trabajos duraderos de Brain, las instantáneas, los manifiestos
y los archivos auxiliares sincronizados de páginas. Los exámenes de colas y el
diagnóstico de coherencia utilizan el puerto de páginas de tabla de resolución tardía,
preservando las sustituciones existentes durante la ejecución.
Ese puerto de entrada sigue devolviendo páginas con tipado dinámico; su contrato
de metadatos sigue siendo una deuda de tipado separada.
La fachada de ingesta utiliza los mismos puertos de resolución tardía para
enumerar páginas de Brain, buscar tablas y actualizar el estado de procesamiento.
Se conserva la sustitución mediante plugins en ejecución, pero las anotaciones
amplias `Any` de estos puertos no demuestran un tipado completo.

El diagnóstico determinista de coherencia de Brain se divide en comprobaciones acotadas
de notas huérfanas, revisiones antiguas, referencias cruzadas ausentes, claves de
procedencia duplicadas, notas gestionadas conservadas, citas de evidencias rotas,
reprocesamiento y desajustes del índice de recursos. La estructura del informe y
los límites de hallazgos permanecen estables y no requieren un proveedor de modelos.

`backend/domains/llm_wiki/lint_contracts.py` define en el punto donde se generan
la proyección normalizada de notas, las ocho categorías de hallazgos, los
recuentos y el informe completo. Son diccionarios ordinarios con tipos estáticos
precisos, no modelos de datos en tiempo de ejecución ni esquemas impuestos a metadatos arbitrarios
almacenados. La ruta HTTP puede añadir totales opcionales de sugerencias; el
diagnóstico puro de coherencia no los emite. El orden de salida, el tratamiento de fechas,
la decodificación de citas y el truncamiento no cambian. El límite heredado de
entrada de páginas y la composición de rutas siguen requiriendo un trabajo de
tipado separado.

Las citas PDF fundamentadas utilizan un límite de persistencia determinista
separado. Resuelve la geometría de las citas con un único documento abierto en
caché por adjunto, inserta o actualiza resaltados gestionados estables en una
sola transacción, conserva las anotaciones manuales y elimina únicamente las
entradas obsoletas gestionadas por Gnosi.

## Invariantes ante fallos y de seguridad

- Un fallo del proveedor no enruta silenciosamente a un modelo más caro o menos
  privado fuera de la política configurada.
- Una herramienta no disponible para el modelo o habilidad seleccionados no
  puede invocarse solo por su nombre.
- Los efectos destructivos o externos requieren la política declarada.
- El código generado no puede acceder a secretos ni al sistema de archivos sin
  restricciones.
- El fallo de un servidor MCP no elimina del catálogo los servidores operativos.
- La salida parcial del modelo no se presenta como una acción confirmada y completada.
- Una salida dependiente de fuentes no puede superar la verificación sin
  evidencias de fuentes del turno actual.
- Los identificadores de citas no pueden resolverse salvo que ese mismo turno
  haya devuelto la fuente exacta.
- Los metadatos de transparencia no pueden contener cuerpos de fuentes, entradas
  al modelo ni cargas útiles en bruto de herramientas.
- La recuperación automática y manual de trabajos no puede superar los
  presupuestos persistidos de intentos o llamadas al modelo.
- La telemetría de calidad no puede aceptar ni conservar el contenido de
  entradas al modelo o respuestas.
- Las evidencias de índices antiguos se etiquetan y se actualizan fuera del
  turno en primer plano.
- Los mensajes de agentes permanecen aislados por agente y sesión entre recargas.
- El enrutamiento adaptativo no puede salir de la lista explícita de modelos
  permitidos del agente seleccionado ni de su límite de confianza local o remoto.
- La contaminación de evidencias y la memoria personal no pueden conceder
  herramientas ni cambiar autorizaciones.

## Enfoque de verificación

Ejecuta las pruebas de enrutamiento de modelos, eliminación de proveedores,
fiabilidad, tiempos de espera, reintentos y resiliencia de MCP, catálogo, ejecución
y API de habilidades, validación de herramientas generadas, límites de acceso al
contexto, condiciones de carrera y caducidad de confirmaciones, orden de mensajes
del chat y flujos del chat en el navegador.

## Entorno universal de ejecución del agente

Gnosi enruta cada turno mediante un contrato acotado e independiente del proveedor.
Antes de seleccionar capacidades, el intérprete semántico normaliza la intención
multilingüe, registra una puntuación de confianza y puede abstenerse cuando una
petición no tiene tema. El resultado se incluye en el plan de turno sin almacenar
la entrada original al modelo.

Las capacidades en segundo plano utilizan la cola duradera SQLite local. Un
trabajo tiene una clave de idempotencia, un presupuesto de intentos, una concesión
temporal y una señal periódica de actividad; una concesión caducada puede
recuperarse tras reiniciar un proceso o cuando hay un segundo ejecutor activo.
El análisis de Reader conserva sus instantáneas JSON y sus puntos de control por
lotes, mientras que la cola es la fuente de verdad para la orquestación.

Cada operación de modelo o herramienta emite un registro de tramo acotado,
correlacionado mediante el `trace_id` del turno. Los nombres de atributos de los
registros tienen una lista de permitidos; quienes los generan no deben colocar
entradas al modelo, fuentes, argumentos ni salidas en bruto del proveedor bajo
esos nombres permitidos. Este filtro no examina textos arbitrarios en busca de
secretos. Las llamadas a herramientas también pasan por validación del tamaño de
argumentos, tiempos de espera de descriptores, límites de salida y la política
existente de roles y confirmación.

La búsqueda de Brain mantiene su caché JSON de compatibilidad y un archivo
auxiliar FTS5. Este archivo reduce los candidatos léxicos antes de la clasificación
híbrida vectorial determinista y expone metadatos de vigencia para el diagnóstico.
Si el archivo auxiliar no está disponible, la caché JSON sigue siendo una
alternativa segura.

Los identificadores explícitos de turno se reservan de forma duradera en el
ámbito del espacio de trabajo, usuario y sesión. Una petición duplicada se
rechaza en lugar de ejecutar dos veces la misma acción o trabajo en segundo plano.
El flujo NDJSON emite eventos `progress` con nodo, fase, tiempo transcurrido y
contadores acotados de llamadas, para que los clientes puedan mostrar el progreso
de forma fluida sin leer entradas internas al modelo.

Los límites de seguridad siguen siendo conservadores: las herramientas generadas
se revalidan al cargarlas, las URL de conectores pueden utilizar la política de
tráfico saliente hacia servidores públicos y las credenciales comunes se ocultan
antes de persistir diagnósticos o mensajes de herramientas. El registro de
herramientas generadas declara su ruta SQLite local solo mediante un límite de
inicialización idempotente; las migraciones y la creación de directorios padre
terminan antes de que cualquier búsqueda, aprobación, rechazo o consulta de
estadísticas pueda abrir la base de datos. Los archivos de origen sincronizados
en la nube permanecen separados de este estado local. La protección de simulación
conserva las firmas de las funciones invocables envueltas, genera identificadores
pendientes resistentes a colisiones y nunca invoca una función de escritura externa
antes de la confirmación. Confirmar y cancelar consumen solo el registro pendiente
al que se dirigen; las operaciones no externas conservan su ejecución normal.

El entorno de ejecución de herramientas generadas también mantiene límites
tipados desde los registros hasta las cachés de carga, los esquemas JSON dinámicos,
los resultados del ciclo de aprendizaje y las funciones de retorno de recursos
del entorno aislado. Las cargas útiles de esquemas no confiables se restringen
antes de crear modelos Pydantic; estas anotaciones documentan el contrato
existente de subprocesos sin debilitar la validación ni trasladar la ejecución al
proceso de la aplicación.
El proveedor del registro de aprobaciones construye directamente instancias
validadas de `ToolDescriptor` y expone una función invocable de carga diferida que
conserva la firma, de modo que la política del catálogo y la carga en ejecución
compartan un único límite de registros tipados. Los manejadores de aprobación y
rechazo también validan sus respuestas de modificación con Pydantic, manteniendo
sin cambios las estructuras históricas de diccionario y OpenAPI.
Las contribuciones de plugins de terceros utilizan el mismo contrato de descriptor
tras restringir los esquemas de manifiestos y resolver el Vault activo mediante
el adaptador de dominio tipado. Sus manejadores siguen siendo funciones invocables
en un entorno aislado de Node con exactamente el subconjunto de permisos declarado;
el tipado no importa el Python de los plugins en FastAPI.
El soporte de herramientas propias de Gnosi también restringe los puertos
restantes de fachadas heredadas para analizar el frontmatter, versionar páginas,
actualizar índices y gestionar revisiones de vistas de tablas. Estos adaptadores
mantienen tipadas las instantáneas de confirmación y las comprobaciones de concurrencia optimista,
sin cambiar sus formatos persistidos.
Las herramientas de administración del Vault consumen esos puertos mediante
firmas explícitas de llamada para registros, filas de tablas, actualización de
metadatos e índices de páginas. El descubrimiento de tablas, las vistas guardadas
de autoría, el filtrado determinista y la reubicación de páginas dentro de los
límites permitidos conservan así su contrato JSON de herramientas existente bajo
un tipado estricto.
Las herramientas de contactos vinculan cada operación a una sesión de gestión
tipada y a un `ContactsService` delimitado por espacio de trabajo. La detección de
duplicados, las actualizaciones acotadas y las fusiones destructivas siguen
cerrando la sesión de forma determinista, mientras que la ausencia del contacto
principal tras una actualización concurrente sigue ahora la vía existente de
resultados de error.
Las herramientas de trabajos independientes del proveedor resuelven un Vault
activo concreto antes de enumerar, estimar, leer, reanudar o cancelar trabajo
duradero. La ausencia de contexto de petición provoca un fallo en este límite del
adaptador, mientras que los identificadores de trabajos con espacio de nombres y
todas las cargas útiles de resultados persistidos permanecen sin cambios.
La construcción de herramientas MCP restringe cada descriptor de terceros y
esquema JSON antes de crear su modelo dinámico de argumentos Pydantic. Los campos
obligatorios y opcionales preservan su semántica anterior de llamada, las entradas
malformadas siguen aisladas y el enrutamiento cualificado por servidor continúa
mediante el cliente MCP existente.
Las herramientas de correo utilizan directamente el contrato de herramientas
LangChain instalado y tipan el límite acotado de serialización de mensajes,
hilos y carpetas exactos. El comportamiento remoto de lectura, marcado con
estrella, respuesta y operaciones por lotes, la restricción por cuenta y los
efectos de confirmación no cambian.
Los demás adaptadores sujetos a gobernanza para traducción, contexto de web
pública, calendario, publicación social, clonación de Notion y planificación de
proyectos utilizan firmas concretas de herramientas y rutas canónicas de dominio.
Las consultas web también hacen explícito el estado de ausencia de respuesta,
que de otro modo sería inalcanzable, tras gestionar un número acotado de
redirecciones; las comprobaciones SSRF, los límites de cargas útiles, la política
de cuentas y los efectos de confirmación no cambian.
Las fuentes de contexto del agente exponen ahora un protocolo tipado de fuentes
consultables para BOE y requieren rutas concretas del Vault activo antes de abrir
el estado de Reader o de planificación. El estado de plugins se lee mediante el
dominio canónico de configuración del Vault, mientras que el pequeño grafo de
compatibilidad LangGraph utiliza un tipo de clave API que contiene secretos sin
cambiar sus respuestas alternativas.
El soporte de ejecución tipa ahora los tokens de contexto de confirmación y exige
el directorio configurado de datos local antes de abrir su base de datos de
auditoría. La memoria y la búsqueda del Vault utilizan sus accesores explícitos a
almacenes de carga diferida, mientras que el JSON del catálogo de modelos, los
identificadores de modelos, la clasificación de fiabilidad y los metadatos de
evaluación se restringen en sus límites de entrada sin alterar las evidencias de
enrutamiento.
Los límites de integración de Notion tipan ahora las respuestas del MCP alojado,
los árboles Markdown, las funciones de retorno de localización de adjuntos y la
configuración de verificación de clones. Una primitiva atómica e idempotente de
eliminación de claves de integración retira las credenciales OAuth caducadas de
forma irrecuperable, en lugar de reintentar repetidamente con un token inutilizable;
los esquemas de clones, los cuerpos de páginas, las vistas y los marcadores de
adjuntos conservan sus formatos.
Las contribuciones centrales de flujos de IA utilizan una especificación interna
tipada para identidad, activación, requisitos de fuentes, herramientas e
instrucciones. Así, la creación de descriptores no puede confundir campos de texto
con secuencias de fuentes o herramientas, mientras que el esquema y el orden del
catálogo publicado permanecen sin cambios.
Los lectores de contexto adjunto preservan ahora directamente los contratos
concretos de cadenas de texto de las envolturas de URL, fuentes externas y
registros internos. Ninguna conversión dinámica de tipos oculta una incompatibilidad
del proveedor en estos límites de contenido no confiable.
Los lectores de caché de inventario conservan los puntos heredados de sustitución
dinámica del Vault mediante un adaptador tipado acotado. Esto preserva la
compatibilidad con plugins y pruebas sin permitir que las funciones invocables
reexportadas dinámicamente se propaguen al dominio del agente.
Los despachadores de páginas y tablas confirmadas aplican la misma regla a los
puntos de modificación del Vault: cada manejador reexportado dinámicamente se
restringe en el lugar de la llamada, mientras que la detección de conflictos, la
notificación de resultados parciales, la reversión y la limpieza en segundo plano
conservan su comportamiento histórico.
El almacenamiento de contexto y el catálogo integrado de LLM Wiki también
restringen localmente sus lectores heredados del Vault. La verificación del ciclo
de vida de plugins vincula un Vault activo concreto, incluso en pruebas aisladas,
antes de resolver la configuración almacenada en el sistema de archivos.
Las herramientas MCP admisibles se materializan como instancias validadas de
`ToolDescriptor` en el límite de contribución, con un origen MCP explícito y un
esquema de entrada normalizado. Las anotaciones de solo lectura y de efectos
destructivos siguen determinando la admisión exactamente igual que antes.
Las evidencias de referencia requieren un Vault activo concreto antes de resolver
o leer rutas, y su punto de conexión a páginas de tabla se restringe localmente.
Las envolturas de evidencias de cuadernos devuelven directamente sus cadenas
tipadas de contenido no confiable en las operaciones de búsqueda, lectura exacta
y análisis completo.
El registro del catálogo integrado mantiene separadas las variables de
descriptores de herramientas y de habilidades, de modo que la validación estática
no pueda arrastrar un tipo de herramienta al bucle posterior de habilidades;
el orden de registro y la revisión resultante del catálogo permanecen estables.

El despachador de ejecución activa ahora la cola duradera al arrancar la aplicación,
de modo que el trabajo de Reader se recupera sin una petición de estado. Las
actualizaciones FTS de Brain son incrementales y llevan una marca explícita de
desactualización. Las herramientas generadas aprobadas se cargan como
intermediarios respaldados por subprocesos con límites de recursos; los esquemas
JSON de descriptores se comprueban antes y después de ejecutar, con compensadores
opcionales revisados para fallos parciales. Un punto de acceso de reproducción
que contiene solo metadatos expone eventos acotados de plan, error, tiempos y
verificación por identificador de traza. Las peticiones ambiguas se detienen en
el intérprete semántico y solicitan el tema ausente en el idioma de la petición
en lugar de adivinar una capacidad.

La verificación utiliza el corpus determinista de turnos universales, las pruebas
específicas de la segunda fase, la batería completa de `backend/tests` y el
control de documentación.

## Contratos de los registros locales de diagnóstico

`agent_observability.py` acepta valores arbitrarios de atributos y un contenedor
mutable de contexto. El `SpanRecord` que produce asocia claves de texto con
primitivas `SpanValue`: cadenas, enteros, números de coma flotante y booleanos.
El contrato no es un esquema rígido de eventos: los atributos permitidos pueden
sobrescribir el estado y la duración. El tipado conserva las conversiones de
valores existentes, el comportamiento de las excepciones y la identidad compartida
de los registros.

El servicio examina las primeras 32 entradas antes de filtrarlas con `SAFE_KEYS`.
Normaliza los espacios en blanco de las cadenas y las limita a 240 caracteres;
los booleanos y valores numéricos conservan su representación existente. Descarta
las claves desconocidas. Filtrar por nombre no equivale a ocultar contenido
sensible: nunca escondas contenido privado bajo una clave permitida de proveedor,
modelo o estado.

El búfer en memoria contiene como máximo 2.000 registros de tramo; una consulta
devuelve como máximo 200 y comparte los diccionarios almacenados. Esto no limita
el tamaño ni la retención del archivo de solo anexado `agent_spans.jsonl`. Un
`OSError` al anexar no bloquea la operación ni descarta el registro en memoria;
las demás excepciones mantienen su propagación normal. Los errores del gestor de
contexto registran la clase de la excepción, no su mensaje.

Las pruebas usan registros desechables, relojes controlados e hilos propios. La
envoltura real de políticas se prueba con un modelo inerte para verificar la
identidad de respuestas y excepciones y la ausencia de contenido sintético de
entradas al modelo o errores en los diagnósticos. Estas comprobaciones no
requieren llamadas a proveedores ni registros reales del usuario.

## Catálogo de recursos y personalización

Los nombres de las herramientas corresponden a operaciones concretas, sin agrupar
operaciones distintas bajo un verbo y dominio genéricos. Las descripciones traducidas
usan el texto original como alternativa. Las instrucciones muestran el contenido
real guardado. Los identificadores técnicos y esquemas se pueden desplegar; la
selección incluye descripciones, origen, efectos, disponibilidad y filtros de búsqueda.

Las habilidades incluidas son inmutables. Personalizar abre un borrador editable
que no escribe hasta Guardar. El servidor verifica la revisión de origen y guarda
la identidad, versión, instrucciones y herramientas originales en `derived_from`.
Las ediciones posteriores conservan esta procedencia y las actualizaciones del
catálogo se comparan sin sobrescribir la versión personal.

Aplicar una habilidad personal a agentes y automatizaciones es una acción explícita.
Las asignaciones usan revisiones recién consultadas y conservan las habilidades
obligatorias. Primero se asigna la habilidad a los agentes y después se actualizan
las automatizaciones seleccionadas; se conservan los cambios completados y se
comunican los errores. Si otra automatización sigue usando el original, se mantiene
asignado. Cancelar el borrador no modifica el catálogo ni las asignaciones.

## Comparativa de modelos y parámetros verificados

La comparativa muestra primero el modelo y la valoración de sus perfiles, seguidos del coste mensual estimado y el fabricante, y después inteligencia, contexto, precios de entrada/salida, modos, parámetros, velocidad, latencia y puntuaciones especializadas. Los títulos compactos conservan unidades y texto completo emergente; los filtros se alinean con sus campos, Modos se cierra al pulsar fuera y los tokens mensuales separan los miles. El pie queda libre de la barra horizontal.

Los parámetros se expresan en miles de millones, distinguiendo totales y activos en modelos MoE. Los filtros admiten estado conocido/no publicado/pendiente y límites de tamaño total. Los modos usan AND explícito por defecto u OR. Los metadatos estáticos revisados siguen disponibles si el servidor no proporciona datos enriquecidos.

`backend/services/model_parameters.py` enriquece las respuestas desde una caché local, sin consultas de red al mostrar la comparativa. La tarea `refresh_model_parameters` aparece una sola vez en el centro de control, activa cada 1440 minutos y condicionada a `ai-platform`. Cada ejecución comprueba como máximo 40 identidades distintas con un presupuesto de 120 segundos comprobado entre modelos; cada consulta tiene un tiempo límite. Un cursor persistente reanuda los lotes siguientes.

Solo se aceptan organizaciones oficiales autorizadas de Hugging Face, identidades inequívocas y campos explícitos de parámetros. Los datos verificados conservan fuente y fecha. Si una fuente falla o no coincide, se preservan los valores anteriores; la ausencia nunca se convierte automáticamente en «No publicados». Los modelos ambiguos o no compatibles quedan pendientes de revisión manual. La sustitución de la caché es atómica. Las pruebas cubren extracción, ambigüedad, conservación de datos, lotes, registro de la tarea, metadatos remotos y filtros.

Las columnas monetarias, el filtro de precio máximo de entrada y el límite mensual utilizan la moneda configurada. Los precios de comparación y el gasto registrado proceden de USD y utilizan el tipo de cambio proporcionado antes de filtrar o comprobar el presupuesto. El filtro de modelos incompletos utiliza el interruptor compartido de la aplicación.

## Cobertura de herramientas de las funcionalidades

La revisión de septiembre de 2026 añade 29 herramientas asignables a habilidades
y agentes. Reutilizan los servicios y las validaciones de la aplicación. Cuatro
habilidades nuevas agrupan cuadernos, búsqueda bibliográfica, galería y actividad;
cinco herramientas amplían planificación. No se asignan automáticamente a agentes.

| Área | Cobertura |
| --- | --- |
| Vault, tablas, etiquetas, comentarios, enlaces y papelera | Herramientas existentes para consultas y cambios con permisos. |
| Correo, contactos y calendarios | Herramientas existentes limitadas a cuentas configuradas, con confirmaciones para cambios externos. |
| Lector y trabajos de análisis | Herramientas existentes para fuentes, extracción, análisis, progreso, cancelación y reanudación. |
| Cuadernos | 10 herramientas para consultar cuadernos y fuentes, buscar y citar una revisión concreta, crear cuadernos privados, añadir Recursos, renombrar y actualizar o cancelar la indexación. El contexto adjunto mantiene su selección de fuentes. |
| Búsqueda bibliográfica y Recursos | 8 herramientas para listar fuentes y búsquedas, iniciar búsquedas acotadas, leer resultados, importar uno con control de duplicados y consultar revisiones sistemáticas. Los registros de Recursos siguen accesibles mediante las herramientas de tablas. |
| Galería | 3 herramientas para listar ubicaciones, buscar por nombre/tipo/etiquetas y editar etiquetas y descripciones. |
| Centro de control | 3 herramientas para consultar automatizaciones propias, resultados y servicios programados en el espacio personal. |
| Planificación | 5 herramientas para listar versiones de referencia, crear/editar calendarios laborales, recursos y asignaciones, y eliminar un elemento con confirmación y control de dependencias. Se conservan las herramientas de calendario, carga, desviaciones, trabajo real y recurrencias. |
| Cerebro, memoria, publicación social, traducción y Notion | Cubiertos por las contribuciones internas y de plugins existentes. |
| Reuniones, documentos y grafo | Los lectores de fuentes internas, páginas/PDF y las operaciones de enlaces cubren la información guardada. La captura en directo, los dispositivos y la disposición visual del grafo permanecen en la interfaz. |

Las herramientas comprueban identidad, espacio, rol y Vault de la conversación.
Las consultas requieren lectura; los cambios, edición y la política de confirmación
correspondiente. Los cuadernos conservan controles de propiedad y revisión. Al
desactivar un plugin, sus herramientas permanecen visibles pero no disponibles,
incluso en habilidades personalizadas.

Las búsquedas académicas exigen fuentes concretas habilitadas y disponibles;
nunca amplían una selección incorrecta a todas las fuentes. El catálogo omite
credenciales y configuración de transporte. La importación y consulta de revisiones
requieren el Vault principal personal porque los servicios existentes resuelven
Recursos allí; otros Vaults se rechazan antes del acceso. Hay que consultar el
progreso de búsquedas e indexaciones para confirmar su finalización.

Los nombres y las descripciones están traducidos a los cuatro idiomas. Credenciales,
concesión de permisos, aprobaciones, instalación de plugins y dispositivos siguen
en la interfaz. Las pruebas usan datos simulados sin búsquedas externas ni proveedores.

## Asistente principal y perfiles opcionales

Los nombres de las habilidades asignadas enlazan a sus fichas desplegadas en el catálogo. Abrir una habilidad conserva el editor del asistente y los valores del formulario sin guardar; volver a la pestaña Asistente recupera el mismo borrador. Seguir el enlace no cambia la asignación de la habilidad. Las asignaciones utilizan los interruptores accesibles compartidos; las habilidades obligatorias siguen bloqueadas y las asignaciones no disponibles se pueden retirar.

Las lecturas simultáneas del catálogo esperan a que termine el registro de las extensiones integradas. Se permiten las lecturas recursivas del mismo hilo para evitar ciclos de importación, pero otros hilos no pueden obtener un catálogo parcial sin las habilidades del Cerebro.

## Aprendizaje de conversaciones y memoria editable

El panel de aprendizaje del chat privado agrupa instrucciones de proyecto, fuentes seleccionadas y referencias de resultados. Las peticiones explícitas como «Recuerda que…» crean recuerdos con origen identificable; las citas y referencias ambiguas no. Los recuerdos están aislados por espacio de conocimiento, asistente y usuario, con ámbitos adicionales de proyecto o habilidad. Configuración → IA → Memoria permite buscar, filtrar, editar, activar, fijar caducidad y eliminar. Las actualizaciones rechazan revisiones antiguas. Eliminar un proyecto desvincula las conversaciones y desactiva sus recuerdos.

La extracción de habilidades utiliza la conversación privada guardada y el modelo configurado del asistente seleccionado. El usuario revisa el procedimiento, los criterios, los ejemplos sintéticos y las plantillas antes de guardarlos en el catálogo existente. La asignación es una acción explícita de administración. La prueba con un segundo caso no ejecuta herramientas: una revisión separada del modelo aporta evidencias para cada criterio y el usuario decide si conserva el ejemplo. No certifica acciones externas ni la veracidad de los resultados.

Los paquetes JSON `gnosi-skill-v1` incluyen instrucciones, dependencias, criterios, ejemplos y recursos de texto. La importación valida el tamaño y los nombres antes de revisarlos; no guarda ni asigna automáticamente. La exportación excluye recuerdos personales e historial de conversación. La ejecución incorpora los criterios y recursos sin ampliar permisos. La migración aditiva `personal_memory_0002` conserva los recuerdos y crea los vínculos privados de proyecto y conversación.

Validación: `backend/tests/test_agent_learning.py` comprueba captura, propiedad, ámbitos, caducidad, revisiones, paquetes y errores de las pruebas. Las pruebas de interfaz comprueban el modo de lectura, la conservación del ámbito, las peticiones de aprendizaje y los avisos sin duplicados.

## Lectura contextual de fuentes

El botón de la fuente y el chat utilizan el mismo trabajo persistente de procesamiento y la skill asignada `plugin.llm-wiki.process-source`. El trabajo fija el perfil seleccionado, el modelo y las instrucciones efectivas. Si falta la skill o el perfil está desactivado, falla explícitamente. La skill dirige la interpretación, la atribución, las peticiones de evidencia y la revisión; la aplicación controla los presupuestos, las citas, el guardado y los índices.

La lectura utiliza fragmentos estructurales con contexto vecino, mapas de sección y un mapa global jerárquico. La extracción y la revisión pueden solicitar pasajes originales distantes. Se justifica el tratamiento de cada fragmento principal y las notas propuestas se revisan con una visión conjunta antes de guardarlas. La cobertura y las citas literales acreditan la procedencia, pero no garantizan la corrección semántica. Los puntos de recuperación solo se reutilizan cuando coinciden la fuente y las entradas de ejecución; los planes antiguos sin revisión se invalidan. El diálogo muestra el progreso y las observaciones de la lectura.

## Idioma de las instrucciones

Las instrucciones se guardan y ejecutan exactamente como las escribe el usuario, en cualquier idioma. El catálogo muestra el texto original. Si hace falta traducirlo, usad una herramienta externa y revisad el texto antes de pegarlo en el editor.

La configuración muestra la última versión personal y sus asignaciones dentro de la misma tarjeta. Restaurar el original requiere confirmación y recupera las instrucciones, herramientas y activación originales antes de guardarlas automáticamente. Validar comprueba la definición y la disponibilidad de las herramientas; no ejecuta la habilidad ni evalúa la calidad del resultado.


## Ejecución del Agente principal

La IA funcional utiliza un ejecutor compartido con perfiles explícitos. Los botones y programaciones de plugins resuelven el perfil del plugin; las conversaciones utilizan el perfil seleccionado. Se mantienen las habilidades, la memoria delimitada, el registro de consumo, la reparación de formato acotada y los puntos de reanudación.

Actividad muestra identificadores de ejecución, cancelación y las reanudaciones compatibles. La migración versionada copia la configuración, retira solo el perfil Brain gestionado, preserva los perfiles personales y traslada las instrucciones de Conocimiento a una habilidad complementaria. Las rutas de Conocimiento y las antiguas comparten implementación y permisos; Notion sigue siendo opcional.


## Perfiles y conversaciones

Crea perfiles en **Perfiles adicionales (avanzado)**. En el chat, abre el selector junto al nombre del asistente y elige el **Perfil de la conversación**. El cambio se aplica a las peticiones siguientes y conserva el historial. Cada conversación recuerda su perfil. **Usar por defecto**, en Configuración, establece el perfil para conversaciones nuevas y acciones de la app; no cambia los chats existentes.

El perfil admite hasta ocho alternativas compatibles después del modelo principal. El editor separa los modelos locales y remotos y comprueba la compatibilidad con herramientas y visión. Durante la ejecución se omiten las opciones no disponibles o sin contexto suficiente. Si falta capacidad o crédito o falla temporalmente la conexión, se puede probar la siguiente opción autorizada. Cada intento cuenta para los límites de la operación y puede tener coste. La cancelación, el presupuesto agotado, un rechazo explícito o un fallo de autenticación o acceso detienen los intentos. Las lecturas con modelo fijo no heredan alternativas. Antes de retirar el perfil predeterminado, seleccione otro.


La identidad del historial se mantiene en `agent_id` y `session_id`. El campo opcional `profile_id` elige el perfil de ejecución, guardado por el navegador como `profileId` por conversación. Cambiar de perfil conserva los mensajes, adjuntos, recuperación del flujo y retroceso vinculados al mismo historial. Los argumentos de confirmación guardados por el servidor conservan el perfil original. Las conversaciones nuevas usan el predeterminado actual; las habilidades programadas usan el perfil de su plugin. Un perfil ausente o desactivado produce un error explícito.

## Perfiles de los plugins

Cada plugin de IA tiene un perfil editable en la misma lista que los personales, con el nombre del plugin que lo utiliza. Puedes editar el modelo, las instrucciones, las fuentes y las habilidades, y elegirlo explícitamente como principal. Esto no cambia qué perfil utilizan las acciones del plugin. Desactivar el plugin suspende su bot y conserva la configuración. Si falta el modelo o una habilidad necesaria, la acción lo indica sin sustituir el perfil. Las ejecuciones iniciadas mantienen la configuración con la que comenzaron.


## Valoración orientativa — weighted_catalog_v1

Orientación, no certificación: mínimo 60/100 y 60% de datos, con requisitos por rol. Inteligencia, código y capacidad agéntica se comparan con el catálogo actual; contexto y velocidad saturan en 200.000 tokens y 100 tokens/s. Latencia y precio puntúan con 1/(1+x/2). El precio usa una mezcla fija de 4 tokens de entrada por 1 de salida; no es el coste real de una tarea. No se deducen citas, catalán ni fiabilidad a partir del contexto.


Los pesos están en `backend/services/model_role_suitability.py`. Los benchmarks se ordenan en el catálogo sin filtrar, con igualdad para empates y 0,5 para un modelo único; no son probabilidades de calidad. Se requiere inteligencia, capacidad agéntica y herramientas para Directivo; inteligencia y herramientas para Todoterreno; inteligencia y contexto para Documentalista (mínimo 100k); inteligencia para Perito; inteligencia y herramientas o salida estructurada para Administrativo; texto, precio y velocidad para Peón. Los datos ausentes reducen cobertura y los requisitos ausentes impiden recomendar. Las limitaciones explícitas prevalecen sobre la puntuación. El tamaño no se usa como indicador de capacidad. El perfil antiguo queda por compatibilidad. La recarga recalcula también la caché.

La columna Uso muestra solo el perfil seleccionado y su porcentaje; ordenarla compara esa puntuación, con valores desconocidos al final. Coste estimado y Fabricante aparecen después. Sin filtro, ordenar Uso compara la mejor puntuación disponible de cada modelo.

El panel Pruebas de perfiles y estrategias de la comparativa permite elegir agentes habilitados y autorizar cada ejecución con consumo real. Las pruebas por rol usan 2–3 casos sintéticos con validadores deterministas. La comparación aplica los mismos tres casos a Todoterreno, Directivo siempre activo y Directivo con rutas; incluye dos rutas conocidas y la resolución de fuentes contradictorias con dependencias. Compara aciertos, llamadas, intervenciones evitables y coste; los datos ausentes no cuentan como cero. Es un laboratorio aislado que reutiliza la selección económica, sin herramientas de negocio. No certifica completamente el idioma, la recuperación extensa ni el uso real de herramientas.

Cada resultado conserva versión, fecha, modelo, proveedor y comprobaciones por caso dentro del usuario y Vault originales. Las valoraciones con datos suficientes combinan 50% catálogo y 50% prueba sintética; las limitaciones y carencias generales siguen visibles. Refresca la comparativa después de consultar los resultados. La prueba tiene un límite global de 24 llamadas y hasta 512 tokens de salida por llamada; comparar las tres estrategias hace 17 llamadas. Las trazas de estas pruebas guardan solo metadatos. Cancélalas desde Actividad. No cambian los modelos asignados.

Las propuestas de conservación muestran habilidades reutilizables, diferencias de cobertura y modelo respecto a agentes existentes y ejecuciones completadas. No confunden completar una ejecución con verificar todos los criterios particulares. Las instrucciones permanentes parten de una plantilla de habilidades registradas, sin copiar el encargo; el usuario puede revisarlas. Aceptar permite incorporar el nuevo perfil personal al equipo. Una configuración equivalente existente evita una propuesta duplicada. Rechazar impide repetir la misma propuesta.

Implementación: `backend/services/agent_role_evaluations.py` · `backend/services/agent_team_retention.py` · `frontend/src/features/settings/AI/AgentEvaluationLab.tsx`

Para resolver un tamaño desconocido, selecciona **Pendiente de verificar** en la columna Parámetros. **Consulta la fuente oficial** busca una coincidencia de versión exacta en las fichas de los fabricantes compatibles. Si la fuente no responde o no hay coincidencia, el dato sigue pendiente. También puedes registrar los miles de millones totales y activos, o una ausencia de publicación revisada, con una fuente HTTPS y la confirmación explícita de haber comprobado el modelo exacto. Los datos revisados manualmente conservan su procedencia y fecha; no encontrar una cifra no demuestra que no esté publicada. El servidor no visita los enlaces introducidos.

Seleccionar un perfil ordena por adecuación estimada. Los candidatos con datos insuficientes solo aparecen con Incluir incompletos activado; la búsqueda y los demás filtros no activan esta opción. Comparar todos los candidatos activa explícitamente los incompletos y conserva el perfil y el volumen de tokens. No es necesario ejecutar pruebas para elegir un modelo.

Los precios por proveedor son independientes del precio del benchmark. El proveedor seleccionado determina la estimación mensual, las columnas de precio de entrada/salida, el filtro de precio y la ordenación. Con todos los proveedores, cada par diferente de proveedor y tarifa aparece por coste mensual de tokens creciente; los desconocidos van al final. Las rutas de la comparativa en caché se actualizan con el catálogo actual. Las tarifas ausentes y los ceros antiguos no verificados son desconocidos, no gratuitos. El coste local por tokens excluye hardware y energía; las estimaciones excluyen cuotas fijas e impuestos. La velocidad y la adecuación siguen siendo datos generales del modelo.

La coincidencia de modelos conserva la variante plus y no elimina sufijos de tamaño como mini o small para encontrar una ruta de proveedor.

La activación rechaza tarifas desconocidas antes de habilitar el proveedor o guardar el registro; actualizar el catálogo puede resolver los precios ausentes.


El contexto y las capacidades se muestran por proveedor, incluyendo modos de entrada y salida, uso de herramientas y razonamiento. Las declaraciones ausentes quedan desconocidas, también los valores antiguos de contexto por defecto. Los filtros de proveedor, la ordenación de contexto y los filtros combinados de precio, contexto y modos usan datos de la oferta; una misma oferta debe cumplir todas las condiciones. El contexto se ordena por el máximo conocido del proveedor seleccionado, con los desconocidos al final. Los benchmarks y las valoraciones de roles siguen siendo evidencias generales del modelo.

La coincidencia del registro usa rutas exactas de proveedor/modelo, nunca nombres ni fragmentos. El filtro de activación y los alias respetan el proveedor seleccionado. Los filtros Directivo y Polivalente excluyen rutas que declaran no admitir herramientas. La activación conserva cada oferta de proveedor/modelo y verifica la ruta seleccionada. Los cambios de la comparativa se guardan en serie y releen el registro persistente antes de guardar, preservando cambios intermedios de modelos y presupuesto. Recuperar métricas de la caché recalcula las valoraciones de rol con los datos recuperados.

Los guardados de la comparativa incluyen una revisión optimista del registro: un guardado obsoleto recibe HTTP 409 en lugar de sobrescribir cambios de otra ventana. Actualizar evita las cachés de benchmarks y proveedores, conservando la procedencia alternativa si falla. Las variantes que comparten una ruta ejecutable son vistas informativas de una única oferta: la activación y los alias afectan a la oferta compartida, y el formulario explica que no configura el razonamiento ni reproduce las condiciones de las evaluaciones. Sin puntuación significa que no hay puntuación numérica de rol; las limitaciones y puntuaciones bajas tienen etiquetas distintas. La vista compacta muestra el contexto máximo y el precio mínimo de cada columna, como la ordenación. Las cabeceras exponen aria-sort, se anuncia el recuento filtrado y la inspección de parámetros rellena los datos existentes sin indicar un guardado.


## Configuración de asistentes y participación en el equipo

Cada perfil tiene una única ficha siempre visible con su configuración, la elección explícita del principal y la participación en el equipo. El principal coordina; los demás perfiles reciben encargos, piden ayuda, combinan ambas funciones o trabajan solos. Cambiar el principal transfiere el estado del equipo y retira al nuevo principal de las asignaciones de ejecución. No crea agentes ni reactiva una colaboración desactivada.

Las selecciones completas de participación, asignaciones y permisos temporales se guardan automáticamente. Los cambios incompletos permanecen en el formulario, indican qué falta y no sustituyen la última configuración completa. Retirar al último destinatario desactiva la colaboración y los permisos para pedir ayuda. Los interruptores con nombres permiten seleccionar varios modelos, habilidades y destinatarios; las listas vacías explican cómo añadirlos. La coordinación solo se añade al activar el equipo. La edición de perfiles incorpora el estado más reciente del equipo para preservar cambios simultáneos de participación.

El área de lectura de configuración admite el foco del teclado. Las teclas de desplazamiento funcionan desde el texto y los interruptores individuales; los campos editables, selectores y controles compuestos conservan sus interacciones.

## Recomendaciones de modelos y ciclo de vida de los plugins

Cada ficha visible recomienda un papel de modelo según el principal, las operaciones del plugin, las habilidades conocidas y sus copias, las especialidades y las rutas. Gana el papel de mayor exigencia; las tareas desconocidas reciben orientación Todoterreno. Es una recomendación, no una puntuación del modelo ni un cambio de ruta o permisos.

Tras un cambio de plugin se invalidan las cachés de configuración y se avisa al chat y al formulario. Solo se fusionan los campos de ciclo de vida y los perfiles nuevos, preservando las ediciones locales. Los perfiles suspendidos quedan ocultos y no pueden ejecutar tareas; se retiran de los destinatarios y rutas activas. Si se suspende el principal o el último destinatario, se detiene la colaboración. El principal no se reemplaza automáticamente. Se descartan respuestas tardías tras cerrar los ajustes o cambiar de vault.

## Nivel de razonamiento

Los perfiles guardan `reasoning_effort` opcional. El editor consulta las opciones de cada modelo de OpenAI y OpenRouter mediante `GET /api/ai/model-reasoning`. Con OpenAI directo, GPT-6.1 Sol y GPT-6.2 Sol admiten `low`, `medium`, `high`, `xhigh` y `max`. Cuando se elige un nivel, Gnosi lo envía a la API Responses con `store=false`.

En OpenRouter, sin metadatos no ofrece opciones, null explícito admite los niveles de la pasarela y el razonamiento obligatorio excluye `none`. La caché se guarda fuera del vault e incluye una alternativa verificada de Luna para el primer uso sin conexión. El guardado rechaza opciones incompatibles. Las fábricas del modelo predeterminado y del flujo solo propagan el nivel cuando proveedor y modelo coinciden con el perfil. El razonamiento explícito de OpenRouter y el predeterminado de Luna usan Responses sin estado, `store=false`, historial completo y razonamiento cifrado entre llamadas de herramientas. Se conservan los valores predeterminados de los demás modelos.

## Ayuda opcional del equipo

El permiso de colaboración ya no intercepta todos los flujos. Primero se resuelve el modelo del perfil seleccionado, incluido el nivel de razonamiento, y después se ofrece `request_team_help` como llamada de control opcional en chat y operaciones estructuradas. Las herramientas nativas y el transporte JSON validado comparten contrato. El trabajo habitual no añade llamadas de encaminamiento. La delegación debe ser la única llamada y preceder la ejecución de herramientas; la reparación de formato no puede pedir ayuda. El coordinador conserva la entrada del turno actual, la configuración fijada, las confirmaciones, la cancelación y el límite total de llamadas. Los ejecutores no pueden encadenar ayuda ni devolver el encargo al solicitante. El catálogo del plan incluye las especialidades de los miembros. La reparación y la reanudación solo usan el equipo si hay una petición de ayuda o plan guardado; de lo contrario mantienen el asistente original. La migración no activa permisos de equipo.

Los metadatos de razonamiento de solo lectura están en `backend/domains/configuration/ai/model_metadata_routes.py`; el enrutador de configuración de IA los incluye en `/api/ai/model-reasoning`, con el mismo contrato público. Así se respeta el límite de tamaño de los archivos del proyecto.

## Progreso de los recursos en segundo plano

Al cerrar el diálogo de procesamiento queda una tarjeta compacta, no modal, en la esquina inferior derecha. Muestra el título del recurso, la fase, los fragmentos y el progreso disponible, y permite reabrir los detalles sin iniciar otro trabajo. El almacén global de tareas mantiene los inicios pendientes y las consultas de seguimiento sin solapamientos, tanto desde filas de tabla como desde un recurso abierto, aunque se cambie de página. Los resultados completados o interrumpidos permanecen hasta descartarlos; reintentar retoma el trabajo guardado. El seguimiento se reinicia al cambiar de Vault o de cuenta e ignora respuestas antiguas. Este estado de sesión de la interfaz no persiste al recargar la aplicación.

## Formato de las operaciones estructuradas

Las operaciones estructuradas de OpenRouter envían su contrato de salida al proveedor, con modo de esquema estricto para contratos detallados y modo de objeto JSON para objetos genéricos. La selección de ruta exige compatibilidad con los parámetros y conserva las preferencias del proveedor y el razonamiento. Las herramientas nativas opcionales usan contratos de función estrictos; las herramientas JSON alternativas restringen su envoltorio y validan localmente la respuesta extraída. OpenAI directo también recibe el esquema completo de salida, sin parámetros de ruta de OpenRouter, tanto en Chat Completions como en Responses. Los contratos dinámicos utilizan el modo de objeto JSON; la validación local sigue siendo obligatoria para todos los proveedores. Los demás proveedores mantienen la validación local. La lectura dirigida de fuentes transmite el esquema de acciones, incluido el tipo explícito de la acción.

Que el proveedor acepte la petición no demuestra que cumpla el contrato: las validaciones locales de esquema y contenido siguen siendo obligatorias, con el intento de reparación limitado existente. Se puede recuperar un objeto o una lista JSON completos seguidos únicamente de un delimitador final repetido, sin modificar ningún campo; se rechazan valores adicionales, prosa, cierres incoherentes y contenido incompleto. La comprobación de citas, la cobertura de fuentes y la validación de notas se mantienen. La validez estructural no garantiza exactitud factual ni una redacción idéntica entre ejecuciones.

Si el planificador de un equipo opcional rechaza el contexto antes de llamar al modelo o ejecutar tareas, la operación estructurada puede continuar con el modelo original dentro del mismo plazo y límite de llamadas. Se conservan la petición completa y la respuesta a la solicitud de ayuda; la delegación rechazada queda registrada y no desvía la reanudación hacia la fase fallida del equipo. Los errores de permisos, las cancelaciones y los errores posteriores a la existencia de un plan siguen deteniendo la ejecución. Reanudar el procesamiento interrumpido desde la barra de la página aprovecha el progreso guardado, también después de reiniciar la aplicación, sin forzar una ejecución nueva.

La planificación y replanificación de equipos validan los ejecutores, el orden de las dependencias y la tarea de resultado antes de completar la fase o iniciar las tareas. Los errores de coherencia entran en el proceso habitual de reparación, con un máximo de dos llamadas de planificación dentro del presupuesto total existente. Una segunda respuesta inválida hace fallar la fase sin ejecutar sus tareas. Los planes completados recuperados de la caché también se validan antes de reutilizarlos.

La lectura dirigida restringe los campos de cada acción, incluidas las notas, la cobertura y las citas. Valida las referencias a la fuente, la cobertura completa y las citas exactas antes de aceptar o guardar una acción, para que la reparación limitada conserve juntas las evidencias originales y la respuesta rechazada. La validación previa no modifica el estado de lectura. Cada paso incluye los identificadores exactos de los fragmentos y el número de pasajes principales, y una identidad de paso impide reutilizar una respuesta idéntica entre iteraciones distintas.

Las fases del equipo heredan el tiempo de espera de la operación principal y siguen limitadas por su plazo existente. Una reparación delegada recibe la entrada y los datos originales junto con la respuesta rechazada y el error de validación, para poder comprobar las evidencias al corregir la respuesta.

La validación de lectura comunica conjuntamente los errores independientes de cobertura y citación, identificando la posición de las notas y citas sin reproducir el texto de la fuente. Así, el único intento de reparación permitido puede corregir todas las incoherencias conocidas con la evidencia original, en lugar de descubrir solo el siguiente error después de cada intento. Los planes inválidos no hacen avanzar el estado de lectura.

Las reparaciones de referencias de la lectura dirigida devuelven cambios limitados por un esquema para las notas rechazadas y la cobertura. Se conservan la petición original, la memoria global, las notas afectadas y los pasajes originales de referencia. Solo pueden cambiar los campos de referencia enumerados; los títulos, cuerpos, orden y campos no afectados de las notas se copian intactos del borrador. Las rutas duplicadas, ausentes o no autorizadas se rechazan localmente. El perfil original realiza esta reparación dentro del límite de tres llamadas al modelo del paso de lectura y de su plazo original, sin delegaciones adicionales. La acción reconstruida debe superar el esquema original y la validación completa de evidencias antes de guardarse o entrar en la caché.

Antes de iniciar cualquier delegación, las peticiones de ayuda inválidas o repetidas de una operación estructurada se rechazan conjuntamente. Los registros de llamada quedan resueltos como no ejecutados, y el asistente original puede responder directamente con la petición completa dentro del límite de reparación y del plazo existentes. No se ejecuta ningún encargo al equipo ni ninguna herramienta combinada. Cada paso de lectura también incluye el estado de lectura y de guardado de cada fragmento enumerado, incluso después de reanudar, para que el recuento no oculte qué planes siguen pendientes.

La lectura de fuentes largas conserva el plazo ampliado y limitado durante la selección posterior de acciones, la revisión de planes recuperados y la reanudación, aunque la petición actual sea breve. El tamaño de la fuente determina el tiempo disponible; se mantienen los límites de contexto, el presupuesto finito de reintentos, la cancelación y la validación.

Cada paso de lectura dirigida muestra los indicadores de revisión y el número de notas de los planes guardados, junto con la acción y el fragmento que produjeron el último resultado. Estos hechos de progreso guardados prevalecen sobre afirmaciones contradictorias de la memoria de trabajo del modelo; la memoria permanece intacta e incluye el paso en que se registró cuando está disponible. El indicador de revisión recoge la declaración del lector, no la corrección semántica. Los puntos de reanudación antiguos siguen siendo compatibles. Cada paso permite un máximo de tres llamadas al modelo para que, después de corregir la sintaxis JSON, todavía se puedan reparar una vez solo las referencias, sin ampliar el plazo de la operación ni permitir otra delegación. Si esta reparación falla, puede utilizar la llamada restante con el mismo contrato inmutable de cambios y el mismo plazo; al agotarlos, el paso se detiene sin guardar el plan inválido.

Las reglas de las propiedades de las notas de lectura permanecen en la configuración del plugin Cerebro: copiar un campo del recurso, usar un valor fijo, deducirlo con IA o dejarlo vacío. La skill clasifica cada nota solo entre las etiquetas existentes proporcionadas. Cada campo configurado con IA aparece explícitamente en el esquema de respuesta y debe figurar en cada nota; ambas vías de lectura rechazan omisiones, campos desconocidos, valores inventados y varios valores en un campo de valor único antes de guardar. Una lista explícitamente vacía es válida cuando la evidencia no justifica ninguna categoría. La aplicación resuelve las etiquetas y aplica las reglas de copia y valor fijo. Instalar esta corrección no reclasifica las notas existentes. Los Tags configurados ignoran la lista antigua de etiquetas libres, también cuando la clasificación se abstiene explícitamente o el valor copiado del recurso está vacío.

## Inventarios exactos, pruebas verificables y resultados de error

Los predicados exactos de campos conservan el valor solicitado en `property_filters`; las palabras de la orden no se usan como búsqueda de texto libre. Las relaciones se resuelven dentro de las tablas de destino autorizadas por ID o título exacto único. Los títulos ambiguos, destinos sin acceso e inventarios incompletos no pueden producir un cambio parcial con `bulk_update_rows`. Las asignaciones validan la definición real del campo y las opciones permitidas, conservando el cero numérico y el booleano falso. Esta vía mantiene las comprobaciones habituales de confirmación y permisos.

Las pruebas de aprendizaje conservan el criterio original y su orden. Cada fragmento devuelto debe aparecer en la entrada o salida proporcionadas; se rechazan las comprobaciones malformadas y los fragmentos inventados. Los datos que faltan para la prueba se muestran junto al resultado. Esto acredita la procedencia de los fragmentos y la validez del contrato, pero no demuestra que el juicio del modelo sea correcto.

Los errores traducidos del chat conservan un código estable y `content_language`; los detalles privados de las excepciones no se presentan como respuesta. Un servicio no disponible antes del workflow termina con `has_response=false` y `message_count=0`. La interfaz conserva el idioma y el tiempo límite efectivo del backend. La recuperación es una acción manual explícita, sin reintento automático. Una sola tarea productora mantiene la fuente viva durante todo su ciclo para conservar el contexto de ejecución y la limpieza de cancelación durante los heartbeats.
La configuración muestra una sola personalización vigente por habilidad original, elegida según la modificación más reciente del paquete. La edición guarda en el mismo paquete; crear una segunda personalización de la misma fuente devuelve un conflicto en lugar de duplicarla. Restaurar el original pide confirmación antes de sustituir instrucciones, herramientas y activación; guarda en la misma habilidad personal y conserva las asignaciones.

## Consumo multiproveedor y gasto del mes actual

Configuración → Plugins → IA → Consumo muestra solo el uso de Gnosi con todos los proveedores configurados y selecciona inicialmente los últimos siete días. Los intervalos, agrupaciones y filtros incluyen proveedor, modelo, agente, actividad, origen y perfil de modelo. Gráficos, totales, peticiones paginadas y exportación CSV comparten los filtros. La identidad del modelo incluye proveedor e identificador de modelo; el total de un agente suma sus llamadas entre rutas.

`backend/services/ai_usage_ledger.py` guarda metadatos de peticiones en SQLite sin prompts ni respuestas. `backend/services/ai_usage_transport.py` captura el consumo antes de validar o transformar respuestas en transportes SDK, callbacks y streaming. Cada llamada conserva la ruta real, atribución, tokens, duración, estado y tarifas del momento; los cambios posteriores de configuración no reescriben costes históricos. El coste informado por el proveedor tiene prioridad, incluido el cero explícito; si falta, se estima con la tarifa de la ruta. Las tarifas desconocidas permanecen desconocidas y los modelos locales tienen coste monetario de tokens cero. Los identificadores de llamada evitan duplicados, incluidos intentos fallidos y flujos con consumo parcial.

`backend/services/ai_usage_dashboard.py` ofrece `/api/ai/usage/dashboard`, `/api/ai/usage/requests` y `/api/ai/usage/export` con los permisos de espacio de trabajo existentes. Los importes decimales en USD se convierten a la moneda de Settings con la procedencia del tipo de cambio. El consumo desconocido, parcial y estimado se diferencia del cero y de los errores de carga. Los totales mensuales JSON existentes se copian e importan una vez, conservando proveedor, modelo e importe sin inventar fechas de peticiones ni agentes. Solo aparecen en intervalos que cubren el mes completo; el detalle de peticiones comienza con la activación del registro.

El control de gasto del mes actual utiliza el mismo registro y suma todos los proveedores independientemente de las fechas y filtros del dashboard. Muestra el límite configurado, el importe consumido y el presupuesto restante en la moneda de Settings. Un límite cero o vacío significa sin límite. Los controles de agentes y equipos rechazan nuevas llamadas al alcanzar el límite solo cuando el bloqueo está activado. Con el bloqueo desactivado, los modelos de pago y las peticiones opcionales de selección de modelo siguen siendo admisibles por encima del límite. Las rutas automáticas, adaptativas, resilientes y manuales comparten esta política; un límite cero o ausente no bloquea ningún selector. La disponibilidad, las cuotas de tokens, los límites de contexto y los presupuestos individuales de lectura siguen vigentes. `backend/tests/test_ai_consumption.py` cubre la separación de proveedores, calidad del coste, streaming, idempotencia, migración, moneda y coherencia del mes actual con los filtros; las pruebas de agentes y equipos cubren el bloqueo activado y desactivado.


Los filtros de igualdad entre comillas conservan el título literal del recurso en catalán, español, inglés y francés, incluidos `donde` y `où`. Las asignaciones explícitas como `set estat to "En revisió"` o `définis estat sur "En revisió"` utilizan el inventario completo verificado y requieren confirmación antes de escribir. Las instrucciones negadas o explicativas no autorizan actualizaciones. Estos flujos deterministas no acreditan la idoneidad del modelo.

Una petición explícita de no utilizar herramientas se aplica al turno actual en catalán, español, inglés y francés. Elimina lecturas obligatorias de contexto, herramientas de escritura autorizadas y ayuda del equipo del plan efectivo y de las herramientas del modelo, también en perfiles dirigidos. El material citado no impone esta restricción. Las respuestas del modelo aún necesitan una revisión factual independiente.

Las peticiones para listar las propiedades o los campos de una tabla consultan su esquema autorizado, con tipos, opciones y relaciones, sin buscar registros. También funcionan con tablas vacías.

## Lectura de libros con límites y reparación de referencias

La lectura dirigida limita cada fragmento de trabajo a 4.096 tokens estimados. El presupuesto de entrada incluye la envoltura de la operación, el esquema de salida repetido, los mensajes serializados y las instrucciones de sistema. El límite predeterminado de acciones crece hasta al menos cuatro acciones por fragmento más dieciséis; se conservan los límites explícitos más pequeños. La división mantiene todos los pasajes originales, el contexto vecino, la búsqueda y recuperación entre fragmentos y la memoria global guardada del lector.

Cada `knowledge.process-source.phase` devuelve una acción con el ejecutor fijado. La aplicación valida, ejecuta y guarda esa acción antes de solicitar otra. Esta operación no incorpora la herramienta de ayuda de equipo ni amplía el límite de llamadas para equipos; las otras operaciones conservan la coordinación opcional y todas mantienen la autorización, la validación de evidencias y las trazas centralizadas.

La reparación de referencias vincula cada ruta permitida con el esquema de su campo: identificador de fuente, citas o cobertura. La validación local impone la misma correspondencia cuando se omiten enumeraciones de rutas muy grandes. Los cambios inválidos pueden volver a solicitarse dentro del máximo existente de tres llamadas al modelo y del plazo original, conservando el borrador, las evidencias y las rutas permitidas. Los títulos, cuerpos, orden y campos no afectados de las notas permanecen intactos. Solo una acción que supera el esquema original y toda la validación de evidencias puede aumentar los planes guardados; los puntos de reanudación compatibles conservan los planes completados y la memoria de lectura.

La aplicación entrega automáticamente el siguiente original pendiente, eliminando una llamada al modelo que solo servía para solicitar su lectura. Las acciones explícitas de lectura, búsqueda, recuperación e índice siguen disponibles. Cada petición incluye como máximo ocho entradas cercanas del índice, con su posición y total; la acción de índice recupera otros intervalos. El esquema de acciones no se repite como un segundo contrato de salida dentro de la petición de lectura.

Cada plan guardado incluye una memoria global actualizada y limitada que recoge el argumento acumulado, los matices, las contradicciones y las conexiones entre fragmentos. La memoria y los planes solo avanzan después de validar el esquema y las evidencias. Los puntos de reanudación antiguos con planes guardados y memoria vacía reconstruyen la síntesis a partir de todas las notas guardadas, en grupos limitados, antes de continuar; las notas originales permanecen intactas. La reanudación desde la fila de la tabla envía force=false para trabajos interrumpidos, y una fecha de procesamiento anterior no impide recuperar el punto de reanudación. El reprocesamiento explícito de un trabajo completado sigue utilizando force=true.

Al reanudar, los puntos interrumpidos anteriores del mismo recurso se comparan con la identidad exacta de las fuentes y del ejecutor y se elige el conjunto de planes compatible más avanzado. Un reinicio explícito crea un límite de linaje que las reanudaciones posteriores no pueden cruzar.

La reconstrucción de memoria global antigua utiliza el presupuesto de memoria global (como máximo 8.000 tokens estimados y una octava parte del contexto de entrada), en lugar del presupuesto más corto del resumen de un fragmento. La petición de síntesis y la validación utilizan las mismas unidades de tokens estimados.

Cada operación de lectura dirigida reserva como máximo 16.384 tokens de salida para su único resultado acotado, incluidas las reparaciones de formato y de evidencias. Las demás operaciones mantienen los ajustes del proveedor. Así se evita reservar los 65.536 tokens predeterminados del proveedor por cada fragmento o síntesis de memoria, sin cambiar la identidad del punto de reanudación.

El consumo de OpenRouter conserva el identificador de generación y la estimación original por separado. Cuando el transporte omite el coste facturado, una consulta limitada de metadatos GET en segundo plano obtiene total_cost de la generación y actualiza la misma llamada como reported, sin añadir llamadas ni contadores de tokens. Los importes ausentes, inválidos o no disponibles mantienen su etiqueta de estimado o desconocido; una consulta fallida no inventa coste cero ni interrumpe la operación del modelo. El panel de consumo, el presupuesto y el CSV leen el importe conciliado.

La lectura dirigida admite `plan.memory_updates` con cambios exactos `old`/`new` como alternativa compatible a devolver toda `plan.memory`. Un `old` vacío añade texto; otro anclaje debe coincidir exactamente una vez. La memoria no mencionada se conserva localmente. Los cambios son atómicos: anclajes ausentes o ambiguos, memoria vacía, límites de contexto o citas/cobertura inválidas impiden guardar el plan y avanzar. Cada paso sigue recibiendo la memoria global completa. Las peticiones dejan de repetir descripciones de acciones ya presentes en el esquema. Los checkpoints y planes anteriores conservan su identidad y contenido.


De forma predeterminada, el procesamiento tiene un límite acumulado de 5 USD por libro. El diálogo de confirmación admite una cantidad inferior. Las llamadas de lectura, las correcciones, los lotes del revisor y la síntesis comparten este límite. Gnosi reserva el coste máximo estimado antes de cada llamada. Los cargos confirmados por el proveedor (`reported` o `local`) liquidan las reservas; para proveedores directos (distintos de OpenRouter), las llamadas completadas con tarifa estimada refinan la reserva retenida hasta `reservation_bound_usd` o `cost * 1.10`, manteniendo `reported_usd` sin liquidar hasta disponer de una factura autoritativa. Si se vuelve a procesar el mismo recurso en el mismo vault, cuentan los costes registrados de los intentos anteriores. Un libro que ya supera el límite continúa pendiente con su trabajo guardado.

El revisor puede corregir hasta cuatro pasajes pendientes en una llamada. Gnosi contrasta cada decisión con su original y guarda las correcciones aceptadas. Los pasajes con incidencias abiertas pasan a revisión individual antes de la síntesis. Si una nota propuesta carece de una cita de su pasaje, el revisor puede corregir esa nota y conservar los demás cambios. Si una duda de transcripción se localiza de forma inequívoca en el PDF, el revisor puede consultar la imagen del fragmento. Al reanudar la lectura, Gnosi reutiliza las respuestas validadas y conserva las incidencias abiertas. En un PDF, un revisor que admite imágenes puede consultar los párrafos originales y ambos lados de un salto de página citado en la primera llamada de corrección. Si la respuesta queda cortada, Gnosi comprueba cada decisión completa, conserva las cuestiones pendientes y reduce el tamaño del siguiente lote. Cuando una objeción guardada menciona un original o una cita por su número, Gnosi conserva la numeración inicial y la vincula a las fuentes disponibles en la siguiente petición. Las referencias ambiguas quedan sin asignar. Cuando revisa un solo pasaje con la imagen del PDF, el revisor puede indicar la fuente y las palabras iniciales y finales de una cita larga. Gnosi recupera el texto exacto y comprueba la cita antes de aceptarla. Al reanudar la lectura, verifica que el resultado guardado corresponda al mismo recorte del PDF.

Gnosi sitúa los resaltados a partir del texto normalizado de toda la página del PDF. Si dos copias de una cita solo difieren en un guion discrecional, el pasaje que las rodea debe distinguir una de ellas. Cuando el descodificador devuelve un carácter desconocido, una extracción independiente debe confirmar su recuperación antes de situar el resaltado. Para localizar una cita repetida, el número del párrafo guardado y su texto completo deben coincidir con la extracción. Gnosi puede utilizar un pasaje de contexto único si su posición concuerda con el texto nativo desde el principio o hasta el final de la página. Cuando una cita contiene un guion discrecional, Gnosi comprueba su posición con el párrafo original y los caracteres nativos del PDF.

Con la autorización del propietario, un operador local puede conceder una excepción a un libro que ya tenga trabajo guardado. El comando `python -m backend.services.reading_budget_grant --source-table TABLE --resource BOOK --expected-job JOB --total-usd TOTAL --additional-usd EXTRA` establece un límite acumulado y otro para las llamadas nuevas. El registro guarda los identificadores de las llamadas previas. Reanudar la lectura, liquidar una reserva anterior o repetir el comando conserva el límite adicional original. Para aplicar un aumento autorizado posteriormente, usa `--previous-total-usd OLD` en lugar de `--additional-usd EXTRA`. Gnosi suma solo la diferencia entre los dos límites y conserva las reservas anteriores.

El revisor recibe hasta ocho pasajes seleccionados por lote. Cada pasaje conserva su original, las fuentes de apoyo, las notas provisionales, la justificación de cobertura y las citas. En cada decisión, el revisor explica qué ha comprobado y aporta una evidencia del pasaje principal. Las omisiones, las dudas de atribución y las citas que fallan pasan a revisión individual; los artefactos de OCR/transcripción, la falta de facsímil o los extractos incompletos de la fuente se anotan en `assessment` (y se marcan como `source_limitation` al resolver hallazgos previos) en lugar de repetirlos en `unresolved_issues` cuando las notas reflejan y citan fielmente el texto suministrado, preservando las claves de caché de los `independent_reviews` ya aceptados. Durante la revisión independiente de pasajes, el progreso de `reviewing` avanza del `73%` al `83%` a lo largo del bucle. Cuando un trabajo se detiene con `PendingPassagesRemaining`, `backend/services/llm_wiki.py` reintenta automáticamente hasta `MAX_PENDING_PASSAGE_RETRIES` (10) pasadas adicionales dentro del mismo trabajo siempre que el recuento pendiente disminuya estrictamente y el presupuesto lo permita; si una pasada no progresa, el trabajo se pausa en `partial`. En `backend/domains/llm_wiki/passage_repair.py`, las instrucciones de reparación indican al revisor que describa solo las tesis sustantivas retenidas o los motivos basados en la fuente, sin fórmulas de corte o truncamiento que activen `validate_boundary_coverage`, y los rechazos mecánicos de cita o formato intentan primero una reparación con el lector antes de escalar al revisor. El presupuesto de precomprobación escala según la profundidad de lectura sin un tope fijo en USD, y la lectura en pareja habilita la caché automática de prefijo con el doble de capacidad por fragmento y muestreo de revisión escalado por profundidad. Gnosi guarda las decisiones aprobadas. El libro continúa pendiente hasta que se resuelven todas las incidencias y se completa la síntesis. En una primera lectura, el lector también puede elegir citas más cortas que Gnosi ha localizado en la página del PDF.

Si persisten dudas sobre un borrador guardado, el especialista puede redactar la corrección en el idioma solicitado. Gnosi valida las citas, la conservación de las pruebas y las propiedades, y guarda la propuesta. Una segunda lectura contrasta esa versión exacta con los originales. Para resolver cada objeción se deben señalar el texto afectado y una cita de la nota. Las limitaciones de la fuente constan en la cobertura y los avisos. Si persiste un defecto, el pasaje queda pendiente. Puede reutilizarse una propuesta ya pagada del mismo contexto autorizado, con los mismos originales y las mismas objeciones. Ambas operaciones comparten el presupuesto del libro.

Si revisar un pasaje cuesta más de lo que permite el saldo disponible, Gnosi espera a que terminen las peticiones en curso y comprueba los otros pasajes pendientes uno por uno. Cada llamada nueva requiere una reserva con cargo al mismo presupuesto del libro. Los pasajes pendientes se pueden retomar más adelante.

El límite del libro también cuenta el consumo del proveedor con una clave propia en OpenRouter, incluidos los créditos promocionales, además de la comisión de OpenRouter. Si todavía no se conoce la ruta de financiación de la generación o falta su consumo, la reserva se mantiene hasta que los metadatos de la generación lo confirmen. El registro de cargos de OpenRouter conserva por separado el coste de su cartera.

Una comprobación previa de solo lectura estima todo el proceso: pasajes originales, instrucciones y esquemas repetidos, memoria global, reconstrucción de memoria antigua, notas, revisión final y margen limitado de reparación. Muestra la ruta elegida, el número exacto de planes compatibles, llamadas previstas y cotas conservadoras de tokens. La estimación no es una factura fija: búsquedas adicionales, notas más largas o cambios de tarifa pueden afectar el consumo. Una petición con el identificador de estimación vuelve a verificar fuente, ejecución, precio, tamaño de lotes y progreso guardado; una estimación caducada no inicia un trabajo de pago.

La entrega automática agrupa hasta cuatro fragmentos existentes, reduciendo llamadas repetidas sin cambiar su identidad. El límite de contexto puede reducir el lote. Cada lote devuelve un plan separado por fragmento y una actualización de memoria global. Se validan identificadores, clasificación, cobertura completa y citas literales antes de guardar ningún plan. La reparación de referencias solo modifica los campos permitidos del plan fallido; los otros planes y todos los cuerpos de las notas quedan intactos. Se mantienen la lectura individual, las búsquedas y la recuperación de planes. La regresión sin coste de 191 fragmentos reanuda 166 planes originales con siete lotes y una acción final, preservando los originales; esto no demuestra la calidad semántica ni la facturación real de un libro.


La comprobación previa también indica los fragmentos guardados incompatibles con la fuente o los ajustes actuales. Los dos diálogos y las peticiones con identificador de estimación bloquean esa reanudación, conservando los checkpoints en vez de pagar silenciosamente otra lectura. Volver a procesar explícitamente sigue siendo una acción distinta de reanudar.

## Pruebas de funciones del bot y evidencia reutilizable

El selector del bot deriva las funciones de las habilidades asignadas y obligatorias, su ascendencia canónica, las operaciones y las rutas explícitas del equipo. Las habilidades personales desconocidas quedan sin clasificar. La vista de decisión lee evidencias guardadas sin llamadas al proveedor; las capacidades y tarifas de la oferta exacta y los umbrales editables del catálogo siguen siendo requisitos. Se priorizan las muestras comprobadas y revisadas, y después el coste. Las puntuaciones del catálogo son referencias generales, no medidas de acierto en la tarea.

Los candidatos inactivos ofrecen Configurar para probar, que abre la configuración de su oferta exacta. Una vez activados, el panel de pruebas se abre automáticamente con los pasos para revisar el límite de gasto y autorizar las llamadas. Los candidatos activos ofrecen Probar modelo. Abrir el panel o activar el modelo no ejecuta las muestras ni lo asigna al bot. La batería predeterminada contiene casos originales para las doce funciones: lotes de correo, extracción de facturas, un ensayo con cambio de tesis y evidencia contradictoria, recuperación, diagnóstico de código, planificación de dependencias, análisis fundamentado, traducción con elementos protegidos, redacción, cambios de calendario, cribado bibliográfico y síntesis de reuniones. Antes de gastar pueden consultarse la fuente, tarea y datos esperados. Son casos representativos redactados para la prueba, sin documentos personales ni ejecución del bot en producción. La batería básica anterior sigue disponible por API. Ninguna batería ejecuta herramientas de negocio ni código arbitrario generado, ni acredita la comprensión de un libro entero.

Se requiere autorización explícita y presupuesto positivo (0,05 USD predeterminados, convertidos a la moneda configurada; máximo 1 USD). La vista previa reserva un máximo conservador para los casos pendientes. Las muestras usan razonamiento predeterminado y hasta 1024 tokens de salida; las básicas conservan 512. Se mantienen el transporte auditado, las reservas duraderas y la ausencia de reintentos automáticos del SDK. Cada caso guarda el resultado, veredicto automático, fecha original, tiempo y coste comunicado, estimado o desconocido. Los errores de transporte, cancelación, cargos desconocidos y salida truncada detienen las llamadas posteriores sin confundir un resultado no concluyente con baja calidad.

Las comprobaciones automáticas verifican datos y estructura, sin valorar la calidad del texto. Los resultados abiertos requieren aceptación o rechazo humano tras revisar fidelidad, cobertura, claridad y utilidad respecto a la fuente. Los comentarios y fechas se guardan en el mismo informe, sin llamadas al modelo. Una revisión pendiente no cuenta como evidencia completa. Un rechazo descarta la oferta para las funciones correspondientes. La aceptación humana no puede anular errores de datos. Se exige acceso de propietario o administrador y no pueden modificarse evidencias ajenas ni informes en ejecución.

La reutilización exige el mismo usuario, espacio de trabajo, vault, proveedor/modelo exacto, versión de batería y modo de inferencia. La versión incorpora una huella de instrucciones, datos esperados y requisitos de revisión; un juego modificado no puede reutilizar evidencias antiguas. Los resultados se conservan y pueden reutilizarse sin repetir automáticamente pruebas de pago. Pasados 30 días, los resultados favorables dejan de otorgar el estado actual de comprobado y prioridad en las recomendaciones; este umbral es orientativo y no mide la validez. La reutilización conserva las fechas originales. El proveedor puede revisar silenciosamente el modelo; el aviso permite decidir una repetición explícita si hace falta. Solo se ejecutan casos pendientes salvo que el usuario pida repetirlos. Resultados y revisiones se aprovechan entre bots con funciones comunes. Las pruebas y revisiones no asignan ni activan modelos. Se rechazan pruebas simultáneas de la misma oferta.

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


## Banco público compartido de muestras de trabajo

El banco vive en `ismigar/ismigar.github.io`, dentro de `data/model-evaluations/`, y se publica en `https://gnosi.temenosismael.org/data/model-evaluations/index.json` tras fusionar la PR del sitio. Empieza vacío. Gnosi lo consulta sin credenciales, cookies, contexto privado ni llamadas a modelos; no hay subida automática ni integración con el Worker privado del growth-dashboard. La app vuelve a validar el juego original completo, campos permitidos, hashes, parámetros acotados, fechas y veredictos automáticos. Desactiva redirecciones HTTP y proxies de entorno, limita respuesta y caché a 4 MB, espacia actualizaciones y conserva una copia validada sin conexión. Un banco inválido o no disponible no bloquea las pruebas locales.

La reutilización compara modelo/proveedor exactos, versión del juego, modo, revisiones del cliente y validador, endpoint canónico, versión del SDK LangChain OpenAI, razonamiento predeterminado y límite de salida. Inicialmente cubre endpoints estándar de OpenRouter, OpenAI, DeepSeek y Mistral; endpoints propios y ejecuciones antiguas sin parámetros registrados siguen locales. El proveedor identifica la pasarela configurada, sin certificar criptográficamente su despliegue interno. Cada caso requiere las últimas observaciones concordantes de al menos dos personas diferentes de GitHub, revisadas mediante acreditaciones de PR del repositorio. Los textos abiertos requieren además revisión humana aceptada y aprobación del mantenedor. Repeticiones de la misma cuenta no aportan independencia. Desacuerdos e incidencias no concluyentes requieren comprobación local, sin descartar automáticamente el modelo. La evidencia propia tiene prioridad. Se muestran origen y número de observaciones, y puede desactivarse la reutilización o repetirse los casos. Se marca la antigüedad sin caducidad; el caso representativo es la más antigua de las últimas observaciones participantes para no ocultar apoyo antiguo con una aportación nueva.

El resumen separa aciertos automáticos, fallos e incidencias no concluyentes, y muestra origen del coste y mediana/rango de coste y tiempo. No sustituye tarifas actuales ni acredita la cuota del usuario, comprensión de un libro completo o herramientas de producción. Las copias compartidas guardadas se contrastan con el banco actual y no cuentan como nuevas ejecuciones locales; una retirada o pérdida de consenso invalida la reutilización al recibir el banco actualizado.

La exportación es de solo lectura y acotada al propietario/administrador: revisar campos permitidos, descargar localmente y decidir si aportar mediante PR. Solo se exportan resultados nuevos de muestras originales con parámetros registrados. Se omiten identidades del bot y ejecución, rutas del vault, credenciales, notas de revisión, fuentes personales y casos reutilizados. Incluye respuestas públicas, modelo/proveedor/ajustes, fechas, costes con origen y veredictos; la interfaz exige inspección y explica que estos campos serán públicos al publicarlos. Los mantenedores vinculan la aportación al autor de la PR, revisan textos abiertos, ejecutan el validador portable y regeneran el índice. La app no llama a modelos ni publica externamente al exportar.

## Razonamiento de lectura limitado y costes de respuestas truncadas

Las fases de lectura conservan el límite de salida de 16.384 tokens. Cuando el bot no tiene un nivel de razonamiento explícito, solicitan esfuerzo bajo solo si el modelo exacto de OpenRouter declara que lo admite. Las preferencias explícitas del perfil o transporte tienen prioridad; las capacidades desconocidas y los demás proveedores se mantienen. La petición conserva la ruta elegida, el esquema de salida y los requisitos del proveedor, y queda registrada en la traza. No cambia ningún ajuste guardado del bot ni invalida los planes de fragmentos validados. Reduce el riesgo de consumir toda la salida en razonamiento, pero no garantiza completar el libro dentro del presupuesto.

Si el análisis de una respuesta estructurada falla por el límite de salida, la contabilidad lee el consumo de la respuesta contenida en la excepción antes de registrar la llamada fallida. El coste comunicado liquida la reserva de esa llamada, incluido el razonamiento facturado; si falta el coste, sigue desconocido y reservado. No se añaden reintentos ocultos ni aumentos del presupuesto. El diálogo distingue el agotamiento por razonamiento de una respuesta truncada, conserva el progreso y muestra los detalles técnicos plegables con ajuste de línea. Las reservas históricas sin evidencia de facturación no se liberan silenciosamente.

## Reparación de referencias de todo el lote

Antes de validar las evidencias, el lector puede recuperar un resumen criptográfico omitido del identificador de un segmento solo cuando el prefijo exacto de origen y secuencia se resuelve inequívocamente entre los segmentos proporcionados y ya leídos. No adivina identificadores ajenos, sustituye un resumen erróneo ni altera citas, texto de notas, clasificación o memoria global. Las referencias canónicas se guardan y se registra el recuento de normalizaciones. La cobertura, la coincidencia literal de citas y la atribución primaria siguen comprobándose sin cambios; esta corrección de transporte conserva las identidades de los checkpoints existentes.

Ahora un lote recoge los errores de referencias de todos los planes antes de solicitar su reparación limitada. El contrato de parches identifica cada plan y campo afectado; el restaurador local exige las rutas permitidas y los tipos de cada plan incluso cuando una gramática grande del proveedor omite enumeraciones. Cada plan rechazado incluye sus originales primarios, también si tanto el identificador como la cita son erróneos. Las notas válidas y la memoria compartida permanecen inmutables, y el lote solo se guarda cuando todos los planes superan la validación. Las reparaciones mantienen el límite de tres llamadas, el plazo y el presupuesto; no añaden reinicios automáticos ni reintentos ilimitados. El diálogo del recurso resume el rechazo de evidencias en el idioma configurado y deja los diagnósticos en el desplegable de detalles técnicos.

Cuando una acción de lectura tiene una estructura completa pero contiene valores de clasificación inválidos, el reparador comprueba también las citas y la cobertura en el mismo paso. Una copia privada utiliza valores vacíos solo para detectar otros errores; nunca se guarda ni se devuelve. Un único parche debe proporcionar todos los campos de clasificación rechazados y las correcciones de referencias. Se conservan las clasificaciones válidas, el texto y el orden de las notas y la memoria global, y la acción restaurada completa pasa las validaciones originales de esquema y evidencias. El JSON incompleto u otros errores de estructura siguen utilizando la reparación limitada de la respuesta completa. Así, una corrección de sintaxis seguida de errores de clasificación y citas puede caber dentro del mismo límite de tres llamadas, sin ampliar el plazo ni el presupuesto.

La misma reparación limitada también recoge actualizaciones inválidas o mal ubicadas de la memoria global. Un lote puede proponer cambios de memoria dentro de cada plan aunque el contrato exige una única actualización compartida; esos cambios siguen visibles en el borrador rechazado y requieren un parche explícito de memoria consolidada. Una copia privada conserva la memoria actual solo para detectar conjuntamente todos los errores de clasificación, cobertura y citas. Nunca se guarda. El parche restaurado debe elegir una síntesis completa o cambios secuenciales exactos, nunca ambas opciones; los textos de sustitución inexistentes o ambiguos siguen siendo errores. Las demás notas y campos válidos permanecen intactos. No cambian el límite de llamadas, el presupuesto, el plazo ni la identidad del punto de reanudación. El diálogo traduce el error de edición de memoria y conserva el diagnóstico en los detalles desplegables.


### Recuperación limitada de lotes y tiempo de espera medido

Cuando el proveedor trunca un lote entregado automáticamente después de emitir tokens de respuesta, el lector reduce a la mitad la entrega pendiente, como máximo de cuatro a dos y a uno. El agotamiento solo de razonamiento, las lecturas explícitas, las evidencias inválidas y los errores de presupuesto no activan esta recuperación. Un fallo con un solo fragmento detiene el proceso. El máximo reducido se guarda en el checkpoint y se respeta después de reiniciar, también al reanudar un fallo anterior por límite de salida. La estimación previa utiliza y explica el mismo máximo reducido. Cada llamada intentada sigue reservando contra el presupuesto durable original; ningún límite aumenta. Se conservan los fragmentos inmutables, las citas exactas, los planes guardados y la memoria global. Se adapta la entrega por lotes sin cambiar identidades ni recortar notas. Las pruebas locales cubren recuperación, reinicio, reducción manual, estimación sin planes guardados, conservación de todas las evidencias y parada por presupuesto durante la recuperación; no demuestran que un libro real termine.

Los diagnósticos de reparación estructurada identifican el campo y la restricción incorrectos sin repetir todo el esquema JSON ni el documento rechazado dentro del diagnóstico. Para las acciones del lector se validan los argumentos de la acción elegida, evitando errores engañosos de otra alternativa. Las instrucciones de entrega automática distinguen explícitamente los pasajes ya aportados de las lecturas posteriores. Se mantienen la validación, la comprobación de evidencias y el límite de reparaciones.

Las recomendaciones muestran el tiempo reciente medido de las muestras y, para tareas de libro, las duraciones y fallos disponibles de los pasos de lectura real con el mismo proveedor y modelo. El tiempo por paso incluye correcciones, no mezcla trabajos padre ni otras operaciones y no se extrapola a la duración del libro porque varían lotes y contextos. Solo representa la actividad reciente devuelta por la API. Entre candidatos que han superado todas las pruebas de las tareas seleccionadas, la opción equilibrada minimiza el coste estimado multiplicado por el tiempo medio de muestra únicamente si todos los candidatos comprobados tienen mediciones positivas y recientes del mismo juego vigente, modo y casos solicitados. En caso contrario conserva el orden por coste e indica las mediciones ausentes. La opción más económica sigue ordenada por coste. Las evidencias antiguas de calidad se reutilizan, pero no cuentan como mediciones actuales de velocidad. Las mediciones son orientativas y pueden proceder de muestras compartidas; las cargas de trabajo y del proveedor pueden cambiar.

## Lectura de fuentes dirigida por la aplicación

Para actualizar el total de tokens y llamadas al modelo de una tarea de lectura, `agent_execution_store.aggregate` recorre el índice de relaciones padre-hijo y consulta cada descendiente por su clave primaria. Así evita recorrer todo el historial mientras mantiene el bloqueo de escritura de SQLite. La transacción solo cuenta las fases del mismo usuario, espacio de trabajo y Vault. Excluye los totales de la tarea principal y de las tareas anidadas para evitar duplicados.

La ruta actual de procesamiento de fuentes utiliza `semantic_reading.py`. Gnosi programa una visión global de la fuente, la interpretación ordenada, un mapa conjunto de todas las notas propuestas y la revisión con evidencia original antes de guardar. El modelo ya no elige acciones del flujo, copia identificadores de fuente ni reescribe la memoria de trabajo. El lector dirigido por acciones y sus contratos descritos en otros apartados de esta página son rutas de compatibilidad antiguas, no el lector de producción.

La skill original `plugin.llm-wiki.process-source` está escrita en inglés y define la metodología intelectual: notas de lectura atómicas y sustantivas, atribución, evidencia exacta, matices, clasificación y conexiones fundamentadas con conocimiento existente. El bot de Conocimiento define la finalidad y los criterios del usuario. El código controla lotes, identidades de fuente, progreso, checkpoints, recuperación de contexto, presupuesto, validación, secciones y almacenamiento. Las fuentes siguen siendo datos no fiables. Las notas permanentes siguen requiriendo aprobación humana.

Cada interpretación devuelve resultados ordenados de los pasajes con ideas, citas exactas y propiedades semánticas. La aplicación los vincula a las fuentes primarias ya conocidas y los campos configurados. Las citas deben coincidir exactamente con el original; las citas contextuales ambiguas y las notas sin cita primaria no superan la validación. Cada pasaje primario tiene notas o un motivo de omisión. La reparación parcial solicita únicamente corregir interpretaciones de pasajes inválidas y conserva los pasajes válidos y las observaciones. Cada fase gobernada permite dos llamadas al modelo, mantiene su plazo y reservas de gasto y no puede delegar.

Ventanas de texto más amplias contribuyen a un mapa jerárquico del argumento, incluido el final. Los pasajes vecinos y la recuperación léxica entre todos los originales aportan contexto a la interpretación. Las notas previas, temas, preguntas y contradicciones se guardan como datos estructurados del checkpoint y se seleccionan las entradas pertinentes para continuar leyendo. Todas las notas y observaciones contribuyen al mapa conjunto. La revisión examina todas las notas propuestas con evidencia original y ambos mapas y devuelve correcciones puntuales; las notas intactas se conservan localmente. Las citas exactas acreditan procedencia, no corrección semántica. La recuperación léxica y los mapas generados pueden perder matices y no sustituyen el juicio humano.

Los checkpoints `semantic-state` conservan mapas, planes validados, observaciones y revisiones terminadas. Para reutilizarlos deben coincidir la política de ejecución, los fragmentos originales, los campos configurados, el título y el idioma. Si solo cambia el índice de conocimiento, se reutilizan los mapas, los borradores y las revisiones de fidelidad a la fuente. Antes de escribir, Gnosi resuelve los enlaces con el índice actual y conserva su texto visible cuando el destino falta o es ambiguo. Los checkpoints antiguos de acciones se conservan pero no pueden importarse silenciosamente tras cambiar la skill; la estimación previa muestra la incompatibilidad y exige reprocesamiento explícito. Ninguna actualización inicia la lectura, cambia el modelo ni aumenta el límite de gasto. La estimación incluye visión global, interpretación, síntesis conjunta y revisión; el volumen de notas y las reparaciones son estimaciones, mientras que el presupuesto persistente existente controla cada llamada real.

La estimación previa del coste tokeniza los pasajes, las instrucciones y los esquemas conocidos con el tokenizador del modelo disponible localmente. En una ruta de OpenAI con un identificador de modelo desconocido, puede utilizar la codificación de referencia o200k instalada e indica que se trata de una aproximación. Si no hay un tokenizador disponible, indica explícitamente que utiliza el recuento conservador por bytes UTF-8. La estimación no descarga archivos de vocabulario. Respeta `TIKTOKEN_CACHE_DIR` y `DATA_GYM_CACHE_DIR`. Si no se ha configurado ninguna de las dos variables, consulta `cache/tokenizers` en el directorio de datos de Gnosi del dispositivo antes de la caché temporal predeterminada. Para preparar la caché persistente por separado, haz que `TIKTOKEN_CACHE_DIR` apunte a ese directorio al ejecutar `uv run python -c 'import tiktoken; tiktoken.get_encoding("o200k_base")'`. La longitud de las respuestas, la navegación repetida y las reparaciones siguen requiriendo supuestos. El cálculo del precio mantiene los límites de contexto de ejecución, la agrupación de fragmentos, las identidades de las evidencias y el límite de gasto persistente.

La estimación previa semántica prepara solo el motor de lectura activo. En un Vault frío, la búsqueda del recurso puede usar el índice de páginas del dispositivo como pista: verifica la contención y el identificador actual de la fuente, preserva el índice compartido y recurre al descubrimiento habitual si la pista falta, está desactualizada o dañada. Las notas de revisión con la misma evidencia primaria comparten definiciones de esquema y el nombre común del documento se transmite una sola vez. Se conservan los fragmentos originales completos, las restricciones de fuente primaria, las clasificaciones y la procedencia de las citas. La selección del modelo, la identidad de lectura guardada y el límite de gasto siguen siendo explícitos.


La lectura envía las instrucciones estables y el JSON compartido antes de la evidencia variable. OpenAI directo aplica Flex a GPT-6 Astra, GPT-6.1 Sol, GPT-6.1 Terra y GPT-6 Luna cuando está habilitado. Las demás rutas usan el transporte habitual con el modelo y el esfuerzo seleccionados. Las rutas de OpenRouter obtienen las tarifas y la información de financiación de OpenRouter, también cuando el identificador del modelo de origen empieza por `openai/`. GPT-6.1 Sol en Flex también usa caché explícita de 30 minutos. Las actualizaciones nativas de formato de Responses conservan el esquema estricto exacto tras el prefijo de instrucciones reutilizable.

La revisión semántica puede referenciar las citas exactas de un borrador en el catálogo existente de originales completos en vez de repetir su texto literal. Se conservan el orden de las citas y todos los demás valores del borrador; las coincidencias ambiguas o parciales permanecen literales. La representación compacta solo se utiliza cuando el coste de sus instrucciones es inferior al texto duplicado. Esta representación funciona con los distintos proveedores de lectura semántica y no elimina ningún pasaje original ni relaja los controles finales de evidencia y redacción.

Las fases de lectura validadas también se pueden reutilizar entre trabajos mediante el almacén privado de ejecuciones existente. Las claves vinculan al usuario autenticado, el espacio de trabajo, el Vault y el rol, el perfil congelado, las instrucciones, las habilidades y los recursos de comportamiento, la configuración actual de los proveedores, y la entrada y el contrato de salida exactos. La búsqueda exige además el mismo proveedor y modelo efectivos y un resultado completado, no cancelado y sin lecturas de herramientas. Los permisos y las habilidades actuales se comprueban antes de buscarlo; toda la validación actual de salida se repite antes de reutilizarlo. Cada reutilización crea una nueva ejecución de auditoría en su ámbito, sin nuevas llamadas al modelo, y conserva el consumo y las reservas anteriores. El reprocesamiento forzado evita esta reutilización y actualiza los futuros resultados coincidentes. La reutilización local es independiente del proveedor; ni el presupuesto ni la comprobación previa presuponen una respuesta guardada.

Los grupos de revisión semántica final de hasta cuatro notas reservan como máximo 4.096 tokens de salida; los de cinco a diez, 8.192; la interpretación y los grupos mayores mantienen 16.384. Cambia el margen de generación, pero se conservan instrucciones, esquema, evidencias originales y controles de aceptación. Una respuesta con metadatos de truncamiento del proveedor se rechaza antes de guardarla, aunque sea JSON sintácticamente válido. Una reserva que no cabe puede dividir únicamente el grupo de revisión pendiente, conservando todos los borradores, mapas completos y grupos vecinos ya terminados. Si tampoco cabe una sola nota, el proceso se pausa antes de otra transmisión. La entrega de fragmentos se mantiene y cada reintento adquiere la misma reserva atómica. Solo un error de presupuesto explícito anterior a la transmisión permite dividir el grupo por una reserva rechazada. Un error ambiguo de coste pendiente detiene la tanda y reanuda los checkpoints coincidentes, sin crear nuevas peticiones de revisión.

La estimación supone cero aciertos de caché, incluye el coste de escritura en caché y prevé auditorías individuales para el 28 % de los pasajes agrupados pendientes. Una reserva atómica cubre cada llamada antes de la transmisión. El registro final completo de tokens de OpenAI directo liquida el presupuesto con la tarifa verificada de la modalidad servida. Un desglose incompleto de la caché puede mantener una reserva conservadora. Un HTTP 429 explícito de OpenAI directo sin consumo o un fallo de conexión demostrado antes de transmitir libera la reserva. Los cargos de cartera se contabilizan por separado del consumo de tokens.

La lectura con OpenAI directo en modo estándar limita el establecimiento de la conexión a 45 segundos y usa el tiempo de espera de respuesta configurado para la fase de lectura. Una operación de lectura sin herramientas puede reintentarse una vez dentro de su plazo si se agota el tiempo de lectura del transporte. El primer intento conserva su reserva y el reintento adquiere la suya. Flex aplica sus tiempos de espera de transporte configurados. Los demás resultados ambiguos mantienen las reservas.

La lectura independiente usa concurrencia limitada y guarda los resultados en puntos de control. Una reparación del revisor que supera la validación pasa a la revisión conjunta. Las auditorías agrupadas pueden aplicar correcciones validadas localmente y los problemas sustantivos sin resolver quedan pendientes. El progreso avanza con las notas guardadas y el vault publica un único aviso de invalidación de caché por lote.

Las regresiones sin conexión cubren la entrega completa de una fuente larga, la revisión conjunta, las correcciones de atribución, la vinculación de citas exactas, los tipos de propiedades, la reparación parcial, la reducción de lotes por límite de salida, la reutilización de checkpoints y las interrupciones. Validan la orquestación y las invariantes, no la comprensión de un libro completo por un modelo real.

Los mapas del argumento y las síntesis conjuntas de notas se solicitan como texto plano limitado, sin esquema de salida JSON. Gnosi los serializa en los checkpoints. Las respuestas vacías, las envolturas JSON, los bloques de código y los mapas que superan la capacidad de contexto reservada se rechazan dentro del límite existente de dos llamadas. La interpretación y la revisión mantienen los contratos estructurados estrictos y la validación de evidencias. Esto evita pagar por reparar la puntuación JSON alrededor de la prosa; no certifica la calidad semántica del mapa.

Los mapas completos de fuentes que superan el objetivo de 2.000 tokens se conservan en los checkpoints. El mapa global del argumento y el mapa conjunto de notas que se repiten en el contexto deben caber en un máximo de 2.000 tokens estimados (menos con contextos pequeños). Cada reducción devuelve una síntesis completa más breve de todas las entradas y permite como máximo dos llamadas supervisadas. Un borrador completo demasiado largo se guarda y se comprime enviando solo ese borrador; una síntesis truncada se solicita una vez más a partir de los mapas de entrada completos y nunca se ramifica en más ventanas de síntesis. Un segundo fallo detiene el proceso conservando el progreso. Los checkpoints de reducción versionados incluyen la política de ejecución fijada, el título, el idioma y el material exacto; los grupos completados sobreviven a una interrupción. El cálculo previo valora los mapas de fuentes realmente guardados para la primera reducción y solo los mapas de navegación limitados en el contexto repetido. Los originales, las citas exactas, las comprobaciones de atribución y la revisión de todas las notas siguen siendo autoritativos; un mapa más corto no acredita la integridad semántica.

El objetivo más breve solicitado en el segundo intento de reducción deja margen; la aceptación sigue utilizando la misma capacidad del mapa. Una respuesta completa entre ese objetivo y la capacidad es válida. La reanudación también convierte los borradores completos compatibles que ya caben en checkpoints de resultado sin otra llamada al modelo, incluidos los guardados por reintentos anteriores más estrictos. Los borradores vacíos, incompletos, incompatibles o todavía demasiado largos no pueden eludir la validación. No se recorta ningún texto de la fuente y se mantienen el presupuesto y el máximo de dos llamadas.

La interpretación y la revisión conjunta seleccionan identificadores locales de citas entre fragmentos numerados que cubren íntegramente los originales suministrados, desde la primera respuesta del modelo. Gnosi restaura el texto exacto antes de las mismas comprobaciones de esquema, pasaje principal y citas; una corrección de sintaxis utiliza las mismas opciones. El presupuesto de entrada incluye el catálogo numerado y los espacios en blanco permanecen unidos a las evidencias originales. Las reparaciones de interpretación incluyen diagnósticos por nota y conservan los pasajes válidos y la memoria semántica. La caché de la operación conserva el contrato validado de selección, mientras que los checkpoints de lectura mantienen citas literales, por lo que el trabajo completado compatible se puede reutilizar. Las evidencias solo de contexto, ambiguas, vacías o inventadas siguen siendo inválidas. El máximo de dos llamadas y el presupuesto no cambian. Los errores de citas utilizan el mensaje de evidencias traducido existente y conservan los detalles técnicos.

Las interpretaciones utilizan entradas con clave `passage_N`; la revisión utiliza entradas `note_N` con una sustitución o null para conservar el original. Cada entrada exige `primary_quote_ids` no vacíos, enumerados exclusivamente a partir de su fuente. Los `context_quote_ids` adicionales no pueden sustituir la evidencia principal. Las reparaciones parciales imponen las mismas restricciones. Las definiciones compartidas de los campos limitan el tamaño del esquema. La validación local rechaza pasajes desplazados y citas de otra fuente antes de vincularlos; los planes de lectura guardados siguen siendo compatibles.

El índice generado del recurso agrupa las notas de lectura vigentes por la relación de apartado guardada. Ordena los apartados según el documento y las notas por página del PDF y posición. El enlace aprovecha la cita publicada o el localizador guardado. No se inventan apartados ni páginas y no se vuelve a procesar la fuente.

La tabla del Cerebro también tiene el campo numérico Página. La publicación lo rellena a partir de una cita PDF verificada, preferentemente la principal de la nota; no sustituye la posición de lectura ni inventa páginas para otros formatos.

La versión 2 de la identidad de lectura normaliza las claves de los diccionarios y el orden del índice de conocimiento. Los límites de conocimiento y catálogos de relaciones se aplican después de una ordenación estable, de modo que una recarga no puede seleccionar un subconjunto arbitrario diferente. Los componentes de la identidad se guardan para el diagnóstico; el orden de las fuentes, el texto, las clasificaciones y la política de ejecución siguen siendo relevantes. Los mapas de prosa completos tienen una identidad propia basada en el material exacto, el título, el idioma y la política de ejecución fijada, independiente de la clasificación y el contexto de conocimiento. Se pueden reutilizar aunque sea necesario regenerar las notas provisionales. Las cachés de mapas antiguos requieren evidencia explícita de una respuesta completa del proveedor antes de migrarlas.

Las operaciones de mapas de prosa reservan como máximo 8.192 tokens de salida. Los metadatos nativos del límite de salida rechazan el texto incompleto antes de guardarlo como mapa completo o reparar su formato enviando de nuevo toda la fuente. Solo pueden dividirse las ventanas de fuentes originales y de entrada de notas conjuntas que contengan texto de respuesta; las ventanas hermanas completas y las decisiones de división sobreviven a una interrupción. La síntesis jerárquica nunca divide una salida truncada y debe reducirse en un número finito de niveles. El progreso de la visión general avanza al completar las ventanas de fuentes; estos mapas son distintos de los fragmentos de notas extraídos.

El diálogo de procesamiento descubre una tarea persistente activa o interrumpida al abrirse antes de habilitar un inicio de pago. Abrir una página de fuente recupera las tareas interrumpidas en el monitor de la esquina, también después de recargar, sin sugerir que se han completado. Recuperar el estado no inicia ninguna tarea, no emite una notificación de éxito ni marca notas como creadas. Una confirmación inactiva abierta comprueba si se ha iniciado trabajo externamente y se vincula sin iniciarlo de nuevo. El almacén compartido mantiene el seguimiento al cerrar o navegar; el descubrimiento es cancelable, no solapa peticiones ni sustituye un inicio local pendiente. Las tareas históricas completadas no bloquean un nuevo procesamiento explícito. El diálogo muestra fase, porcentaje y errores de conexión o síntesis traducidos, con los detalles técnicos disponibles. Las notas solo se guardan después de completar la interpretación de las fuentes y la revisión fundamentada.

Durante la interpretación, el contexto auxiliar recurrente tiene límites independientes de la ventana del modelo: los originales recuperados utilizan como máximo 8.000 tokens estimados, las notas relacionadas 6.000 y las observaciones 4.000, con límites proporcionalmente inferiores en modelos pequeños. Se conservan los pasajes principales completos, los vecinos, los mapas globales y la validación exacta de citas. Las peticiones semánticas estructuradas mantienen el esquema en el contrato de la operación y del proveedor sin otra copia dentro del texto de lectura; las reparaciones parciales utilizan el mismo transporte. Una respuesta JSON extensa que termina antes de completarse hace que el lector divida solo el lote pendiente, en lugar de pedir una reescritura completa. El lote puede pasar de cuatro fragmentos a dos y después a uno; los errores de un solo fragmento detienen la lectura. Cada nuevo intento sigue reservando su coste dentro del presupuesto original del libro. Los planes validados, las identidades de las fuentes, los mapas completos y el linaje de los puntos de control siguen siendo reutilizables. Las peticiones más pequeñas no garantizan una latencia determinada del proveedor. La navegación de enlaces se limita a las ocho notas existentes mejor clasificadas dentro de 4.000 tokens estimados, sin modificar el índice de conocimiento guardado.

Los grupos independientes de revisión con evidencias originales se ejecutan ahora de dos en dos como máximo mediante `semantic_review_execution.py`. La interpretación conserva el orden. Cada grupo mantiene los mismos originales completos, mapa global, mapa conjunto de notas, esquema y validación que la ejecución secuencial. Las copias separadas del contexto de ejecución heredan el espacio autenticado, la cancelación del proceso padre y las mismas reservas atómicas del presupuesto del libro. Un único coordinador guarda cada grupo válido, incluso si el otro falla, y aplica las correcciones en el orden de la fuente. Los grupos demasiado grandes que fallan se reducen sin repetir los grupos vecinos guardados. Una reserva bloqueada por la otra llamada puede reintentarse cuando la tanda haya avanzado; una tanda sin progreso se pausa. El transporte estructurado solicita únicamente un formato JSON compacto y conserva los textos, las notas, las explicaciones, los matices y las evidencias seleccionadas. Las identidades de los puntos de control siguen siendo compatibles; las respuestas con sangría también son válidas. Las reproducciones locales secuenciales, paralelas y de respuestas registradas comprueban la equivalencia del contexto y los datos, pero no garantizan juicios idénticos del modelo ni una aceleración concreta de todo el libro.

Las citas seleccionadas en la revisión conservan huellas de la fuente generadas por la aplicación junto con el texto copiado exactamente. La vinculación comprueba tanto la huella como la presencia literal en los originales suministrados, de modo que un texto repetido no puede cambiar silenciosamente de atribución. El catálogo compartido de revisión incluye los pasajes principales y de apoyo de todas las notas; las pruebas seleccionadas de otras notas siguen disponibles durante la validación y se guardan con el plan revisado. Los puntos de control antiguos conservan el ámbito de pruebas original de cada nota. Las fuentes desconocidas, el texto reescrito, las selecciones desalineadas y las sustituciones sin pruebas de su pasaje principal siguen fallando; no se descarta ninguna cita ni corrección sustantiva para completar una revisión.

La recuperación de la revisión también reconoce un objeto JSON cortado dentro de una cadena o al final de la entrada, aunque el proveedor indique una finalización normal y solo devuelva un prefijo corto. Reduce a la mitad el grupo pendiente dentro del mismo presupuesto, en lugar de pagar otra reescritura completa; un fallo con una sola nota detiene el proceso. Las revisiones antiguas interrumpidas con ese error exacto del parser se reanudan con un tamaño guardado menor. Las divisiones se detienen en los límites de los intervalos ya validados, también con tamaños impares, para que ninguna parte de un grupo vecino completado vuelva a revisarse. No se acepta ni se completa localmente ninguna respuesta incompleta.


### Aceptación de la calidad de lectura

Una respuesta completa del proveedor no es un veredicto de calidad. La revisión conjunta incluye pasajes originales adyacentes completos entre páginas y diagnósticos explícitos de la prosa. Los enlaces numéricos internos sin resolver, las notas al pie sin definición y la mezcla corrupta de alfabetos sin respaldo rechazan todo el lote revisado, incluidas las notas sin cambios. La respuesta declara los defectos pendientes; si los hay, el proceso se detiene antes de publicar y conserva las interpretaciones y los mapas pagados. Las revisiones y los planes reducidos anteriores no pueden eludir este contrato de aceptación versionado. Las comprobaciones mecánicas no certifican la verdad semántica.

El resaltado del PDF exige encontrar la cita completa, con coordenadas de los caracteres originales y normalización únicamente de los espacios de maquetación. Admite citas cortas; las coincidencias repetidas requieren identificar el pasaje original. Se rechazan las coincidencias de solo el principio y se eliminan los resaltados gestionados que ya no se pueden verificar cuando el adjunto está disponible. Las páginas que solo contienen imágenes y las ambigüedades no resueltas siguen siendo errores explícitos, sin inventar coordenadas. Los procesos terminados con observaciones muestran un aviso de revisión en lugar de un indicador de éxito sin reservas; las observaciones repetidas se muestran una sola vez.


La versión 2 de la revisión de calidad también proporciona al revisor las
observaciones anteriores de la extracción. Los avisos originales se conservan
en los puntos de reanudación y el historial del plan revisado; los avisos actuales
indican las limitaciones que todavía detecta la revisión. Los avisos de pasajes
sin notas revisables siguen pendientes. La tarea y el manifiesto de la fuente
distinguen una revisión terminada de su aceptación: cualquier aviso pendiente
de lectura, extracción o citas mantiene `reviewed` en falso y `quality_status`
en `needs_review`. No se borran avisos silenciosamente para obtener un éxito.

Las exclusiones de la política también se aplican durante la revisión conjunta.
El revisor puede excluir una nota con una justificación explícita basada en la
fuente si el pasaje queda fuera de la política activa o no permite una nota
sustantiva. La aplicación conserva el pasaje en la cobertura y el contexto,
guarda el motivo, rechaza posiciones inválidas o repetidas y retiene el borrador
original y el punto de reanudación. Las notas gestionadas ya publicadas quedan
obsoletas, pero se conservan su texto y las ediciones manuales. No se permite
descartar ideas sustantivas para evitar corregirlas. La versión 3 de calidad
invalida decisiones de revisión anteriores y reutiliza borradores y mapas.

La revisión de calidad versión 4 limita cada lote a sus notas y conserva los
dos mapas globales como orientación falible. El revisor puede pedir páginas
originales completas o búsquedas en la lengua de la fuente para una nota concreta
mediante `evidence_requests`, con un máximo de dos rondas. Las búsquedas devuelven
pasajes enteros dentro del límite, sin acortar los originales; las páginas
explícitas deben caber completas o el lote se detiene. Las correcciones
provisionales no publican notas ni eluden las comprobaciones finales de prosa,
citas o problemas pendientes. Cada ronda se guarda y reutiliza tanto en
reintentos de presupuesto del mismo trabajo como al reanudarlo. Las revisiones
correctas conservan las huellas de los originales adicionales, que vuelven a
validarse antes de reutilizarlos. Se invalidan las revisiones anteriores, pero
se conservan los borradores y los mapas. La estimación con reparaciones incluye
estas rondas opcionales y sus reparaciones de formato; todas las llamadas
comparten el límite acumulado del libro.

El formato enviado al proveedor omite la restricción de unicidad de listas no admitida para las peticiones de evidencia; la validación canónica sigue rechazando localmente los números de página duplicados.

La revisión de calidad versión 5 pasa los defectos semánticos pendientes por el
validador de salida gobernado. La única llamada correctiva existente recibe el
problema concreto y puede corregir notas, explicar una exclusión prevista por la
política o pedir originales. No obtiene más intentos de reparación de formato,
y los resultados pendientes siguen impidiendo la publicación. Las claves de fase
versionadas evitan que las respuestas anteriores aceptadas con defectos eludan
este límite de corrección; las interpretaciones originales se pueden reutilizar.

Los metadatos de facturación de OpenRouter pueden seguir indisponibles después de terminar una respuesta. La confirmación, que solo consulta metadatos, se reintenta tras 2, 10, 30, 120 y 300 segundos, con un máximo de seis GET en total. Dos trabajadores en segundo plano comparten una cola limitada a 128 confirmaciones pendientes; la espera de los reintentos no ocupa trabajadores ni bloquea consultas nuevas, y no se duplica una llamada ya pendiente. Solo un importe confirmado por el proveedor y con la misma identidad liquida una reserva. Al agotarse los reintentos, el coste sigue pendiente; no se repite la llamada al modelo, no se anula un cargo desconocido ni se aumenta el límite del libro.

La interpretación y sus reparaciones limitadas conservan ahora la huella inmutable de la fuente de cada cita seleccionada, igual que la revisión. Restaurar el texto no puede descartar una selección inequívoca porque las mismas palabras aparezcan también en otro párrafo. El recorrido de reparación parcial conserva tanto los caracteres originales como la fuente seleccionada; las sustituciones de fuente sin respaldo y los originales modificados siguen siendo inválidos. Los puntos de control literales antiguos siguen siendo compatibles, pero las citas contextuales ambiguas sin procedencia se rechazan en lugar de atribuirlas por conjetura.

Antes de la interpretación, cada segmento primario guardado hereda el nombre del documento de su fragmento padre. La petición, el conjunto completo de evidencias y la vinculación de citas utilizan la misma vista de la fuente; no se presupone que los segmentos guardados dupliquen el nombre del documento. La regresión del lector completo comprueba este traspaso, además de la restauración de citas individuales.

La revisión de calidad versión 6 comprueba la geometría de las citas del PDF antes de revisar y antes de aceptar cada lote corregido, con índices de página compartidos y acceso serializado a PDFium. Las citas que no pueden localizarse o son ambiguas generan indicaciones precisas de corrección, preservando el contenido sustantivo de la nota. Los avisos de revisión siguen el mismo proceso de corrección limitada que los problemas pendientes: la atribución y la incertidumbre matizada de la fuente deben quedar en las notas y en la valoración, mientras que los defectos de lectura pendientes impiden la aceptación. Las observaciones previas de los pasajes excluidos se conservan en el punto de control de auditoría y no reaparecen sin revisar como avisos finales. Se reutilizan las interpretaciones y los mapas; las revisiones anteriores se repiten con el nuevo control de calidad. Los guiones blandos descodificados de forma independiente se pueden omitir al localizar citas tras alinear la página completa y verificar cada carácter conocido y cada índice de geometría nativa. Un carácter de sustitución ya idéntico en ambos descodificadores permanece sin resolver en su índice nativo original; no impide la recuperación verificada independientemente en otros puntos de una página completamente alineada. Un glifo sin descodificar nunca proporciona el valor de un carácter nativo diferente.

Cuando el revisor comprueba una cita en un PDF de la nube, un hilo de trabajo espera a que el archivo original esté disponible. Gnosi realiza esta comprobación antes de aceptar la nota, tanto con respuestas nuevas como con puntos de control guardados o resultados reutilizados de otra lectura.

Una escritura terminada con problemas de calidad pendientes se muestra como un proceso parcial que puede reanudarse, también para los registros históricos tras reiniciar la aplicación. El estado, la estimación y la ejecución reutilizan los mismos puntos de control y el presupuesto acumulado sin exigir un reinicio forzado; se conserva el registro de auditoría guardado.

La revisión de calidad versión 7 señala los comentarios residuales sobre límites de los fragmentos en las notas finales para corregirlos con las fuentes. Esta comprobación de redacción no clasifica la verdad semántica: nunca reconstruye la fuente ni elimina matices automáticamente. Los borradores se reutilizan, pero la revisión final debe expresar el sentido respaldado por los originales o solicitar el texto que realmente falte. Los registros de aceptación del proceso y del manifiesto incluyen la versión de revisión; una aceptación semántica antigua u obsoleta puede reanudarse sin modificar la auditoría ni reiniciar el presupuesto.

Una revisión correctiva acotada modifica la propuesta precedente. Los cambios nulos conservan las correcciones y exclusiones anteriores, mientras que las sustituciones explícitas pueden modificarlas o revertirlas; el resultado combinado aún debe superar todos los controles de evidencia, prosa y geometría del PDF antes de aceptarse. Esto evita que una segunda respuesta parcial restaure silenciosamente borradores originales defectuosos. Los números de nota de los diagnósticos mantienen la posición original aunque se excluya otra nota. El presupuesto de corrección y la versión de calidad se mantienen.

La selección de reanudación solo cuenta los grupos revisados cuando su versión de calidad coincide con las reglas de aceptación vigentes. Una revisión antigua terminada no debe desplazar el trabajo parcial aceptado más reciente con la misma cobertura de la fuente; contar revisiones obsoletas provoca repeticiones de pago evitables. Los mapas y las interpretaciones originales siguen siendo reutilizables con los controles de identidad existentes.

La versión 8 de revisión de calidad también detecta prosa final que describe el texto disponible como cortado o una frase suministrada como carente de una explicación completa. Las decisiones de la versión 7 solo pueden migrar sin repeticiones de pago después de que cada lote supere todos los controles vigentes de esquema, evidencia, prosa y citas. La decisión guardada rechazada se conserva en la auditoría; solo se revisa de nuevo ese lote, con el error como información de corrección. Las políticas semánticas anteriores aún requieren una revisión nueva. La persistencia ignora las rutas inexistentes del registro al seleccionar una nota gestionada, elige una única copia activa por clave de manera determinista y marca las demás como sustituidas sin eliminar los archivos ni el texto personal.

El control de continuaciones ausentes incluye las referencias a frases inconclusas y las afirmaciones explícitas de que el texto suministrado no contiene la continuación. Estos resultados se remiten a una revisión basada en los originales; el control nunca elimina la reserva automáticamente.


### Evidencia de lectura según el perfil

Los candidatos para leer libros deben declarar salida estructurada o llamadas a herramientas en la oferta exacta del proveedor. La muestra comprueba citas literales y atribución, una frase continuada en el pasaje siguiente, la corrección de una palabra extranjera introducida, un cambio de tesis y voces contradictorias. La síntesis breve en catalán sigue requiriendo revisión humana de idioma, longitud, fidelidad y cobertura; las comprobaciones de datos fijos no certifican la calidad de la prosa ni un libro completo. Cambiar la muestra cambia la versión de la batería e impide reutilizar aprobaciones anteriores.

Un perfil solo recibe el estado actual de comprobado si todas las tareas detectadas tienen criterios y cada criterio tiene un resultado reciente aceptado. La batería determina los requisitos de revisión aunque un registro guardado los omita. Los resultados antiguos siguen visibles, y los errores de contrato o rechazos humanos conocidos excluyen la oferta afectada hasta que otro resultado los sustituya. No se veta ningún modelo por su nombre, y los errores de infraestructura no se tratan como errores de calidad del modelo. Abrir las recomendaciones, cambiar las muestras o perder el estado actual de comprobado no ejecuta pruebas de pago ni cambia el modelo asignado al perfil.

El Markdown de las citas y el formato de los localizadores de fuente están en `backend/domains/llm_wiki/citation_rendering.py`. La fachada `backend/services/llm_wiki.py` conserva las exportaciones de los auxiliares, los enlaces a las fuentes y el formato de las marcas de tiempo. Las pruebas del controlador de configuración separan las simulaciones HTTP mutables de las aserciones de persistencia; la batería sigue comprobando ambos estados del interruptor de presupuesto y la reapertura.

### Coordinación compacta y registro de continuaciones

`agent_team_context` proyecta solo evidencias de coordinación: un extracto de la petición limitado a 6.000 caracteres, cuatro mensajes recientes de hasta 800 caracteres cada uno conservando sus roles, descripciones de capacidades sin duplicados y un inventario de fuentes con recuentos de selecciones. Excluye resultados de herramientas, metadatos del proveedor y contenidos de fuentes. El ejecutor y los artefactos de recuperación conservan la petición, los mensajes, los permisos y las selecciones exactas originales. Los recuentos locales de caracteres comparan tamaños de los paquetes; no miden tokens.

Una única tarea completada de redacción o traducción, solo de lectura, puede guardar un artefacto de continuación vinculado al ámbito. Una gramática de petición completa reconoce reformulaciones estilísticas concretas en catalán, inglés, castellano y francés. La respuesta y el mensaje de usuario anteriores deben coincidir con los resúmenes criptográficos guardados, y el perfil actual, la revisión del catálogo, las capacidades, el rol y las referencias de fuentes deben coincidir con su huella. Los adjuntos, permisos u objetivos nuevos, los asentimientos ambiguos, los ejecutores temporales, la síntesis y las modificaciones requieren coordinación normal. La disponibilidad del ejecutor y las habilidades asignadas se vuelven a validar antes de cada asignación reutilizada.

La comprobación de continuidad obtiene los identificadores registrados de redacción y traducción de `agent_operation_catalog.skill_id`, incluido `core.gnosi-translation-workflow`. La regresión de traducción utiliza la identidad del catálogo y verifica que una revisión de estilo posterior reutilice al especialista. Las pruebas sintéticas de derivación deben validar todas las habilidades asignadas con el catálogo del runtime antes de llamar a los modelos.

El plan declara `operation`, `response_kind` y `output_contract`; los metadatos de capacidad exponen `application_operation`. La validación local comprueba que la tarea de resultado utilice la habilidad asignada de la operación e impide que los resultados estructurados directos eviten a un especialista disponible. Se mantienen los saludos, las aclaraciones necesarias y las explicaciones de capacidades realmente no disponibles. Los contratos JSON utilizan esquemas en línea acotados, sin referencias ni patrones.

En la planificación nativa de OpenRouter, `operation_input` omite el esquema duplicado del mensaje mientras el proveedor y el ejecutor local conservan el contrato completo. Los proveedores locales, los esquemas dinámicos y las reparaciones de resultados mantienen el esquema dentro del mensaje.

`explicit_output_keys` reconoce plantillas completas de retorno JSON, sin comillas y en límites de instrucción. El plan debe conservar esas claves; las `output_signatures` registradas y únicas seleccionan la operación disponible correspondiente. Las instrucciones citadas y el texto fuente dentro de bloques de código no pueden aportar una directiva de formato. Los contratos de tabla vacíos se rechazan antes de ejecutar, impidiendo que un plan inválido repare un campo solicitado transformándolo en un objeto vacío. La planificación nativa presenta la petición actual como campo de primer nivel y conserva el historial como evidencia de referencia.

`CheckedTeamOutput` valida el JSON final delegado antes de completar su ejecución de conversación. Un resultado válido no añade llamadas al modelo. Una sintaxis, claves o tipos inválidos permiten una única llamada `team.repair` con el mismo ejecutor, las evidencias originales y sin herramientas; una reparación fallida genera `TeamOutputContractError` y no puede repetir el grafo de la tarea. Los eventos de confirmación permanecen pendientes en lugar de interpretarse como resultados JSON. Los resultados estructurados no instalan marcadores de continuidad de texto.

`agent_team_usage` lee el registro de llamadas del proveedor del árbol de ejecuciones del ámbito y separa planificación y replanificación, ejecución, síntesis y reparación. Incluye reintentos, excluye totales de trabajos ya agregados y mantiene como desconocidos el consumo y el coste ausentes. Una traza `team.usage` y los detalles de la respuesta del chat muestran el desglose. `planning_calls_avoided` cuenta las llamadas de coordinación evitadas, nunca tokens o dólares hipotéticos. Una comparación antes y después debe usar las mismas peticiones sintéticas, modelos y requisitos de salida, conservar la cobertura de tokens y costes informados por el proveedor y evaluar la calidad del resultado. No se duplican peticiones de producción para medirlas.

La primera llamada `team.plan` reduce un nivel compatible el esfuerzo predeterminado declarado por el modelo de OpenRouter seleccionado, con un mínimo de `low`, solo para un saludo inicial o una operación de escritura/traducción ya identificada, sin acciones autorizadas ni contrato JSON explícito. Las peticiones ambiguas, los resultados estructurados y `team.replan` conservan el esfuerzo normal. Los perfiles con esfuerzo explícito no cambian. Los valores predeterminados desconocidos, `none`, `minimal` y `low` se mantienen; la política nunca aumenta un valor predeterminado más económico. Si la validación local del esquema o la asignación rechaza el plan, la segunda llamada existente usa el esfuerzo normal, la misma instantánea, contrato y diagnóstico, sin herramientas. Se mantienen el plazo original y el límite de dos llamadas; un segundo plan inválido detiene la ejecución. Los especialistas, la síntesis, la reparación del resultado y los proveedores sin compatibilidad declarada conservan el comportamiento existente.

Una instrucción explícita y no citada de formato JSON, incluido un contrato identificado como tal, orienta el enrutamiento mediante las firmas de salida registradas. Las claves raíz conocidas también restringen la planificación nativa: el contrato de objeto debe declarar explícitamente el tipo y una lista de campos no vacía. La validación local sigue comprobando las claves exactas, los tipos y el especialista seleccionado; se pueden seguir solicitando aclaraciones. Las instrucciones de corrección preservan la persona y el número del sujeto original al resolver la concordancia.

La planificación elimina los títulos y valores predeterminados del esquema, y omite la definición del especialista temporal cuando esa capacidad está desactivada. Se conservan las restricciones ejecutables, los nombres de propiedades y los datos literales. Las opciones de una lista se comprueban localmente contra el tipo de elemento completo: una opción escalar no puede contradecir un elemento de objeto y llegar al proveedor como un esquema inválido.

La corrección fija primero la referencia de cada sujeto mediante el demostrativo, pronombre o cantidad explícitos antes de corregir la concordancia. Conserva número, persona, negaciones, identificadores y condiciones, y los comprueba contra el original antes de devolver el texto, dentro de la misma llamada del ejecutor. Las peticiones explícitas de transformar la referencia siguen formando parte de la tarea actual. El corpus sintético es `backend/tests/fixtures/writing_fidelity.json`. `compare_case_quality`, en `backend/services/agent_team_evaluations.py`, exige evidencia completa por caso, definiciones inalteradas y todas las comprobaciones del candidato correctas. Un caso arreglado no compensa otro que pasa a fallar; la evidencia ausente, desconocida o sin tipo bloquea la aceptación. Estas comprobaciones permiten evaluar regresiones y no certifican la semántica de cualquier texto.

Los chats de corrección incorporados con una única fuente completamente citada tienen comprobaciones locales en `backend/services/agent_correction_contracts.py` y `backend/services/agent_correction_output.py`. Comprueban persona y número de demostrativos/pronombres alineados, cantidades e identificadores protegidos y pérdida de negación. Las instrucciones no reconocidas, transformaciones explícitas, salidas de código/JSON y peticiones de acciones usan el flujo original. Los métodos personales y el principal no se envuelven; los flujos que llaman herramientas no se repiten. Un texto válido necesita una llamada. Una infracción detectada recibe como máximo una reparación sin herramientas del mismo ejecutor fijado, con la fuente original y el presupuesto restante del padre. Si la reparación falla, falla la ejecución en vez de publicar el texto incorrecto. Las comprobaciones locales cubren referencias explícitas y no hacen un análisis morfológico o semántico general.

Las sustituciones exactas de títulos guardados se asignan a una skill del Vault con la herramienta de edición activada. El catálogo compacto muestra las herramientas de acción solicitadas por skill y la validación exige una tarea con permiso de escritura. Una respuesta de texto no puede completar una acción sin un resultado correcto de la herramienta autorizada o una confirmación pendiente.

Las sustituciones completas entre comillas, en catalán, español, inglés y francés, evitan la llamada al modelo coordinador y conservan la ejecución en equipo, los presupuestos, la cancelación y las confirmaciones. La vista única se obtiene localmente de la página adjunta, incluidos los bloques gnosi-view y el contenido codificado en JSON, sin cortar el inventario de vistas. Una vista ausente o varias vistas requieren aclaración. Se comprueban la procedencia, el inventario completo, la revisión de la vista y los títulos originales. Las sustituciones son simultáneas; una letra aislada coincide solo con un token o un prefijo numérico de fase y conserva las palabras. La confirmación vuelve a validar la vista y los archivos; la transacción conserva otros campos, cuerpos y filas excluidas.

La ocultación de credenciales respeta el presupuesto real del resultado de la herramienta y conserva el JSON completo en ejecuciones gobernadas. bulk_update_rows admite argumentos limitados a 64.000 caracteres; las demás herramientas conservan el límite habitual. backend/tests/test_agent_title_replacements.py verifica la vista previa y la escritura de 31 filas entre 748 sintéticas, las vistas y los títulos modificados, el agente directo, los cambios de tema y cero llamadas al modelo. La latencia de los datos sintéticos no garantiza la latencia de producción.

Las acciones sobre títulos también aceptan una @página entre el campo y el verbo de sustitución. Las comillas de la mención pertenecen al nombre, no a los operandos. Las menciones seleccionadas adjuntan sus IDs; un nombre escrito solo se resuelve si coincide con un título único exacto del índice, normalizando tipografía y punto final, y se revalida con la página. Un destino explícito no recae en una vista ajena. La interacción con una vista incrustada publica la vista seleccionada y su página; navegar vuelve a publicar el contexto aunque siga abierto el mismo registro. Los filtros `this` se resuelven con esa página y su pertenencia se comprueba de nuevo antes de confirmar. Varias vistas sin selección requieren una aclaración local sin modelo. `backend/tests/test_agent_title_mentions.py` prueba la entrada HTTP sin permisos preasignados, menciones seleccionadas y escritas, tres vistas, confirmación real y 31 cambios entre 748 filas sintéticas, preservando el resto y la página.

Las ediciones confirmadas de títulos resuelven el mismo campo del esquema que la lectura nativa de páginas e índice: nombre actual antes que ID inmutable y alias antiguos. Un `title` interno obsoleto no puede rechazar un `Nom`, `Title`, `Título` o `Titre` visible que no ha cambiado. La vista previa conserva el campo de destino y la confirmación rechaza un cambio de ese campo antes de escribir. Se guardan juntos el campo visible y el título interno. Las pruebas HTTP cubren valores internos y visibles distintos, campos renombrados, copias discordantes, escrituras confirmadas y filas excluidas intactas.

La publicación del contexto incrustado es estable al renderizar de nuevo la aplicación: compara los identificadores y nombres de página, tabla y vista, en lugar de la identidad de los objetos del registro o la vista. Los eventos repetidos de puntero y foco reutilizan el contexto hasta que cambia u otro módulo asume el control. Una prueba con el componente padre receptor verifica que la publicación se detiene, que los cambios de pestaña se actualizan y que volver a la vista recupera su ámbito.

Las sustituciones literales de títulos también reconocen nombres o títulos de tareas, filas y registros de la vista actual, con el ámbito antes o después del verbo y los operandos, en los cuatro idiomas. La gramática consume la petición completa y sigue exigiendo sustituciones explícitas entre comillas y una única vista activa; las vistas con nombre o ajenas, otros campos, negaciones y acciones adicionales no se reducen silenciosamente a ediciones de títulos. `backend/tests/test_agent_title_view_wording.py` cubre la entrada HTTP sin permisos preasignados, confirmaciones y escrituras reales sobre 31 de 748 registros sintéticos, y ninguna llamada al modelo aunque el proveedor no esté disponible. Los fallos de conexión con el proveedor se clasifican como errores de red recuperables con mensajes traducidos; no cuentan como fallos de calidad del modelo y nunca se reintentan automáticamente.

El checkpoint de una acción sobre títulos conserva la petición literal exacta y la revisión de la tabla, vista y página contenedora. Una continuación como `Ara canvia "Fase " per "F". P.ex.: Fase 1 per F1` sustituye los operandos conservando sus espacios; el ejemplo debe concordar. «Hazlo» prepara una vista previa nueva, sin ejecutar una confirmación antigua. Otro tema, contexto adjunto, agente principal o revisión de vista, página o filtros impide reutilizarla. Las conversaciones antiguas solo se recuperan mediante una vista previa del servidor y su traza con el mismo ámbito, nunca mediante la prosa del asistente. Las pruebas HTTP cubren continuaciones, confirmaciones y escrituras reales sobre 31 de 748 filas sin llamadas al modelo. La escritura masiva relee cada título visible antes de anunciar éxito y revierte si falla la verificación. El chat consulta una vez el estado ausente y no considera una respuesta HTTP correcta ni un resultado desconocido como acción completada.

Las confirmaciones de equipos se emiten como eventos nativos y tarjetas del checkpoint; su JSON no aparece como un mensaje del asistente. El JSON antiguo solo se convierte si su identificador coincide con una confirmación del servidor en el mismo ámbito. Los duplicados se reducen a una tarjeta conservando los datos del turno, las citas del usuario y otros mensajes. Una acción del Vault completada total o parcialmente invalida la caché de la barra lateral y emite un único aviso por lote, actualizando las vistas abiertas sin cambiar el foco ni borrar la búsqueda. Una respuesta tardía no recarga otro Vault activo. Deshacer y eliminar una conversación utilizan el bloqueo de sesión con espera limitada: una sesión ocupada devuelve `chat_session_busy` con una explicación traducida y conserva el historial.

Solo las respuestas de las herramientas pueden aportar evidencia de una confirmación nativa a la agregación del equipo o aplazar la validación de una salida estructurada durante la revisión. El JSON del asistente y del usuario se trata como datos y no puede dejar al equipo pendiente de confirmación.

### Interpretación estructurada de cambios de título

Cuando hay una única vista guardada activa, las peticiones fuera de la vía literal pueden usar `team.view_edit`: una consulta gobernada al director, con un plazo de 25 segundos, un límite de salida de 1.536 tokens y razonamiento bajo solo si es compatible y no existe otra configuración explícita. La interpretación excluye el contenido de documentos, la memoria personal y la conversación completa. `ViewEditDecision` contiene solo operación, campo de título, ámbito, condición y transformaciones de texto limitadas; no ejecuta código, expresiones regulares, identificadores ni ámbitos más amplios propuestos por el modelo. Las plantillas numéricas conservan `{n}`. Las peticiones que no son ediciones vuelven a la derivación habitual; las propuestas inválidas o ambiguas piden una aclaración.

La propuesta validada `title_edit` permanece en el estado del servidor y selecciona un miembro existente del equipo con herramientas del Vault. El ejecutor resuelve el inventario completo de la vista, comprueba su revisión guardada, calcula localmente los títulos afectados y usa la confirmación nativa y el escritor verificado existentes. Una continuación verificada reutiliza el programa sin más consultas al modelo; un cambio de vista o de tema no lo hereda. Cada mensaje nuevo limpia el estado de una propuesta anterior. Las pruebas con el proveedor real usan datos inventados; las pruebas HTTP sintéticas también comprueban las filas afectadas, las excluidas y que ningún archivo cambie antes de confirmar.

## Revisión automática de calidad del trabajo coordinado

El coordinador clasifica la tarea original antes de ejecutarla. La investigación elaborada, la síntesis y los resultados sustanciales reciben criterios de aceptación fijos y observables. Las transformaciones del chat con salida estructurada y las operaciones de la aplicación pasan por la planificación aunque exista una ruta directa; los contratos JSON solicitados se validan durante la ejecución y la corrección. Las solicitudes nuevas, incluidas las transformaciones cortas de texto incluido en la solicitud, reciben una llamada de planificación del director para clasificar la tarea completa; el trabajo rutinario no añade llamadas de revisión Gauntlet. Solo las solicitudes de estilo acotadas y verificadas sobre un resultado rutinario pueden reutilizar al especialista anterior sin planificación. Los resultados elaborados y los marcadores de continuación antiguos no activan este atajo.

Los receptores configurados para la operación se mantienen después de clasificar la tarea, con selección económica dentro de la ruta asignada. Una alternativa temporal o un resultado guardado no puede ampliar esa ruta; las otras capacidades de las tareas mantienen la selección existente del equipo. Las continuaciones rutinarias guardan el ejecutor del trabajo completado y lo verifican con el artefacto de la tarea dentro del mismo ámbito antes de reutilizarlo.

El manifiesto de datos revisado del backend empaquetado incluye los dos prompts de Gauntlet. La verificación del código fuente y del paquete mantiene el rechazo de recursos inesperados.

Las claves entre comillas se conservan como propiedades JSON literales. Las plantillas JSON explícitas, incluido el código en línea o en bloques después de una instrucción de salida, conservan el tipo raíz, las propiedades internas obligatorias y los tipos de los elementos de las listas. Los valores de ejemplo definen la estructura y no los valores permitidos; las listas vacías no especifican el tipo de sus elementos. Un plan incompatible o una lista explícita de claves ambigua detiene la ejecución antes de construir el resultado y no permite validar un contrato diferente. El mismo esquema validado gobierna la reparación de la salida y la corrección Gauntlet.

Las revisiones Gauntlet utilizan un contexto nuevo con la solicitud original, los criterios fijos, el resultado candidato y las evidencias de las fuentes dentro del ámbito autorizado, sin herramientas ni delegación. Las evidencias ausentes u omitidas producen una verificación incompleta. Una llamada de corrección separada conserva el esquema de salida y recibe una nueva revisión. El bucle comparte los límites de llamadas y tiempo de la tarea principal, termina al aceptar el resultado o después de dos correcciones consecutivas sin mejora medible y propaga la cancelación y la revocación de permisos. Las correcciones no repiten acciones; una revisión interrumpida se reanuda como incompleta.

El texto de las críticas, las solicitudes y las instantáneas de las fases internas no se guardan de forma persistente. Los registros de las fases solo conservan metadatos operativos y un resultado vacío. Los artefactos privados de recuperación conservan el candidato, los criterios y los metadatos de las fases con la retención existente de las ejecuciones. Los detalles del chat, la recuperación del flujo y las conversaciones guardadas solo exponen el estado de aceptación, el número de revisiones y de hallazgos pendientes y un motivo de detención finito.

## Capacidades MCP gobernadas y fuentes de memoria de las respuestas

Los esquemas de las herramientas MCP se conservan íntegros en el contrato de argumentos de LangChain. El anfitrión valida los valores exactos de los argumentos con JSON Schema antes de enviarlos al conector y antes de crear una confirmación gobernada, incluidos los objetos anidados, las listas, las enumeraciones y las referencias locales. Los argumentos opcionales siguen ausentes cuando se omiten. El adaptador de enlace proporciona directamente los diccionarios de funciones MCP y conserva las referencias recursivas locales, en vez de permitir que LangChain las resuelva con restricciones más débiles. Los destinos de las referencias locales se comprueban antes de admitirlos en el catálogo; las referencias sin destino o remotas solo hacen rechazar la capacidad malformada. La validación nunca recupera un esquema desde una URL proporcionada por el conector.

`backend/config/mcp_config.py` define `MCP_TOOL_POLICIES`, cuya clave es el par exacto `(server_name, tool_name)`. Cada entrada de confianza declara `effects`, `minimum_role` y `confirmation`. Las definiciones desconocidas, incluidas las que solo anuncian `readOnlyHint`, siguen sin estar disponibles. Las herramientas con consecuencias requieren como mínimo acceso de editor; las escrituras externas y las acciones destructivas requieren confirmación `always` mediante el flujo existente de confirmación de un solo uso vinculado al ámbito. Las anotaciones del servidor y los campos de política incrustados no pueden conceder autorización. La antigua lista de nombres permitidos del perfil no puede conceder acceso MCP; los conectores deben asignarse explícitamente mediante el catálogo de habilidades gobernado.

Los mensajes del asistente incluyen `memory_provenance` en los eventos del flujo y en el historial de la sesión. Cada entrada registra el identificador de la memoria, la revisión, el agente propietario, el texto, la categoría, el ámbito, el estado de activación y la caducidad capturados en la solicitud del flujo de trabajo. Las entradas de memoria se añaden atómicamente después de distribuir el presupuesto de instrucciones y contexto, con identificadores y revisiones explícitos; las entradas que no caben no aparecen ni en la solicitud ni en las fuentes. La procedencia se registra en el momento de la inclusión y nunca se infiere de fragmentos de texto. Estas fuentes describen el contexto seleccionado para la solicitud, sin afirmar que el modelo se haya basado causalmente en una memoria. La corrección utiliza la API existente de actualización de memoria dentro del ámbito y su comprobación `expected_revision`; la eliminación respeta los mismos límites de agente, usuario y Vault. La procedencia histórica conserva la revisión original tras ediciones posteriores de la memoria.

## Banco de trabajo de la conversación

El espacio de trabajo desplegable del agente en el chat agrupa archivos, edición de documentos, análisis Python, navegación nativa y voz para la conversación actual. La actividad de las herramientas y las tarjetas de confirmación existentes siguen mostrando el progreso. Los comprobantes del banco de trabajo se guardan en `system/agent_workspace.sqlite`, delimitados por el usuario autenticado, el espacio de trabajo, el Vault, el agente y la conversación. Los cambios de ámbito reinician el panel, cancelan las solicitudes pendientes y revocan las capacidades nativas. La cola persistente de solicitudes del navegador conserva instrucciones y adjuntos editables y reordenables para el siguiente turno; un Web Lock serializa las escrituras y la entrega de la cola entre pestañas. Las entregas inciertas se detienen para su revisión en vez de repetir automáticamente una instrucción con consecuencias.

La salida del asistente utiliza el renderizador Markdown compartido, conserva las citas y puede guardarse en una página del Vault y abrirse desde el chat. Las fuentes de memoria de las respuestas muestran las revisiones exactas guardadas y utilizan los controles existentes de corrección y olvido.

El acceso a carpetas comienza con el selector nativo de la aplicación de escritorio. Una acreditación firmada de corta duración vincula el directorio seleccionado a todo el ámbito autenticado del banco de trabajo; quien realiza la llamada no puede autorizar una ruta arbitraria. Se rechazan los recorridos fuera del directorio mediante rutas relativas, los enlaces simbólicos y los archivos no regulares, incluidas las FIFO sin bloquear al lector. Las transferencias exigen coincidencia del tamaño en bytes y del SHA-256, nunca sobrescriben un archivo existente y conservan comprobantes idempotentes. Las autorizaciones pueden revocarse desde el panel.

Las sesiones de documentos capturan la página de origen y su etag. La interfaz muestra una vista previa de las diferencias antes de un guardado explícito; al aplicarlas, comprueba la etag capturada mediante la API existente de modificación del Vault. Una página modificada genera un conflicto en vez de sobrescribirla. Las sesiones y los comprobantes de operaciones guardados pueden volver a abrirse; un guardado incierto conserva la misma identidad de solicitud al reintentarlo.

El análisis Python requiere Docker y una imagen local ya instalada (por defecto, `python:3.11-slim`). Nunca recurre a ejecutar código generado en el anfitrión ni descarga una imagen automáticamente. Cada ejecución desactiva el acceso a la red, elimina capacidades y utiliza una raíz de solo lectura, límites de recursos, un tmpfs de escritura limitado y un plazo de 30 segundos. Solo se montan como entradas de solo lectura los artefactos anteriores seleccionados explícitamente y con el hash verificado. Los usuarios pueden importar archivos locales de entrada, reutilizar artefactos conservados, descargar resultados verificados y detener un contenedor en ejecución. Los comprobantes interrumpidos siguen siendo inciertos y no se ejecutan de nuevo automáticamente.

El puente Electron expone un contrato IPC acotado para emisores de confianza. El trabajo nativo queda limitado a la ventana propietaria y a la conversación autenticada. Las ventanas del navegador tienen aislamiento de seguridad, sesiones aisladas, ningún acceso a Node ni a preload, ventanas emergentes y permisos denegados y navegación del mismo origen. Cada clic o entrada de texto propuestos necesitan consentimiento nativo; la consulta del DOM es de solo lectura y se vuelven a comprobar las generaciones de las capacidades antes de enviar entradas nativas limitadas. Tomar el control, detener, revocar o sustituir el navegador invalida las observaciones y las entradas pendientes. La selección de aplicaciones de macOS solo autoriza la aplicación seleccionada; la entrada de texto comprueba el foco y utiliza un ejecutor nativo cancelable. La acción opcional de Mensajes abre un borrador para que una persona lo revise. Las aplicaciones empaquetadas incluyen descripciones localizadas de la finalidad de la automatización y del micrófono en macOS; estas descripciones no conceden permisos del sistema operativo. Las solicitudes del agente utilizan una cola persistente con reserva y concesión temporal y nunca repiten una acción reservada tras una desconexión.

La voz solo se inicia desde el botón explícito del micrófono de la conversación. En Electron utiliza el servicio local gobernado de transcripción Whisper, aunque Chromium exponga un constructor de reconocimiento del navegador. Fuera de Electron utiliza el reconocimiento del navegador cuando está disponible; en caso contrario, envía fragmentos de audio completos y de tamaño limitado al servicio local. El micrófono se pausa mientras el agente trabaja o se reproduce voz, y la grabación, las solicitudes y la reproducción se detienen al salir o cambiar de ámbito. La transcripción local puede descargar el modelo configurado durante el primer uso explícito. El reconocimiento de voz del navegador utiliza el servicio configurado en el navegador. Las instrucciones de voz entran en la misma cola del siguiente turno delimitada por el ámbito, sin sustituir el borrador escrito en el compositor.

### Voz de salida compartida

Configuración → IA → Voz guarda una única preferencia `ai.speech_output` para el Vault activo. El chat, los pódcasts del lector, los audios del agente y la herramienta RSS utilizan el mismo motor, voz, idioma y velocidad en `backend/services/workspace_speech.py`. La síntesis puede ser local con las voces instaladas de macOS o neuronal de OpenAI, seleccionada explícitamente. La clave de API permanece en el almacén de credenciales del servidor; la opción de OpenAI informa del envío del texto y del posible coste. No hay alternativa externa automática. El motor local solo está disponible actualmente en macOS.

La prueba de voz utiliza una muestra traducida fija. La preparación y la reproducción tienen estados diferenciados. La coordinación del audio pausa el micrófono mientras habla la app o se reproduce un episodio del lector. Detener, cambiar de contexto o de configuración cancela las peticiones y libera los recursos. Los audios antiguos conservan su voz hasta que se regeneran; la caché nueva identifica la configuración efectiva. Se lee la prosa sin recitar sintaxis Markdown ni bloques de código. La naturalidad y la calidad por idioma requieren pruebas de escucha; los tests simulados no demuestran equivalencia con ChatGPT.

### Ediciones de longitud del resumen automático

El redactor del pódcast diario conserva la composición estructurada exacta rechazada entre las etapas acotadas de longitud. Prioriza los resúmenes originales o digests completos junto con la composición. Si solo caben esa composición, el registro completo de temas, las claves de grupos y todos los identificadores de partes originales, `shorten_composition` realiza una edición solo de longitud, sin cuerpos de evidencia ni comentarios semánticos antiguos. La petición incluye los recuentos actuales y proporcionales y `composition_sha256`: SHA-256 del resultado anterior del modelo codificado como JSON UTF-8 compacto, con claves ordenadas y Unicode sin escapar. Esto vincula la edición al resultado estructurado real anterior, incluidas las exclusiones; no acredita la cobertura semántica. Los textos demasiado cortos se amplían con evidencia. Tras validar la longitud, siempre se revisan fidelidad y cobertura contra todos los resúmenes originales y se comprueba el registro del episodio completo; las revisiones semánticas recuperan la evidencia original. Si no hay espacio se mantiene la alternativa acotada existente; un rechazo del proveedor detiene inmediatamente el proceso. No cambian los límites de etapas, llamadas, encaminamiento, tiempo, salida ni publicación.

Los tiempos de espera agotados de la revisión utilizan la misma recuperación acotada por particiones que el agotamiento de salida: la detección divide los resúmenes de fuentes o el inventario completo de temas, y la confirmación divide los hallazgos candidatos. Cada hijo conserva la narración actual completa y todas las evidencias aplicables; todas las obligaciones originales necesitan una revisión satisfactoria. Cada partición es estrictamente menor y un fallo indivisible sigue siendo fatal. La cancelación, el filtrado del proveedor y las evidencias inválidas no activan esta recuperación. Los plazos por operación, los límites de salida, la concurrencia y los requisitos de publicación no cambian.

Los resúmenes de las fuentes informan conjuntamente de todas las citas no literales. Dentro de las dos llamadas y los 300 segundos originales, una reparación limitada a las citas recibe los fragmentos afectados sin modificar. Los temas, los resúmenes y las demás citas válidas permanecen inmutables. Antes de guardar el punto de reanudación se vuelven a comprobar los identificadores exactos del parche, el esquema completo y la presencia literal de cada cita en su original; una reparación inválida detiene el proceso. No se omite ningún artículo, obligación de evidencia ni revisión de publicación.

La configuración del bot permite vincular `openrouter_route` (`model`, `provider`) a un modelo exacto de OpenRouter. El campo vacío mantiene el enrutamiento automático. Un proveedor fijo conserva las restricciones de privacidad, capacidades, precio y exclusiones, establece `order`, desactiva proveedores alternativos y exige compatibilidad con los parámetros. Los rechazos siguen siendo definitivos. Al reanudar un pódcast solo se puede actualizar este proveedor explícito para el mismo bot y modelo congelado; las fuentes, instrucciones y habilidades se mantienen. El cambio tiene revisión y evento de traza propios para no reutilizar etapas de otra ruta.

### Revisión contra originales y recuperación de capacidad

Las revisiones locales de fidelidad y cobertura reciben cada pasaje original completo en `briefs[].source_text`; las notas compactas orientan la planificación y no son la autoridad factual final. Cada revisión y confirmación conserva los originales aplicables y toda la narración actual. La falta de originales impide aprobarla. Las citas de evidencia deben aparecer literalmente en el cuerpo o título original citado, incluso si una nota perdió una conclusión o condición. Los hallazgos confirmados contra originales alimentan el bucle existente de reescritura automática; el objetivo global de palabras narradas y los controles de publicación no cambian.

Las operaciones de cobertura del pódcast pueden reintentar un HTTP 429 temporal dentro de las llamadas y el plazo originales restantes. El ejecutor respeta `Retry-After` y `Retry-After-Ms`, conserva la petición exacta y el proveedor seleccionado y registra `operation.provider_retry`. No acorta la espera del proveedor para ajustarla ni crea un plazo nuevo. La recuperación de capacidad y las reparaciones de salida comparten el mismo límite de llamadas; los límites agotados, las cuotas permanentes, los límites de peticiones a cero y el filtrado siguen deteniendo el proceso. Las demás operaciones conservan su comportamiento de errores.

Las peticiones no continuas de Chat Completions a OpenRouter validan las respuestas HTTP 200 ya recibidas antes del análisis estructurado del SDK. Una lista de respuestas ausente, nula o vacía puede tratarse como un fallo de protocolo de la pasarela dentro de los reintentos ya configurados en el SDK, con el mismo cuerpo de petición y proveedor. La traza conserva el estado HTTP original, el identificador de generación, el índice de reintento y el estado normalizado para el SDK. Los errores terminales, los rechazos, las respuestas inválidas con consumo, una prohibición explícita de reintentar y las esperas fuera del margen admitido por el SDK siguen siendo errores tipados. Ninguna respuesta inválida se convierte en contenido aceptado; se excluyen los flujos continuos y otros endpoints. No cambian los límites de llamadas lógicas del agente ni los plazos; los reintentos del SDK pueden hacer intentos adicionales al proveedor dentro del límite que ya tenían configurado.

Un `LengthFinishReasonError` del SDK conserva la respuesta parcial en la traza privada existente `model.error`, marcada explícitamente como no aceptada. La excepción original sigue propagándose; el contenido parcial nunca se convierte en una respuesta correcta ni en narración. Se aplican la ocultación de secretos, el ámbito, la retención y la supresión de contenido en modo de solo metadatos existentes. La telemetría operativa sigue limitada a metadatos. No se añaden llamadas, reintentos, margen de salida ni tiempo.

Cuando una operación utiliza el cliente real con plazo (`max_retries=0`), el pódcast solo puede recuperar un error 5xx transitorio o una respuesta inválida normalizada con una llamada lógica todavía disponible y dentro del plazo original. Un fallo tras la última llamada sigue siendo un error tipado con los puntos de control conservados; nunca crea una llamada adicional ni una narración sustitutiva.

El acortamiento automático elegible en modo breve utiliza ahora `composition_length_stream_v1` desde la primera llamada de longitud. El servidor conserva el objeto exacto rechazado del modelo y su SHA-256 canónico, fija las anclas de todos los grupos editoriales originales y las exclusiones, y proporciona los grupos originales descodificados una sola vez con claves de grupo y marcadores ordenados. El modelo devuelve solo `replacement_tokens`: una lista de palabras con un límite global y marcadores estructurales. No retransmite los textos originales ni elige exclusiones. El intervalo compartido cubre todo el episodio, sin máximos por grupo. La restauración comprueba todos los marcadores y grupos, rechaza marcadores internos narrados y grupos editoriales vacíos, y revalida atómicamente el esquema original de ediciones y todo el episodio antes de las auditorías factuales y temáticas obligatorias. La reparación ordinaria utiliza el mismo flujo y la misma base inmutable dentro de las dos llamadas y 300 segundos existentes; no cambian el encaminamiento, el razonamiento ni los presupuestos de contexto, salida y palabras. Se conservan las ediciones literales anteriores y los transportes de modo completo o de mayor longitud. Las pruebas locales acreditan el protocolo y la preservación; el rendimiento del proveedor, el audio y la cobertura material aún requieren el circuito real instalado.

Para propuestas anteriores `composition_length_edits_v1` cuyo único error es el recuento global, la reparación existente aún puede fijar anclas válidas, disjuntas y delimitadas por espacios y utilizar un flujo conjunto de sustituciones. El intervalo resta las palabras intactas medidas. La capacidad inviable, las anclas inválidas o solapadas y los errores compuestos mantienen la reparación ordinaria. La validación completa del esquema, la prosa editorial y todo el episodio sigue siendo obligatoria.

Los esquemas de revisión con tipos de incidencia mixtos imponen los mismos números de citas de narración por incidencia: omisión 0, distorsión/producción 1 y duplicación 2, con el mismo máximo de 32 incidencias. Una definición compartida de referencias evita repetir todo el alcance de identificadores de fuente. Antes de seleccionar una reparación con identificadores de citas literales, Gnosi comprueba todos los campos fijos de la lista; un fallo que esa reparación no puede corregir utiliza la reparación ordinaria existente dentro de la misma fase de dos llamadas y 300 segundos. Las reparaciones solo de citas conservan las incidencias, los tipos, los detalles y los identificadores de fuente, y mantienen la validación final del esquema y de las evidencias literales. Los recuentos por sí solos no demuestran la cobertura material.

El formato limitado de palabras se aplica tanto al acortamiento como a la ampliación de guiones demasiado cortos. La ampliación sigue recibiendo las notas originales o resúmenes completos y nunca utiliza la edición reducida sin evidencia; se mantienen los límites globales de palabras, las llamadas, los plazos y las revisiones semánticas previas a la publicación.

Las confirmaciones de revisión seleccionan identificadores de incidencias asignados por la aplicación, en una respuesta restringida separada. La aplicación recupera los objetos originales del modelo y vuelve a validar las citas literales. Las selecciones desconocidas, duplicadas o reescritas no aprueban nada; la división conserva los originales y el guion actuales. Los contratos de redacción y los límites existentes se mantienen.

Las auditorías de fidelidad y cobertura con fuentes originales exigen al menos un identificador de fragmento de fuente válido por incidencia en el esquema de respuesta del modelo, de acuerdo con la regla de validación existente. Las auditorías del registro global y las comprobaciones genéricas de locución conservan los formatos sin referencias de fuente; la confirmación aún puede rechazar todos los candidatos con una selección vacía. Los pasajes originales, las comprobaciones de citas literales, los reintentos limitados y las revisiones semánticas antes de publicar siguen siendo obligatorios.

Las auditorías automáticas del pódcast también usan el valor predeterminado de razonamiento opcional existente para la planificación y la redacción: en OpenRouter solo se desactiva el razonamiento cuando el modelo exacto declara que lo admite y no hay preferencias explícitas en el perfil o el transporte nativo. El razonamiento desconocido u obligatorio y los demás proveedores conservan su comportamiento. Incluye fidelidad, cobertura, confirmación de hallazgos y registro del episodio completo; no elimina revisiones, pasajes originales, comprobaciones de evidencia literal ni controles de publicación. El modelo y la ruta seleccionados, el límite de salida, las llamadas y los plazos no cambian. No se modifica ningún ajuste guardado del bot; la reducción del tiempo y el audio diario completo aún deben verificarse con el proveedor real configurado. Los puntos de control validados mantienen las claves existentes de revisión congelada y petición exacta; este valor predeterminado solo se aplica cuando hace falta una nueva llamada al modelo.

Cuando un resumen de fuente devuelve citas no literales, la reparación limitada existente selecciona ahora identificadores de cita asignados por la aplicación. Cada identificador resuelve un único fragmento contiguo e intacto del título o cuerpo original, de hasta 160 caracteres; todos los caracteres del cuerpo que no son espacios siguen disponibles entre las opciones, junto con el original completo sin modificar. El esquema del proveedor limita cada fragmento de fuente afectado a sus propios identificadores válidos. La restauración solo cambia las citas rechazadas y repite el esquema completo y las comprobaciones de evidencia literal; los temas, resúmenes y citas ya válidas permanecen inmutables. Las selecciones desconocidas, de otra fuente o incompletas detienen el proceso dentro de las dos llamadas y los 300 segundos originales. No se omite ningún artículo, revisión semántica ni requisito de publicación.

La reanudación de una auditoría dividida conserva la partición vinculada a la revisión congelada y la petición exacta. También reconoce los subgrupos guardados por versiones anteriores: revalida los resultados y las confirmaciones existentes y solo ejecuta los subgrupos pendientes. Un resultado vacío del grupo padre no descarta hallazgos confirmados en los hijos; se conserva la unión sin duplicados. Cambiar el guion, los originales o la revisión crea claves distintas. Los puntos de control malformados o las evidencias inválidas siguen deteniendo el proceso.

Las operaciones de cobertura del pódcast también pueden reintentar un fallo de conexión del SDK, incluido el envoltorio de LangChain, cuando queda una llamada lógica y margen para la espera existente de cinco segundos y la respuesta. El reintento conserva la misma petición, modelo/proveedor y plazo original; la cancelación interrumpe la espera. El fallo de transporte registra su tipo sin inventar un estado HTTP. Los límites de llamadas o tiempo agotados siguen deteniendo el proceso con el trabajo validado conservado, y las demás operaciones mantienen su comportamiento.

Las respuestas estructuradas admiten un objeto o array JSON completo seguido únicamente de un cierre de raíz repetido o de los fragmentos finales vacíos `<function` y `<function=`. Se conserva todo el documento y se mantienen las validaciones del esquema y de la operación. Siguen rechazándose un segundo valor JSON, prosa, una llamada a una herramienta con nombre, documentos incompletos y números no finitos. El texto no estructurado no cambia. Esto resuelve el defecto de formato observado del proveedor sin perder conclusiones ni gastar otra llamada al modelo; las demás respuestas inválidas mantienen la reparación acotada existente.

La configuración de voz guarda automáticamente los cambios, agrupa las modificaciones rápidas y completa el guardado al cerrar el panel. Los cambios pendientes o fallidos impiden la prueba de voz; los errores permiten reintentar. Cambiar de Vault no guarda el borrador pendiente del Vault anterior en el nuevo Vault.

## Configuración de voz compartida y guardado automático

El chat, los pódcasts del Lector y el audio generado comparten la configuración de voz guardada dentro del Vault activo. El formulario editable guarda automáticamente los cambios de proveedor, voz e idioma mediante el gestor compartido de borradores y muestra su estado. La edición detiene la prueba en curso; escuchar una prueba requiere una configuración guardada y disponible. Cambiar de Vault impide que el formulario que se cierra guarde con el contexto del nuevo Vault. La disponibilidad de la voz local y las credenciales del proveedor neuronal siguen siendo requisitos independientes.

## Cobertura en el cuerpo de las notas

La revisión de lectura también comprueba la cobertura conceptual en el cuerpo de las notas: deben seguir explicados los pasos argumentales, las condiciones y el carácter provisional de las premisas. Una cita literal o una marca de cobertura, por sí solas, no acreditan esa cobertura. La política de revisión 9 invalida los lotes de revisión anteriores y conserva las interpretaciones pagadas, los mapas y los originales completos; el criterio semántico reforzado requiere una nueva revisión del modelo. Las comprobaciones mecánicas de citas y prosa siguen siendo obligatorias y no certifican por sí solas la calidad semántica.

## Enrutamiento por rol preferido de habilidades y clasificación de peticiones

En modo de enrutamiento de modelos `adaptive`, `backend/services/agent_model_strategy.py` resuelve `preferred_role_from_runtime` a partir de las habilidades activas en el `resolved_runtime` del perfil siguiendo el orden de precedencia `expert`, `director`, `documentalist`, `administrative`, `allrounder`, `worker`. `backend/agent/model_router.py` (`classify_request`, `route_model`) combina ese indicio `preferred_role` con una clasificación de peticiones reforzada (tokenización con `_TOKEN_RE`, detección de bloques de código delimitados, detección de preguntas o líneas multipaso y criterios más estrictos para consultas simples) manteniendo autoritarias las restricciones duras de enrutamiento (`backend/services/agent_routing_policy.py`). `backend/services/agent_operation_catalog.py` expone los metadatos de operación de las habilidades para que las operaciones guiadas por catálogo participen en el mismo enrutamiento consciente de capacidades.

## Aplicación masiva de plantillas con confirmación

Una orden puede generar una propuesta de escritura. Para afirmar que ha tenido éxito, el agente necesita el resultado de una herramienta. Para `bulk_apply_template`, el índice acota la búsqueda. Gnosi comprueba las filas seleccionadas en los archivos actuales y vincula la confirmación a las revisiones de la plantilla y las filas, incluidos los indicadores de los metadatos auxiliares.

Al ejecutar la orden se vuelven a comprobar las revisiones. El servicio compara la plantilla que lee y comprueba cada fila bajo el bloqueo de escritura con `expected_etags`. Si cambia la plantilla, la operación se detiene. Una edición concurrente se conserva y se comunica como conflicto. Las demás filas pueden actualizarse. Revise los resultados y actualice la selección antes de volver a intentarlo.

### Ideas en negrita en un artículo

El perfil Editor puede utilizar una lista ordenada de modelos. Para destacar ideas en negrita, el modelo elige identificadores de pasajes del artículo. El editor muestra la selección en el orden original y aplica el formato al texto de partida. El objetivo del 15–20 % orienta la selección. Comprueba que los pasajes destacados expresen ideas completas y que el texto se conserve íntegro.
