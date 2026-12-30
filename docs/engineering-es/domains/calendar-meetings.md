---
status: implemented
last_verified: 2026-12-30
source_paths:
  - backend/api/booking_routes.py
  - backend/domains/booking
  - backend/models/booking.py
  - frontend/src/features/booking
  - frontend/src/shared/api/booking.ts
  - backend/api/calendar_routes.py
  - backend/domains/calendar/geocoding.py
  - backend/api/meeting_routes.py
  - backend/models/calendar.py
  - backend/services/google_calendar_service.py
  - backend/services/hybrid_calendar_service.py
  - backend/services/meeting_reminders.py
  - frontend/src/features/calendar
  - frontend/src/features/meetings
tests:
  - backend/tests/test_booking_availability.py
  - backend/tests/test_booking_local_recurrence.py
  - backend/tests/test_booking_reservations.py
  - frontend/src/features/booking/BookingPage.test.tsx
  - frontend/src/features/booking/bookingModel.test.ts
  - frontend/src/shared/api/booking.test.ts
  - frontend/src/features/meetings/MeetingControls.test.tsx
  - frontend/src/features/meetings/public-entry.test.ts
  - frontend/src/features/calendar/page/CalendarPage.test.tsx
  - frontend/src/features/calendar/public-entry.test.ts
  - backend/tests/test_calendar_geocoding_domain.py
  - backend/tests/test_hybrid_calendar_service.py
  - backend/tests/test_calendar_path_containment.py
  - backend/tests/test_google_calendar_event_updates.py
  - backend/tests/test_meeting_reminders_race.py
  - tests/e2e/tests/e2e/calendar.spec.ts
---

# Calendario y reuniones

## Responsabilidad

Calendario agrega los eventos locales del vault y los de las cuentas conectadas de Google Calendar y CalDAV. Permite seleccionar calendarios, crear, leer, actualizar y eliminar eventos, enviar invitaciones, responder a ellas (RSVP), consultar disponibilidad, geocodificar, gestionar recordatorios y eventos ocultos, exportar ICS, grabar reuniones, transcribirlas y generar notas con IA.

El frontend `features/calendar/`, estrictamente tipado, gestiona la página de
calendario, la selección de fuentes, la búsqueda, la coordinación de recurrencias
y los diálogos de la página. Su entrada pública conserva el límite original de
carga diferida. Los componentes de renderizado del calendario que también consumen
Vault y Mail siguen compartidos fuera de la feature de ruta; no cambian los
adaptadores de proveedores, los observadores de recordatorios ni los payloads de eventos.

`features/meetings/` gestiona la grabadora flotante, su controlador de captura y
subida, y la presentación de recordatorios. Su entrada pública difiere de forma
independiente los módulos de grabación y recordatorios. El shell los monta con
los mismos controles de plugins; el traslado no cambia los permisos de grabación,
las consultas periódicas, la navegación ni los payloads.

La frontera HTTP está tipada estrictamente y conserva el contrato de respuesta
existente. La normalización de etiquetas de Photon, el rechazo de URL, la
validación de resultados y la deduplicación pertenecen al dominio de
geocodificación de Calendar, no al módulo de rutas; los payloads de proveedores
se validan en esa frontera de adaptación.

El servicio híbrido de proveedores está estrictamente tipado y mantiene Google
como un adaptador junto al CalDAV genérico. La detección de cuentas CalDAV admite
Nextcloud, iCloud, Fastmail, Radicale y servidores compatibles mediante URL
configuradas, sin comportamiento ligado al proveedor de almacenamiento.

La ruta híbrida consulta directamente a los proveedores externos. Abrir el
calendario no inicia un segundo espejo del proveedor hacia el vault, por lo que
los refrescos del índice de páginas no pueden duplicar ni retrasar las lecturas
de Google y CalDAV. El Markdown existente bajo `Calendar/External` sigue siendo
datos del usuario y esta transición nunca lo elimina, pero el entorno web ya no
actualiza ese espejo heredado.

## Agregación de eventos

Al pasar el cursor sobre una cita de un calendario conectado, se muestran el título, la hora y los detalles disponibles del evento, incluso cuando se puede editar. Las páginas locales del vault tienen una vista previa de página.

