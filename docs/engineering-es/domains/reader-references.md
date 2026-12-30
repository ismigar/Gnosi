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

# Lector, referencias y citas

Los dominios del frontend `features/reader/` y `features/literature/`,
estrictamente tipados, gestionan sus respectivas páginas, componentes locales,
estado y pruebas. Cada uno expone una entrada pública de carga diferida para
cargar de forma independiente la lectura de feeds y la búsqueda bibliográfica.
Los estilos de Literatura conservan su orden de cascada dentro de la feature.
Los adaptadores compartidos de peticiones, la integración Zotero, la configuración
de proveedores y el renderizado de citas no se duplican en estos dominios.

La cabecera de la búsqueda bibliográfica sitúa el botón del perfil junto a Buscar y Revisiones. El botón abre el editor del asistente asignado a la operación de búsqueda bibliográfica en el cuadro de configuración. Al cerrar el cuadro, el foco regresa al botón y se conserva la búsqueda. El botón se actualiza al guardar la configuración.

Las rutas, el almacenamiento, el análisis y las fuentes del Reader viven ahora
en `backend/domains/reader/`; los repositorios, la búsqueda, la sincronización y
el almacenamiento bibliográfico, en `backend/domains/literature/`. Los módulos
anteriores permanecen como fachadas compatibles.

El análisis del Reader dependiente del vault, el acceso a resultados, la
reanudación, la cancelación, la recuperación de contenido de artículos y la
generación de pódcast pasan por un único control de vault activo. Si falta el
contexto, se devuelve una respuesta recuperable de servicio no disponible antes
de crear trabajos o hilos; las rutas válidas del vault y los payloads existentes
no cambian. La generación de pódcast consume directamente el generador canónico
tipado de sesiones de base de datos y lo cierra en el bloque `finally` existente;
no hay conversiones de tipos ni factorías de sesiones duplicadas entre la
orquestación del Reader y la persistencia.

Las rutas HTTP, los modelos canónicos y los servicios de revisión sistemática
están tipados estrictamente. El recuento PRISMA, las transiciones de cribado, la
evidencia de acceso abierto y las exportaciones CSV/JSON/Markdown/SVG viven en
el dominio puro `review_logic.py`; las funciones históricas siguen como fachadas.

## Portadas automáticas y plantillas de recursos

La creación desde una fuente carga las plantillas de la tabla antes de comparar
el tipo Zotero detectado, incluidas sus etiquetas traducidas. La plantilla
correspondiente aporta contenido y valores iniciales; los metadatos importados
tienen prioridad, pero se conserva una portada existente de la plantilla. Sin
coincidencia se usa la plantilla predeterminada. Los registros nuevos no
heredan los indicadores de plantilla.

La búsqueda por ISBN consulta Open Library, la Biblioteca Nacional de España
(BNE) y Google Books, en ese orden. La BNE no requiere ninguna clave. Para usar
la cuota de tu proyecto de Google Books, configura la variable opcional del
servidor `GOOGLE_BOOKS_API_KEY`. Open Library y Google Books pueden proporcionar
la portada de la edición. Las consultas
DOI y web usan la imagen declarada por el editor mediante la consulta existente
de URL públicas. La portada es opcional y no condiciona los metadatos. Si el PDF
subido no tiene portada propuesta ni de plantilla, el navegador genera un JPEG
acotado de la primera página y lo guarda en Assets/Covers antes de crear el
recurso. El PDF original sigue adjunto. Los errores al generar o subir la portada
no impiden la creación. Las portadas en línea son URL externas; las generadas
del PDF son archivos locales. El enriquecimiento muestra una vista previa y
no preselecciona sustituir una portada existente.

Un único aviso de progreso permanece visible después de cerrar el diálogo de
búsqueda. Indica la preparación, la subida del PDF, la generación de la portada,
el guardado y la apertura al empezar cada etapa. El mismo aviso confirma el
éxito cuando se ha abierto el registro, o muestra un error si falla la creación.
Las importaciones por identificador muestran solo las etapas aplicables.

La importación valida el ISBN-10 y el ISBN-13 del texto de las cinco primeras
páginas del PDF y usa la búsqueda por ISBN descrita arriba. Si el PDF carece de
DOI, identificador de arXiv e ISBN, busca ediciones por título y autoría. Si las
propiedades del PDF carecen de título, se usa el nombre del archivo. Cuando los
resultados completos confirman una única edición por título y autoría, se aplica
automáticamente. Si quedan dudas, se puede elegir una edición o conservar los
datos del PDF.

Los datos de la fuente y la plantilla rellenan columnas existentes. Los nombres
actuales y los alias registrados tienen prioridad sobre las equivalencias
bibliográficas inequívocas. Se omiten los campos sin columna de destino.

## Metadatos bibliográficos completos

Las tablas de referencias nuevas utilizan el campo estructurado `Autoria`.
Las importaciones desde una fuente y el enriquecimiento por identificador asignan
la autoría del proveedor al campo de autoría de destino. El enriquecimiento
manual permite seleccionar las demás propuestas, incluidos los campos ajenos
al esquema de la tabla. La importación de referencias normaliza la autoría
estructurada antes de resolver los alias de los campos, de modo que los nombres
de entidades se conservan completos al importar y citar. Las referencias
anteriores todavía pueden leer la autoría de los campos heredados.

Los campos `Autoría`, `Editors`, `Traductors` y los demás roles CSL de Recursos usan el editor de tipo `autoria`. La configuración `citation_role` y los metadatos internos `_citation_roles` mantienen los roles diferenciados al renombrar campos. La ampliación del esquema es aditiva e idempotente.

El esquema Zotero fijado genera `reference_catalog.py` y `referenceCatalog.ts` mediante `pipeline/skills/zotero_schema/scripts/build_reference_catalog.py`. Ambos conversores CSL comparten el catálogo de campos y fechas, conservan año, mes y día y aprovechan los valores antiguos de `Zotero Extras`. La importación académica conserva los metadatos complementarios durante la deduplicación y la importación.

BibTeX y RIS incluyen los campos y roles compatibles. El campo `gnosimetadata` y la etiqueta `GN` guardan una extensión exclusivamente bibliográfica para los dos apellidos, las entidades, los tipos de recurso y los campos sin equivalencia en el formato. Gnosi los recupera al reimportar y respeta los cambios externos a los campos estándar. Otros programas pueden descartar la extensión y no garantizan recuperar esos datos. Se excluyen las rutas locales y las propiedades personales ajenas a la bibliografía.

## Responsabilidad

