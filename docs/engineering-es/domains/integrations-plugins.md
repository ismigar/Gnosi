---
status: implemented
last_verified: 2026-12-30
source_paths:
  - backend/domains/sites/transport_settings.py
  - backend/domains/sites
  - frontend/src/features/websites
  - frontend/src/shared/api/sites.ts
  - extensions/web-publishing
  - extensions/marketplace/build_vault_templates.py
  - extensions/marketplace/catalog_content.py
  - extensions/marketplace/reviewed_templates.py
  - frontend/src/features/vault-management/VaultTemplateMarketplace.tsx
  - frontend/src/features/vault-management/VaultTemplatePrivacyPreview.tsx
  - backend/api/integrations_routes.py
  - backend/api/google_auth_routes.py
  - backend/services/auth_public_surface.py
  - desktop/google-sign-in.js
  - desktop/main.js
  - frontend/src/shared/api/google-auth.ts
  - frontend/src/features/settings/global-settings/AccountProviderChoices.tsx
  - frontend/src/features/settings/global-settings/accountProviders.ts
  - frontend/src/features/settings/global-settings/DavAccountForm.tsx
  - backend/api/microsoft_auth_routes.py
  - backend/api/notion_routes.py
  - backend/api/notion_oauth_routes.py
  - backend/api/vault_routes.py
  - backend/domains/vault/pages/runtime.py
  - backend/domains/vault/registry/state.py
  - backend/domains/notion
  - backend/domains/configuration/api/plugin_lifecycle.py
  - backend/domains/configuration/api/plugin_models.py
  - backend/domains/configuration/api/plugins.py
  - backend/domains/configuration/plugin_state.py
  - backend/domains/plugins
  - backend/services/integration_manager.py
  - backend/services/google_contacts_service.py
  - backend/services/plugin_system.py
  - backend/services/builtin_plugins.py
  - backend/services/plugin_access.py
  - backend/app/lifespan.py
  - backend/domains/calendar/google.py
  - backend/domains/mail/sync/idle.py
  - backend/scheduler/manager.py
  - backend/domains/vault/tables/rules/automations.py
  - backend/api/share_routes.py
  - backend/api/public_routes.py
  - frontend/src/app/routes.tsx
  - frontend/src/app/App.tsx
  - backend/services/plugin_catalog.py
  - backend/services/plugin_signing.py
  - backend/services/plugin_sandbox.py
  - backend/services/plugin_dispatcher.py
  - backend/services/marketplace_http.py
  - backend/services/marketplace_submission.py
  - backend/services/web_clipper.py
  - backend/services/notion_clone.py
  - backend/services/notion_importer.py
  - backend/services/notion_view_recreator.py
  - extensions/examples
  - frontend/src/shared/plugins
  - extensions/mcp
  - extensions/office
  - frontend/src/features/plugin-management
  - frontend/src/features/notion-import
tests:
  - backend/tests/test_sites_url_import.py
  - backend/tests/test_sites_public_http.py
  - backend/tests/test_sites_ssh_transport.py
  - backend/tests/test_sites_generic_configuration.py
  - backend/tests/test_sites_generic_rendering.py
  - backend/tests/test_sites_contact_retry.py
  - frontend/src/features/websites/CreateSiteDialog.test.tsx
  - frontend/src/features/websites/ConnectionAuthentication.test.tsx
  - backend/tests/test_site_management.py
  - frontend/src/shared/api/sites.test.ts
  - frontend/src/features/websites/WebsitesManagement.test.tsx
  - tests/e2e/tests/critical/websites-management.spec.ts
  - backend/tests/test_drupal_retirement.py
  - backend/tests/test_sites.py
  - backend/tests/test_sites_newsletter.py
  - backend/tests/test_sites_pangea_read_recovery.py
  - frontend/src/features/websites/WebsitesPage.test.tsx
  - frontend/src/features/websites/WebsiteAppearance.test.tsx
  - extensions/marketplace/test_reviewed_templates.py
  - frontend/src/features/vault-management/VaultTemplateMarketplace.test.tsx
  - backend/tests/test_integration_secret_storage.py
  - backend/tests/test_google_auth_routes.py
  - desktop/google-sign-in.test.js
  - frontend/src/shared/api/google-auth.test.ts
  - frontend/src/features/settings/global-settings/AccountProviderChoices.test.tsx
  - frontend/src/features/settings/global-settings/settingsController.test.tsx
  - backend/tests/test_microsoft_auth_routes.py
  - backend/tests/test_google_contacts_service.py
  - backend/tests/test_keychain_manager.py
  - backend/tests/test_configuration_plugins_facade.py
  - backend/tests/test_configuration_plugins_route_contract.py
  - backend/tests/test_plugin_domain_contract.py
  - backend/tests/test_builtin_plugins.py
  - backend/tests/test_optional_runtime_boundaries.py
  - backend/tests/test_google_calendar_event_updates.py
  - backend/tests/test_vault_runtime_calendar_contract.py
  - backend/tests/test_app_lifespan.py
  - backend/tests/test_app_async_boundaries.py
  - backend/tests/test_agent_factory_facade.py
  - backend/tests/test_plugin_system.py
  - backend/tests/test_plugin_sandbox.py
  - backend/tests/test_plugin_network_guard.py
  - backend/tests/test_plugin_signing.py
  - backend/tests/test_mcp_tool_contributions.py
  - backend/tests/test_web_clipper.py
  - backend/tests/test_notion_clone.py
  - backend/tests/test_notion_domain_facades.py
  - backend/tests/test_notion_oauth_routes.py
  - backend/tests/test_notion_importer.py
  - backend/tests/test_notion_view_recreator.py
  - backend/tests/test_openapi_contract.py
  - frontend/src/shared/plugins/host.test.ts
  - frontend/src/shared/plugins/registry.test.ts
  - extensions/office/libreoffice-cite/tests
---

# Integraciones y complementos

## Responsabilidad

Las integraciones conectan cuentas de usuario y sistemas externos. Los complementos extienden Gnosi con contribuciones declarativas y comportamiento ejecutable limitado. Los servidores MCP aportan herramientas de agente a través de un límite de protocolo separado.

La frontera HTTP de integraciones está tipada estrictamente sin cambiar los
payloads públicos. Las pruebas de conexión Mail y DAV validan las credenciales
de texto obligatorias antes de abrir sockets. Las URL DAV pueden apuntar a
redes privadas autoalojadas como Nextcloud, pero se bloquean loopback,
link-local, multicast, direcciones reservadas y no especificadas.

## Selección del proveedor de la cuenta

