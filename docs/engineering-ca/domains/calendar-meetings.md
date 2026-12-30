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

# Calendari i reunions

## Responsabilitat <span id="reversio" data-section-alias=""></span>

El calendari aplega les cites locals del Vault i les dels comptes de Google Calendar i CalDAV connectats. Permet triar calendaris, crear, consultar, modificar i eliminar cites, enviar invitacions i respondre-hi, consultar la disponibilitat, geocodificar adreces, configurar recordatoris, amagar cites i exportar-les en format ICS. Les reunions es poden enregistrar, transcriure i resumir en notes amb IA.

El mòdul `features/calendar/` gestiona la pàgina, la selecció de fonts, la cerca, les recurrències i els diàlegs amb tipatge estricte. L’entrada pública ajorna la càrrega del mòdul fins que cal. Els components que també utilitzen el Vault i Correu continuen compartits. Es mantenen els adaptadors dels proveïdors, la supervisió dels recordatoris i les dades dels esdeveniments.

`features/meetings/` gestiona la gravadora flotant, la captura i pujada de l’àudio i la presentació dels recordatoris. L’entrada pública carrega per separat la gravadora i els recordatoris. L’aplicació comprova que els complements corresponents estiguin actius. Es mantenen els permisos de gravació, les consultes periòdiques, la navegació i les dades intercanviades.

La interfície HTTP conserva el contracte de resposta amb tipatge estricte. El servei de geocodificació de Calendari normalitza les etiquetes de Photon, rebutja URL, valida els resultats i n’elimina els duplicats. L’adaptador valida les dades del proveïdor.

El servei híbrid té un adaptador de Google i un de genèric per a CalDAV. La detecció de comptes CalDAV funciona amb les URL configurades de Nextcloud, iCloud, Fastmail, Radicale i servidors compatibles. El proveïdor d’emmagatzematge no altera el comportament de l’espai de treball.

La ruta híbrida consulta directament els proveïdors externs. Obrir el calendari no inicia una segona sincronització amb el Vault. Així, l’actualització de l’índex de pàgines no duplica ni endarrereix les lectures de Google i CalDAV. Els fitxers Markdown que ja hi ha a `Calendar/External` es conserven com a dades de l’usuari. L’aplicació web ha deixat d’actualitzar aquesta còpia antiga.

## Agregació d’esdeveniments <span id="esdeveniment-agregregacio" data-section-alias=""></span>

En passar el cursor sobre una cita d’un calendari connectat se’n mostren el títol, l’hora i els detalls disponibles, també quan es pot editar. Per a les pàgines locals del Vault es mostra la previsualització de la pàgina.

Cada calendari es pot amagar per separat. Quan es torna a obrir la pàgina, les preferències desades tenen prioritat sobre la visibilitat heretada del compte, fins i tot si s’han descobert nous calendaris.

La ruta determina l’espai de treball i les integracions seleccionades. Després normalitza els esdeveniments externs i els locals en Markdown i els retorna en una mateixa resposta. Per modificar un esdeveniment cal identificar també el compte i el calendari d’origen, perquè l’identificador es pot repetir.

Amagar un esdeveniment crea una marca local reversible. El proveïdor conserva la cita. En treure la marca, la cita torna a aparèixer a la consulta següent.

## Modificació d’esdeveniments <span id="flux-de-la-mutacio" data-section-alias=""></span>

```mermaid
sequenceDiagram
    participant UI as Interfície del calendari
    participant API as Rutes de calendari
    participant Resolver as Selecció de la integració
    participant Provider as Google o CalDAV
    participant Vault as Pàgina de la cita local
    UI->>API: Crea, modifica, elimina, respon o convida
    API->>Resolver: Identifica el compte i comprova els permisos d’edició
    alt Cita externa
        Resolver->>Provider: Operació específica del proveïdor
        Provider-->>API: Cita normalitzada o error
    else Cita del Vault
        Resolver->>Vault: Operació Markdown dins del Vault
        Vault-->>API: Cita local actualitzada
    end
    API-->>UI: Resposta unificada
```

## Recordatoris i notes de reunió <span id="recordatoris-i-notes-de-reunio-info-whatsthis" data-section-alias=""></span>

La configuració determina l’antelació i el comportament dels avisos. El servei agrupa les cites properes i evita que dues peticions simultànies generin recordatoris duplicats. La interfície mostra els avisos actius i permet obrir el calendari o descartar l’avís.

Les dades JSON dels recordatoris es validen com a configuració, claus ja notificades i avisos actius. El servei interpreta els horaris del proveïdor en un sol punt, normalitza els noms dels assistents com a text i converteix la sortida de la IA abans de desar-la. Un bloqueig durant tot el cicle i la combinació amb l’estat acabat de llegir eviten conflictes entre el planificador i l’API.

La gravadora envia l’àudio dins dels límits admesos a una tasca en segon pla. Les consultes d’estat distingeixen la gravació, la transcripció, el resum, la creació de la nota, la finalització i els errors. Les notes es desen amb les operacions segures del Vault i conserven la cita i la font. El servei normalitza el resultat de la ruta antiga del Vault abans de llegir l’identificador de la pàgina creada. Així, els gestors de compatibilitat queden fora de la interfície tipada. Els models de Pydantic validen les respostes de gravació i de consulta d’estat, que mantenen els diccionaris que utilitzen els clients.

## Invariants