Este dominio combina la lectura de feeds y boletines con un gestor de referencias compatible con Zotero, renderizado de citas CSL, importación por identificador o desde la web, lectura de PDF/EPUB y anotaciones que pueden convertirse en evidencia citable.

## Ingesta de referencias

Crossref, Open Library, arXiv, PubMed y los metadatos HTML tienen normalizadores
tipados separados en `backend/domains/vault/citations/normalizers/`. Conservan
los payloads canónicos de Zotero y el comportamiento de función pura, mientras
`backend/services/lookup_normalizers.py` sigue siendo la fachada compatible.

Las referencias se incorporan mediante DOI, ISBN, arXiv, PMID, BibTeX, RIS, archivos o URL web. Los resolutores de identificadores y el servidor de traducción de Zotero producen metadatos específicos del proveedor. Los normalizadores los mapean al esquema de referencias configurado, generan una clave de cita estable, deduplican candidatos y escriben un registro del vault.

`backend/services/references_io.py` es el límite tipado y determinista de
BibTeX/RIS. Sus pequeños ayudantes de análisis, normalización, mapeo de campos y
serialización preservan el orden, el escape, la resolución del tipo y el contrato
público de importación/exportación, sin persistencia ni red ocultas.
El deduplicador puro de importaciones utiliza estructuras explícitas de metadatos
e índices de identificadores; conserva la prioridad clave de cita, DOI, ISBN y
título normalizado. Las entradas creadas antes en la misma importación se añaden
de forma idempotente a esos mismos índices. Las entradas del catálogo CSL y el
mapeador declarativo de Zotero a Recursos exponen contratos serializables
explícitos y conservan los campos adicionales arbitrarios del proveedor en la
frontera JSON externa. Los resaltados de citas gestionados de Brain utilizan el
mapeo tipado de SQLAlchemy; la única excepción sin tipado está localizada en el
adaptador opcional `pypdfium2`, que no publica un marcador `py.typed`.

La orquestación de consulta, que es solo de lectura, reside en el dominio de citas,
mantiene la prioridad DOI → arXiv → PMID → ISBN → URL y hace pasar las URL del
usuario por el descargador protegido contra SSRF antes de sugerir cualquier campo.
La tabla de Recursos designada se lee desde una única configuración canónica;
solo los vaults heredados que nunca se hayan configurado pueden adoptar
automáticamente la primera tabla con Citation Key, bajo el mismo bloqueo que Ajustes.

Translation-server es un sidecar opcional. La ejecución nativa puede funcionar sin él; los resolutores específicos de identificadores y las referencias existentes siguen funcionando. Los fallos de traducción web devuelven errores que permiten actuar, no un registro vacío presentado como correcto.

`citations/pdf_fallback.py` deriva un registro citable de los metadatos PDF cuando
falla la resolución de identificadores. `citations/web_capture.py` selecciona y
mapea resultados Zotero, y `platform/translation_server.py` gestiona el transporte HTTP.

## Descubrimiento académico federado

El plugin integrado de Recursos gestiona la configuración de repositorios, mientras `/api/vault/reference-table` sigue siendo la única fuente de verdad de la tabla de Recursos de destino. `/literature` ejecuta cada conector seleccionado de forma independiente y transmite resultados parciales; los límites de cuota y los fallos de proveedor se atribuyen a su fuente sin descartar los resultados válidos de las demás.

`backend/domains/literature/connectors/` gestiona el transporte HTTPS acotado,
la auditoría de solicitudes, la normalización canónica, OAI-PMH y JSON
personalizado, los grafos de citas y los adaptadores por familia de proveedores.
`backend/services/academic_connectors.py` es solo una fachada de compatibilidad.
El puerto tipado resuelve los colaboradores de la fachada en cada llamada para
que pruebas e integraciones puedan sustituir transporte, validación, parsers y
dispatch sin duplicar estado mutable.

El adaptador de Dimensions trata `dimensions_api_key` como una clave API. Cada
búsqueda envía primero `{ "key": "..." }` a `https://app.dimensions.ai/api/auth`
mediante POST, valida el token recibido y envía la consulta DSL en UTF-8 a
`/api/dsl/v2` con `Authorization: JWT <token>`. El token se obtiene para cada
búsqueda y no se guarda. Se requiere una suscripción con acceso a la API habilitado.

El transporte POST compartido conserva la validación HTTPS, los tiempos de espera,
los límites de tamaño y los errores seguros de credenciales y cuota. Rechaza las
redirecciones para no reenviar la clave ni el token. La auditoría registra el método
HTTP real sin incluir cuerpos de petición ni cabeceras de autorización. Los tokens
ausentes o inválidos y los errores de consulta se comunican como fallos del conector.
`backend/tests/test_dimensions_connector.py` verifica el flujo y sus errores con
respuestas HTTP simuladas; la validación real requiere una clave API habilitada.

`AcademicWork` es el contrato canónico de los conectores. Las fusiones deterministas utilizan, por orden, DOI normalizado, PMID o PMCID, identificador arXiv sin versión, ISBN-13 y título normalizado junto con el año y el apellido del primer autor. Una coincidencia aproximada de títulos solo genera un aviso. Los trabajos fusionados conservan cada aparición en las fuentes, las ubicaciones de acceso abierto, los recuentos de citas de cada proveedor, la procedencia de campos y las variantes en conflicto.

La vista previa es de solo lectura. Adjuntar el texto completo es una acción manual independiente, ofrecida únicamente para ubicaciones de acceso abierto verificadas. La importación convierte el trabajo fusionado mediante el mapeador compartido de Recursos compatible con Zotero y repite la comprobación de identidad dentro de un bloqueo atómico. Si ya existe un registro de Recursos coincidente, la API lo devuelve en lugar de crear un duplicado.

El adaptador de importación restringe todos los objetos anidados del proveedor
—publicación, identificadores, fechas, ubicaciones de acceso abierto y campos
adicionales de Zotero— mediante un único límite de mapeo antes de convertirlos.
Los payloads de autores siguen siendo intencionalmente heterogéneos solo en el
punto de integración con Zotero; las claves deterministas de trabajos, la inyección
de claves de cita, la pertenencia a cuadernos y la reutilización de duplicados
conservan su comportamiento.

Las rutas asíncronas de literatura y la orquestación de búsquedas en segundo plano
(`create_search` mediante `start_search_async`, `_execute_search`,
`_execute_source`, `stream_search_events`, `discover_review_citations`,
`manual_capture` y `run_ai_operation`) delegan las lecturas síncronas de metadatos
del Vault, las consultas de credenciales y las escrituras de estado de búsqueda
mediante `asyncio.to_thread(...)`, manteniendo la planificación de tareas en el
bucle de eventos ASGI. Esto garantiza que los archivos del Vault en la nube (como
los montajes FileProvider de OneDrive) puedan solicitar y esperar su
materialización local en lugar de fallar inmediatamente con `MetadataUnavailable`
en el bucle de eventos.