La configuración reconoce los dominios exactos conocidos de Google, Microsoft,
iCloud, Yahoo y AOL en cuanto se introduce una dirección completa, ignorando los
espacios exteriores y las mayúsculas del dominio. Los dominios conocidos muestran
solo el botón para continuar con su proveedor y no preguntan si la cuenta es de
Google. Los dominios desconocidos mantienen la selección explícita y la
configuración manual, incluidas las cuentas de Google Workspace. La detección no
inicia la autenticación ni modifica servidores: continuar requiere una acción
explícita. El icono y el texto de cada botón quedan centrados juntos como un único
grupo, también en traducciones de varias líneas.

## Persistencia de las integraciones

El gestor de integraciones almacena la configuración no secreta de las cuentas y las referencias a secretos en los datos locales. Cada máquina reconecta las cuentas de forma independiente. Las API de configuración muestran el estado de conexión enmascarado, validan los ajustes, prueban la conectividad, seleccionan valores predeterminados y desconectan proveedores sin exponer tokens en bruto.

Los callbacks de Google y Microsoft OAuth crean o actualizan registros de proveedores. IMAP, SMTP, CalDAV, Notion y adaptadores similares normalizan sus propios ajustes en el registro de integración común cuando es posible.

Google OAuth conserva los verificadores PKCE pendientes en un mapa de estados
con una vigencia de diez minutos. El estado del callback se consume una sola vez,
antes de intercambiar tokens o cancelar; se rechazan estados ausentes, caducados
o reutilizados. Solo `GET /api/auth/google/callback` queda exento del requisito
de sesión de la aplicación, porque el navegador del sistema no comparte la
cookie del escritorio. PKCE y la validación del estado pendiente siguen siendo
obligatorios; el inicio de sesión, el estado y la salud permanecen protegidos.

El escritorio intercepta la navegación de confianza hacia Google sin reemplazar
Configuración. Electron resuelve la redirección local autenticada mediante
`ClientRequest`, valida el destino de autorización de Google y abre el navegador
del sistema. El correo ya introducido en Configuración se envía como
`login_hint`; los parámetros opcionales `desktop=true` y `ui_locales` seleccionan
una página de resultado localizada con `no-store` y `no-referrer`. Los clientes
web conservan su redirección al frontend. Volver a Configuración actualiza las
cuentas sin borrar los campos pendientes. La configuración y las cuentas siguen
tipadas en la frontera del adaptador; Pydantic valida las respuestas de estado y
salud, con excepciones de tipado limitadas a las llamadas sin tipado del SDK de Google.

El adaptador Google People restringe las respuestas de descubrimiento a registros
de contacto de Gnosi, renueva y guarda tokens de acceso mediante el gestor de
integraciones, conserva las actualizaciones con ETag y normaliza nombres principales,
direcciones, organizaciones, fotos y marcas temporales del proveedor. Los objetos
del SDK sin tipado quedan confinados al adaptador y no atraviesan sus funciones
de servicio tipadas.

Microsoft OAuth aplica el mismo límite de estado: los estados de autorización
generados caducan a los diez minutos y se consumen antes del intercambio de tokens.
El JSON de tokens y perfiles Graph se restringe dentro del adaptador de ruta;
su mapeo de estado se valida con Pydantic y los handlers de redirección tienen
tipos explícitos. Así se rechazan configuraciones obsoletas antes de las llamadas
de red y se conserva la estructura histórica de la cuenta de correo sin cambiar
las redirecciones ni OpenAPI.

El MCP alojado de Notion utiliza registro dinámico de clientes OAuth 2.1 y PKCE.
Su frontera tipada valida los objetos de descubrimiento y registro, exige que
se devuelva un identificador de cliente, conserva el origen del frontend que
inició la operación y almacena los valores de acceso, renovación, cliente y estado
pendiente únicamente mediante las operaciones de IntegrationManager que gestionan
secretos. La desconexión elimina los tres registros OAuth de Notion.

## Responsabilidades y compatibilidad del backend

El dominio de configuración gestiona las 23 operaciones HTTP de plugins integrados y de terceros. `backend/domains/configuration/api/plugins.py` traduce peticiones HTTP; `plugin_lifecycle.py` gestiona la activación según dependencias y las transiciones en ejecución; `plugin_models.py` define los contratos Pydantic; y `plugin_state.py` es el único responsable de los bloqueos por proceso y del almacén de estado normalizado de cada vault.

El paquete tipado `backend/domains/plugins/` es responsable de validar los
manifiestos, contener las rutas de instalación, preparar y revertir los ZIP,
exportar paquetes de forma determinista, normalizar permisos y ejecutar el
sandbox de Node con JSON por líneas. Los módulos históricos
`backend/services/plugin_system.py` y `plugin_sandbox.py` siguen siendo fachadas
delgadas. Son los únicos propietarios de las constantes compatibles, el
registro de controladores del host inyectados, la ruta del runner y los puntos
de sustitución tardía; el estado del ciclo de vida y del sandbox no se duplica
entre las capas.

La integración de Notion pertenece a `backend/domains/notion`. Sus módulos
tipados separan la conversión de la importación REST, la recreación de vistas
incrustadas, las fases del clon exacto, el descubrimiento del workspace, la
persistencia de archivos y del registro de rutas, y la verificación de solo
lectura. `backend/api/notion_routes.py` conserva la traducción HTTP y el estado
de progreso del clon. Las tres rutas históricas
`backend/services/notion_{importer,clone,view_recreator}.py` son fachadas de
compatibilidad explícitas: los imports, las variables globales y los puntos de monkeypatch con
resolución tardía siguen disponibles, mientras la implementación canónica reside
en el paquete del dominio. Las preferencias de importación de Notion requieren
la raíz `LOCAL_DATA` configurada; las dependencias de clonación y verificación
consumen directamente el accesor tipado del vault activo opcional, sin volver
a convertir su resultado en cada frontera de ruta. El orden, métodos, paths, payloads,
descripciones y documento OpenAPI de Notion permanecen idénticos byte a byte.

`backend/api/vault_routes.py` sigue siendo una fachada temporal de composición
para los imports heredados. Inyecta colaboradores de rutas, persistencia,
entorno de ejecución, selección de modelos y bloqueo de modificaciones, y
reexporta los modelos y handlers históricos. Los puntos de sustitución de carga,
guardado, ciclo de vida, modelo de resumen y bloqueo de modificaciones siguen
siendo reemplazables dinámicamente para plugins y pruebas. Algunos módulos de
páginas extraídos todavía importan esa fachada dinámicamente, y las fronteras de
páginas y registro conservan excepciones al tipado. Eliminar estas dependencias
heredadas sigue pendiente; superar una comprobación estricta de tipos no demuestra
una separación tipada completa. El orden de rutas, los paths, métodos, códigos de estado,
esquemas de payload, identificadores de operación y contrato OpenAPI generado
permanecen congelados durante esta migración estructural.

