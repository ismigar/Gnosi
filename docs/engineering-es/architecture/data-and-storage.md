---
status: implemented
last_verified: 2026-12-30
source_paths:
  - backend/migrations/alembic/versions/management_0006.py
  - backend/domains/vault/publishing/models.py
  - frontend/src/shared/offline
  - backend/services/plugin_fields.py
  - backend/domains/llm_wiki/brain_fields.py
  - backend/config/paths_config.py
  - backend/data/management_db.py
  - backend/models/management.py
  - backend/api/vault_routes.py
  - backend/services/page_sidecar.py
  - backend/services/reference_table_config.py
  - backend/services/reference_config_migration.py
tests:
  - backend/tests/test_publication_migration.py
  - backend/tests/test_plugin_required_fields.py
  - backend/tests/test_auto_provisioned_migration.py
  - backend/tests/test_e2e_etag_concurrency.py
  - backend/tests/test_page_sidecar.py
  - backend/tests/test_reference_config_migration.py
---

# Datos y almacenamiento

## Configuración bibliográfica

`GNOSI_DATA_DIR/config/references.json` contiene la designación de la tabla
bibliográfica, la desactivación explícita y los ajustes de adjuntos enlazados.
Las copias dentro del código se migran explícitamente con
`scripts/migrate-reference-config.py`, nunca mediante una petición API ni una copia
implícita al arrancar. El migrador conserva el original y los campos desconocidos,
verifica los bytes JSON UTF-8, publica sin sustituir otros archivos y conserva un
diario privado de recuperación. El arranque rechaza configuraciones antiguas no
migradas antes de actualizar bases de datos o iniciar tareas en segundo plano.

## Mapa de propiedad

| Datos | Almacenamiento persistente responsable | Regla de reconstrucción o recuperación |
| --- | --- | --- |
| Contenido de página y frontmatter | Vault Markdown | Hacer copias de seguridad y versionar como archivos ordinarios. |
| Adjuntos y archivos de biblioteca | Vault activo | Preservar referencias relativas o portátiles. |
| Metadatos internos de página | Archivos auxiliares `.gnosi` del vault | Migrar con la página; mantener los campos internos fuera del contenido del usuario. |
| Índices de páginas y wikilinks | Cachés de datos locales | Reconstruir desde el vault; los escaneos parciales no deben reemplazar cachés completas. |
| Usuarios, espacios de trabajo, miembros, accesos al vault, PAT y comparticiones | SQLite de gestión | Hacer copias como estado local de la aplicación; nunca sincronizar la base activa en la nube. |
| Índices de correo, lector, notificaciones, anotaciones y ejecuciones | SQLite local | Según el dominio, recuperar de proveedores o datos de origen cuando sea posible. |
| Tokens OAuth y secretos de integración | Secretos locales o gestor de credenciales del sistema | Reconectar cada máquina si se pierden; no copiarlos a un vault compartido. |
| Puntos de control del agente | Datos locales | Memoria de ejecución de cada instancia, no contenido del vault. |

## Formato del vault

Una página es un archivo Markdown con frontmatter YAML. Los identificadores
estables permiten que enlaces y relaciones sobrevivan a los cambios de título.
Los enlaces visibles usan sintaxis wikilink; los adjuntos y las propiedades de tipo
archivo usan rutas portátiles o metadatos estructurados, no rutas absolutas
específicas de una máquina.

Las vistas de tipo base de datos son proyecciones sobre páginas y registros. No
sustituyen Markdown por un almacén relacional opaco. La capa de servicios del
vault resuelve las definiciones de vistas, esquemas, fórmulas, rollups, relaciones
y estado de presentación.

## Campos obligatorios de los plugins

Los contratos guardan `config.plugin_roles` junto al ID inmutable. Los procesos
resuelven los roles por ID y leen el nombre actual o sus alias históricos.
El servidor rechaza con HTTP 409 la eliminación, sustitución del ID, cambio de
tipo o cambio de destino de una relación obligatoria. Permite renombrar el campo
y conserva sus vínculos al guardar el esquema.

La activación de LLM Wiki recibe el idioma de la interfaz: catalán, inglés,
español o francés. La reconciliación repara ID obsoletos, vincula los campos
existentes, crea los ausentes y completa los catálogos. Conserva los nombres
personalizados. Las opciones necesarias no se pueden eliminar; renombrarlas
actualiza su correspondencia semántica y los registros existentes.

