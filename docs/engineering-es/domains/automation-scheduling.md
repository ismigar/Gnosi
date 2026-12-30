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
# Automatización y programación

## Responsabilidad

El planificador ejecuta las tareas periódicas y puntuales configuradas, conserva
el historial, expone el estado operativo y coordina trabajos de sincronización,
publicación, ingestión, mantenimiento y actualización de la planificación.

La funcionalidad de automatizaciones contiene la pantalla del planificador y
la conversión de intervalos. El centro de control contiene el panel operativo,
historial, miembros y diálogos de directivas. Las rutas se cargan bajo demanda;
los adaptadores compartidos preservan identificadores, unidades, permisos y
payloads. Mover una pantalla no habilita tareas ni inicia trabajos.

Los metadatos, el estado persistido y la frontera opcional de notificaciones
tienen contratos estrictamente tipados en módulos específicos. El gestor valida las definiciones heredadas antes de
construir tareas de ejecución y respeta el límite de tamaño del código.

## Modelo de tarea

Cada definición tiene identidad estable, estado habilitado, programación,
operación, configuración y política de ejecución. El historial registra inicio,
finalización, estado, mensaje y duración. Las definiciones se alinean con las
conexiones antes de ejecutarse para evitar integraciones eliminadas o equivocadas.

## Flujo de ejecución

```mermaid
sequenceDiagram
    participant Clock as Reloj del planificador
    participant Manager as Gestor de tareas
    participant History as Historial de ejecuciones
    participant Job as Tarea o habilidad del dominio
    Clock->>Manager: Llega la hora de la tarea
    Manager->>Manager: Comprueba la activación y la política de solapamiento
    Manager->>History: Registra el intento en curso
    Manager->>Job: Ejecuta con un contexto aislado
    Job-->>Manager: Resultado o error controlado
    Manager->>History: Guarda el estado, el mensaje y la duración
```

Las operaciones deben ser idempotentes cuando puedan repetirse. El gestor
controla solapamientos según la política de tarea y utiliza contextos nuevos de
base de datos o proveedor. Tras un reinicio, reconcilia la configuración persistida.

El arranque nativo activa el planificador por defecto. Las pruebas deterministas
y los diagnósticos con datos locales pueden establecer `GNOSI_DISABLE_SCHEDULER=1`
para comprobar API e interfaz sin ejecutar integraciones pendientes. Este
interruptor no modifica la configuración guardada.

El gestor conserva ciclo de vida, persistencia, solapamientos e historial;
`task_handlers.py` contiene el despacho y las operaciones grandes, incluido el
mantenimiento acotado. Así, su ejecución es reutilizable y estrictamente tipada,
sin acoplarla al ciclo de vida del hilo del planificador.

Las notificaciones operativas y de usuario se despachan mediante una frontera de
plataforma independiente del proveedor (`backend/platform/notifications.py`) con
preferencias por dispositivo, horario silencioso, interruptores por categoría y
deduplicación (`notification_settings.py`), más un flujo Server-Sent Events por
espacio de trabajo (`GET /api/system/notifications/events`,
`backend/domains/system/notification_routes.py`, revisión de esquema `mgmt_0008`).
La persistencia en base de datos y Markdown por dispositivo sigue disponible en
todos los hosts; en Electron Desktop, el proceso principal
(`desktop/native-notifications.js`) se suscribe directamente al flujo SSE local
para entregar notificaciones nativas en macOS, Windows (`AppUserModelId`) y Linux
con navegación directa al hacer clic y retención opcional en la bandeja del
sistema de Windows/Linux (`tray_on_close`), mientras que las sesiones de
navegador usan la campana de notificaciones de la barra lateral con respaldo
opcional de notificaciones web. `task_reminders` explora páginas indexadas del
Vault con metadatos de vencimiento o recordatorio junto con `meeting_reminders`,
alertas localizadas de finalización o error del planificador, turnos o
aprobaciones largas del agente IA y alertas opcionales de correo IMAP IDLE. Los
logs Markdown viven bajo `GNOSI_DATA_DIR`, nunca dentro de un Vault sincronizado
en la nube, y el fallo de un canal no bloquea los demás. La antigua ruta de la
habilidad de notificaciones es una fachada de compatibilidad.

## Sincronización académica y actualización de revisiones

`academic_repository_sync` es un trabajo persistente y reanudable para índices
OAI locales. Conserva cursor, recuentos, error, cancelación y última sincronización
correcta fuera de la petición. Un administrador inicia la primera recolección;
después, la tarea incremental diaria continúa desde el último punto completo y
aplica las marcas de eliminación OAI.

Las estrategias guardadas pueden programar `academic_review_update`. Cada
ejecución reproduce la estrategia versionada, registra actividad y errores
parciales por fuente y añade solo candidatos con una identidad nueva para esa
revisión. La próxima ejecución se guarda con la configuración de la revisión.

La cola abre SQLite en el directorio local `LOCAL_DATA` del dispositivo aunque
la configuración del Vault esté pendiente de descarga. Los adaptadores validan los payloads antes del despacho y
rechazan registros sin función ejecutable. La sincronización de contactos pasa
explícitamente base de datos, workspace e integración para evitar confundir
argumentos.

Los trabajos académicos resuelven el Vault activo antes de acceder a literatura.
Sin Vault, registran una omisión estructurada como resultado correcto, con cero trabajos en vez de
construir `Path(None)`. La recuperación de la cola del Reader comprueba que
existe el documento del trabajo gestionado por el proveedor antes de reclamarlo;
los registros huérfanos se rechazan una sola vez y nunca crean hilos destinados a fallar.

## Automatizaciones del Vault

