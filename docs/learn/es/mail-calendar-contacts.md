# Utiliza correo, calendario y contactos

Conecta las cuentas necesarias e identifica qué fuente es propietaria de cada mensaje, evento o contacto.

## Antes de empezar {#before-you-begin}

Activa Correo, Calendario y Contactos según necesites. Las cuentas externas requieren credenciales o autorización; los eventos y contactos locales no requieren nube.

## Pasos {#steps}

1. En Integraciones, añade la cuenta y prueba la conexión. El correo utiliza IMAP/SMTP; los calendarios admiten Google Calendar o CalDAV; los contactos Google o CardDAV, además de entradas locales.

2. Abre Correo y elige cuenta y carpeta. Lee un mensaje y prepara un borrador; revisa destinatarios y adjuntos antes de enviarlo.

3. Abre Calendario y selecciona las fuentes visibles. Crea un evento en el calendario local o externo previsto y comprueba zona horaria, inicio, final y repetición.

4. Abre Contactos y crea uno local ficticio o sincroniza una fuente autorizada. Comprueba el origen antes de editar datos del proveedor.

5. Utiliza una sugerencia de contacto en un borrador o campo de asistentes y verifica la dirección: nombres parecidos pueden ser personas distintas.

6. Para grabar reuniones, activa la función correspondiente y concede permisos del dispositivo. La transcripción y las notas generadas necesitan sus servicios configurados.

## Lee un mensaje y reacciona {#read-and-react}

La barra adaptable, las reacciones y el nuevo ajuste de los boletines dependen de la versión de Gnosi que tengas instalada. Si no ves el selector de reacciones, puedes redactar una respuesta al mensaje.

Oculta una cuenta en la barra lateral para filtrar el buzón. Se sigue sincronizando y puedes usarla para enviar. Navega con ↑ y ↓. Pulsa Intro o haz clic en el cuerpo del mensaje para desplazarte con las flechas. ⌘Intro abre el mensaje en una ventana nueva. Esc cierra el lector y devuelve el foco a la lista. En la configuración del correo puedes gestionar las imágenes externas y los remitentes autorizados. En Apariencia, elige si los mensajes HTML siguen el tema de la aplicación o mantienen el fondo claro u oscuro.

Para ver mejor un boletín, amplía la ventana de Gnosi u oculta la barra lateral de buzones. Las tablas y las imágenes se adaptan al espacio disponible y los logotipos pequeños conservan el límite de tamaño del remitente.

En ventanas estrechas, busca en **Más** las acciones que no quepan. Abre el selector de reacciones del mensaje concreto del hilo. **Al elegir un emoji, se envía de inmediato al remitente de ese mensaje.** Puede llegarle como correo. Cierra el selector sin elegir nada para cancelar. Si no puedes identificar un único remitente, prepara un borrador y comprueba la dirección.

## Antes de volver a enviar {#delivery}

Si solo se han rechazado algunas direcciones, Gnosi conserva el borrador y los adjuntos. Comprueba los destinatarios aceptados y rechazados. Reenvía solo a las direcciones rechazadas. Si el resultado es incierto, también cuando Gmail no ha podido confirmar la copia, comprueba **Enviados** de la cuenta emisora y espera a que termine el envío en curso. Repetirlo puede crear duplicados.

## Recordatorios y desplazamientos {#reminders-travel}

Las citas nuevas tienen recordatorios 120 y 10 minutos antes. Cámbialos o desactívalos en **Configuración → Cuentas → Calendario**. Las citas existentes conservan sus ajustes. Edita una cita para añadir hasta cinco avisos o quitarlos todos. Los avisos locales requieren que el planificador esté en marcha.

En las citas del Vault y Google puedes indicar por separado los tiempos de ida y vuelta. En las citas nuevas de Google con hora y sin repetición, Google puede mostrar dos bloques privados de tiempo ocupado sin invitados. Gnosi muestra una sola cita. Edítala en Gnosi para ajustar los bloques.

## Varios datos de contacto {#contact-fields}

Edita el contacto y añade una fila para cada teléfono, correo o dirección. Identifica las entradas y comprueba la dirección principal antes de enviar. Agrupa los contactos con etiquetas. Revisa la fuente antes de sincronizar. Se conservan los datos locales que el proveedor no aporta.

## Resultado esperado {#expected-result}

Puedes encontrar correo de una cuenta, un evento en el calendario previsto y un contacto de origen conocido.

## Si algo falla {#troubleshooting}

Si faltan datos, revisa autorización y filtros. Ocultar un evento no lo elimina del proveedor. Evita reconectar cuentas o reenviar mensajes mientras la operación anterior siga sin resolverse.

## Guías relacionadas {#related-guides}

- [Activa complementos, conecta servicios y automatiza](integrations-automations.md)
- [Preguntas frecuentes y recuperación](troubleshooting.md)

## Escritura CalDAV y videollamadas <span id="escritura-caldav-y-videollamadas" data-learn-alias=""></span> {#caldav-writes-and-video-calls}

Los calendarios CalDAV con permiso de escritura, incluido iCloud, permiten crear, editar y eliminar eventos individuales. Las modificaciones conservan el UID, las zonas horarias, las fechas de día completo y las propiedades iCalendar no modificadas. El ETag del proveedor evita sobrescribir cambios simultáneos; actualiza el evento antes de volver a editarlo si hay un conflicto. Las series recurrentes CalDAV siguen siendo de solo lectura en Gnosi.

Si el proveedor ofrece un enlace de vídeo, abre la cita y pulsa **Entrar en la videollamada**. El enlace se abre en el navegador.

## Disponibilidad y reservas públicas <span id="disponibilidad-y-reservas-publicas" data-learn-alias=""></span> {#availability-and-public-bookings}

Abre **Disponibilidad** en el panel lateral del calendario. Selecciona todos los calendarios que deben bloquear reservas, incluidos los eventos locales de Gnosi y calendarios de varias cuentas. Configura zona horaria, días y horas laborables, duración, margen, antelación y horizonte de reserva. Consulta las franjas, elige un destino entre los calendarios seleccionados y crea un enlace. Puedes copiar y revocar los enlaces publicados.

Los visitantes eligen una franja e indican su nombre y correo. Gnosi vuelve a comprobar la disponibilidad antes de crear la cita. Si no puede consultar algún calendario, las reservas se detienen. Si el resultado de una escritura es incierto, la franja sigue bloqueada y la reserva queda pendiente; verifica el calendario de destino antes de crear otra. Las cuentas externas solo están disponibles para reservas públicas del propietario del espacio personal.

El enlace público requiere que sus destinatarios puedan acceder al servidor web de Gnosi. Una dirección localhost o de escritorio solo funciona en ese dispositivo; crear el enlace no publica ni expone la instalación.
