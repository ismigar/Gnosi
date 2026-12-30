# Organitza registres i planifica la feina

Una base de dades agrupa taules. Una taula defineix propietats dels registres, que són pàgines; les vistes mostren els mateixos registres de maneres diferents.


Els camps Data comparteixen un editor amb modalitat puntual o període i hores opcionals independents. Un període pot abastar diversos dies amb hores d’inici i fi; la fi pot quedar pendent. La durada natural compta dies de calendari inclusius sense hores, i hores transcorregudes amb hores. Canviar de modalitat conserva l’interval i les hores desades; les opcions de planificació continuen disponibles. L’inici, la fi, la durada, la repetició i l’ajuda de les regles de planificació segueixen l’idioma seleccionat de la interfície.

En una vista incrustada en una pàgina, un filtre com **Contenidor = Aquesta pàgina** omple automàticament aquest camp amb la pàgina contenidora quan afegeixes un registre. Funciona amb qualsevol taula, també amb plantilles i subitems. Així, els registres nous continuen a la vista quan el valor que faltava era aquesta relació amb la pàgina.

Passa el punter per una propietat d’imatge o pel nom o el botó d’obertura d’un fitxer d’imatge per veure’n una previsualització més gran a les propietats de pàgina, taules, galeries i canals. Els enllaços a imatges de les propietats URL també mostren una previsualització. Enfocar un enllaç o botó amb el teclat mostra la mateixa previsualització; **Esc** la tanca. Les miniatures i les accions de clic continuen disponibles.

## Abans de començar {#before-you-begin}

Un Vault amb escriptura. Les vistes generals formen part del coneixement; la programació avançada de projectes requereix Planificació.

## Passos {#steps}

1. A Coneixement, tria **Crea una BD** o **Afegeix una base de dades** i anomena-la “Projecte de lectura”. Dins seu crea la taula “Fonts”: crear el grup no crea una taula.

2. Afegeix propietats com estat i data. Utilitza estats coherents, per exemple “Per llegir”, “En lectura” i “Llegit”.

3. Crea dos registres i omple’n les propietats. Desplega **Contingut** sota la taula per obrir les pàgines i **Vistes** per trobar les vistes desades.

4. Crea una vista filtrada de fonts pendents. Tria un tauler o un calendari quan les propietats d’estat o data ho permetin i comprova els registres que coincideixen amb el filtre.

5. Per programar tasques, activa Planificació i configura setmana laboral i festius. Prova inici, durada i dependències en un exemple petit abans d’aplicar-ho a un projecte real.

6. Consulta l’ajuda al costat de la restricció de data per entendre la regla seleccionada. Comprova la data final calculada segons els dies laborables.

Per llegir les notes seguides, obre la configuració de la galeria i tria **Mida de les targetes → Ample complet** i **Previsualització → Contingut**. Les targetes ocupen tot l’ample de la vista, queden una sota l’altra i creixen segons el text. En una galeria agrupada, **Espai** desplega el grup enfocat i entra a la primera nota; **Esc** des d’una nota torna a la capçalera del grup i el plega. Un segon **Esc** torna a la vista. El clic a la capçalera continua plegant i desplegant el grup.

Al **cronograma**, tria **Dia**, **Setmana** o **Mes**, **Any**, **Avui** o **Enquadra el projecte**. Pots ajustar l’amplada dels títols i plegar les fases. Amb un període o camps d’inici i final editables, arrossega el cos d’una barra per moure la tasca i els extrems per allargar-la o escurçar-la. Arrossega el punt de connexió del final d’una tasca fins a la barra d’una successora per afegir una dependència de final a inici. Els canvis es desen als registres compartits amb la taula; les successores afectades es recalculen, encara que estiguin ocultes pels filtres. Els cicles es rebutgen. **Desfés el canvi del cronograma** restaura l’última operació durant la sessió de la vista. **Esc** cancel·la un arrossegament. Amb una barra enfocada, les fletxes la mouen i **Majúscules + fletxa** ajusta el final. Els registres sense dates mostren **Defineix les dates**; les fites tenen forma de rombe.

Per eliminar una dependència, clica la línia que connecta les tasques i confirma **Elimina la dependència**. Les dates es conserven i pots desfer el canvi.

## Desfés un canvi de títol desat {#undo-title}

Prem Retorn per desar el títol o Esc per cancel·lar. Després de desar, fes servir **⌘Z** al Mac o **Ctrl+Z** als altres sistemes dins de la taula. Si el registre ha canviat mentrestant, actualitza’l i compara el títol actual abans d’editar-lo de nou.

## Resultat esperat {#expected-result}

Pots consultar els registres en diferents vistes i explicar la data calculada d’una tasca.

## Si alguna cosa falla {#troubleshooting}

Una vista buida pot tenir un filtre massa restrictiu. Revisa dates, estats i dependències abans de recrear registres. Les dates de creació i modificació les manté Gnosi i no són dates de planificació editables.

## Guies relacionades {#related-guides}

- [Crea pàgines, enllaços i adjunts](pages-files.md)
- [Activa complements, connecta serveis i automatitza](integrations-automations.md)

## Formularis públics de taula <span id="formularis-publics-de-taula" data-learn-alias=""></span> {#public-table-forms}

Activa **Compartició externa**, obre una taula i tria **Formularis públics**. Publica un formulari amb títol, descripció, preguntes seleccionades, text d'ajuda, camps obligatoris i caducitat. Admet text, números, dates, correu, URL, telèfon, caselles i opcions de la taula. No exposa fórmules, relacions ni camps interns.

Comparteix l'enllaç des d'un servidor de Gnosi accessible als destinataris. Poden respondre sense compte i no poden consultar registres existents. Cada resposta acceptada crea una pàgina a la taula fixada mitjançant el procés normal de creació. Reintentar un enviament interromput conserva la identitat de la petició i no duplica el registre. Revoca l'enllaç per aturar respostes noves. Retirar el permís d'escriptura del propietari o canviar l'esquema d'un camp exposat també atura el formulari.

Els enllaços sempre caduquen: tria 7, 30, 90 o 365 dies en publicar. Publica un formulari nou quan necessitis un altre enllaç després del venciment.

## Tornar a un registre sense perdre el punt <span id="tornar-a-un-registre-sense-perdre-el-punt" data-learn-alias=""></span> {#return-to-a-record-without-losing-your-place}

Obrir i tancar un registre conserva la posició de desplaçament de la taula, la selecció i els grups desplegats. Les actualitzacions en segon pla mantenen, sempre que és possible, l’edició de cel·les activa i el focus del teclat. Canviar el nom d’un registre manté el títol coherent entre la pàgina i la taula. Si surts d’una taula mentre es carrega un registre, la resposta tardana no el torna a obrir damunt de la nova selecció.