Cada calendario se puede ocultar por separado. Las opciones elegidas se conservan al volver a abrir la página y tienen prioridad sobre la visibilidad heredada de la cuenta cuando se descubren más calendarios.

La capa de rutas resuelve el contexto del workspace y las integraciones seleccionadas, y normaliza los eventos de proveedores y los eventos Markdown locales en una respuesta común. Los identificadores de proveedor conservan su cuenta y calendario de origen; un identificador aislado no garantiza la unicidad global necesaria para modificar un evento.

Los eventos ocultos se registran en una capa local superpuesta. Ocultar un evento no lo elimina del proveedor. Volver a mostrarlo elimina esa marca local, de modo que la siguiente agregación lo incluya de nuevo.

## Flujo de mutación

```mermaid
sequenceDiagram
    participant UI as Interfaz del calendario
    participant API as Rutas de calendario
    participant Resolver as Selección de la integración
    participant Provider as Google o CalDAV
    participant Vault as Página de la cita local
    UI->>API: Crea, modifica, elimina, responde o invita
    API->>Resolver: Identifica la cuenta y comprueba los permisos de edición
    alt Cita externa
        Resolver->>Provider: Operación específica del proveedor
        Provider-->>API: Cita normalizada o error
    else Cita del Vault
        Resolver->>Vault: Operación Markdown dentro del Vault
        Vault-->>API: Cita local actualizada
    end
    API-->>UI: Respuesta unificada
```

## Recordatorios y notas de reunión

Los ajustes de recordatorios determinan la antelación y el comportamiento. La recopilación combina los próximos eventos y deduplica las peticiones concurrentes para evitar recordatorios duplicados. El observador del frontend muestra los recordatorios activos y permite ir al calendario o descartarlos.

La persistencia de recordatorios restringe su estado JSON a ajustes explícitos,
claves de notificaciones ya emitidas y objetos de recordatorios activos. El
análisis temporal acepta valores de proveedores en un único límite, las etiquetas
de asistentes se normalizan a cadenas y la salida de IA se convierte antes de
almacenarse. El bloqueo de todo el ciclo y la fusión con el estado recién leído
siguen resolviendo las condiciones de carrera entre planificador y API.

La grabación de reuniones sube audio de tamaño acotado a un flujo de trabajo en segundo plano. Las consultas periódicas de estado distinguen grabación, transcripción, resumen, creación de notas, finalización y fallo. Las notas generadas se escriben mediante operaciones seguras del vault y conservan el contexto del evento y de la fuente. El servicio en segundo plano normaliza el resultado de la ruta heredada del vault a un mapeo concreto antes de leer el identificador de la página creada; los handlers dinámicos de compatibilidad no atraviesan el límite tipado del trabajo. Las respuestas de grabación y consulta de estado pasan por modelos Pydantic específicos, pero siguen devolviendo los mismos diccionarios directamente indexables que utilizan los llamadores existentes.

## Invariantes

- La identidad del evento del proveedor incluye el contexto de cuenta y calendario.
- Las escrituras de calendario requieren un contexto con permisos de editor.
- Los eventos locales identificados por ruta permanecen dentro del vault activo.
- La ocultación es local y reversible; la eliminación utiliza el proveedor autoritativo.
- Los recordatorios resisten condiciones de carrera y no se duplican para el mismo evento y ventana temporal.
- La ausencia de proveedores de transcripción o IA hace fallar el trabajo de la reunión, no el calendario.
- La salida del ICS utiliza zonas horarias normalizadas y no expone credenciales privadas.

## Enfoque de verificación

Pruebe el confinamiento de rutas locales, la normalización de eventos, las recurrencias, los eventos ocultos, las condiciones de carrera de recordatorios, la selección de cuentas, las zonas horarias y los flujos de creación, edición y eliminación con Playwright. La QA de reuniones debe grabar o subir un archivo de prueba, observar el estado en segundo plano y verificar la página resultante del vault.

## Escrituras CalDAV condicionales, videollamadas y reservas