El tipo de idea clasifica Entidad, Concepto, Resumen o Síntesis. La verificación
indica Provisional, Verificado, Por revisar o Refutado, independientemente del
estado del flujo de trabajo. La última revisión registra la revisión del
conocimiento y se distingue de cualquier modificación del archivo. La generación
actualiza tipo, verificación provisional, orden y fecha por ID. La revisión
automática, los índices y la marca de procesamiento usan los mismos ID estables.

## Concurrencia de escritura

El ETag de una página depende de sus bytes e indicadores internos guardados. La sincronización en la nube puede cambiar la fecha sin invalidar el ETag. Al escribir, el cliente envía el ETag esperado. Gnosi rechaza la escritura si ha cambiado el contenido guardado. Con los ETag antiguos basados en la fecha hay que volver a leer la página. Las escrituras atómicas solo sustituyen el archivo cuando la nueva versión está completa.

Cambiar un nombre requiere el índice de wikilinks para actualizar enlaces entrantes.
La operación afecta a la identidad de página, nombre de archivo, registro, archivos
auxiliares e índices de enlaces; debe ejecutarse de forma coordinada.

## Base de datos de gestión

Los modelos SQLAlchemy representan:

```mermaid
erDiagram
    USER ||--o{ MEMBERSHIP : participa
    WORKSPACE ||--o{ MEMBERSHIP : contiene
    WORKSPACE ||--o{ VAULT : registra
    VAULT ||--o{ VAULT_ACCESS : concede
    USER ||--o{ VAULT_ACCESS : recibe
    USER ||--o{ API_TOKEN : posee
    USER ||--o{ SHARE_LINK : crea
```

Todos los modelos de gestión heredan de una misma `DeclarativeBase` tipada de
SQLAlchemy. Las factorías de motor y sesión se inicializan atómicamente y devuelven
tipos concretos `Engine` y `Session`. Los metadatos y nombres de tabla siguen siendo
la referencia de Alembic y de las instalaciones SQLite existentes.

Antes de iniciar trabajadores, el coordinador de esquemas localiza la base de
gestión, cada vault dinámico y los almacenes auxiliares persistentes de Gnosi.
Líneas de revisiones Alembic independientes reconocen huellas estructurales 2.x
revisadas, crean copias verificadas y aplican migraciones hacia delante. Los esquemas
desconocidos o divergentes provocan una parada sin aplicar una migración de esquema. Las cachés
derivadas y las bases de datos externas quedan fuera de estas migraciones.

Durante el arranque, las bases de datos propias existentes se abren con acceso de lectura y escritura bajo el bloqueo de migración para que SQLite pueda revertir una transacción interrumpida antes de inspeccionar el esquema confirmado. Esta recuperación nativa conserva los datos confirmados y no autoriza migraciones de esquemas desconocidos. Las auditorías mantienen conexiones de solo lectura y dejan intacto cualquier diario de reversión pendiente.

Los archivos `academic_index.sqlite3` delimitados pertenecen a la familia
`literature_index`. Los registros OAI y `oai_sync_state` son duraderos; la tabla
virtual FTS se puede reconstruir, pero permanece en la misma migración revisada
porque sus identificadores de fila se mantienen sincronizados con los registros
duraderos. Las conexiones en tiempo de ejecución solo establecen pragmas
operativos de SQLite y nunca ejecutan DDL de esquema.

Solo se guardan los hashes de los PAT y un prefijo reconocible. Los tokens de
compartición pública son identificadores opacos; sus filas conservan el creador,
el vault, los permisos, la caducidad y el estado de revocación.

## Evidencia bibliográfica

Las revisiones de literatura guardan copias de los estudios y celdas de evidencia en el vault. Cada columna personalizada tiene un identificador estable independiente de su nombre. Al guardar una celda, Gnosi comprueba la cita literal en el resumen capturado, el cuerpo del artículo accesible en Europe PMC con una licencia compatible o un fragmento de un cuaderno accesible. La revisión de cada fragmento de cuaderno queda fijada. Los cuerpos de los artículos se guardan en un archivo gestionado por el servidor e identificado por la revisión, el candidato y el identificador de PubMed Central.