- La identitat d’una cita externa inclou el compte i el calendari.
- Per escriure cal tenir permisos d’edició.
- Les cites basades en fitxers locals es mantenen dins del Vault actiu.
- L’ocultació és local i reversible. L’eliminació es fa al proveïdor d’origen.
- Les execucions simultànies no poden duplicar un recordatori per a la mateixa cita i franja.
- Si falta un proveïdor de transcripció o d’IA, falla la tasca de reunió i el calendari continua funcionant.
- L’exportació ICS normalitza els fusos horaris i exclou les credencials privades.

## Aspectes que cal verificar <span id="concentrat-de-verificacio" data-section-alias=""></span>

Comproveu que les rutes locals es mantinguin dins del Vault. Proveu la normalització de cites, la repetició, l’ocultació, els recordatoris simultanis, la selecció de comptes i els fusos horaris. Amb Playwright, creeu, editeu i elimineu una cita. Per a les reunions, enregistreu o pugeu una mostra de prova, seguiu-ne l’estat en segon pla i reviseu la pàgina resultant al Vault.

## Escriptures CalDAV condicionals, videotrucades i reserves

Les escriptures privades conserven el proveïdor explícit en crear, actualitzar amb PATCH i eliminar amb DELETE. Si diversos comptes comparteixen correu, aquesta indicació selecciona el compte correcte; els proveïdors no admesos es rebutgen abans d’accedir-hi. DELETE accepta el paràmetre de consulta opcional `provider`, que els clients existents poden ometre. Els noms dels calendaris són etiquetes; les destinacions d’escriptura utilitzen els identificadors del proveïdor, compte i calendari.

`domains/calendar/provider_operations.py` resol el proveïdor del compte configurat. CalDAV utilitza descobriment i URL de recursos confinats, PUT/DELETE condicionals i l'ETag anterior. El frontend conserva l'ETag retornat per al desament següent. Un recurs modificat retorna un conflicte. Les sèries recurrents CalDAV no es poden modificar. Els esdeveniments nous amb hora utilitzen instants UTC per enviar dades completes sense dependre de l'extensió de fusos horaris per referència del servidor; les actualitzacions conserven la representació de les dates existents. `conference_links.py` normalitza l'enllaç de vídeo a `join_url`; l'inspector només obre HTTP(S), sense credencials ni referent.

El text no modificat conserva els espais i tots els paràmetres de la propietat. En editar-lo, es conserven els paràmetres d’idioma i d’extensió, però es retira ALTREP perquè la representació alternativa pot descriure el valor anterior.

`domains/booking/` agrega els intervals ocupats dels calendaris seleccionats, inclosos els locals, i aplica fus horari, setmana laboral, durada, marges, antelació i horitzó. Els errors del proveïdor tanquen la disponibilitat. La consulta alternativa CalDAV conserva la distinció entre dies nominals i hores transcorregudes, i bloqueja les recurrències no compatibles, incloses les hores locals inexistents que no pot resoldre amb garanties. El calendari de destí ha d'estar seleccionat. Com que les credencials externes són globals de la instal·lació, les reserves amb aquests comptes es limiten al propietari de l'espai personal.

La recurrència local omet les hores inexistents abans d’aplicar COUNT; les instàncies reals excloses continuen consumint el recompte. Les cites amb hora conserven la durada transcorreguda i les de tot el dia conserven dies nominals. L’expansió amb recompte finit es valida des de la primera instància, amb un límit de 3.000 instàncies avaluades; els intervals invàlids i les expansions no compatibles tanquen la disponibilitat.

L'accés anònim es limita a GET `/api/booking/public/{token}`, GET `/slots` i POST `/reservations` sota aquest enllaç. La gestió privada és a `/api/booking/links` i la consulta agregada a `/api/booking/availability`. Una reserva persistent a SQLite serialitza les franges dels enllaços del mateix propietari i de propietaris diferents que consulten el mateix vault o calendari extern abans de crear l'esdeveniment. Els calendaris de propietaris sense recursos compartits no es bloquegen entre ells. Els reintents no repeteixen una escriptura incerta: la petició pendent bloqueja la franja i és visible al propietari. Els canvis simultanis fets en altres clients de calendari no poden formar part de la mateixa transacció.

La lectura selecciona les metadades del compte sense desbloquejar credencials. L’autenticació continua dins de l’adaptador del proveïdor seleccionat, i es conserva la selecció de proveïdor, compte i calendari quan els comptes comparteixen una adreça de correu.

## Recordatoris i desplaçament de les cites

Les cites noves de Gnosi tenen recordatoris 120 i 10 minuts abans de començar.
A Configuració → Comptes → Calendari es poden canviar o desactivar sense modificar les
cites existents. Cada cita pot tenir de zero a cinc avisos. Google fa servir avisos
emergents, CalDAV alarmes visuals i el Vault avisa des de Gnosi mentre el planificador
està actiu. Les cites de Google ja existents mantenen els valors del seu calendari fins
que se n'editen els recordatoris.

Les cites del Vault i de Google poden guardar temps diferents abans i després de la
cita. El valor antic del Vault es conserva com a temps d'anada. Les cites noves de
Google no recurrents que tenen hora reserven fins a dos blocs privats i ocupats si
s'indica el temps de desplaçament. Google mostra els blocs sense convidats, avisos
ni detalls de la cita; Gnosi mostra una sola cita. Els canvis i esborrats des de
Gnosi actualitzen o retiren els blocs. No s'afegeixen blocs automàtics a cites
antigues, recurrents o de dia complet.