El dominio de plugins y el dispatcher comparten un contrato tipado de handler
del host con dos argumentos: argumentos acotados e identificador del plugin.
La fachada histórica del sandbox conserva su anotación pública introspectable
de un argumento por compatibilidad y la adapta una sola vez en el punto interno
de inyección. Las pruebas de contrato congelan esa firma de la fachada. Los
RPC de Vault importan de forma perezosa los propietarios canónicos de páginas,
registro y configuración, evitando ciclos y llamadas a la fachada dinámica.

El web clipper integrado mantiene pura su lógica de mapeo. Las columnas de destino
se resuelven por identificador inmutable, nombre actual o alias histórico; las
exclusiones explícitas siguen diferenciándose de la detección automática de roles.
Solo se aceptan campos almacenados que puedan solicitarse al usuario, los valores
de la extensión se convierten según el tipo del esquema y se descartan las columnas
obsoletas o derivadas antes del límite normal de escritura del vault.

## Ciclo de vida del complemento

```mermaid
stateDiagram-v2
    state "Detectado" as Discovered
    state "Validado" as Validated
    state "Instalado" as Installed
    state "Activado" as Enabled
    state "Desactivado" as Disabled
    state "Eliminado" as Removed
    [*] --> Discovered
    Discovered --> Validated
    Validated --> Installed
    Installed --> Enabled
    Enabled --> Disabled
    Disabled --> Enabled
    Installed --> Removed
    Disabled --> Removed
```

Los paquetes de plugins declaran identidad, versión, compatibilidad, permisos, contribuciones e información de integridad. La instalación valida rutas, estructura del manifiesto, firmas cuando se exigen y efectos declarados. La activación reconcilia de forma idempotente los ajustes gestionados, los perfiles de IA, las habilidades o las herramientas. La desactivación suspende las contribuciones gestionadas y conserva los valores sobrescritos por el usuario.

La capa de composición de configuración del vault consume directamente los tipos
de retorno estrictos de los servicios de estado de plugins, ciclo de vida y resumen.
Mantiene los puntos de sustitución tardía de la fachada para pruebas y extensiones,
pero ya no convierte estados que están tipados; los contratos de persistencia y
actualización del entorno de ejecución tienen así un único responsable autoritativo.
Las transiciones de plugins integrados no resuelven rutas del sistema de archivos.
La validación del manifiesto de terceros resuelve de forma diferida el directorio
de plugins del vault actual, solo después de identificar el destino como externo;
esto mantiene deterministas la selección del vault por petición y las llamadas
aisladas al ciclo de vida.

Las capacidades secundarias integradas utilizan el mismo límite de ciclo de vida por vault. El registro autoritativo declara dependencias, rutas, áreas de interfaz y destinos de Configuración. La versión 2 del esquema de `.gnosi/plugins.json` registra listas explícitas `enabled_builtin` y `enabled_third_party`, y conserva `disabled` para clientes antiguos. La migración desde un esquema anterior o ausente es atómica e idempotente: resources comienza activado, las demás capacidades opcionales comienzan desactivadas y se conservan los ajustes, permisos y registros desconocidos compatibles con versiones futuras.

Los cambios de ciclo de vida pasan por el contrato general `POST /api/vault/plugins/{id}/lifecycle`. Un cambio con requisitos previos o dependientes activos devuelve primero un conflicto estructurado; después, un administrador confirma la activación agrupada o en cascada. Las rutas desactivadas fallan antes de ejecutar la implementación de la funcionalidad, y el trabajo externo programado comprueba el mismo registro. El mantenimiento básico, Markdown, las vistas de calendario de bases de datos, los campos de contacto, los adjuntos multimedia y los dibujos no dependen de estos plugins.

La sección de plugins de Configuración gestiona la instalación, la activación, la concesión de permisos, las actualizaciones y la eliminación. La configuración de capacidades activas se expone en Conexiones, Conocimiento o Avanzado. La acción de configurar abre ese destino directamente; las capacidades sin configuración global no crean páginas vacías.

El comportamiento ejecutable de los plugins pasa por un sandbox con un entorno restringido y un tiempo máximo de ejecución. Los plugins no reciben el entorno completo del host ni acceso arbitrario a secretos.

El acceso directo a la red permanece desactivado en ambos entornos de ejecución de plugins. La capacidad `network`, cuando se concede, expone solo el RPC del host, que rechaza destinos privados y acota métodos, redirecciones, tiempo y tamaño de respuesta. Los frames de interfaz conservan `connect-src 'none'`; el padre llama al mismo límite del backend después de comprobar los permisos declarados y concedidos al plugin.

Los plugins de terceros pueden declarar el permiso adicional `ui:settings` y llamar a `gnosi.registerSettingsPanel(...)`. Los paneles activos con permiso concedido aparecen en el grupo dinámico Extensiones, se renderizan dentro del sandbox iframe existente de origen opaco y desaparecen al desactivar, revocar o eliminar el plugin. Leer o escribir la configuración propia del plugin requiere además el permiso existente `settings`. La API del host permanece en la versión principal 2.

El puente de interfaz se divide en un host tipado, adaptadores de métodos sujetos
a permisos, gestión del ciclo de vida de frames y un entorno sandbox independiente
en TypeScript. Este entorno se serializa solo después de compilarse; las pruebas
también ejecutan la salida minificada de Vite para evitar que dependencias
capturadas del host rompan el iframe. Ambos extremos verifican la ventana emisora,
no solo el marcador del mensaje o el origen opaco. Se descartan respuestas de frames
retirados o de generaciones anteriores del documento; las modificaciones nunca
se reproducen sobre un documento sustituto.

Mover un iframe activo mediante una inserción DOM ordinaria recarga su documento.
El host de Configuración utiliza un movimiento que conserva el estado cuando está
disponible o espera a que el panel solicitado vuelva a registrarse antes de
renderizarlo. La limpieza del montaje pertenece a una sola instancia del panel,
y actualizar las instantáneas de contribuciones no vuelve a montar un panel que
no ha cambiado. Las pruebas cubren ambas formas de movimiento, la denegación de
permisos, las respuestas obsoletas y el registro repetido. La QA en navegador real
debe comprobar además la apertura, el cierre, la reapertura y la sustitución del
plugin contra una API de prueba aislada.

