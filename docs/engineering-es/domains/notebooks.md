---
status: implemented
last_verified: 2026-08-28
source_paths:
  - backend/domains/notebooks
  - backend/services/notebook_service.py
  - backend/api/notebook_routes.py
  - backend/domains/agent/routes/checkpoints.py
  - backend/domains/agent/routes/shared.py
  - backend/services/durable_job_worker.py
  - backend/agent/agent_context.py
  - backend/agent/factory.py
  - backend/api/agent_routes.py
  - frontend/src/features/notebooks
  - frontend/src/shared/api/notebooks.ts
  - frontend/src/features/agent
tests:
  - backend/tests/test_pr6_domain_facades.py
  - backend/tests/test_notebook_service.py
  - backend/tests/test_notebook_agent_context.py
  - frontend/src/features/notebooks/create/NotebookCreateDialog.test.tsx
  - frontend/src/features/notebooks/NotebooksPage.test.tsx
  - frontend/src/features/notebooks/detail/NotebookDetail.behavior.test.tsx
  - frontend/src/features/notebooks/public-entry.test.ts
  - frontend/src/app/composition.contract.test.ts
  - frontend/src/features/notebooks/model/notebookTableActions.test.ts
  - tests/e2e/tests/e2e/notebooks.spec.ts
---

# Cuadernos fundamentados en fuentes

## Resultados de búsqueda y conversación

Al enviar un resultado guardado, el diálogo del cuaderno se abre cuando se
identifican los recursos. Los PDF disponibles se preparan en paralelo con el
diálogo abierto; la creación espera a que termine este paso. La importación
comprueba los duplicados sin bloquear otras peticiones durante el acceso a la nube.

Las preguntas sencillas de resumen o tesis principal sobre uno a cuatro PDF
seleccionados pueden usar una sola llamada de síntesis sobre fragmentos
indexados. Las citas se siguen verificando. Las demás preguntas o la falta de
pruebas usan el flujo habitual. El resumen rápido del cuaderno completo indica
que la cobertura es parcial si alguna fuente no está disponible. Las recomendaciones distinguen los límites del
proveedor de los resultados vacíos. Vaciar una conversación también borra su
copia local, sin cambiar las fuentes ni otras conversaciones.

## Responsabilidad

`backend/domains/notebooks/` gestiona ahora el repositorio, el catálogo, las
fuentes, la ingestión, las evidencias, el análisis, el chat y el estado. El
servicio histórico queda como fachada compatible para la API y los workers.

Los cuadernos fundamentados ofrecen un espacio `/notebooks` dedicado a
preguntar sobre los adjuntos y las URL de los registros seleccionados en la
tabla Referencias configurada. Combinan una biblioteca consultable, un panel de
fuentes paginado, la configuración y el mismo transporte de conversación en
streaming que el asistente flotante.

La conversación integrada importa la exportación pública `AgentChat` de la
feature del agente, nunca sus módulos privados de sesión o streaming. El shell
de la aplicación carga dinámicamente esa misma entrada pública. Ambos consumidores
utilizan el contrato completo de propiedades tipadas, incluidas las referencias
inmutables de contexto, la identidad del cuaderno y el modo de solo lectura.
Solo el payload HTTP saliente recibe una copia mutable del array; no cambian el
contenido de las referencias, la selección de fuentes, las claves de almacenamiento
ni la autorización.

El cuerpo, el título, las etiquetas y los demás metadatos del registro no son
evidencia. Gnosi solo lee los metadatos para localizar campos definidos como
adjunto/archivo o URL. Un cuaderno nunca modifica ni elimina el registro fuente,
el adjunto o la URL original.

La primera versión no incluye resúmenes de audio, Studio, notas generadas ni
edición de las fuentes.

## Actores y acceso

| Actor | Cuaderno privado | Cuaderno de workspace |
| --- | --- | --- |
| Creador | Descubrir, leer, conversar y gestionar fuentes y configuración | Descubrir, leer, conversar y gestionar fuentes y configuración |
| Editor del workspace | No visible | Descubrir, leer y conversar |
| Lector del workspace | No visible | Descubrir y leer la conversación y las fuentes |

Cada petición queda limitada al Vault y al workspace activos. El acceso privado
no se extiende implícitamente a administradores con otro principal de usuario.
Solo el creador puede modificar miembros, configuración o eliminar el cuaderno.

## Flujo de fuentes y revisiones