## Revisiones bibliográficas

El estado de las revisiones sistemáticas se almacena en cuatro tablas del vault gestionadas de forma idempotente: `Literature Reviews`, `Literature Activities`, `Literature Candidates` y `Literature Decisions`, esta última solo admite adiciones. Las estrategias de búsqueda, las consultas exactas a proveedores, los errores parciales, las operaciones de IA, las decisiones de cribado y las exportaciones siguen siendo auditables y se sincronizan con el vault principal.

El cribado por un único revisor y el cribado ciego con dos revisores comparten el mismo modelo de fases. En modo ciego, la decisión de cada revisor se oculta hasta que ambos la envían; los conflictos pasan a un consenso explícito. La IA puede proponer consultas editables, reordenar, cribar o sintetizar los metadatos recuperados, pero no puede excluir candidatos ni atribuir evidencia más allá del título, resumen o texto completo realmente proporcionados.
La alternativa basada en solapamiento de tokens y el reordenador opcional con
embeddings locales utilizan la misma estructura tipada de clasificación,
conservando la puntuación y el orden por posición original en ambas implementaciones.

Los índices OAI y el estado temporal de búsqueda pueden reconstruirse y residen bajo `LOCAL_DATA`; los protocolos, historiales, candidatos, decisiones y artefactos de auditoría permanecen en el vault principal. Las credenciales de repositorios utilizan el Keychain nativo o el entorno de despliegue y nunca se escriben en el vault ni en el estado de plugins.
Las filas OAI filtradas conservan la lista canónica tipada de trabajos del conector
sin conversiones de tipos posteriores. El OCR opcional de PDF y el análisis de
EPUB limitan sus únicas excepciones de tipado a los imports concretos de
`pypdfium2` y `ebooklib`, cuyos paquetes no publican `py.typed`; los objetos dinámicos
no salen del adaptador de documentos.

## Ruta de citación

```mermaid
flowchart LR
    Record["Página de referencia"] --> CSL["Normalización de elementos CSL"]
    CSL --> Citeproc["Motor citeproc + estilo seleccionado"]
    Citeproc --> Text["Citación en texto"]
    Citeproc --> Bibliography["Bibliografía"]
    Annotation["Anotación PDF"] --> Evidence["Cita/evidencia persistente"]
    Evidence --> Record
```

Los valores CSL se derivan del frontmatter de las referencias mediante mapeos de campos explícitos. Las listas de nombres, fechas, tipos de elementos, escapes de BibTeX/LaTeX y metadatos `extra` de Zotero requieren normalización. El esquema fijado protege los tipos y campos compatibles frente a cambios del proyecto de origen.

`backend/domains/vault/citations/exporting.py` gestiona la limpieza del Markdown,
el subconjunto de citas, los marcadores de bibliografía, la ejecución de Pandoc
y el empaquetado de la descarga. La ruta de compatibilidad conserva su firma
pública e inyecta los puertos de archivos, CSL y procesos.

## Lector y anotaciones

El lector Zotero incluido muestra contenido PDF y EPUB. Gnosi posee el puente que localiza archivos, sirve rangos de bytes seguros, recibe anotaciones y enlaza la evidencia seleccionada de nuevo a registros de Vault. Las filas de anotación incluyen URI de origen, página, tipo, geometría, texto, comentario, etiquetas, clave administrada estable y marcas de tiempo.

Los endpoints de archivos validan el confinamiento de rutas y gestionan la hidratación de archivos en la nube. Los identificadores persistentes de anotaciones evitan duplicar una cita generada cada vez que se reabre un documento.

El procesamiento conserva todas las citas en las notas y selecciona un
subconjunto para resaltar en el PDF. Una heurística local compara cada cita
completa con el título y el cuerpo de su nota, dando preferencia a la evidencia
principal. Se resalta como máximo el 15% del texto de cada página, con un máximo
de dos citas sin solapamientos y de pasajes distintos. Son límites, no cuotas
obligatorias; las citas largas o poco adecuadas permanecen en las notas sin
resaltado. La geometría de todas las citas se valida independientemente de
esta selección visual. Sincronizar de nuevo elimina solo los resaltados
obsoletos gestionados por el recurso y conserva las anotaciones manuales y
las de otros recursos.

Las propiedades de archivo abren los adjuntos PDF y EPUB en el lector interno
mediante la acción compartida de apertura. Las rutas relativas al vault se
convierten en URL de activos servidos; los enlaces locales y los URL externos de
documentos usan la misma ruta del lector. Si ningún panel gestiona el evento de
apertura, se navega a la página del lector. Abrir un adjunto no modifica el valor
guardado de la propiedad. Los activos del lector se compilan con el script
existente y no se incluyen en el control de versiones.

## Fuentes y boletines informativos

Los modelos del Reader almacenan fuentes, artículos, estado de lectura, contenido completo extraído y una cuenta de boletines. La ingesta de feeds utiliza savepoints de transacción para que una entrada malformada no revierta todo el lote. Los extractos y la extracción del texto completo son procesos separados; truncar durante la ingesta no debe descartar permanentemente contenido recuperable de la fuente.

## Navegación del lector y guardado en Recursos

La lista mantiene visibles los artículos leídos y no leídos. Las flechas arriba
y abajo mueven el foco entre artículos y desplazan la lista para mostrar la fila
seleccionada. Cuando el foco permanece en una fila durante 500 ms, el lector
abre el artículo y lo marca como leído. Mover el foco, cambiar de fuente o salir
de la lista cancela la apertura pendiente; un clic abre el artículo de inmediato.
Los cambios del estado de lectura conservan el artículo seleccionado y la
posición de la lista. El cuerpo se carga bajo demanda, y una respuesta tardía
de una selección anterior no puede sustituir el cuerpo actual.

La acción manual de marcar como leído se sustituye por Añadir a Recursos cuando
el complemento Recursos está activado. La acción espera el cuerpo completo del
artículo y comprueba `/api/vault/reference-table`; si no hay destino configurado,
muestra un error que indica cómo resolverlo sin crear ningún registro. El
guardado llama a `/api/vault/literature/imports` con el título, la fecha de
publicación, el nombre de la fuente, la URL original y el texto del cuerpo. El
importador existente resuelve la tabla designada y gestiona la persistencia;
el lector no introduce una segunda configuración de tabla ni una vía separada
de escritura de registros.