## Distribución mediante el marketplace

El índice oficial de plugins y su firma separada se publican como recursos de GitHub Release. La instalación desde un catálogo remoto exige un índice firmado de confianza; cada paquete seleccionado requiere integridad SHA-256 y una firma separada Ed25519 de confianza. La procedencia de la instalación registra la URL de origen, la suma de comprobación y el publicador verificado. La instalación de ZIP locales sigue disponible para desarrollo, pero comienza desactivada y sin permisos concedidos.

El JSON del catálogo, el estado de cada vault, los permisos concedidos y el almacén
local de confianza se normalizan en sus límites dinámicos antes de llegar a los
servicios tipados de ciclo de vida y firmas. Los campos desconocidos compatibles
con versiones futuras se conservan; los mapas de claves malformados se recuperan
como una colección vacía de claves del usuario sin reemplazar la confianza incluida.

Los plugins instalados pueden exportarse como ZIP deterministas. El envío público es una operación de administrador dirigida a un servicio intermediario de moderación configurado explícitamente; Gnosi nunca incluye un token de escritura de GitHub. El intermediario pone el paquete en cuarentena y solo lo publica después de la CI y la revisión humana.

## Límite MCP

Los servidores MCP configurados son procesos independientes o endpoints remotos. Durante el arranque se descubren sus esquemas de herramientas y se normalizan en el catálogo del agente. Los reintentos y el tratamiento de `Retry-After` están acotados. Se registra el fallo de un servidor sin descartar las herramientas de los servidores operativos.

## Ejemplos e integraciones complementarias

El repositorio incluye ejemplos de empaquetado de plugins, la extensión de citas de LibreOffice y un asistente de citas de Word. Son clientes independientes con contratos limitados con el backend; no comparten automáticamente su sistema de archivos ni el acceso a credenciales.

## Invariantes

- Los secretos de integración permanecen fuera de Git y del vault sincronizado.
- La desconexión elimina o revoca de forma coherente la referencia local a credenciales
  y las selecciones predeterminadas.
- Los valores administrados por plugins y usuarios siguen siendo distinguibles.
- La extracción de archivos y las rutas de plugin no pueden escapar de su raíz de instalación.
- La compatibilidad y la validación de permisos se producen antes de la activación.
- Los índices oficiales y los paquetes remotos se rechazan si faltan metadatos de integridad.
- Los sockets directos de plugins y las conexiones del navegador nunca eluden el RPC del host.
- Una capacidad deshabilitada no puede iniciar una nueva ruta, sincronización, automatización o efecto externo.
- Desactivar o migrar nunca elimina datos, configuraciones, credenciales o perfiles del plugin.
- El origen y efecto de la herramienta MCP permanece visible después de la normalización del catálogo.

## Contrato de búsqueda y editor de código para plugins de interfaz

El entorno aislado de interfaz con origen opaco expone estos métodos adicionales de la API v2:

| Método | Permiso | Comportamiento |
|---|---|---|
| `gnosi.vault.search(query, {offset})` | `vault:read` | Utiliza la misma API de búsqueda de contenido completo que la interfaz del Vault. Devuelve coincidencias con contexto y paginación. Las peticiones quedan fijadas a la cuenta, espacio de trabajo y Vault activos; cambiar de contexto las cancela y rechaza resultados obsoletos, también si el cambio se hace en otra pestaña. El plugin no puede indicar otro Vault. |
| `gnosi.editor.getSelection()` | `vault:read` | Devuelve `vaultId`, `documentId`, `sessionId`, `documentVersion`, `selectionVersion`, `readOnly`, `mainIndex` y `ranges` (`from`, `to`, `text`) del editor de código Markdown activo. Falla si no hay un editor activo. |
| `gnosi.editor.replaceSelection(text, snapshot)` | `vault:write` | Sustituye cada selección actual en una sola transacción que se puede deshacer. La instantánea debe coincidir con el Vault, página, sesión, versión del documento y versión de selección actuales. Rechaza páginas bloqueadas, selecciones cambiadas e instantáneas obsoletas. La persistencia sigue la ruta normal de borrador y autoguardado. El texto insertado tiene un límite total de un millón de caracteres. |

Lea la selección justo antes de una transformación asíncrona y pase la misma instantánea al sustituirla. Si se rechaza, obtenga una selección nueva y deje que el usuario decida si desea repetir la transformación. No reintente automáticamente sobre una selección cambiada. Los editores se desregistran cuando la página queda inactiva o se desmonta; los cambios de cuenta, espacio de trabajo y Vault invalidan las capacidades, aunque se vuelva al contexto anterior. Un editor montado conserva su contexto original al reactivarse.

El iframe conserva `sandbox="allow-scripts"` sin `allow-same-origin`; los métodos transmiten datos serializables por el puente de mensajes existente con comprobación de permisos. No exponen el DOM del padre ni la instancia CodeMirror. Los plugins de editor enriquecido y la compatibilidad binaria con plugins arbitrarios de Obsidian quedan fuera de este contrato.

## Enfoque de verificación

Ejecute las pruebas de manifiestos, firmas, sandbox, condiciones de carrera del estado, contribuciones de IA, enrutamiento MCP, reintentos y conectores. Una prueba de integración real utiliza una cuenta de pruebas dedicada y no debe modificar involuntariamente datos de producción.

El [plugin Genogramas](genograms.md), opcional por Vault, añade tablas familiares enlazadas, vistas SVG y exportación local a SVG/PNG/PDF, sin servicios externos ni IA.

Para el registro del correo de Microsoft en escritorio y el consentimiento institucional, consulte la [guía de configuración de Microsoft](../microsoft-mail-setup.md).

## Catálogo y moderación de plantillas de Vault

En modo personal, Configuración → General → Estructura de archivos → Vaults → Desde el repositorio abre el catálogo verificado. La búsqueda, los filtros por categoría y las vistas previas del contenido ayudan a elegir una plantilla; la instalación crea un Vault nuevo. Publicar plantilla abre un inventario con búsqueda de archivos incluidos, exclusiones y posibles datos sensibles. Actualizar el inventario borra la aceptación anterior.

El generador prepara Research Starter Workspace 2.1.0, Study Workspace 1.0.0 y Project Workspace 1.0.0 en catalán, inglés, español y francés. Los paquetes generados solo están disponibles tras la firma oficial y la publicación; instalar la interfaz no publica los archivos del catálogo.

