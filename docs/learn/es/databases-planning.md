# Organiza registros y planifica el trabajo

Una base de datos agrupa tablas. Una tabla define propiedades de registros que son páginas; sus vistas muestran los mismos registros de distintas formas.


Los campos Fecha comparten un editor con modalidad puntual o período y horas opcionales independientes. Un período puede abarcar varios días con horas de inicio y fin; el fin puede quedar pendiente. La duración natural cuenta días de calendario inclusivos sin horas, y horas transcurridas con horas. Cambiar de modalidad conserva el intervalo y las horas guardadas; las opciones de planificación siguen disponibles. El inicio, el fin, la duración, la repetición y la ayuda de las reglas de planificación siguen el idioma seleccionado de la interfaz.

En una vista insertada en una página, un filtro como **Contenedor = Esta página** rellena automáticamente ese campo con la página contenedora al añadir un registro. Funciona con cualquier tabla, también con plantillas y subitems. Así, los registros nuevos permanecen en la vista cuando el valor que faltaba era esa relación con la página.

Pasa el puntero por una propiedad de imagen o por el nombre o el botón de apertura de un archivo de imagen para ver una vista previa más grande en las propiedades de página, tablas, galerías y canales. Los enlaces a imágenes de las propiedades URL también muestran una vista previa. Enfocar un enlace o botón con el teclado muestra la misma vista previa; **Esc** la cierra. Las miniaturas y las acciones de clic siguen disponibles.

## Antes de empezar {#before-you-begin}

Un Vault con escritura. Las vistas generales forman parte del conocimiento; la programación avanzada de proyectos requiere Planificación.

## Pasos {#steps}

1. En Conocimiento, elige **Crear una BD** o **Añadir base de datos** y llámala “Proyecto de lectura”. Dentro crea la tabla “Fuentes”: crear el grupo no crea una tabla.

2. Añade propiedades como estado y fecha. Utiliza estados coherentes, por ejemplo “Por leer”, “Leyendo” y “Leído”.

3. Crea dos registros y completa sus propiedades. Despliega **Contenido** bajo la tabla para abrir las páginas y **Vistas** para encontrar las vistas guardadas.

4. Crea una vista filtrada de fuentes pendientes. Elige tablero o calendario cuando los campos de estado o fecha lo permitan y comprueba qué registros coinciden con el filtro.

5. Para programar tareas, activa Planificación y configura semana laboral y festivos. Prueba inicio, duración y dependencias en un ejemplo pequeño antes de aplicarlo a un proyecto real.

6. Consulta la ayuda junto a la restricción de fecha para entender la regla. Comprueba el final calculado según los días laborables.

Para leer las notas seguidas, abre la configuración de la galería y elige **Tamaño de las tarjetas → Ancho completo** y **Vista previa → Contenido**. Las tarjetas ocupan todo el ancho de la vista, quedan una debajo de otra y crecen según el texto. En una galería agrupada, **Espacio** despliega el grupo enfocado y entra en la primera nota; **Esc** desde una nota vuelve a la cabecera del grupo y lo pliega. Un segundo **Esc** vuelve a la vista. El clic en la cabecera sigue plegando y desplegando el grupo.

En el **cronograma**, elige **Día**, **Semana**, **Mes**, **Año**, **Hoy** o **Encuadra el proyecto**. Ajusta el ancho de los títulos y contrae las fases. Con un período o campos de inicio y final editables, arrastra una barra para mover la tarea y sus extremos para alargarla o acortarla. Arrastra el punto de conexión del final de una tarea hasta la barra de una sucesora para añadir una dependencia de final a inicio. Los cambios se guardan en los registros compartidos con la tabla; las sucesoras afectadas se recalculan aunque estén ocultas por filtros. Se rechazan los ciclos. **Deshacer el cambio del cronograma** restaura la última operación durante la sesión de la vista. **Esc** cancela un arrastre. Con una barra enfocada, las flechas la mueven y **Mayúsculas + flecha** ajusta el final. Los registros sin fechas muestran **Define las fechas**; los hitos tienen forma de rombo.

Para eliminar una dependencia, haz clic en la línea que conecta las tareas y confirma **Eliminar dependencia**. Se conservan las fechas y puedes deshacer el cambio.

## Deshaz un cambio de título guardado {#undo-title}

Pulsa Intro para guardar el título o Esc para cancelar. Después de guardar, usa **⌘Z** en Mac o **Ctrl+Z** en otros sistemas dentro de la tabla. Si el registro ha cambiado entretanto, actualízalo y compara el título actual antes de volver a editarlo.

## Resultado esperado {#expected-result}

Puedes consultar registros en distintas vistas y explicar la fecha calculada de una tarea.

## Si algo falla {#troubleshooting}

Una vista vacía puede tener un filtro restrictivo. Revisa fechas, estados y dependencias antes de recrear registros. Gnosi mantiene las fechas de creación y modificación; no son fechas de planificación editables.

## Guías relacionadas {#related-guides}

- [Crea páginas, enlaces y adjuntos](pages-files.md)
- [Activa complementos, conecta servicios y automatiza](integrations-automations.md)

## Formularios públicos de tabla <span id="formularios-publicos-de-tabla" data-learn-alias=""></span> {#public-table-forms}

Activa **Compartición externa**, abre una tabla y elige **Formularios públicos**. Publica un formulario con título, descripción, preguntas seleccionadas, ayuda, campos obligatorios y caducidad. Admite texto, números, fechas, correo, URL, teléfono, casillas y opciones de la tabla. No expone fórmulas, relaciones ni campos internos.

Comparte el enlace desde un servidor de Gnosi accesible a los destinatarios. Pueden responder sin cuenta y no pueden consultar registros existentes. Cada respuesta aceptada crea una página en la tabla fijada mediante el proceso habitual. Reintentar un envío interrumpido conserva la identidad de la petición y no duplica el registro. Revoca el enlace para detener nuevas respuestas. Retirar el permiso de escritura del propietario o cambiar el esquema de un campo expuesto también detiene el formulario.

Los enlaces siempre caducan: elige 7, 30, 90 o 365 días al publicar. Publica un formulario nuevo cuando necesites otro enlace tras el vencimiento.

## Volver a un registro sin perder la posición <span id="volver-a-un-registro-sin-perder-la-posicion" data-learn-alias=""></span> {#return-to-a-record-without-losing-your-place}

Abrir y cerrar un registro conserva la posición de desplazamiento de la tabla, la selección y los grupos desplegados. Las actualizaciones en segundo plano mantienen, siempre que es posible, la edición de celdas activa y el foco del teclado. Cambiar el nombre de un registro mantiene el título coherente entre la página y la tabla. Si sales de una tabla mientras se carga un registro, su respuesta tardía no lo vuelve a abrir sobre tu nueva selección.