Las reglas combinan desencadenantes, condiciones y acciones. Las fórmulas y
rollups se evalúan de forma determinista, no como código arbitrario. Las acciones
externas o destructivas conservan los mismos límites de autorización y
confirmación que las interactivas.

## Trabajo autónomo de calidad

Los ciclos de mantenimiento y calidad son tareas operativas acotadas. Pueden diagnosticar, generar informes o aplicar cambios
dentro de su ámbito. La programación no amplía los permisos sobre archivos,
secretos, Git o publicaciones.

## Límite del mantenimiento por dispositivo

`system_maintenance` vacía la caché en memoria de la aplicación y trunca únicamente
el archivo ordinario `logs/gnosi.log`, con un solo enlace físico, bajo el
`GNOSI_DATA_DIR` canónico, solo si es el `LOG_FILE` configurado.
Conserva el inodo para que el logger siga escribiendo.
Ni los directorios ni el archivo pueden ser enlaces simbólicos. Si la ruta no es
válida o la plataforma no ofrece operaciones seguras relativas a un directorio,
omite la limpieza de disco.

No limpia código fuente, bytecode, logs configurados en otras ubicaciones,
buzones privados del workspace, bases de datos, secretos, documentos del Vault
ni carpetas sincronizadas. Los contadores heredados de buzón, temporales y
bytecode se conservan con valor cero. Retirar checkouts antiguos es una operación
separada y revisada del workspace, no una tarea programada de la aplicación.

## Generación diaria de audio

El servicio de pódcast del Reader selecciona modelo e idioma con contratos
tipados, limita los trabajadores TTS por frase y sustituye el MP3 atómicamente.
Captura el Vault seleccionado antes de comenzar y rechaza el inicio sin Vault activo,
para impedir que la salida acabe en una ruta local ambigua.

El planificador, **Ejecutar ahora** y el Reader comparten un episodio diario
por Vault y ámbito autorizado. Gnosi guarda en el dispositivo el episodio y el
límite de la ventana de noticias de 24 horas antes de cargar los archivos de la
nube. Si falta un archivo, el episodio queda en espera. El planificador busca
trabajos recuperables al arrancar y en cada ciclo. El panel y el Reader pueden
mostrar el archivo, el proveedor, el motivo y la hora del siguiente intento.

Al reanudar el episodio se aprovechan las entradas, los resúmenes parciales,
el guion y la grabación ya guardados. Antes de publicar el MP3 fechado, Gnosi
registra la intención de publicación y la huella del contenido. Si se reinicia
tras el cambio de nombre, verifica el MP3 y completa el mismo episodio.

## Invariantes

- Las tareas deshabilitadas o inválidas no se ejecutan.
- Cada ejecución tiene un resultado persistente en el historial.
- Los reintentos no duplican efectos externos sin una estrategia de idempotencia.
- Eliminar o reasignar conexiones actualiza las programaciones dependientes.
- Las zonas horarias tienen semántica explícita.
- Las excepciones no interrumpen el bucle del planificador.
- Los trabajos no reutilizan sesiones de base de datos de una petición.
- Cancelar una recolección OAI conserva el cursor para reanudarla.
- Repetir una revisión no duplica resultados ya identificados.

## Verificación

Compruebe la resistencia de la configuración a fallos, la coherencia de las conexiones,
las tareas de planificación, el historial, los solapamientos, las zonas
horarias, reintentos, reanudación y cancelación OAI, marcas de eliminación,
detección de nuevos resultados y confinamiento del mantenimiento. Ejecute también
las pruebas de automatización de Playwright y una integración representativa de
principio a fin con datos sintéticos o una cuenta de pruebas.

## Centro de actividad unificado

El panel contiene programaciones, historial de ejecuciones y aprobaciones pendientes.
Distingue las automatizaciones personales de habilidades de los servicios de
mantenimiento e integración del sistema. Configuración conserva modelos, agentes,
habilidades y herramientas; las antiguas pestañas de operaciones redirigen al panel.
La ruta independiente del planificador redirige a las programaciones del sistema.

Las programaciones personales admiten intervalos, horas locales diarias y días de
la semana seleccionados, con zona horaria IANA explícita. Una hora inexistente en
primavera se desplaza según el salto horario; una hora ambigua en otoño se ejecuta
solo en su primera ocurrencia. Editar otros campos conserva la siguiente ejecución.
La migración aditiva `automations_0002` mantiene los intervalos existentes y añade
una respuesta final de tamaño limitado al historial.

El historial relaciona definiciones y ejecuciones dentro del Vault, espacio y usuario
actuales. La paginación y el límite de los filtros a las páginas cargadas son visibles.
El historial del sistema, los trabajos de fondo y las ejecuciones personales tienen
orígenes distintos. El distribuidor interno se oculta hasta activar la actividad
técnica. Los detalles traducen mensajes genéricos sin afirmar que se ha realizado
trabajo cuando el registro no lo confirma. El enlace de programación abre el servicio
concreto; las referencias y mensajes originales se pueden desplegar y copiar, con
etiquetas explicativas. Los errores se distinguen de resultados vacíos. Eliminar una
automatización conserva las filas guardadas pero las excluye de esta consulta personal
conjunta; es un historial operativo, no un archivo permanente de auditoría.

### Entrega de notificaciones nativas en macOS

Electron realiza el primer intento. Si el sistema indica que la entrega ha fallado, el puente de escritorio lo intenta una sola vez por una vía alternativa de macOS. Pasa el texto como argumentos, respeta el modo silencioso y conserva la notificación original en el registro de Gnosi. La vía alternativa no permite abrir el elemento directamente. El servidor sigue enviando las notificaciones dentro del espacio de trabajo correspondiente.