Las noticias utilizan `newspaper-article`, mapeado a `newspaperArticle` de Zotero.
Si no hay un identificador bibliográfico más fuerte, la deduplicación de noticias
utiliza la URL HTTP(S) original sin el fragmento antes de considerar título, año
y autor. La clave guardada permite reutilizar el recurso existente en
importaciones repetidas aunque el artículo tenga otro identificador local en el
lector. El botón impide guardados simultáneos, informa del éxito y permite
reintentar después de un error.

## Invariantes

- Las claves de citación permanecen estables a menos que el usuario cambie explícitamente los datos de identidad.
- La importación se deduplica mediante identificadores autoritativos y metadatos normalizados.
- Un fallo de fuente federada no puede invalidar los resultados ya devueltos por otras fuentes.
- La similitud difusa nunca fusiona las obras académicas automáticamente.
- Las métricas de citas permanecen separadas por proveedor y nunca se suman.
- Las sugerencias de IA nunca se convierten en decisiones finales de cribado sin una acción humana.
- Las rutas de archivos del lector no pueden escapar de las raíces permitidas.
- La identidad del documento y la geometría de página de una anotación sobreviven a los reinicios.
- El código interno del lector incluido como dependencia se considera código del
  proyecto de origen; las modificaciones locales de integración son explícitas y reproducibles.
- Las contraseñas de configuraciones heredadas de boletines se tratan como secretos
  incluso si un modelo antiguo sigue exponiendo un campo de compatibilidad.

## Enfoque de verificación

Ejecute las pruebas de claves de cita, PubMed, tipos de elementos, estilos CSL, escapes BibTeX, entrada y salida de referencias, anotaciones, confinamiento de rutas, deduplicación de importaciones y savepoints de feeds. Añada pruebas de normalización de conectores, tokens y marcas de eliminación OAI, SSRF/XML, errores parciales, ocultación de decisiones entre revisores, importación concurrente y recuentos PRISMA. La validación en el navegador debe abrir un documento de prueba real y completar un ciclo de creación y lectura de una cita o anotación; después debe realizar una búsqueda bibliográfica progresiva, inspeccionar la procedencia e importar un resultado deduplicado.

## Procesamiento de fuentes completas y tiempos de espera

El procesamiento conserva la capacidad de contexto del modelo seleccionado y envía
las fuentes completas cuando caben. El límite de contexto y el tiempo de ejecución
son independientes. Las peticiones de más de 96.000 bytes UTF-8 disponen de hasta 900
segundos por intento y 1.920 segundos en total; las fases menores mantienen 240
segundos por petición y 360 en total. Se mantienen cinco intentos y un máximo de 120
segundos de espera entre intentos. El umbral solo cambia el tiempo, nunca el contenido
ni la fragmentación.

Los errores de tiempo de espera guardan un mensaje útil, traducido en el diálogo y
las notificaciones. La lectura dirigida copia los planes guardados al nuevo trabajo
antes de contactar con el proveedor, conservando el progreso si vuelve a fallar.
Las llamadas estructuradas respetan el mismo límite de contexto que las demás lecturas.

## Archivos del lector PDF

La construcción del lector instala las dependencias fijadas con `npm ci`, conserva el límite de memoria de Node del proceso invocador y compila solo el motor PDF y la configuración webpack web que utiliza Gnosi. No se construyen en paralelo las variantes Zotero, de desarrollo y móviles. La CI transfiere los recursos resultantes a las pruebas nativas con el SHA exacto de la candidata; un artefacto ausente sigue siendo un fallo de validación.

El lector PDF integrado necesita todos los archivos generados de Zotero en `frontend/public/zotero-reader`. Hay que ejecutar `bash scripts/runtime/build-zotero-reader.sh` antes de compilar una copia nueva. Vite comprueba los archivos de entrada y salida, incluidos el motor PDF, el worker, el visor y el idioma alternativo. El empaquetado de escritorio utiliza el mismo validador. Las actualizaciones solo de la interfaz también deben copiar este directorio; si falta el host, la espera se agota antes de abrir el documento. Tanto el CI de la interfaz como las releases preparan estos archivos.

Cuando la evidencia de una cita tiene vacía la dirección de la fuente, se utiliza el documento adjunto del recurso. Las direcciones locales de los adjuntos y las rutas HTTP del vault activo comparten la misma pestaña del lector y la identidad de las anotaciones. El lector carga los resaltados existentes de ambas formas de URI, elimina duplicados según el identificador de la base de datos y guarda las anotaciones nuevas con el URI canónico del adjunto. Las anotaciones generadas y manuales siguen disponibles sin volver a procesar la fuente; los documentos de otros vaults y las direcciones externas mantienen identidades separadas.

## Asignación de campos a las notas generadas

Cada fuente selecciona `assignment_field_ids` independientemente de `index_field_ids`. Si la lista no existe, se conserva el comportamiento anterior basado en índices; una lista vacía desactiva las asignaciones. Las reglas admiten `ai`, `source`, `fixed` y `empty`. Solo se pueden asignar campos editables. Los valores de IA siguen esquemas tipados y los valores categóricos deben pertenecer a las opciones existentes. La copia y los valores fijos conservan cero y falso; las reglas vacías borran el valor al reprocesar, mientras que eliminar una regla conserva los metadatos existentes.

El resolvedor compartido `backend/domains/llm_wiki/options.py` consulta `config.catalog_ref` del vault activo antes de las opciones locales, de modo que la configuración y el procesamiento utilizan los mismos valores categóricos. Un `agent_id` antiguo vacío selecciona el agente principal. El editor espera que las reglas de copia y valor fijo estén completas antes de guardar. Las pruebas de regresión incluyen `backend/tests/test_llm_wiki_field_assignments.py` y `backend/tests/test_llm_wiki_processing_domain_contract.py`.

## Apartados de las fuentes y paratexto

El procesamiento excluye de las notas las portadas, los metadatos editoriales,
las citas iniciales y los prólogos o prefacios, salvo petición explícita del
usuario. La cobertura registra estos pasajes y se conservan como contexto.

El Brain conserva `Position` (Posición) numérica y añade una relación única `Section` (Apartado) con
una tabla gestionada de apartados de las fuentes. Los encabezados originales
conservan su jerarquía, texto e identidades distintas aunque no estén numerados
o repitan título. Cada apartado pertenece a una fuente y un documento de entrada;
los selectores rechazan apartados de otras fuentes. Los filtros de igualdad
seleccionan un apartado; los de inclusión también sus descendientes. Las páginas
y marcas de tiempo permanecen en las citas. El audio y el vídeo utilizan los
capítulos originales disponibles; no se inventan capítulos.

