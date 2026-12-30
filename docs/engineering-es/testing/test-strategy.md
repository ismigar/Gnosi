---
status: implemented
last_verified: 2026-12-30
source_paths:
  - scripts/ci/pre_pr_resources.py
  - scripts/check_public_pipeline.py
  - scripts/check_backend_types.py
  - package.json
  - .github/workflows/ci.yml
  - .github/workflows/build-release.yml
  - Dockerfile.backend
  - scripts/ci/build_container_image.py
  - scripts/ci/pre_pr.py
  - scripts/ci/browser_acceptance.py
  - scripts/ci/acceptance_backend.py
  - scripts/ci/pre_pr_commands.py
  - desktop/update-policy.js
  - backend/tests
  - frontend/src
  - frontend/tests/contracts
  - frontend/feature-public-entries.json
  - tests/e2e
  - pyproject.toml
  - frontend/package.json
  - frontend/scripts/check-bundle-size.ts
  - frontend/scripts/lint.mjs
  - frontend/scripts/lint-files.mjs
  - frontend/scripts/lint-worker.mjs
  - frontend/scripts/typecheck.mjs
  - frontend/scripts/typecheck-worker.mjs
tests:
  - backend/tests/test_pre_pr_resources.py
  - pipeline/tests/test_public_pipeline.py
  - backend/tests/test_ci_backend_parser.py
  - backend/tests/test_root_typecheck_contract.py
  - backend/tests/test_ci_scheduling_contract.py
  - backend/tests/test_ci_container_build.py
  - backend/tests/test_ci_docker_python_policy.py
  - backend/tests/test_pre_pr_validation.py
  - frontend/tests/bundle-size.test.ts
  - frontend/tests/contracts/lint-runner.test.ts
  - frontend/scripts/lint-worker.test.mjs
  - frontend/tests/contracts/typecheck-runner.test.ts
  - tests/e2e/tests/accessibility/accessibility.spec.ts
---

Los trabajos pesados de CI siguen este orden: backend, frontend, aceptación nativa de navegador y Docker. El Mac y la MV Linux comparten recursos físicos; el frontend utiliza un solo proceso de pruebas. Un fallo anterior no omite las comprobaciones siguientes, pero se mantienen la cancelación y las restricciones de los forks. Las suites aisladas de dibujos y citas disponen de cinco minutos por proceso, incluidas las importaciones iniciales y todas las aserciones. Las pruebas integradas de herramientas generadas utilizan el límite de producción sin modificarlo; una regresión separada verifica el límite explícito.

Todas las ejecuciones de CI utilizan máquinas locales: Linux ARM64 para backend, native smoke y Docker; macOS ARM64 para frontend; macOS X64 para documentación. Si falta un ejecutor compatible, los trabajos quedan en cola. Ninguna PR, subida ni validación de versiones recurre a ejecutores de GitHub. Se mantienen los permisos de solo lectura, las dependencias y las restricciones al mismo repositorio; los forks no pueden ejecutarse en las máquinas del propietario.

Los grupos de `concurrency` del flujo de trabajo utilizan un prefijo específico
de CI, el nombre del flujo y el número de PR. Un commit nuevo cancela los trabajos
anteriores en ejecución y en cola solo de esa PR. La cancelación se activa
únicamente para eventos `pull_request`; los demás utilizan el `github.run_id`
único, de modo que las subidas y las comprobaciones reutilizables de versiones
no se cancelan entre sí ni entran en conflicto con el bloqueo de versiones del
flujo que las invoca. Los nombres de las comprobaciones obligatorias, los ámbitos
completos de pruebas, los permisos de solo lectura y las restricciones de forks
se mantienen. Añadir capacidad no elimina las dependencias existentes entre trabajos.

El trabajo de frontend desactiva la caché remota de dependencias en
`setup-node`: omite `cache` y establece explícitamente
`package-manager-cache: false`. Esto evita esperar restauraciones opcionales
atascadas y omite las subidas de caché remota, conservando el almacén local de
pnpm. `pnpm install --frozen-lockfile` sigue instalando y verificando las
dependencias, y todas las comprobaciones de frontend y escritorio siguen siendo
obligatorias. Esto no elimina el acceso a la red necesario para obtener las
dependencias que falten.