La revisión profunda conserva las consultas y los informes como actividades de la revisión. Si OpenAlex o Semantic Scholar forma parte de las fuentes elegidas, sigue las citas en ambas direcciones desde un máximo de tres trabajos y registra las consultas al proveedor. Fusiona los resultados antes de filtrar y excluye las retractaciones conocidas antes de analizarlos. El mapa usa identificadores académicos públicos y distingue las citas directas de la similitud. La importación Zotero RDF guarda las rutas de colecciones y subcolecciones de cada referencia. Consensus y Connected Papers son proveedores opcionales con claves propias. Cada ampliación explícita del presupuesto de lectura registra un identificador de operación para que repetir la misma solicitud no vuelva a subir el límite. Con OpenAlex, Gnosi solicita los trabajos citantes en orden descendente de fecha de publicación. La respuesta del mapa conserva los avisos de posibles duplicados, con el otro registro y la similitud entre los títulos.

## Presupuestos de lectura

Al ampliar el presupuesto acumulativo de un libro se conserva el saldo sin utilizar. Del total autorizado se restan el gasto y las reservas pendientes de todas las tareas del libro. Las autorizaciones anteriores mantienen un límite independiente para el suplemento.

Al reintentar, solo se acepta un importe superior al límite exacto si la diferencia es inferior a un centavo de dólar y ambos importes se redondean al mismo centavo (medio centavo se redondea hacia arriba). El registro limita el importe al máximo exacto. La tarea conserva el saldo del momento del rechazo y el diálogo muestra la estimación actual.

## Aislamiento de datos locales

`GNOSI_DATA_DIR` apunta a la raíz de cada instancia. El resolutor de rutas crea
directorios de caché, sistema, puntos de control, registros, audio, salidas, copias
de seguridad y secretos. Docker utiliza `/data`; los valores nativos siguen la
convención de datos de aplicación del sistema operativo. `GNOSI_LOCAL_DATA` sigue
siendo un alias obsoleto admitido durante la serie 3.x.

Los archivos SQLite no deben situarse en OneDrive, iCloud Drive, Dropbox ni otra
capa de sincronización de archivos. Esta sincronización no ofrece los bloqueos
que necesita SQLite y puede corromper la base o crear versiones divergentes.

## Vaults con archivos en la nube

Los adaptadores separan el comportamiento ordinario del sistema de archivos de la
descarga local bajo demanda y la disponibilidad. Las lecturas gestionan errores
transitorios por archivo y continúan cuando una respuesta parcial es útil. Un
escaneo parcial se marca y nunca se guarda como caché completa. En macOS, la
descarga bajo demanda usa una acción de la sesión gráfica porque un LaunchAgent
puede recibir `EDEADLK` al acceder a contenido disponible solo en línea.
OneDrive, iCloud Drive, Google Drive, Nextcloud y Dropbox tienen adaptadores y
prefijos de configuración independientes. Un servicio desconocido montado bajo
`~/Library/CloudStorage` usa el adaptador genérico `fileprovider`. Las carpetas
montadas ordinarias o totalmente sincronizadas usan el sistema de archivos local.

## Propiedad de la configuración

La configuración combina recursivamente los parámetros base con los del usuario o
del vault activo en `.gnosi/params.yaml`. El entorno tiene prioridad sobre las rutas
de despliegue y algunos comportamientos de arranque. Las credenciales son referencias
al gestor local de secretos, no valores en bruto dentro de la configuración del vault.

Las variables del proceso tienen prioridad sobre el `.env` local de Gnosi. El
archivo compartido solo se carga si `GNOSI_SHARED_ENV_FILE` lo indica explícitamente
y es de solo lectura para la app. Las credenciales gestionadas por la interfaz van
al gestor del sistema, con alternativa cifrada bajo `GNOSI_DATA_DIR/secrets`.

## Instantáneas publicadas y copias cifradas sin conexión

La revisión de gestión `mgmt_0006` añade `publication_previews`, `publication_sites` y `publication_revisions` mediante el proceso de migración protegido. Las tablas anteriores y las huellas históricas revisadas se conservan. Las vistas previas caducan; una revisión confirmada guarda su instantánea Markdown pública, independiente de los cambios posteriores del origen. La propiedad incluye cuenta, espacio de trabajo y Vault. La revocación impide nuevas lecturas del servidor; no puede retirar copias ya descargadas por un visitante.

El complemento sin conexión guarda una colección cifrada con contraseña por perfil de navegador en IndexedDB. Incluye notas de texto seleccionadas y estado de versiones y conflictos. Cada guardado utiliza cifrado autenticado con un IV nuevo y comprobación atómica de versión local. Claves y datos descifrados permanecen en memoria hasta el bloqueo. Perder la contraseña o borrar los datos del navegador puede hacer perder cambios no sincronizados; la colección no es una copia de seguridad ni cifrado de extremo a extremo del servidor.