La actualización del esquema conserva las notas y no inicia procesamiento.
El reprocesamiento explícito asigna apartados y marca los desaparecidos como
antiguos, conservando las relaciones históricas. La aplicación deriva las
asignaciones de segmentos verificados, también al reanudar un punto revisado.


### Evidencia PDF estable y búsqueda de citas

La extracción PDF se guarda localmente con el SHA-256 de todos los bytes del
archivo, la versión del extractor y una suma de comprobación del texto ordenado
y sus localizadores. La estimación y el procesamiento comparten la extracción:
repetir el OCR no invalida la lectura guardada de un PDF sin cambios. Las
solicitudes simultáneas comparten una sola extracción. Los bytes modificados,
las entradas corruptas, el OCR fallido y los archivos que cambian durante la
extracción no pueden reutilizar ni publicar esta caché. La falta de OCR en
páginas con imágenes es un error explícito; las páginas en blanco son válidas.
Los recursos nativos se cierran incluso ante errores. La caché conserva la
evidencia, pero no certifica la precisión del OCR.

Si una página con imágenes carece de texto incrustado y el OCR termina correctamente sin detectar texto, la extracción solo continúa si todo el interior de la página renderizada es blanco. A 144 ppp, la comprobación excluye una franja de hasta ocho píxeles (1,4 mm) a cada lado para tolerar las sombras del escáner. Las marcas limitadas a esa franja pueden pasar inadvertidas. Las páginas siguientes conservan la numeración original.

La geometría de citas indexa los caracteres nativos una sola vez por página y
sincronización. Los índices no se comparten entre archivos ni sobreviven a la
sincronización. Se mantienen las comprobaciones de la cita completa, las letras
exactas y la ambigüedad; solo se elimina la lectura repetida de los caracteres.

Los hilos de revisión comparten un bloqueo de PDFium por proceso. El renderizado de páginas, la localización de citas, los recortes y la preparación de imágenes para OCR mantienen el bloqueo hasta liberar los recursos nativos. Tesseract y las llamadas a los modelos se ejecutan fuera del bloqueo.

La publicación parcial conserva los subrayados generados y solo añade los de notas validadas en las páginas del PDF que aún no tienen subrayados generados para ese recurso. Al terminar el procesamiento, los lectores abiertos reciben `resource-annotations-updated` y recargan las anotaciones sin cambiar de página.

Si PDFium devuelve un glifo desconocido U+FFFE, un segundo decodificador PDF
puede recuperarlo solo si toda la página normalizada tiene la misma longitud y
todos los demás caracteres coinciden. El valor no se deduce de la cita solicitada;
cualquier otra diferencia impide la recuperación. Se conservan los índices de
geometría nativos originales.

Las suscripciones son autoritativas en `<Vault>/.gnosi/reader_sources.json`
(versión 1). SQLite local es una proyección identificada por URL. El primer acceso
migra las fuentes existentes si falta el registro; después permite reconstruir
una base local nueva al mover el Vault o cambiar el directorio de datos. Los
identificadores siguen siendo locales y se conservan los vínculos de artículos
existentes. Artículos, estado de lectura y credenciales de newsletters siguen
en SQLite local; mover el Vault no traslada esos registros.

Crear y eliminar fuentes, importar OPML y crear remitentes de newsletters guarda
el registro atómicamente antes de confirmar SQLite. Un bloqueo local serializa
los cambios y relee el registro. Una lista vacía es autoritativa: una base antigua
no puede resucitar fuentes eliminadas. Los metadatos inválidos, de versión
desconocida o no disponibles en la nube generan un error reintentable sin
sobrescribirlos. Las URL con usuario y contraseña incrustados deben limpiarse
antes de migrar. El bloqueo local no coordina escrituras simultáneas entre
dispositivos; se aplica la gestión de conflictos del proveedor de nube.

Las direcciones de newsletters también admiten `newsletter://address@example.test`
y se guardan como `mailto:address@example.test`, incluso al importar OPML o el
registro. Se rechazan duplicados entre ambos formatos y alias con contraseñas,
delimitadores codificados, controles, rutas o parámetros. Se conservan los vínculos
de artículos. Las entradas RSS y mailto existentes mantienen su comportamiento;
el alias no configura una cuenta de correo ni credenciales.

### Cobertura del día completo y artículos sin contenido

El modo de revisión predeterminado es `brief`: revisa la narración con las notas de las fuentes y los temas, permite como máximo una reescritura correctiva y, si se reescribe, vuelve a revisar la narración final antes de generar la voz. La narración debe superar la revisión. Las auditorías exhaustivas de fragmentos originales y las tres rondas completas de escritura y revisión como máximo descritas a continuación corresponden al modo explícito `full`. La selección de fuentes y las garantías de recuento de palabras y publicación son comunes a ambos modos; el apartado de preferencias editables de más abajo describe el flujo predeterminado.

El pódcast diario fija todos los artículos publicados durante las 24 horas
anteriores, incluidos los ya leídos, y excluye los fechados en el futuro. Los
reintentos conservan la selección, el período, el idioma y el nombre del archivo
del trabajo principal privado, también en instantáneas antiguas sin recursos de
comportamiento.

La generación normaliza el cuerpo completo y después prueba el resumen del canal.
Los artículos sin ninguno de los dos se omiten antes de la síntesis. El estado
expone `skipped_articles` con identificadores y títulos; el Lector muestra un
aviso localizado. Si ninguno es legible, `podcast_no_readable_articles` conserva
el MP3 anterior. Los avisos pertenecen al trabajo y a sus entradas fijadas.

`podcast_briefing.py` divide los originales completos en partes y lotes de hasta
ocho partes. Cada parte contiene como máximo 10.000 tokens contados y debe
producir una nota no vacía con una cita literal del original, un resumen de hasta
400 caracteres y una cita de hasta 160. Las entradas ausentes, sobrantes o con
citas incorrectas fallan antes de guardarse. Los puntos de recuperación privados
y versionados no dependen de la memoria opcional de conversación del modelo.

`podcast_outline.py` clasifica conjuntamente todas las tarjetas con sus resúmenes
cuando la petición cabe en el límite de 80.000 tokens y en el contexto de la
aplicación, con hasta 32 grupos editoriales. Las colecciones mayores utilizan una
jerarquía acotada de hasta 48 tarjetas y 40.000 tokens por petición, respetando el
contexto. Los campos obligatorios cubren cada identificador opaco. El servidor
expande las fuentes, valida particiones exactas sin duplicados y conserva todos
los asuntos de cada grupo.