El panel privado de moderación pone los envíos en cuarentena y registra una aprobación o un rechazo definitivos. Las plantillas de Vault aprobadas ofrecen un comprobante vinculado al ZIP exacto mediante SHA-256 y tamaño. El operador de publicación descarga ambos desde el panel autenticado, ejecuta `python -m extensions.marketplace.reviewed_templates` y pasa `--reviewed-dir` al generador del catálogo. La validación rechaza archivos inseguros, identidades discrepantes, credenciales e identificadores duplicados antes de cargar la clave oficial. Los comprobantes son registros de auditoría, no aprobaciones criptográficas: solo se aceptan mediante el proceso de mantenimiento de confianza. Aprobar no firma ni publica; los complementos tienen un proceso de publicación separado.


## Contrato de activación de los módulos opcionales

La activación es por vault. Desactivar retira la interfaz opcional y rechaza
nuevas peticiones protegidas; conserva configuración y datos locales. El trabajo
aplazado debe conservar el vault de origen y comprobar el estado vigente antes
de una operación externa. Una petición ya enviada al proveedor no se puede
deshacer: la cancelación ocurre en el siguiente límite seguro, sin borrar datos.

Los callbacks de guardado de Calendar comprueban ahora la activación antes de
programar y ejecutar la tarea, y antes del patch del evento en Google. IMAP IDLE
comprueba el estado vigente de Mail al iniciar, reiniciar tras cambiar credenciales
y reconectar; inicio y parada comparten un bloqueo, y la reconciliación ignora
respuestas de activación antiguas. Los workers pendientes reciben una señal de
parada. Una sesión IDLE existente puede tardar hasta el timeout del socket
(actualmente 60 segundos) en salir de una lectura bloqueante; no se permite
ninguna nueva reconexión mientras el módulo esté desactivado.

La matriz recoge controles de entrada revisados y excepciones del núcleo
compartido. No certifica cada implementación de proveedor ni cada tarea
programada previamente. La configuración compartida de cuentas, OAuth y las
pruebas explícitas de conexión siguen disponibles independientemente de la
activación; no deben reactivar workers opcionales silenciosamente. Referencias
y lectura forman parte de la promesa de investigación, aunque la ruta actual
de recursos utiliza el interruptor del módulo integrado.

| Capacidad | Frontera revisada |
|---|---|
| `genograms` | Endpoint del grafo e interfaz; las relaciones genéricas son del núcleo. |
| `daily-notes` | Endpoint de creación e interfaz; crear páginas normales es del núcleo. |
| `tags-page` | Paleta y vistas; los metadatos y lecturas agregadas de etiquetas son del núcleo. |
| `page-comments` | Endpoints de comentarios e interfaz. |
| `share-links` | Controles de creación, gestión y lectura pública de comparticiones. |
| `canvas-cards` | Interfaz de tarjetas; dibujos y adjuntos son del núcleo. |
| `web-clipper` | Control de estado en el endpoint público de captura. |
| `project-planning` | Router e interfaz. |
| `resources` | Router e interfaz; activado por defecto, frontera de investigación conservada. |
| `feeds-reader` | Router, scheduler de feeds/boletines y catálogo de fuentes. |
| `translation` | Endpoints de traducción e interfaz. |
| `contacts` | Router, scheduler y catálogo; los campos genéricos son del núcleo. |
| `mail` | Router, scheduler, catálogo y lifecycle IDLE con estado vigente. |
| `calendar` | Router, scheduler, catálogo y sincronización aplazada; las vistas de bases de datos son del núcleo. |
| `social-publishing` | Router, scheduler de publicación e interfaz; los adjuntos ordinarios son del núcleo. |
| `notion-import` | Routers de importación/OAuth y catálogo de fuentes. |
| `ai-platform` | Routers de IA, superficies globales y scheduler; el trabajo en curso puede finalizar. |
| `llm-wiki` | Prerrequisito de IA, transición de lifecycle y scheduler de mantenimiento. |
| `grounded-notebooks` | Prerrequisito de IA, router y superficies globales. |
| `automations` | Rutas del scheduler y tareas gobernadas; fórmulas y reglas locales son del núcleo. |

## Gestión de sitios web

El complemento opcional `web-publishing` incorpora un gestor de varios sitios en `/websites` y operaciones por vault en `/api/vault/sites`. La configuración editorial se sincroniza; los datos privados y las credenciales permanecen en el dispositivo o servidor configurado. Los campos, cuerpos y adjuntos públicos requieren selección explícita. Las versiones revisadas se generan con Astro y Pagefind; formularios, suscriptores y colas de boletines usan un servicio PHP/SQLite separado. La producción requiere un destino configurado por separado y ajustes privados de envío; las vistas previas capturan siempre correos sintéticos sin enviarlos realmente. Consulte la `extensions/web-publishing/README.md`.

La publicación de un registro puede incluir todos sus descendientes de la misma tabla. Por defecto, `subitem_ids` está vacío. Si los descendientes seleccionados cambian o una fuente excluye alguno, la revisión se detiene antes de publicar. La retirada solo afecta al registro seleccionado.

Los menús de publicación utilizan los metadatos existentes del índice sin leer cuerpos; si el índice no está disponible, la búsqueda se limita al registro o la tabla solicitados. Las previsualizaciones y revisiones de publicación desde la tabla localizan las entradas de las fuentes nativas activas, enumeran de nuevo sus carpetas y el espacio antiguo de notas en la raíz, y siguen las identidades de traducción necesarias. El índice de páginas solo ayuda a localizarlas: los originales seleccionados se vuelven a leer antes de utilizar identidad, pertenencia, privacidad o contenido. No se leen los cuerpos de dominios anidados ajenos al sitio. Cada instantánea queda vinculada al vault, sitio y selección cubierta; las comprobaciones posteriores al renderizado, la confirmación y la activación en cola mantienen lecturas actuales independientes y rechazan fuentes ausentes o duplicadas. Si falta el localizador, las páginas directas y los originales de traducciones pueden encontrarse por el nombre propio del archivo leyendo solo sus metadatos iniciales de forma acotada, sin consumir cuerpos ajenos. Una fila seleccionada ausente no amplía esta búsqueda de metadatos.

En los vaults en la nube de macOS, toda la construcción de la vista previa local del sitio se ejecuta en un proceso hijo propio, separado de las tareas Python en segundo plano. Conserva las dos lecturas actualizadas de las fuentes y las comprobaciones de confirmación. El proceso solo acepta vistas previas, fija la raíz autorizada del vault y limita los canales de petición y respuesta, con señales de actividad y un plazo de construcción. Si desaparece el proceso padre, termina su grupo, incluidos el renderizador y el PHP de vista previa. Al abrir desde Finder, busca PHP primero en el PATH habitual y después en las ubicaciones estándar de Homebrew, sin modificar el PATH de la aplicación.