```mermaid
flowchart LR
    Selection["Tabla Referencias configurada\nidentificadores seleccionados"] --> Fields["Campos de adjunto y URL\nexclusivamente"]
    Fields --> Fingerprint["Huellas del registro\ny de las fuentes"]
    Fingerprint --> Queue["Trabajo durable\nde ingestión"]
    Queue --> Extract["Extractores seguros\nexistentes"]
    Extract --> Draft["Revisión SQLite\ninactiva"]
    Draft --> Index["FTS5 y vectores locales\ndeterministas"]
    Index --> Switch["Activación atómica\nde la revisión"]
    Switch --> Tools["Herramientas del cuaderno\nde solo lectura"]
    Tools --> Chat["Respuesta fundamentada\ncon citas"]
```

Al crear un cuaderno se guarda la identidad de la tabla Referencias activa. Las
creaciones y adiciones posteriores utilizan la tabla configurada actualmente,
mientras que un cuaderno existente sigue vinculado a su tabla original.

Abrir el cuaderno, formular una pregunta o pedir una actualización manual
compara las fuentes actuales con la revisión activa. La cola durable fusiona
los disparadores repetidos. Las fuentes sin cambios reutilizan fragmentos; solo
se vuelven a extraer las modificadas. Una revisión incompleta nunca se hace
visible. Tras la primera revisión correcta, la conversación sigue utilizando
la última revisión completa mientras se ejecuta la actualización.

Las fuentes URL solo se revalidan después de
`GNOSI_NOTEBOOK_URL_REFRESH_TTL_SECONDS` (seis horas por defecto). Gnosi envía
los validadores ETag y Last-Modified guardados mediante el mismo descargador
protegido contra SSRF y con redirecciones validadas. Si el servidor no ofrece
validadores, compara un hash acotado del contenido. Una comprobación sin
cambios queda registrada, pero no activa una revisión nueva de evidencia.

YouTube, Vimeo y los demás adaptadores de streaming compatibles realizan una
comprobación de metadatos sin descargar el contenido tras el mismo TTL. Gnosi compara una huella
determinista de identidad, duración, marcas temporales, estado en directo y
tamaño; solo vuelve a descargar y transcribir cuando cambia. Un reintento por
Recurso fuerza únicamente el Recurso seleccionado y copia el resto de la
revisión activa.

Retirar un Recurso elimina inmediatamente su pertenencia. La recuperación y el
análisis global comprueban los miembros actuales, de modo que la evidencia
retirada queda excluida antes de que una revisión nueva esté preparada.
Los adaptadores del catálogo de Recursos y de actualización leen directamente
los responsables canónicos de páginas, tablas y referencias del vault. No llaman
a través de la fachada dinámica de compatibilidad HTTP, por lo que la dirección
de las dependencias del dominio permanece explícita.

## Persistencia y recuperación

El estado es local a la instancia en `LOCAL_DATA/system/notebooks.sqlite3`.
El repositorio contiene definiciones, ACL, pertenencia de Recursos, revisiones,
fuentes, fragmentos, filas FTS5, análisis durables y los principales de seguridad de las
conversación de cada modo. Las filas se aíslan mediante un hash de la ruta del
Vault y el identificador del workspace.

El worker durable registra `notebook_ingest` y `notebook_analysis`. Los
trabajos pendientes o con el arrendamiento caducado se reanudan tras reiniciar
el proceso. La activación de una revisión es transaccional. Si falla la
actualización de una fuente ya indexada, su última versión válida sigue
disponible con estado `stale`; una fuente nueva fallida muestra el error y
queda excluida.
La admisión de análisis resuelve un vault activo concreto antes de encolar el
trabajo; si falta el contexto de la petición, falla antes de que el payload
persistente pueda contener una ruta ambigua o dependiente de la máquina.

Las revisiones nuevas están sujetas a la política de retención. La limpieza conserva la revisión activa, las tres revisiones completas y los
veinte resultados de auditoría más recientes por defecto, todas las revisiones
fijadas por conversaciones y las usadas por análisis durables. Las revisiones
anteriores a esta política se protegen de forma conservadora. Los límites se
ajustan con `GNOSI_NOTEBOOK_COMPLETED_REVISION_RETENTION` y
`GNOSI_NOTEBOOK_AUDIT_REVISION_RETENTION`.

Los adjuntos reutilizan la materialización, el precalentamiento de OneDrive, la
contención de rutas, los límites de tamaño y los extractores de documentos, OCR
y multimedia. La recuperación web mantiene la protección SSRF, valida cada
redirección y trata el contenido como datos no fiables, nunca como instrucciones
para el modelo.

## Recuperación, análisis y citas

La barra de contexto permite elegir fuentes concretas de adjuntos o URL del
cuaderno actual y añadir otros cuadernos accesibles. Un cuaderno añadido aporta
todas sus fuentes disponibles, pero el cuaderno actual sigue siendo el
propietario del historial compartido o privado.
Los cuadernos adjuntos aportan evidencia de solo lectura y nunca fusionan sus
historiales de conversación.