El redactor automático produce una única narración natural. Las peticiones iniciales conservan todos los resúmenes originales cuando la petición completa cabe en el presupuesto de contexto resuelto del modelo seleccionado. Si no cabe, pueden utilizar digests temáticos con la pertenencia de las fuentes controlada por la aplicación; las correcciones conservan la evidencia original. Cada hecho sustantivo requiere una decisión explícita de cobertura. Un detalle secundario puede agruparse con un hecho ya cubierto, pero la agrupación no puede hacer desaparecer un tema minoritario independiente.

El recuento de palabras orienta la composición sin imponer una cuota exacta. La tolerancia de duración predeterminada es del 20%: un objetivo de diez minutos admite aproximadamente entre ocho y doce minutos. La duración real del audio debe medirse por separado; una estimación de palabras no demuestra la duración del MP3.

Si el guion inicial queda fuera de la duración orientativa, la llamada restante de redacción recibe el borrador rechazado, el objetivo de palabras y las fuentes preparadas. Los episodios con un máximo inferior a 4.096 palabras utilizan una lista global de palabras pronunciables para toda la narración. El proveedor y la validación local rechazan la prosa unida, los marcadores de transporte y los elementos de más de 128 caracteres. Gnosi ancla la sustitución al guion original completo, reconstruye todas las palabras devueltas y aplica la misma revisión semántica antes de la voz. Los párrafos son flexibles y no hay límites por tema. Los episodios más largos conservan la selección de pasajes originales o abreviados completos. Si falta contexto, la llamada redacta un nuevo guion con las mismas fuentes y el mismo objetivo. El planificador distingue el archivo guardado, la ausencia de artículos y el error. Los esquemas de salida nativos de OpenAI y DeepInfra omiten la palabra clave de unicidad no admitida antes del transporte. El esquema completo comprueba la unicidad durante la validación local. El transporte de OpenAI también omite los enums literales con comillas dobles o barras inversas. Las opciones completas se mantienen en el mensaje de la operación y en la validación local.

Un borrador automático revisado se corrige mediante ediciones locales basadas en las fuentes, también cuando se detectan muchas omisiones. Cada edición debe anclarse al texto original exacto y al hash inmutable del borrador, responder a los hallazgos requeridos y preservar la prosa fuera de su intervalo. Si la corrección no cabe en el contexto existente, la generación falla explícitamente en lugar de sustituir todo el episodio. La narración corregida pasa una revisión semántica final antes de sintetizar la voz. El modo breve permite dos revisiones semánticas y una corrección; la aprobación queda vinculada a la revisión actual de la política. La revisión breve comprueba los resúmenes aportados y no certifica todos los matices de cada artículo original. La revisión completa mediante `podcast_review.py` conserva sus comprobaciones de evidencia. El informe `podcast-coverage-report` registra el modo efectivo y la validación final.

Reanudar un podcast conserva la selección congelada de artículos y las instrucciones, y actualiza el modelo, la ruta del proveedor y el razonamiento configurados explícitamente. Los resúmenes preparados solo se reutilizan si coincide la huella completa de las fuentes; la preparación antigua debe coincidir con los originales congelados exactos y las citas literales. Los podcasts completados con una política de aprobación obsoleta pueden revalidarse mediante la reanudación normal; las demás operaciones completadas mantienen la protección existente.

La selección de un modelo debe considerar conjuntamente el proveedor real, el razonamiento, la capacidad útil de salida, el contexto y el plazo. Hay que validar esa combinación con una jornada representativa, incluyendo la revisión final del contenido, la duración medida del MP3 y la reproducción nativa. Cambiar de proveedor no selecciona otro algoritmo editorial. Los adaptadores pueden simplificar el esquema enviado a un endpoint fijado o utilizar transporte JSON, pero el esquema completo original sigue validándose localmente. Una reanudación correcta con preparación guardada no mide el rendimiento de una jornada completa desde cero. Cambiar la configuración del agente no implica ninguna ruta alternativa ni llamada adicional al modelo.


### Guías internas de corrección acotadas

Si las objeciones confirmadas por sí solas superan el presupuesto de contexto
del redactor, las operaciones de resumen acotadas producen una guía de corrección
obligatoria por objeción. El redactor recibe un transporte compacto por columnas
con todos los identificadores, tipos y ámbitos de fuente originales; las
objeciones fundamentadas completas y las confirmaciones permanecen en los puntos
de control existentes. Esto no aprueba las objeciones ni la narración. Las
revisiones de fidelidad, cobertura y episodio completo frente a las fuentes
originales siguen condicionando la publicación del guion reescrito. No aumenta
ningún límite de contexto, palabras, llamadas, tiempo o rondas semánticas.

Las guías internas utilizan un alfabeto ASCII imprimible restringido por el
esquema, sin comillas dobles, barras inversas ni caracteres de control.
Por tanto, el límite dinámico de caracteres coincide con el de bytes UTF-8
con doble serialización, como máximo 160 bytes; el backend también comprueba
el tamaño codificado real. Las salidas inválidas utilizan la reparación de
validación acotada existente y no llegan al redactor sin comprobar.
Las fuentes originales, las objeciones confirmadas completas y la narración
final en catalán conservan el texto Unicode. Esta restricción de transporte
no cambia las fuentes incluidas ni aprueba el episodio final: las revisiones
semánticas completas y el presupuesto de palabras siguen siendo obligatorios
antes de generar voz o publicar.

El esquema enviado al proveedor utiliza un ancla final portable en lugar de una
aserción anticipada, que Xiaomi rechaza como petición inválida. El backend exige
independientemente ASCII imprimible y excluye comillas dobles, barras inversas y
saltos de línea, incluido el salto final que algunos validadores regex aceptan.
Se mantienen el esquema cerrado, los identificadores exactos de las objeciones
y el límite real de bytes.

La reparación de guías internas inspecciona todos los valores devueltos en lugar
de limitarse al primer diagnóstico del esquema. La última llamada existente del
modelo recibe exactamente todos los identificadores inválidos, los hallazgos
originales confirmados, los recuentos reales de caracteres y bytes serializados
y un objetivo orientativo inferior al límite estricto existente. El parche no
puede añadir claves ni reescribir guías válidas. La aplicación restaura el mapa
completo y repite las comprobaciones originales de esquema, alfabeto y bytes
antes de guardarlo. Si es necesario, se omite el borrador interno rechazado por
su tamaño; se conservan los hallazgos originales y los recuentos, dentro del
límite de contexto existente de 40.000 tokens. No cambian las llamadas permitidas,
el plazo compartido ni las revisiones semánticas finales.