Las escrituras privadas conservan el proveedor explícito al crear, actualizar con PATCH y eliminar con DELETE. Si varias cuentas comparten correo, esta indicación selecciona la cuenta correcta; los proveedores no admitidos se rechazan antes de acceder a ellos. DELETE acepta el parámetro de consulta opcional `provider`, que los clientes existentes pueden omitir. Los nombres de calendario son etiquetas; los destinos de escritura utilizan los identificadores de proveedor, cuenta y calendario.

`domains/calendar/provider_operations.py` resuelve el proveedor de la cuenta configurada. CalDAV utiliza descubrimiento y URL de recursos confinados, PUT/DELETE condicionales y el ETag anterior. El frontend conserva el ETag devuelto para el siguiente guardado. Un recurso modificado devuelve un conflicto. Las series recurrentes CalDAV no se pueden modificar. Los eventos nuevos con hora utilizan instantes UTC para enviar datos completos sin depender de la extensión de zonas horarias por referencia del servidor; las actualizaciones conservan la representación de las fechas existentes. `conference_links.py` normaliza el enlace de vídeo a `join_url`; el inspector solo abre HTTP(S), sin credenciales ni referente.

El texto no modificado conserva los espacios y todos los parámetros de la propiedad. Al editarlo, se conservan los parámetros de idioma y de extensión, pero se retira ALTREP porque su representación alternativa puede describir el valor anterior.

`domains/booking/` agrega los intervalos ocupados de los calendarios seleccionados, incluidos los locales, y aplica zona horaria, semana laboral, duración, márgenes, antelación y horizonte. Los errores del proveedor cierran la disponibilidad. La consulta alternativa CalDAV conserva la distinción entre días nominales y horas transcurridas, y bloquea las recurrencias no compatibles, incluidas las horas locales inexistentes que no puede resolver con garantías. El destino debe estar seleccionado. Las credenciales externas son globales de la instalación, por lo que estas reservas se limitan al propietario del espacio personal.

La recurrencia local omite las horas inexistentes antes de aplicar COUNT; las instancias reales excluidas siguen consumiendo el recuento. Las citas con hora conservan la duración transcurrida y las de todo el día conservan días nominales. La expansión con recuento finito se valida desde la primera instancia, con un límite de 3.000 instancias evaluadas; los intervalos inválidos y las expansiones no compatibles cierran la disponibilidad.

El acceso anónimo se limita a GET `/api/booking/public/{token}`, GET `/slots` y POST `/reservations` bajo ese enlace. La gestión privada está en `/api/booking/links` y la consulta agregada en `/api/booking/availability`. Una reserva persistente en SQLite serializa las franjas de los enlaces del mismo propietario y de propietarios distintos que consultan el mismo vault o calendario externo antes de crear el evento. Los calendarios de propietarios sin recursos compartidos no se bloquean entre sí. Los reintentos no repiten una escritura incierta: la petición pendiente bloquea la franja y es visible al propietario. Los cambios simultáneos desde otros clientes de calendario no pueden participar en la misma transacción.

La lectura selecciona los metadatos de la cuenta sin desbloquear credenciales. La autenticación permanece dentro del adaptador del proveedor seleccionado, y se conserva la selección de proveedor, cuenta y calendario cuando las cuentas comparten una dirección de correo.

## Recordatorios y desplazamiento de las citas

Las citas nuevas de Gnosi tienen avisos 120 y 10 minutos antes. En Configuración →
Cuentas → Calendario se pueden cambiar o desactivar sin modificar citas existentes.
Cada cita admite de cero a cinco avisos. Google utiliza notificaciones emergentes,
CalDAV alarmas visuales y Vault avisa desde Gnosi mientras el planificador está
activo. Las citas de Google existentes conservan los valores del calendario hasta
que se editan sus recordatorios.

Vault y Google pueden guardar duraciones distintas antes y después de la cita.
El valor antiguo de Vault se conserva como tiempo de ida. Las citas nuevas de
Google no recurrentes con horario reservan hasta dos bloques privados y ocupados
si se indica la duración del trayecto. Google muestra los bloques sin invitados,
avisos ni detalles; Gnosi muestra una sola cita. Los cambios y eliminaciones
desde Gnosi actualizan o retiran los bloques. No se añaden bloques automáticos
a citas antiguas, recurrentes ni de día completo.