Una caché privada y limitada de metadatos interpretados se autentica con una clave privada del espacio y queda vinculada al formato del parser. Cada consulta requiere una nueva lectura confinada del Markdown original y su SHA-256; cualquier cambio se vuelve a interpretar. Las entradas contienen metadatos serializados, nunca contenido público ni permisos de publicación. Una caché dañada, redirigida o inaccesible utiliza la interpretación de las fuentes. La confirmación sigue reconstruyendo y comprobando las fuentes actuales de forma independiente.

La vista previa reutiliza como máximo 64 descriptores iniciales de carpeta; cada archivo conserva una comprobación final nueva de la ruta sin seguir enlaces. Los adjuntos revisados se verifican por hash y se incorporan a la construcción de HTML y búsqueda ya completada, evitando una copia intermedia en el directorio público de Astro.

Al crear un sitio se puede empezar en blanco o importar desde una URL pública. La operación `POST /api/vault/sites/import/preview`, reservada a administradores, recorre un número limitado de páginas HTML del mismo origen y guarda las imágenes ráster validadas en una copia privada del dispositivo que caduca. Cada petición y redirección valida las direcciones públicas y fija la dirección de conexión conservando la identidad del servidor y del certificado. Se excluyen las credenciales, las redes privadas, los scripts y los formularios originales. La revisión muestra las rutas, los idiomas, el número de imágenes y los avisos de contenido parcial o incompatible. Con `POST /api/vault/sites/import/create` se seleccionan páginas de esa misma copia, vinculada al propietario y al vault, y se crea un sitio editable con un destino local. Se conservan las rutas originales y las páginas iniciales por idioma; los enlaces fuera de la selección apuntan al sitio original. La importación HTML pública no migra bases de datos del CMS ni funciones de JavaScript o del servidor. El adaptador del piloto sigue disponible para sitios existentes.

La conexión admite cualquier proveedor con acceso a comandos SSH. Se puede usar un agente SSH, una clave concreta o una contraseña guardada solo en el gestor de credenciales del sistema. La contraseña queda vinculada al vault, al sitio, al destino, al servidor, al puerto y a la cuenta remota; se guarda explícitamente y solo se indica si está configurada. Las transferencias admiten SSH o SFTP con la verificación del servidor del sistema. Por SFTP los archivos se escriben primero en el espacio privado del destino y se comprueba su integridad mediante SSH y PHP antes de activar la versión. La prueba de conexión distingue el acceso SFTP de los requisitos de publicación SSH, PHP y SQLite.

Después de verificar la activación, las publicaciones por SSH y Pangea conservan la versión remota actual y la que estaba activa justo antes, por sitio y destino. La limpieza se ejecuta bajo el bloqueo de publicación y verifica los manifiestos antes de eliminar versiones antiguas. Conserva los servicios privados, los datos del usuario y los demás espacios. Las cargas en curso se registran mediante un marcador privado bajo el mismo bloqueo, y los elementos incompletos desconocidos se conservan. Si la limpieza falla, el sitio nuevo sigue activo y la tarea completada muestra `release_retention_pending`; la próxima publicación vuelve a intentar la limpieza. Se puede restaurar cualquiera de las dos versiones conservadas. El historial y los paquetes locales se mantienen.

Los formularios permiten editar el orden, el tipo, las opciones y la obligatoriedad de los campos, así como las etiquetas, las ayudas, los ejemplos, la introducción, el botón, la confirmación y la privacidad por idioma. También se pueden personalizar los textos de consentimiento, el enlace de privacidad y los mensajes de error, con textos predeterminados cuando se dejan en blanco. Las opciones conservan los valores admitidos y permiten traducir sus etiquetas. El formulario de reintento PHP conserva los textos, las ayudas y los valores introducidos sin JavaScript. Los formularios originales del sitio importado se omiten hasta configurar otros nuevos. `privacy_urls` define destinos de privacidad por idioma tanto en el sitio estático como en los reintentos PHP, con `privacy_url` como alternativa compatible. Estos enlaces utilizan la validación de URL y los límites de exportación de archivos subidos existentes.

Formularios también permite editar `newsletter_privacy_text` por idioma del sitio mediante el mismo autoguardado. El boletín público muestra este aviso de primera capa como texto escapado antes del consentimiento, junto al enlace de privacidad localizado. Las configuraciones antiguas vacías conservan su disposición. `newsletter_names_required` mantiene los nombres obligatorios por defecto; desactivarlo hace opcionales ambos campos en HTML y en el servicio privado, manteniendo obligatorios el correo y el consentimiento. Los nombres opcionales parciales se guardan provisionalmente hasta que la doble confirmación verifica la dirección; los nombres malformados se rechazan. Los honeypots de contacto y suscripción quedan fuera de la navegación asistida y se verifican en el servidor: solo se acepta la ausencia del campo `website` o la cadena vacía. Los valores cero rellenados y los tipos malformados se descartan sin crear registros ni correos, antes de consumir el límite de envíos legítimos. No se carga ningún CAPTCHA ni servicio de seguimiento de terceros.

Los títulos de bloque utilizan `heading_level` (H1–H6, H2 por defecto). El formulario omite su título cuando repite el de la página o del bloque que lo contiene; los formularios insertados con un título distinto lo conservan.

Los bloques de contenido seleccionado, colecciones y colaboradoras permiten configurar enlaces al final, por ejemplo a la lista completa. Reutilizan el editor de enlaces por idioma, la validación segura de URL y los límites de exportación de archivos subidos. Los artículos creados en Páginas se añaden al RSS general de su idioma, igual que las nuevas fuentes seleccionadas de los sitios migrados. Las páginas estáticas, los borradores y las sustituciones de páginas estáticas importadas quedan fuera; los identificadores importados y los feeds de cada fuente se mantienen estables.

Los errores de validación del catálogo se muestran sin ocultar los sitios existentes ni impedir editar páginas manuales. La publicación sigue exigiendo una revisión correcta y la validación de las fuentes.

La importación de Temenos conserva las URL de adjuntos públicos, años de publicación, materiales, destinos de las colaboradoras y botones para compartir. Las traducciones en borrador se excluyen antes de recopilar sus adjuntos exclusivos. Las lecturas de portada mantienen el orden configurado, con una única versión en el idioma original cuando falta una traducción. El catálogo importado muestra solo identificadores públicos e idiomas disponibles; se puede retirar un idioma o una aparición en una colección sin modificar la nota original. Las páginas retiradas y sus alias devuelven HTTP 410 y siguen retirados en publicaciones posteriores; restaurar la versión elimina esta marca. La navegación del mapa XML y los RSS utiliza el destino seleccionado, mientras los enlaces canónicos HTML conservan el origen de producción.