El trabajo de frontend nativo solicita explícitamente Python 3.11 gestionado
para macOS ARM64 con `UV_PYTHON=cpython-3.11-macos-aarch64-none` y verifica
`platform.machine()` antes de instalar dependencias. Un intérprete Intel
instalado no debe seleccionar silenciosamente las dependencias x86_64 mediante
Rosetta. El flujo compartido de CI establece un límite de lectura HTTP de 120
segundos, tres reintentos HTTP, un máximo de cuatro descargas simultáneas y dos
hilos de instalación para todas las instalaciones Python directas: frontend,
backend, smoke nativo y documentación. Los trabajos y pasos deben heredar estos
valores sin sobrescribirlos. La comprobación previa del intérprete del frontend
tiene cinco minutos. Las instalaciones completas `uv sync --frozen`, incluido
el smoke nativo, tienen cuarenta y cinco minutos; la instalación congelada de
`docs-ci` tiene quince. Esto admite descargas sin caché en los ejecutores locales.
Estos límites conservan
los entornos nuevos por trabajo, el aislamiento de la caché y todas las pruebas;
no ocultan errores de instalación ni garantizan la disponibilidad de la red.
Las asignaciones de ejecutores, el empaquetado de versiones y las pruebas no cambian.

El CI compartido fija `uv` en `0.10.0` para que el límite de reintentos existente
también cubra los tiempos de espera tras recibir parte de un paquete. Con
`0.9.15`, ese fallo durante la transferencia podía detener la instalación sin
reintentarla, pese a los reintentos HTTP configurados. Se utiliza la
[corrección original de tiempos de espera en transferencias](https://github.com/astral-sh/uv/pull/17875),
no un envoltorio de reintentos ni un plazo más largo. Las descargas completadas
permanecen en la caché del mismo trabajo; una instalación fallida sigue haciendo
fallar el trabajo. Las dependencias congeladas de la app y las versiones del
instalador de Pages y del empaquetado de versiones no cambian.

# Estrategia de pruebas

## Capas de calidad

```mermaid
flowchart TB
    Static["Comprobaciones estáticas\nSintaxis de Python, ESLint, i18n"] --> Unit["Pruebas unitarias\nnormalizadores, políticas, algoritmos"]
    Unit --> Integration["Pruebas de integración\nrutas, almacenamiento, adaptadores"]
    Integration --> E2E["Playwright\nnavegador real y servicios en ejecución"]
    E2E --> Visual["Inspecciones visuales y instantáneas de regresión"]
    Integration --> Deploy["Pruebas básicas de Docker y paquetes"]
```

Ninguna capa es suficiente por sí sola. La compilación del frontend detecta errores de importación y sintaxis, pero no una interacción rota. Una prueba unitaria de ruta no demuestra la integración con el navegador. Una captura de pantalla no demuestra persistencia ni autorización.

## Validación unificada antes de una PR

Preparad primero las dependencias congeladas de JavaScript, ejecución y documentación:

```bash
pnpm install --frozen-lockfile
uv sync --frozen --group docs-ci
uv run --frozen --no-sync python scripts/ci/pre_pr.py --base-ref origin/main
```

En macOS, usad `--resource-profile mac-idle` para la validación local acotada. Sustituye el heap predeterminado por 1536 MiB, ejecuta con prioridad 10, un worker y un hilo de cálculo, y supervisa un presupuesto RSS de 2 GiB para el comando y sus descendientes. Cada fase comienza solo después de 30 segundos de presión de memoria normal. Las comprobaciones estáticas tienen un límite de cinco minutos, excepto el lint completo del frontend, que tiene un presupuesto explícito de diez minutos para el análisis tipado en frío. Las compilaciones mantienen el límite de diez minutos. Las suites completas de Python y del frontend tienen 40 y 25 minutos respectivamente, según los tiempos observados con un solo proceso de pruebas. Las demás suites mantienen el límite de quince minutos.

## Memoria del análisis estático del frontend

`pnpm lint:frontend` descubre los archivos con el recorrido configurado de ESLint
y los comprueba en lotes de hasta 16 archivos, con procesos nuevos y secuenciales.
Cada proceso conserva el servicio de tipos durante un máximo de 192 archivos.
Después de cada lote, cede el control y recoge la memoria temporal antes de seguir.
El descubrimiento no analiza el código ni rellena la caché de lint; solo las
comprobaciones CLI posteriores pueden acreditar el éxito. Cada lote conserva
todas las reglas, la comprobación tipada con project service, las exclusiones y
el umbral de cero avisos. Un lote fallido detiene el comando. `GNOSI_ESLINT_CACHE`
sigue activando la caché basada en contenido. El entorno canónico de validación
conserva esta opción explícita del analizador y sigue aislando los selectores de
la aplicación, las credenciales y los indicadores de pruebas contra servicios
reales. Preparad las cachés reutilizadas con `scripts/ci/prepare_analysis_cache.py`
para que los tipos de fuentes importadas, la configuración y los archivos de
dependencias invaliden los resultados obsoletos; por defecto no se usa caché.
Los límites de heap, RSS y duración
de mac-idle no cambian. Las regresiones comparan el descubrimiento con ESLint real
y cubren errores en lotes posteriores, reglas tipadas, invalidación de caché y
terminación del proceso hijo.

El aviso sostenido durante 2 segundos, la presión crítica, el timeout, el exceso de RSS o un fallo de supervisión detienen los procesos propios y dejan la validación incompleta. No hay reintento automático ni aumento del límite. Mantened detenidos otros jobs de validación; no cerréis aplicaciones del usuario ni carguéis modelos locales durante esta auditoría. Las suites Node de contratos y escritorio usan explícitamente `--test-concurrency=1`.

```bash
uv run --frozen --no-sync python scripts/ci/pre_pr.py --base-ref origin/main --resource-profile mac-idle
```

El entorno Python congelado se comprueba sin instalar paquetes ni eliminar los adicionales.

La entrada directa de Python evita la comprobación automática externa de
dependencias de pnpm. El alias de paquete `check:pre-pr` también está disponible
tras instalarlas. Usad `--quick` para comprobaciones estáticas y contratos de CI,
o `--list` para inspeccionar el plan sin ejecutarlo. Ninguno acredita toda la PR.
El plan completo predeterminado también ejecuta compatibilidad de API, todas
las comprobaciones de tipos del backend y pipeline, la política de recursos
congelados, las suites completas de Python, frontend y escritorio, el build de
producción del frontend y la validación completa de documentación con actualización.

La base indicada mediante `--base-ref` se resuelve una vez a un commit inmutable;
la orden no descarga referencias ni cambia de rama. Informa de `HEAD` y valida
el árbol de trabajo actual, incluidos los cambios seguidos preparados y no
preparados. Resolved conflictos y revisad/preparad o ignorad los archivos no
seguidos antes de empezar, para que las comprobaciones del índice no omitan
código nuevo. Python 3.11 y Node deben tener arquitecturas coincidentes.

Las fases se ejecutan consecutivamente con el heap revisado de Node de 4 GiB
y un solo proceso de pruebas de frontend. El primer error detiene la validación,
conserva el código de salida e identifica la fase fallida; no se reintenta ni
se convierte en éxito. Las herramientas ausentes y las interrupciones siguen
siendo errores. Leed el registro de la primera fase fallida antes de decidir
si la causa es el código, las dependencias o la infraestructura.

El entorno hijo utiliza `GNOSI_VALIDATION_ROOT` y directorios temporales de
datos y vault, desactiva las pruebas contra servicios reales, elimina las
variables de credenciales heredadas y dirige los destinos reales del backend
y navegador a un puerto loopback cerrado. Conserva el directorio personal real.
`UV_NO_SYNC=1`, `UV_FROZEN=1` y `pnpm_config_verify_deps_before_run=error`
impiden instalaciones implícitas en las órdenes hijas; si hace falta, usad la
preparación congelada explícita anterior. La validación no arranca la aplicación
personal, contenedores ni el empaquetado de versiones.

El modo completo regenera intencionadamente la documentación. Revisad y
preparad esos cambios y repetid la validación de documentación previa a la PR
con la misma base; no debe producir diferencias adicionales. Las regresiones
comparan el plan completo con todas las órdenes de validación existentes del
frontend y backend de CI para detectar omisiones cuando esta cambia.

El éxito local no es el éxito de GitHub: las cinco comprobaciones obligatorias
deben pasar en el commit final de la PR, incluidos el arranque nativo real y la
persistencia de Docker en sus ejecutores. La validación local no reproduce
descargas sin caché, planificación de ejecutores, otros sistemas operativos,
instaladores ni despliegues. La orden no publica ni fusiona commits.

Si el código o `HEAD` cambian durante la validación, esta falla y debe repetirse;
solo se excluyen las diferencias previstas de los catálogos generados.

Antes de iniciar una fase mac-idle, la preparación espera como máximo 90
segundos para observar 30 segundos consecutivos de presión normal. Un aviso
reinicia la secuencia normal; la presión crítica, una supervisión ilegible o
la expiración dejan la verificación incompleta sin iniciar la orden. Esta
espera nunca repite una fase iniciada o fallida. Se mantienen el heap, los
hilos, la RSS del árbol de procesos, la parada por aviso o presión crítica
y los plazos de ejecución de cada fase.

## Comprobación unificada de tipos

Ejecute `pnpm typecheck` desde la raíz del repositorio. Comprueba, en este
orden, TypeScript del frontend, mypy estricto de todo el backend (excepto las
pruebas), mypy estricto de todos los archivos Python públicos indexados del
pipeline y, finalmente, la sintaxis Python de backend, pipeline, scripts y
extensiones. Cada error detiene las etapas siguientes y conserva el código de salida.

Las órdenes de raíz, CI y pre-PR usan `scripts/check_backend_types.py`. Cada
ejecución empieza con una caché privada vacía. Procesos nuevos secuenciales
preparan los imports instalados de PyTorch/Transformers usados por el módulo de
manuscritos descubierto y después comprueban ese módulo; un proceso nuevo final
debe comprobar el target completo `backend` sin cambios. Así evita retener
los AST de dependencias cargados en frío junto con todo el backend. El módulo
inicial conserva la identidad y el directorio base de mypy y la precedencia de
stubs; es una optimización, nunca cobertura autoritativa. Si falta, también se
ejecuta el target completo. Los modos de import sensibles a las raíces o los
diagnósticos de configuración usan solo el target completo. Todas las etapas mantienen `--strict`, la exclusión de
pruebas y los imports normales. Los errores, procesos interrumpidos y ediciones
de fuentes o configuración (incluso con tamaño y fechas iguales) hacen fallar la
ejecución. Las cachés compartidas existentes no pueden establecer la aceptación.

Los procesos activan el parser nativo fijado con un hilo de parsing y ningún
proceso trabajador. La CPU declarada solo cambia dentro de cada proceso de la
herramienta. Los targets Python distintos del del intérprete conservan los
diagnósticos de sintaxis del parser original. Se mantienen las dependencias
fijadas, el límite de 2 GiB de RSS del árbol de procesos y el plazo de cada fase.
Las regresiones con la CLI real comparan diagnósticos estrictos, de imports y
versiones, descubrimiento, stubs, ciclos, promoción a raíces, sintaxis inválida,
aislamiento de caché, ediciones y terminación de procesos; también comprueban la
concurrencia del parser con una petición heredada de trabajadores.

La pipeline pública indexada completa usa el mismo ejecutor de caché privada
con `--strict --explicit-package-bases` y todas las rutas Python indexadas
validadas, incluidas pruebas y directorios ignorados indexados. Su localizador
de documentación es el módulo inicial seleccionado por el descubrimiento. No
se aplica la exclusión del backend al target de pipeline; raíz, CI y pre-PR
conservan el punto de entrada de pipeline existente.

La orden del frontend usa la API de la versión fijada de TypeScript con todo el
programa de `tsconfig.json` cargado en cada proceso nuevo y secuencial. Primero
comprueba sintaxis, opciones y diagnósticos globales; después comprueba todos los
archivos resueltos, incluidos imports transitivos y declaraciones, en lotes de
256 archivos costosos. Las declaraciones cubiertas por `skipLibCheck` también se
comprueban con esa opción y no ocupan cuota del lote. Los diagnósticos de
declaración se ejecutan cuando la configuración los activa. No se divide el
proyecto, no se suprimen diagnósticos ni se aceptan resultados de caché. Las
huellas de contenido detectan cambios entre procesos; un resultado ausente o un
proceso fallido deja la verificación incompleta. Los límites de mac-idle se
mantienen. Las regresiones sintéticas comparan diagnósticos con `tsc --noEmit`,
incluidos globales entre lotes, referencias e interrupciones. La orden no acepta
argumentos adicionales; para otras tareas, use `tsc` directamente. No emite
código ni metadatos incrementales.

Los proyectos sintéticos de TypeScript enlazan solo el compilador fijado. Las
pruebas de configuración malformada aportan su propio paquete de tipos ambientales
y comparan los diagnósticos con la CLI real, evitando declaraciones ajenas de
la aplicación. Se mantienen el plazo de cinco segundos y las comparaciones completas.

Las órdenes individuales `typecheck:backend-boundaries` y
`typecheck:pipeline` siguen disponibles. Es una comprobación estática:
no sustituye lint, pruebas unitarias, builds, flujos de navegador ni validación
del despliegue. Superarla no acredita la eliminación de todos los límites
con `Any` explícito. La regresión comprueba los ámbitos completos y utiliza
ejecutables simulados aislados en POSIX para verificar el orden y la propagación
de errores; no acredita la ejecución en Windows.

## Pruebas del backend

Pytest cubre servicios, dependencias de rutas, normalización, almacenamiento, seguridad, concurrencia y regresiones. Las pruebas utilizan directorios temporales para vaults y datos locales. Los proveedores externos se sustituyen por stubs salvo que la prueba esté marcada explícitamente como live/E2E.

Las suites importantes incluyen:

- Autenticación, PAT, inicialización del workspace, roles e interfaces públicas.
- Confinamiento de rutas, escrituras seguras, ETags, condiciones de carrera, registro y sidecars.
- Fórmulas, rollups, filtros tipados, relaciones, planificación y tareas programadas.
- MIME/CID del correo, fusión de contactos y vCard, confinamiento de calendario y recordatorios.
- Enrutamiento de IA, habilidades, resiliencia MCP, confirmaciones y herramientas generadas.
- Complementos, importaciones, citas, normalización de lectores, XSS y SSRF.

## Pruebas del frontend

Vitest cubre componentes, hooks, registros, utilidades de formato, lógica tipada de vistas y comportamiento del estado. ESLint y la compilación de producción con Vite son obligatorios. `check:i18n` verifica que las claves referenciadas de textos visibles para el usuario existan en todos los idiomas.

La compilación debe terminar con cero errores. Las advertencias existentes no son permiso para añadir nuevas advertencias sin revisión.

Los límites de propiedad se comprueban con `gnosi/feature-boundaries` en ESLint.
La ampliación revisada prevé un manifiesto de entradas públicas exactas en
`frontend/feature-public-entries.json`, con un motivo por ruta.
Los consumidores externos a una feature usan su raíz/`index` o una entrada
explícitamente revisada; los archivos vecinos no listados siguen siendo privados.
Se comprueban imports estáticos, reexports, imports diferidos literales e imports
de tipos TypeScript. El manifiesto no debe crear un agregador de carga inmediata
ni alterar los límites de carga diferida.

Las reglas `shared` → ninguna feature/`app` y features → ningún `app` son
incondicionales, también para tipos y entradas del manifiesto. Los módulos
internos de una feature pueden usar imports locales. Los contratos globales de
código están en `frontend/tests/contracts/`; el guardrail complementa el lint AST.
Se debe verificar la implementación después del traslado; esta documentación
no acredita que la verificación global haya pasado.

En máquinas con recursos limitados, ejecute las comprobaciones de compilación y
tipado que consumen mucha CPU por separado de la suite completa con DOM real.
Si el trabajo en paralelo provoca que las pruebas agoten sus plazos, repita la
suite afectada de forma aislada y después la suite completa con un número acotado
de workers (por ejemplo, `pnpm --filter @gnosi/frontend exec vitest run
--maxWorkers=2 --minWorkers=2`). Mantenga intactas las aserciones y los plazos;
superar una ejecución aislada no demuestra que la suite completa pase.

## Límites de tamaño de producción

El build del frontend ejecuta `scripts/check-bundle-size.ts` después de Vite.
Los límites fijos, en bytes JavaScript sin comprimir, son: archivo de entrada
1.400.000; fragmento mayor 1.800.000; editor vendor 1.550.000; tldraw vendor
1.350.000; ruta de configuración 600.000. Un fragmento revisado ausente o
duplicado hace fallar la comprobación. Las pruebas cubren URL de despliegue
relativas, de raíz y con prefijo, crecimiento y fragmentos ausentes. El tamaño
del archivo de entrada no mide todo el grafo inicial de dependencias, la
transferencia comprimida ni el tiempo de arranque. El aviso existente de Vite
de 1.500 kB sigue visible; estos límites evitan crecimiento, no acreditan un
rendimiento óptimo.

## Pruebas visuales y de extremo a extremo

La comprobación obligatoria `native-smoke` ejecuta ahora `scripts/ci/browser_acceptance.py`.
La misma aceptación forma parte de la validación local completa antes de una PR.
Construye el frontend de producción e inicia una previsualización loopback propia
y el backend de producción con autenticación real y datos temporales. Ejecuta
los proyectos anónimo, de contratos sintéticos, autenticado, de accesibilidad
y de trabajo diario con un solo proceso y sin reintentos. Los informes vacíos,
fallidos, inestables o con pruebas omitidas no acreditan aceptación. Las capturas
visuales de macOS siguen siendo una comprobación específica de plataforma y no
se atribuyen al job Linux.

El runner conserva todos los casos y comprueba sus identificadores exactos. Accesibilidad utiliza grupos de seis casos; «disposable-web» utiliza grupos con un objetivo de doce, manteniendo cada archivo completo para preservar hooks y series. Un archivo mayor se mantiene entero y sigue sujeto al mismo límite de memoria. No cambian los reintentos, los plazos ni el proceso único.

La fixture crea usuarios owner/viewer sintéticos, dos vaults y una tabla con datos.
La aceptación diaria edita con el editor real, reabre la página guardada, comprueba
el aislamiento de vaults y exige que un viewer no pueda sobrescribirla. Después
reinicia el proceso real del backend y comprueba que contenido y metadatos
persistan. Las suites con API simulada acreditan solo el frontend. Los proyectos
crítico y de reinicio utilizan rutas y persistencia reales.

Una fixture nueva en modo personal utiliza después el selector real de vaults para salir de una página abierta del primer vault y abrir contenido del segundo. Ambos modos exigen autenticación y mantienen datos y secretos de firma separados. Cada proyecto de navegador seleccionado debe ejecutar una prueba superada.

`GNOSI_VALIDATION_ROOT` delimita los datos y desactiva la lectura de archivos de
entorno y del almacén de credenciales. El navegador no tiene transporte externo
fuera de los dos puertos loopback propios. La fixture también rechaza sockets externos
y escrituras fuera de su raíz. No toma servicios personales ni puertos ocupados.
La construcción conserva la validación de activos del lector y los límites de
tamaño. El informe vincula el commit, el diff y el inventario compilado, y falla
si cambian durante la prueba. La evidencia de código y navegador no acredita
por sí sola el paquete de escritorio instalado.

La protección del proceso de aceptación resuelve las llamadas a `os.open` relativas a un descriptor con la ruta real del descriptor de directorio, mediante `F_GETPATH` en Darwin o `/proc/self/fd` en Linux, y comprueba su identidad antes de aplicar la política de rutas existente. Un contexto de auditoría acotado proporciona la ruta completa que omite el evento de apertura de Python; se conservan la operación original relativa al descriptor y el comportamiento de `os.supports_dir_fd`. Los descriptores no verificables se rechazan. Las regresiones cubren las lecturas propias de `.gnosi` y el rechazo de lecturas de credenciales y escrituras externas mediante descriptores de directorio.

Ejecute `uv run --frozen --no-sync python scripts/ci/browser_acceptance.py` para
crear un directorio nuevo de evidencia ignorada, o indique uno nuevo con `--output`.
La configuración Playwright habitual sigue conectándose a servicios existentes
seleccionados explícitamente. La creación y propiedad de servicios se limita
a este lanzador de aceptación.

El lanzador de aceptación reserva dos puertos de loopback distintos por ejecución.
Use `--frontend-port` y `--backend-port` solo para fijarlos explícitamente.
Si el puerto indicado está ocupado, la prueba falla sin conectarse al servicio existente.

Playwright se ejecuta como un proyecto del host contra la aplicación nativa. La configuración anónima cubre el arranque y el comportamiento público; la autenticada cubre la funcionalidad del workspace. Las pruebas de dominio ejercitan Vault, paneles, correo, calendario, contactos, dibujos, automatización, chat del agente y navegación.

Las instantáneas visuales cubren páginas representativas de escritorio y móvil. Ante un cambio de interfaz, inspeccione la página renderizada, pulse el control modificado, observe la consola y tome una captura. Confirme que los modales, las capas superpuestas, las notificaciones emergentes y los menús utilizan el sistema registrado de z-index y no bloquean la interacción.

## Control de accesibilidad

El proyecto `accessibility` de Playwright es un control bloqueante de WCAG 2.2
AA. Ejecuta axe sobre doce rutas seleccionadas del producto en los
temas claro y oscuro, incluidos el contraste de color, las etiquetas, las
regiones y las relaciones ARIA. El marcado propio de la aplicación siempre
permanece dentro de la auditoría y la suite no mantiene una lista permanente de
infracciones permitidas. Los datos de prueba deterministas activan los
módulos opcionales de la matriz de rutas, y cada ruta también falla si el
navegador genera un error de página no controlado; una superficie rota no
puede superar axe.

Antes del análisis, cada caso exige la URL canónica esperada y una superficie
visible propia de la funcionalidad, sin esqueleto de carga ni aviso de
complemento desactivado. No recarga la página para reintentar un arranque
fallido. La prueba del enlace de salto verifica el borde visible de dos píxeles
y el subrayado de teclado; la navegación al grafo sigue el enlace del vault.
Las capturas de multimedia y del centro de control conservan evidencia del
contraste en claro y oscuro. Un resultado verde cubre estos casos y estados,
no todas las interacciones, tecnologías de asistencia, datos personales ni la
conformidad completa con WCAG.

Las comprobaciones de interacción complementan axe en aspectos que el análisis
estático no puede demostrar: navegación de salto, foco visible y orden lógico,
manejo completo por teclado, desplazamiento del foco entre pestañas móviles,
Escape en diálogos cancelables, confinamiento y restauración del foco, nombres
accesibles y anuncios de cambio de ruta. Los cambios compartidos de foco,
modales, navegación o tokens de color deben superar este proyecto antes de una release.

El estilo global de foco utiliza el atributo `data-focus-modality` en la raíz
del documento. La activación con puntero elimina los contornos genéricos; con
teclado se aplican indicadores contextuales: el borde existente en los campos,
subrayado en los enlaces y contorno en los controles sin borde. Los títulos
editables del Vault conservan únicamente el cursor de escritura. Las pruebas
unitarias cubren los cambios de modalidad y las pruebas de navegador, el foco
con puntero y teclado en los temas claro y oscuro.

## Pruebas de despliegue

El constructor de imágenes de CI registra la revisión Git extraída en
`org.opencontainers.image.revision` y un identificador único de la invocación en
`io.gnosi.ci.build-id`. Se deben listar y eliminar correctamente las imágenes de
destino existentes, sin forzar imágenes en uso. Tras cada construcción, incluso
si termina con código cero, la inspección debe devolver ambas etiquetas
coincidentes. Un fallo del cliente posterior a la carga solo puede recuperarse
con esta evidencia; una imagen anterior del mismo commit también falla porque
su identificador de invocación es diferente. Los metadatos ausentes o malformados
y los fallos de inspección o eliminación siguen siendo errores. La prueba real
de arranque y persistencia sigue siendo obligatoria.

La imagen del backend ahora utiliza `uv` `0.10.0` con `UV_HTTP_TIMEOUT=120`,
`UV_HTTP_RETRIES=3`, `UV_CONCURRENT_DOWNLOADS=4` y `UV_CONCURRENT_INSTALLS=2`
explícitamente en la orden de instalación congelada. Las variables del workflow
no se heredan implícitamente dentro de las construcciones Docker. Estos valores
solo afectan a la instalación, no al entorno de ejecución de la aplicación. Las
pruebas de regresión comparan el instalador y los límites con la CI compartida
y rechazan valores ausentes, cambiados o duplicados. Las dependencias de la
aplicación, los lockfiles, la asignación de ejecutores y el empaquetado de
versiones no cambian.

La CI de Docker valida Compose, construye ambas imágenes y ejecuta
`scripts/smoke_docker.sh`. La prueba comprueba el backend y el frontend en marcha,
recrea los contenedores y verifica un marcador sintético en `/data`. Su limpieza
de salida solo afecta a su proyecto Compose con nombre único, incluidos los
volúmenes de prueba de ese proyecto.

La limpieza final ejecuta `scripts/ci/prepare_docker_runner.py --cleanup`: retira
solo las etiquetas de imagen `gnosi-frontend:ci` y `gnosi-backend:ci` sin forzar
imágenes en uso, limpia la caché de construcción no utilizada y regenerable,
y verifica al menos 12 GiB libres. Nunca limpia globalmente contenedores,
redes ni volúmenes. Una orden de limpieza de caché finalizada que informa de
`context deadline exceeded` se puede repetir hasta tres intentos totales,
separados por cinco segundos. Cada intento tiene un límite de proceso de
120 segundos; los pasos de capacidad y limpieza final tienen límites de diez
minutos. Otros errores, un límite de proceso agotado, los reintentos agotados
o el espacio insuficiente siguen haciendo fallar el check. Nunca se omiten
las construcciones ni la prueba de persistencia.

La eliminación de imágenes tiene una recuperación limitada propia: si se agota
el límite de proceso de 60 segundos, una consulta correcta debe confirmar si
todavía existe la etiqueta exacta de CI. Su ausencia verificada completa la
eliminación. Si sigue existiendo, se permite un reintento tras cinco segundos,
comprobando de nuevo su presencia antes de eliminarla. Una inspección fallida,
una imagen en uso o un segundo timeout con la etiqueta todavía presente siguen
siendo errores. Se mantienen el límite exterior de diez minutos y la
comprobación final de 12 GiB.

El trabajo de frontend aplica el presupuesto revisado de 4 GiB de
heap de Node a todo el trabajo para que lint, comprobación de tipos, pruebas y
build de producción compartan el mismo contrato de memoria previsible.
Las pruebas de política de versiones de escritorio verifican las asignaciones locales exactas y todo el entorno de recursos Node/Python. Las pruebas de mutación rechazan ejecutores de GitHub, asignaciones locales modificadas, presupuestos ausentes y sobrescrituras por paso. Los cambios de CI requieren toda la suite de escritorio y los contratos de planificación Python.

La CI de Electron configura paquetes para macOS arm64/x64, Linux arm64 y
Windows x64. Configurar esa matriz, pasar pruebas unitarias desktop o comprobar
una migración sintética del perfil del navegador no valida los instaladores
ni el backend congelado. Cada arquitectura requiere evidencia de instalación,
arranque, persistencia y actualización desde 2.x. Actualmente, macOS utiliza
actualizaciones manuales mediante el instalador. Una ejecución local en macOS
no acredita las otras plataformas: no publique 3.0 antes de superar toda
la matriz de release.

## Correspondencia entre cambios y pruebas

| Cambio | Pruebas mínimas |
| --- | --- |
| Solo documentación revisada | Comprobación del generador, validador, compilación estricta de documentación y prueba básica del portal en el navegador. |
| Lógica de generación de catálogos | Pruebas unitarias del generador, determinismo entre dos ejecuciones, validador y compilación estricta de documentación. |
| Comportamiento del backend | Regresión acotada con pytest y suite de integración afectada. |
| Comportamiento del frontend | Vitest cuando sea viable, comprobación i18n, compilación de producción, acción en el navegador y captura. |
| Accesibilidad o token compartido de interfaz | Vitest de la primitiva, paridad de los cuatro idiomas, matriz axe en claro y oscuro, pruebas de teclado y captura del navegador. |
| Autenticación, seguridad o comportamiento de rutas | Pruebas negativas e intentos de acceso entre ámbitos, además del caso correcto. |
| Despliegue o dependencias | Verificación nativa y CI de Docker o empaquetado, según corresponda. |

## Catálogo de pruebas

El [catálogo de pruebas](../generated/tests.md) generado enumera los archivos de pruebas propios y las señales de navegación. La recopilación del ejecutor sigue siendo la fuente autoritativa del número de pruebas ejecutables.

## Resultados de tipos del frontend verificados explícitamente

La pareja opcional `GNOSI_TYPECHECK_CACHE` y `GNOSI_TYPECHECK_CACHE_SHA256` vincula un manifiesto privado y propio, el ayudante fijo `verify-typecheck-cache.py` y el ejecutable Python bloqueado antes de ejecutarlo. Verifica una fase completa de tipos realmente finalizada y todas las huellas actuales de fuentes, configuración, dependencias, enlaces simbólicos y Node. Solo pueden diferir archivos de calidad no TypeScript revisados explícitamente; la función original completa `typecheck()`, el compilador, el trabajador, las raíces y las reglas no cambian. Una validación global posterior fallida sigue fallida.

Sin la pareja se ejecuta el comprobador original intacto. Los vínculos parciales, malformados u obsoletos fallan sin alternativa ni reintento. La verificación correcta muestra `VERIFIED_CACHED_WHOLE_FRONTEND_TYPES`, sin inventar lotes semánticos actuales. El entorno pre-PR expone la pareja solo a la fase exacta `Frontend types` y elimina ambas claves de cualquier otra fase, incluidas las pruebas del frontend. Los límites, la limpieza y las demás obligaciones de validación se mantienen.

## Validación interactiva explícita en macOS

El perfil separado y opcional `mac-interactive` se selecciona con `--resource-profile mac-interactive` cuando la validación debe convivir con `Codex` abierto. Requiere 30 segundos continuos de presión no crítica dentro de la misma ventana previa de 90 segundos. El nivel de aviso del anfitrión `2` se registra como convivencia, incluidos los cambios de nivel durante el trabajo propio; no detiene este perfil. El perfil original `mac-idle` y el comportamiento de `--resource-profile mac-idle` no cambian: se requieren 30 segundos normales y un aviso sostenido durante dos segundos detiene el trabajo propio. Los resultados interactivos deben identificar el perfil y no pueden presentarse como aceptación estricta en reposo.

Ambos perfiles se detienen ante el nivel crítico `4`, sondas de presión desconocidas o fallidas, RSS propio superior a 2 GiB, plazos o procesos hijos huérfanos. Mantienen el techo Node de 1536 MiB, un trabajador/hilo, nice 10, límites de 300 segundos para las comprobaciones estáticas y 600 para las compilaciones, y sondas de procesos de dos segundos. El lint completo del frontend tiene 600 segundos. Las suites completas de Python y del frontend tienen 2.400 y 1.500 segundos respectivamente. Las demás suites y regresiones tienen 900 segundos.

La suite completa de Python puede guardar bytecode reutilizable en la caché temporal de la validación. Las demás fases mantienen desactivada la escritura de bytecode. La validación elimina la caché junto con el resto del entorno temporal. En los perfiles acotados, la suite completa del frontend usa un solo hilo de Vitest con aislamiento por archivo para reducir el tiempo de arranque de los procesos.

El modo interactivo solo cambia el tratamiento de los avisos observados de presión de fondo; no añade reintentos, alternativas silenciosas, aumentos de recursos ni obligación de cerrar aplicaciones. La limpieza propia y las demás obligaciones de validación siguen siendo obligatorias.

Las pruebas de scripts de shell reutilizan un ejecutable sintético inmutable por suite mediante enlaces duros locales de cada prueba. Esto evita que macOS vuelva a evaluar ejecutables nuevos con contenido idéntico. Cada prueba conserva sus rutas de comandos, checkout, entorno, entradas y registros; eliminar un comando solo afecta a esa prueba. Los scripts reales y todas las aserciones siguen ejecutándose. Se mantienen la cobertura completa, la ejecución en serie y los límites de recursos y tiempo.

La memoria RSS del árbol de procesos se lee directamente del sistema con psutil, incluyendo el grupo propio, los descendientes que cambian de grupo y los hijos reasignados que ya se seguían. Cada observación conserva el plazo estricto de dos segundos. La falta de datos, los errores de acceso y las observaciones fuera de plazo hacen fallar la validación; no se cuentan como memoria cero ni se reintentan silenciosamente. Los procesos terminados pueden desaparecer normalmente. El monitor evita iniciar repetidamente un `ps` global y su bloqueo de inicio bajo carga compartida. Los límites de memoria, presión, trabajadores y fases se mantienen.