Cada turno fija en el servidor una revisión positiva y completa de cada
cuaderno seleccionado. Los identificadores de fuente se validan contra la
revisión inmutable, la pertenencia actual, el estado, el Vault, el workspace y
la ACL. Este límite se aplica a la inspección, búsqueda híbrida, lectura exacta
de evidencia y análisis durable. El flujo del cuaderno solo expone estas operaciones:

- Inspeccionar metadatos acotados de fuentes.
- Buscar fragmentos del cuaderno con FTS5 y el vector local determinista existente.
- Leer evidencia exacta mediante un identificador estable de fragmento.
- Iniciar, inspeccionar y leer un análisis jerárquico durable sobre la revisión fijada.

Las preguntas dependientes de fuentes deben efectuar una búsqueda real antes de
que el modelo responda. No se exponen herramientas de mutación del Vault, MCP,
cambios de habilidades ni acciones externas. El análisis jerárquico procesa
lotes acotados de evidencia y combina sus resúmenes, en vez de colocar cientos
de fuentes en un único prompt.

Las citas incluyen el Recurso, la revisión, la fuente, el fragmento y el
localizador. Cada afirmación fundamentada del chat se vincula desde su
`chunk_id`, validado por el servidor, a un enlace visible. Los adjuntos utilizan
`gnosi-cite` y el endpoint autorizado de la revisión fijada para abrir el
adjunto, la página o el fragmento exactos incluso después de una actualización;
los enlaces de adjuntos antiguos se actualizan al leerlos para que los cuadernos
existentes no tengan que reindexarse. Las fuentes web enlazan con la URL original
validada.

## Espacios de nombres de conversación

El modo privado por miembro deriva un principal de checkpoint por usuario. El
modo compartido deriva un principal común autorizado y serializa turnos
concurrentes mediante el bloqueo existente del hilo. Los mensajes compartidos incluyen al autor y el historial es
append-only; solo el creador puede vaciarlo. Cambiar de modo no fusiona
historiales: volver a un modo anterior restaura su espacio de nombres.

Eliminar un cuaderno enumera todos los principales derivados registrados y borra
sus hilos de checkpoint antes de
eliminar en cascada índices, revisiones y análisis. Los datos originales del
Vault quedan fuera de este límite.

Las rutas HTTP de cuadernos están estrictamente tipadas y consumen helpers
públicos de checkpoints del dominio Agent en lugar de símbolos privados de la
fachada compatible. La ausencia de Vault activo o almacenamiento de checkpoints
falla explícitamente; el borrado y lectura de conversaciones conserva los mismos
hilos aislados y las respuestas OpenAPI congeladas.

## Contratos HTTP

| Endpoint | Finalidad |
| --- | --- |
| `GET/POST /api/notebooks` | Biblioteca paginada y creación desde identificadores de Recursos |
| `GET/PATCH/DELETE /api/notebooks/{id}` | Detalle, configuración y eliminación de datos derivados |
| `GET /api/notebooks/resources` | Selector paginado alfabético con facetas de tipo, autor y etiquetas de la tabla Referencias |
| `GET/POST /api/notebooks/{id}/sources` | Inspeccionar o añadir Recursos |
| `GET /api/notebooks/{id}/chat-sources` | Opciones autorizadas de fuentes y cuadernos para el contexto de conversación |
| `DELETE /api/notebooks/{id}/sources/{resource_id}` | Excluir inmediatamente un Recurso |
| `POST /api/notebooks/{id}/sources/{resource_id}/refresh` | Reintentar solo un Recurso reutilizando la evidencia de los demás |
| `POST /api/notebooks/{id}/refresh` | Actualización explícita fusionada del cuaderno |
| `POST /api/notebooks/{id}/refresh/cancel` | Cancelar cooperativamente la ingesta activa |
| `GET /api/notebooks/{id}/evidence/{chunk_id}?revision={revision}` | Resolver una cita autorizada dentro de su revisión inmutable |
| `GET /api/notebooks/{id}/conversation` | Conversación canónica del modo activo |
| `POST /api/chat` | Conversación en streaming con contexto de cuaderno autorizado |

El chat del cuaderno ignora los intentos del cliente de elegir la revisión,
el principal de checkpoint o el espacio de nombres de sesión. El servidor deriva
las revisiones, el principal de checkpoint y el espacio de
nombres tras la autorización. Acepta hasta dieciséis cuadernos autorizados,
mantiene el cuaderno de la página como propietario de la conversación y rechaza
contextos que no sean de cuaderno, adjuntos, menciones y sustituciones de
habilidades.