Se conservan las URL RSS de secciones y etiquetas, los alias XML, los GUID, las fechas y las descripciones completas de los ítems; la navegación de los flujos permanece en el destino seleccionado.

Los controles de tipografía usan el selector compartido con búsqueda y muestran cada opción con su fuente. El endpoint `/api/vault/sites/{site_id}/theme/font`, restringido a editores, sirve solo archivos locales WOFF/WOFF2/TTF/OTF seleccionados o subidos explícitamente al mismo sitio, sin caché y comprobando el vault o la importación. Las muestras usan nombres de familia aislados y se retiran al cambiar de contexto o cerrar el panel; no modifican los estilos de Gnosi. Las muestras cargan como máximo 24 familias y 16 MB, tras una pausa de 200 ms; los cambios ajenos no vuelven a cargarlas.

La configuración de los sitios se guarda automáticamente mediante el escritor de borradores y el indicador de estado compartidos. Las escrituras se serializan, las respuestas anteriores conservan las nuevas ediciones y las revisiones se actualizan tras confirmar el guardado. La revisión y la publicación esperan los cambios pendientes; los errores conservan el borrador y permiten reintentar. La configuración privada y las conexiones también se guardan solas; publicar y enviar campañas siguen siendo acciones explícitas.

Los correos capturados se leen desde la cola mediante `captured_get` y `captured_apply`, operaciones privadas para administradores. Las capturas deben coincidir con la cola del sitio y el destinatario ficticio; los enlaces se validan con la dirección configurada y los tokens vinculados al correo. Leer no ejecuta acciones; la vista HTML desactiva navegación y recursos remotos. Los formularios explícitos de prueba en Gnosi usan la misma operación de confirmación, preferencias y baja que el POST público. El correo real y la producción siguen desactivados; los enlaces externos al piloto conservan la autenticación HTTP.

Los borradores del boletín se guardan automáticamente por web y destino en la tabla privada `newsletter_drafts`, con control de revisiones. El recurso de administración `/sites/{site_id}/newsletter` ofrece solo título, URL, idioma y extracto de la versión publicada activa. La revisión compone una plantilla de resumen o lectura destacada con introducción y hasta 20 páginas únicas ordenadas, HTML escapado, texto equivalente y enlaces al destino publicado. Una publicación modificada, una entrada retirada u otro idioma exigen revisar la selección. Se mantienen el saneamiento PHP, el tema del correo y la revisión de destinatarios antes de ponerlo explícitamente en cola. Editar invalida la revisión. También hay modo HTML/texto manual. Los borradores quedan fuera del vault, los archivos públicos y la restauración del sitio.

Cada conexión SSH del servicio privado de Pangea permite hasta tres intentos ante desconexiones transitorias anteriores a cualquier contraseña u orden. Las sesiones se serializan hasta cerrar el proceso SSH; la espera, la autenticación, las pausas y las órdenes comparten un único plazo de 45 segundos. Si persiste una interrupción de transporte identificada, las consultas (estado, listas, exportaciones y correos capturados) pueden reiniciarse una vez automáticamente dentro del mismo plazo y turno de conexión. Los errores de clave de host, autenticación, permisos, servicio o respuesta inválida no activan esta recuperación. Las modificaciones, las vistas previas de campañas, los envíos a la cola y las acciones sobre enlaces capturados no se repiten tras una respuesta incierta. Véanse `backend/domains/sites/bounded_bridge.py`, `backend/domains/sites/pangea.py` y las pruebas de recuperación.

Logo, favicon y tipografías se eligen subiendo archivos (máximo 4 MB); las imágenes muestran una miniatura con transparencia. `POST /api/vault/sites/{site_id}/theme/assets` recibe los archivos con acceso restringido a editores. Las referencias se guardan automáticamente. El selector busca tipografías del sistema y WOFF/WOFF2/TTF/OTF propias; las fuentes del sistema pueden variar según el dispositivo. Los archivos están aislados por sitio y solo se publican al seleccionarlos. Webs abre la configuración sin esperar el catálogo, que se carga en Contenidos o Páginas y se reutiliza hasta refrescar.

Las sesiones SSH/Suweb acotadas de Webs normalizan una copia de los ajustes de conexión del controlador externo mantenido. Un `WORKING_DIRECTORY` explícito tiene prioridad; de lo contrario, el valor histórico de `DRUPAL_PATH` aporta el directorio de trabajo. Los ajustes originales no se modifican. Esta compatibilidad del transporte no habilita la sincronización de contenido Drupal.

La barra ofrece **Gestiona los alojamientos** y **Elimina el sitio web**, con confirmación. La pestaña Alojamientos permite añadir y eliminar conexiones locales o SSH, incluida la última. `DELETE /api/vault/sites/{site_id}?revision=N` exige un administrador y la revisión actual. La eliminación conserva el contenido del vault, los archivos publicados en el servidor y el historial privado; detiene servidores locales y vistas previas, e indica al proceso local que se detenga. Las publicaciones pendientes o un bloqueo de publicación impiden eliminar hasta que se resuelvan. Las nuevas vistas previas y tareas vuelven a comprobar la configuración dentro de la transacción antes de registrarse.

Las versiones anteriores siguen visibles después de eliminar su alojamiento. La acción de restauración se sustituye por una etiqueta de alojamiento eliminado; el backend vuelve a comprobar la configuración actual con el bloqueo de publicación y devuelve un conflicto controlado sin activar una versión huérfana.


El editor de Páginas ofrece bloques seleccionables, vista de escritorio/móvil, ordenación con ratón y teclado, deshacer/rehacer y anchura, alineación y espaciado por bloque. El texto nuevo reutiliza el editor enriquecido Markdown. Incorporar una página estática importada crea una sustitución editorial explícita y conserva su copia original, idioma y URL. Las filas claras de texto/imagen se convierten en bloques divididos; las composiciones complejas conservan el HTML con edición segura del texto. La vista previa HTML queda aislada sin scripts ni cargas externas. El renderer sanea el HTML y conserva las columnas estáticas, separadas de las imágenes de blog a toda anchura. Publicar sigue siendo explícito. Webs habilitado aparece al final del menú; el botón de opciones ocultas solo aparece si quedan opciones.