Si una guía rechazada contiene Unicode inválido, no tiene un recuento válido de
bytes UTF-8. Su texto interno se excluye de la reparación y el recuento se marca
como no disponible; se conservan el hallazgo original confirmado y el número de
caracteres. La sustitución sigue sujeta a los mismos controles de ASCII imprimible y bytes.

El patrón enviado al proveedor también codifica el mismo límite dinámico de bytes con un cuantificador acotado. Así el límite queda explícito en los servicios que no aplican de forma fiable el campo separado `maxLength`. Se mantienen el límite del esquema, la validación local de ASCII y bytes y las revisiones semánticas completas.

Las correcciones de longitud transportan el mismo flujo completo y ordenado de palabras en una sola cadena `token_text`, en lugar de un elemento JSON por palabra. El esquema del proveedor comprueba la cadena y todas las exclusiones sin un patrón global de recuento; el servidor impone el mismo intervalo exacto de palabras locutadas antes de la revisión semántica o la voz. Las respuestas fuera del intervalo pasan por la corrección automática acotada existente, con el recuento medido y el objeto original recibido del modelo. Se comprueban todos los marcadores ordenados, las exclusiones explícitas y los matices, y se conserva la lectura de los arrays antiguos. No se recorta ni se sustituye manualmente ningún texto. Se mantienen las revisiones de fidelidad, cobertura y conjunto del episodio, y los límites de contexto, llamadas y tiempo. Los tiempos de espera reales del transporte con recuento restringido motivan esta separación; solo una generación automática real completada puede acreditar el resultado.

## Preferencias editables del podcast diario

La skill asignada `core.gnosi-daily-briefing` contiene el criterio editorial y un bloque JSON `podcast_preferences` en las instrucciones editables. Puede personalizarse en Configuración → IA. Por defecto solicita diez minutos y un máximo de doce grupos temáticos. El bloque también configura el umbral de artículos, palabras por artículo y longitud mínima de los días con poco contenido. `podcast_policy.py` solo lee la skill canónica efectiva, incluida una personalización asignada; los artículos, otras skills y el contexto del bot no pueden establecer estos parámetros. Los bloques parciales heredan los valores originales. Una configuración inválida, duplicada o ambigua falla antes de llamar al modelo. Cada tarea fija las preferencias resueltas, las pasa a planificación, redacción y revisión, y las registra en el informe de cobertura.

El planificador puede devolver menos temas que el máximo configurado; ya no rellena los días amplios hasta 32 posiciones. Cada tarjeta mantiene exactamente una asignación a un tema declarado y se conservan todos los identificadores y asuntos originales. El motor mantiene los límites técnicos, las validaciones de esquema y evidencias, la revisión de las fuentes originales, el rango de palabras, la persistencia, la cancelación y las garantías de publicación. Cambiar la duración modifica el objetivo; el valor predeterminado para días amplios sigue siendo 1.380 palabras.

El `review_mode` editable es `brief` por defecto: una revisión global de los resúmenes de fuentes y temas principales, como máximo una reescritura correctiva y, después de reescribir, una nueva revisión de la narración final antes de publicar la voz. `full` activa explícitamente las auditorías exhaustivas de fragmentos originales. Los metadatos guardados identifican el alcance real.

En el modo `brief` por defecto, se preparan simultáneamente como máximo cuatro lotes independientes. Cada lote conserva la petición y la clave de caché originales, el contexto autenticado y la validación; los resultados se ordenan según las fuentes. La cancelación o un fallo impide publicar cobertura parcial. La reanudación reutiliza los mismos puntos validados. El razonamiento opcional predeterminado del proveedor se desactiva para la extracción cuando el modelo declara que lo permite; se respetan las opciones explícitas del perfil. El modo `full` explícito mantiene la extracción secuencial.

La síntesis breve utiliza el presupuesto de contexto resuelto del modelo seleccionado, después de las reservas existentes para respuesta e instrucciones. La planificación, redacción y revisión única reciben directamente todas las notas de fuentes cuando caben, sin forzar resúmenes intermedios mediante un límite independiente de 80.000 unidades. Se mantienen el recuento conservador y la comprobación final del límite de cada petición. Los contextos pequeños conservan la compresión alternativa; el modo `full` explícito mantiene el límite de síntesis de 80.000 unidades.

Las reescrituras semánticas breves en modo `brief` mantienen el contrato de lista `word_tokens_v1` cuando el máximo de palabras más los marcadores de grupo no supera 2.048 elementos. Las reducciones solo de longitud en modo `brief` usan la misma lista limitada cuando son elegibles; las demás reparaciones iniciales conservan el transporte compacto `word_text_v1`; el servidor sigue imponiendo el mismo rango global exacto de palabras, los marcadores ordenados y las exclusiones antes de la revisión o la voz. Una composición `brief` demasiado larga usa la petición existente de reducción solo de longitud aunque toda la evidencia quepa: conserva la composición rechazada exacta, las indicaciones medidas actuales, todos los grupos temáticos y todos los identificadores de fragmentos, sin reenviar los resúmenes originales ni comentarios semánticos antiguos. Este paso solo puede acortar prosa sustentada; después, la única revisión del día sigue recibiendo todos los resúmenes originales. La ampliación de textos demasiado cortos conserva la evidencia. No se recorta prosa ni se imponen límites rígidos por grupo, y no cambian los límites de llamadas, etapas, contexto y tiempo. El modo completo y los episodios largos mantienen su comportamiento; los transportes admitidos guardados siguen siendo legibles.

La planificación agrupa los relatos repetidos y los ángulos complementarios de un mismo hecho antes de repartir los grupos. Evita dedicar varias posiciones a un solo acontecimiento mientras oculta ámbitos minoritarios en grupos genéricos. La revisión breve comprueba la cobertura concreta de todos los subtemas antes de la fidelidad factual; el título de un grupo no acredita sus líneas independientes. Se pueden comprimir detalles rutinarios, pero la ausencia de un ámbito sustantivo o de una investigación de interés público sigue siendo una omisión material. Se mantienen una sola revisión y los límites existentes de llamadas, tiempo y salida.