## Comportamiento de la interfaz de usuario

El dominio `frontend/src/features/notebooks/`, estrictamente tipado, gestiona
la biblioteca, los paneles de detalle, los selectores de recursos, el diálogo
de creación, los estilos y sus pruebas. La composición de la aplicación solo
consume su entrada pública `index.ts`. La página y el diálogo de creación
mantienen imports diferidos independientes: abrir uno no carga anticipadamente
el otro. Los componentes internos del dominio utilizan imports locales directos;
los adaptadores HTTP compartidos conservan los contratos canónicos por vault.
Este cambio de responsabilidades no altera las rutas, la selección de fuentes,
las consultas periódicas ni el estado de conversación.

La acción múltiple solo aparece cuando la identidad de la tabla abierta
coincide con la de Referencias; nunca por un nombre o ID fijo. El diálogo
acepta título, visibilidad, modo de conversación y hasta mil identificadores de
Recursos. Los selectores de creación y adición ordenan alfabéticamente todo el
catálogo sin distinguir acentos antes de paginar y ofrecen filtros de tipo, autor y etiquetas
derivados del esquema. Estos metadatos solo sirven para seleccionar y nunca
entran en la evidencia. Las páginas marcadas como plantillas de tabla se
excluyen del selector, de la validación de peticiones y de las instantáneas de
ingesta.

También se excluyen los registros sin adjuntos ni URL HTTP públicas; el
selector indica cuántos se han omitido en lugar de ofrecer una opción
inutilizable.

En escritorio, fuentes, conversación integrada y configuración se muestran
juntas. En móvil se convierten en pestañas. Solo se sondea el cuaderno activo y
visible: un intervalo corto sigue la ingestión mientras hay un trabajo activo
y otro acotado actualiza la conversación colaborativa. Los cuadernos inactivos
no se consultan periódicamente.

El progreso muestra el Recurso actual y permite al creador cancelar la
indexación. Cada Recurso muestra la última comprobación correcta y el motivo acotado del
error; las fuentes fallidas también muestran su propio motivo. El reintento
individual se desactiva mientras hay otra revisión en curso.

Los lectores del workspace ven la conversación canónica en un chat claramente
de solo lectura, sin compositor ni acciones de reintento, edición o rebobinado.
Solo los editores pueden enviar turnos y solo el creador ve la actualización
manual y los demás controles de gestión.

## Comportamiento ante fallos y operaciones

La primera conversación queda bloqueada hasta que una revisión activa completa
contiene una fuente. Los estados son `pending`, `indexing`, `available`,
`stale` y `error`; la actualización manual permite reintentar. Un error
nunca sustituye una revisión completa.

La cancelación es cooperativa: la cola pasa al estado persistente `cancelled`
y el worker lo comprueba antes de
cada Recurso y antes de la activación atómica. La transacción en curso se
revierte y la última revisión completa sigue disponible; si se cancela la
primera ingesta, la conversación queda bloqueada con un error visible hasta que una actualización
termine correctamente.

Los operadores pueden inspeccionar el repositorio SQLite y la cola durable bajo
`LOCAL_DATA`, pero nunca deben moverlos a un vault compartido. El código del backend
se recarga durante el desarrollo nativo, pero los cambios de dependencias requieren
actualizar el entorno fijado por el lock y reiniciar el proceso del backend.
Reinicie su LaunchAgent solo si utiliza esa configuración opcional de macOS.
Las mismas rutas derivadas de la configuración se utilizan en despliegues nativos y Docker.

## Límites de la verificación

Las pruebas cubren exclusión de campos no fuente, reutilización incremental,
retirada inmediata, identidad de citas, aislamiento de ACL, espacios de nombres de
checkpoints, validación de revisiones positivas, herramientas de solo lectura,
filtros del selector y análisis durable. También cubren PDF, URL, OCR,
fragmentos grandes, recuperación de arrendamientos caducados, validación web
condicional y una ingesta real de 300 Recursos. Vitest y Playwright verifican
los permisos de solo lectura, la exclusión de Recursos vacíos, la acción masiva de
la tabla configurada, los selectores, la conversación fundamentada, una cita
navegable y la actualización automática de fuentes. La verificación de una
release exige también un arranque limpio del backend, la compilación del frontend
y el flujo en navegador tanto de escritorio como móvil.

Los límites
actuales son mil Recursos por petición,
doscientas filas de selector por página, cincuenta resultados de recuperación y
lotes de análisis acotados. La configuración y los índices son locales a una
instancia y no se sincronizan entre instalaciones.