La configuración de redes sociales del pie ofrece un icono con nombre y un campo URL para cada red disponible, y conserva los enlaces personalizados por separado. Una URL vacía oculta la red. El pie publicado muestra iconos de color primario con nombres accesibles y tooltips; los enlaces específicos de un idioma siguen el idioma de la página.

El pie contiene la suscripción, una fila adaptable de columnas y una fila menor con copyright y textos legales. La disposición automática sitúa Mapa/RSS a la izquierda, los enlaces de colaboración en el centro y las redes a la derecha. Navegación e idiomas ofrece un editor del pie: activa la personalización, añade u ordena columnas, configura su idioma/alineación y compón bloques a todo el ancho o dentro de cada columna con el editor visual de páginas. Textos, imágenes, galerías, contenido seleccionado, colecciones, formularios y botones comparten las garantías de archivos y exportación; los bloques Enlaces, Redes sociales y Boletín utilizan la configuración del sitio. El copyright y los enlaces legales adyacentes son editables. Los bloques repetidos tienen identificadores propios; una disposición explícitamente vacía permanece vacía.

Las tarjetas de Webs muestran su contenido por defecto. Los componentes pueden solicitar explícitamente una tarjeta plegable; las subsecciones siguen plegándose independientemente sin desmontar borradores ni cargas en curso. Las páginas admiten filas con una a cuatro columnas; cada columna dispone de texto con formato, inserción de imágenes y los controles de bloques existentes. Filas y columnas se pueden ordenar y eliminar, con deshacer y rehacer por página. Todos los cambios de contenido y distribución se guardan automáticamente mediante el escritor serializado del sitio, también al plegar o cambiar de pestaña. Los bloques planos y el HTML importado se conservan hasta su edición explícita. Las columnas públicas tienen igual ancho en escritorio y se apilan en móvil. Las subsecciones plegables se muestran plegadas por defecto; desplegarlas o plegarlas no interrumpe el guardado automático. Las tarjetas de Resumen permanecen abiertas. Contenidos y Páginas muestran sus controles directamente, sin un desplegable exterior redundante.

CSS avanzado muestra las hojas empaquetadas de base, plantilla y disposición como capas editables independientes, además del CSS adicional. Sin sustitución se utiliza el original; una sustitución vacía elimina la capa. Los cambios se guardan automáticamente por web y permiten restaurar el original. La publicación valida cada capa y genera un archivo CSS con hash del contenido antes de las reglas del tema y las páginas. El gestor tipográfico permite seleccionar fuentes del sistema o importadas, detectar los datos de los archivos y añadir fuentes del catálogo de Google Fonts y Fontsource. Una URL de muestra, selección o CSS de Google Fonts importa las variantes normal y negrita sin escribir nombres ni rutas. Las descargas reutilizan el lector público con dirección fijada y límites; el CSS del proveedor solo se analiza y no se publica. Las fuentes se guardan como archivos locales inmutables del sitio y se seleccionan mediante el guardado automático existente. El catálogo enlaza el origen y la licencia; los visitantes utilizan archivos publicados localmente.

Webs separa Configuración (identidad, idiomas y redirecciones), Menús (navegación y enlaces legales) y Bloques y regiones (distribución común). Los grupos SiteRegion utilizan el mismo editor SiteBlock de las páginas y se sitúan en cabecera, antes o después del contenido y pie, con idioma opcional. Los bloques comunes se guardan una sola vez por sitio y rodean cada página; los bloques de página siguen siendo locales. Se conservan las acciones de cabecera, columnas del pie, boletín y perfiles sociales existentes. Las regiones reutilizan el guardado serializado, exportación de archivos, validación de CSS y renderizador. El catálogo carga muestras tipográficas aisladas solo para opciones visibles, con dos peticiones simultáneas y un endpoint autenticado y limitado que no importa nada al vault.

Apariencia agrupa la paleta de marca, los colores generales y las asignaciones de cabecera, cuerpo, pie y botones. El color secundario de marca y el texto atenuado son independientes. Las asignaciones pueden heredar, referenciar un color de la paleta, seleccionar blanco/negro o utilizar un color personalizado; las referencias siguen vinculadas tras editar la paleta y el autoguardado conserva los demás tokens y archivos del tema. Los logos no se recolorean: el fondo de la cabecera debe mantener sus formas visibles. Las asignaciones regionales explícitas habilitan una capa CSS `appearance` entre componentes y ajustes de página/bloque; el parser CSS sitúa las reglas antiguas sin capa en componentes, conservando el texto guardado de las hojas. Sin asignaciones regionales se mantiene el comportamiento anterior y CSS avanzado sigue siendo la capa final. Véanse `frontend/src/features/websites/WebsiteColors.tsx`, `extensions/web-publishing/renderer/src/lib/color-tokens.json` y `backend/domains/sites/stylesheets.py`.

Las lecturas de Markdown, registros y adjuntos seleccionados toleran la hidratación transitoria de la nube repitiendo la lectura completa o la copia acotada un máximo de tres veces. Cada intento fija el origen resuelto y comprueba la identidad del descriptor y de la ruta y el número de bytes; descarta los datos inestables y las copias temporales. Los cambios persistentes, los enlaces fuera de la raíz autorizada y los archivos demasiado grandes siguen siendo errores. Una discrepancia con el hash de un adjunto revisado es definitiva, y una edición real posterior a la revisión rechaza la confirmación antes de cambiar la selección pública o crear una tarea. Esta recuperación no repite ninguna mutación de publicación.

## Estadísticas del sitio web

La pestaña Estadísticas lee el resumen mensual público de Webalizer/AWFFull de cada sitio mediante `GET /api/vault/sites/{site_id}/statistics`. La configuración opcional `statistics_url` utiliza por defecto `/webalizer/` en el origen del sitio. Se aplican las comprobaciones de acceso de editor y de Vault; las respuestas no se almacenan en caché. Las lecturas HTTP públicas reutilizan el transporte con dirección fijada, rechazan direcciones privadas y redirecciones hacia ellas, y limitan la petición a veinte segundos y un MiB. El HTML remoto se transforma en contadores mensuales y nunca se renderiza en la aplicación.

El panel ofrece un selector de mes, tarjetas de visitas, páginas, peticiones, clientes y transferencia, un gráfico de visitas y una tabla de historial accesible. Muestra la fecha de actualización de la fuente y la hora de consulta. Los meses actuales son parciales, los clientes del servidor no son personas únicas y los datos pueden incluir robots. Los informes incompatibles o inaccesibles muestran un error visible con la opción de actualizar, en lugar de totales de cero.