Cuando un borrador revisado en modo `brief` ya cumple el rango global de palabras y todas las evidencias caben en el contexto seleccionado, la corrección semántica utiliza `grounded_edits_v1` en lugar de regenerar el episodio. El modelo devuelve sustituciones acotadas, con anclas únicas en el borrador inmutable exacto, índices de incidencias desde cero y su SHA-256. El servidor rechaza huellas antiguas, anclas ambiguas o solapadas, incidencias no referenciadas y un resultado fuera del rango de palabras. La prosa no afectada se conserva literalmente; siguen disponibles todas las notas de fuentes, los grupos temáticos y las incidencias. La etapa conserva dos llamadas, 300 segundos y el límite de tokens de salida. No se publica ningún cambio parcial y la generación normal de voz continúa solo tras validar. Las reescrituras completas y las primeras reparaciones de longitud conservan los transportes anteriores.


Las correcciones factuales pueden solaparse parcialmente con un pasaje citado en su posición original; compartir palabras en otro lugar no vincula una corrección. La petición incluye el recuento original y el margen neto global de palabras. La validación devuelve juntos los errores de anclaje, incidencias y longitud dentro del mismo presupuesto de reparación; los recuentos parciales se identifican y no se publican. Las afirmaciones de la revisión se contrastan con todas las evidencias para distinguir los hechos descritos de las normas que infringían.

Cuando hay cláusulas literales completas disponibles, `grounded_anchor_ids_v1` utiliza una sustitución o valor nulo por cada identificador de ancla del servicio y exige todas las asignaciones de hallazgos. El valor nulo conserva la cláusula original literalmente; una cadena vacía la elimina deliberadamente. El modelo no vuelve a copiar las anclas originales. El servicio restaura el esquema original, el hash, las anclas disjuntas, todos los hallazgos y el presupuesto del episodio. La reparación restante `grounded_edit_alternatives_v1` exige dos variantes íntegras, una compacta y otra más extensa, para cada identificador fijo. Cada variante debe resolver los hallazgos asignados. El servidor solo selecciona frases íntegras propuestas dentro del rango global de palabras de sustitución, restaura los marcadores y repite los validadores originales y la revisión semántica final. No se recorta texto ni se fija una cuota de palabras por cláusula; se mantienen el plazo y las llamadas.

Una sustitución rechazada por repetir el texto puede conservar su ancla original única en la misma reparación restante de palabras. La sustitución debe cambiar realmente y resolver los hallazgos asignados; se siguen rechazando las ediciones obsoletas, ambiguas, solapadas, incompletas o todavía idénticas. Así también se trata el presupuesto completo sin ampliar el alcance de las ediciones ni las llamadas.

El índice de claves de cita comprueba la tabla conocida de la caché antes de abrir archivos sin clave. Las tablas de tareas o notas no relacionadas no provocan lecturas de archivos en la nube al guardar una referencia. Los metadatos incompletos y los archivos de la tabla de referencias conservan la lectura alternativa de la cabecera; si no hay una tabla de referencias configurada, se conserva el comportamiento anterior sin ámbito de tabla.

El diálogo de procesamiento muestra el límite del libro en la moneda seleccionada. El valor predeterminado es de 5 USD. Si el propietario autoriza una excepción para este libro, el diálogo muestra el límite acumulado y tiene en cuenta el saldo adicional disponible. Descuenta los cargos y las reservas del recurso, incluidos los intentos anteriores. Al agotarse el presupuesto, el libro queda pendiente con los pasajes guardados.

Cada decisión del revisor corresponde a un pasaje. Gnosi guarda cada observación nueva antes de reservar el importe de la corrección. Si una respuesta tiene un error de formato, se conservan las decisiones válidas de los demás pasajes. Al reanudar la lectura, el revisor debe responder a cada observación pendiente y Gnosi comprueba la cita de la valoración en el PDF antes de elaborar la síntesis.

### Editar un índice de recurso generado

El editor visual muestra los títulos, las ideas y las subnotas del índice como bloques editables. La flecha despliega las subnotas sin abrir la vista de código. Al guardar se conservan Markdown, los enlaces y las citas. Los esquemas personalizados que no se pueden representar con seguridad se muestran en la vista previa y se pueden editar en la vista de código. Esto modifica el texto del índice, no las notas de lectura enlazadas.

### Importación desde Apple Books

En macOS, la aplicación de escritorio puede listar archivos y compras sin importarlos. Para los elementos seleccionados puedes elegir entre una referencia y una copia. Antes de guardar, Gnosi vuelve a comprobar la tabla de Recursos activa y aplica la plantilla del tipo detectado. Los libros protegidos no se pueden copiar. Para actualizar la lectura hace falta un recurso vinculado. Si la comprobación en segundo plano no puede leer los metadatos locales, indica que no están disponibles.

## Cola de procesamiento de recursos y recuperación

Un editor autenticado consulta y modifica la cola en `/llm-wiki/queue` dentro de la API del Vault. `backend/services/reading_queue.py` guarda una cola por orden de llegada para cada combinación de usuario, espacio de trabajo y Vault. Se pueden reordenar, pausar y retirar las entradas en espera. Pausar la cola impide nuevos inicios y deja terminar las tareas activas. Se pueden procesar de uno a ocho recursos a la vez. Tras reiniciar el servidor, hay que revisar las interrupciones y reanudar la cola explícitamente. Consultar el estado no autoriza ningún gasto.

La cola suma las reservas pendientes y los cargos liquidados. Si se deja vacío el límite acumulado en USD, siguen vigentes los límites de los libros. Se rechaza un límite inferior al coste comprometido. Antes de iniciar una tarea aplazada, Gnosi vuelve a comprobar el recurso y la estimación. Tras una interrupción se pueden conservar fragmentos compatibles, decisiones de revisión o una síntesis parcial. Reanudar el trabajo pendiente puede tener coste.

Empezar de cero descarta el progreso guardado al iniciar el trabajo. En `backend/services/reading_replacement.py`, `index_and_retire` comprueba las notas nuevas antes y después de indexarlas. Solo una sustitución completa y validada, con un único índice del recurso y sin avisos, omisiones ni tareas pendientes, permite retirar los originales confirmados. Sus revisiones deben seguir coincidiendo. Después, Gnosi actualiza el índice. Si la sustitución queda incompleta, conserva los originales para revisarlos. La reanudación los protege sin renovar el permiso para enviarlos a la papelera.

Cuando está disponible, publicar con avisos reutiliza el trabajo guardado sin otra llamada al modelo. Las notas pendientes conservan el motivo y la fuente. Las comprobaciones o resaltados del PDF que falten quedan pendientes. Véanse las pruebas de la cola en `backend/tests/test_reading_queue.py` y de publicación con avisos en `frontend/src/features/literature/records/ProcessResourceWarnings.test.tsx`.
