# Configura els bots i perfils

Tots els bots i perfils apareixen en una sola llista. Només un és el principal: s’utilitza per defecte en converses noves i coordina l’equip. Les accions dels plugins continuen utilitzant els seus perfils.

## Abans de començar {#before-you-begin}

Activa la funció d’IA. Un proveïdor al núvol necessita credencials vàlides i pot tenir cost; un model local necessita el servei en funcionament.

## Passos {#steps}

1. Obre la configuració de models i proveïdors i configura un proveïdor compatible o un servei local. Desa les credencials a Configuració i selecciona un model disponible.

2. Obre Configuració → Plugins → IA → Assistents. Prem **Crea el primer assistent** si la llista és buida, o **Crea un perfil** per afegir-ne un. Tria el model, posa nom al perfil i assigna-li les habilitats necessàries.

3. Obre el xat i comprova l’agent i el model seleccionats. Fes una pregunta curta per verificar la connexió.

4. Afegeix la pàgina, taula o fitxer concret com a context. Demana una tasca acotada, com “Resumeix les preguntes d’aquesta pàgina”.

5. Si vols que actuï, comprova que el model admet eines i que les habilitats i eines requerides estan disponibles. Revisa les peticions de confirmació abans d’acceptar-les.

6. Inspecciona el resultat i les fonts. Desa les conclusions útils en una pàgina i distingeix la interpretació pròpia del text generat.

### Perfils i converses <span id="perfils-i-converses" data-learn-alias=""></span> {#profiles-and-conversations}

Cada fitxa té una roda de configuració i, si no és el principal, **Fes-lo principal**. Triar-ne un altre conserva els bots i les seves configuracions; el nou principal assumeix la coordinació de l’equip. Les converses existents conserven el seu perfil. Al xat, el selector **Perfil de la conversa** permet canviar-lo per a les peticions següents sense perdre l’historial ni afectar les altres converses.

### Prioritat dels models <span id="un-unic-model-per-perfil" data-learn-alias=""></span> {#model-priorities}

Edita el perfil a **Configuració → Complements → IA → Assistents**. Si fa servir un nivell de model, el nivell determina la tria. Si tries un model concret, selecciona primer el proveïdor i el model principals. Per admetre reintents, prem **Afegeix una alternativa…**, ordena els models compatibles i desa els canvis. Treu les alternatives si vols mantenir només la primera opció.

Si falta crèdit o hi ha un error temporal, Gnosi pot enviar la mateixa petició al proveïdor següent de la llista. Cada intent compta per als límits de l’operació i pot tenir cost. Les tasques fixades a un sol model el mantenen. Si un perfil desapareix, tria’n un altre al xat. Abans d’eliminar el predeterminat, assigna’n un altre. Per desactivar la IA, desactiva el complement.

### Edita les instruccions en Markdown <span id="edita-les-instruccions-en-markdown" data-learn-alias=""></span> {#edit-instructions-in-markdown}

Les instruccions dels agents i de les habilitats comparteixen un editor de blocs, actiu per defecte, amb comandes **/**. La barra de format apareix en seleccionar text, igual que a l’editor de pàgines. Igual que a l’editor de pàgines, un únic botó **</>** alterna entre la vista normal editable i el codi Markdown. Canviar de vista no modifica el text. **Amplia l’editor** obre una vista més gran; prem **Esc** o **Redueix l’editor** per tornar al formulari. En el codi Markdown, **Ctrl/Cmd + ]** sagna les línies seleccionades i **Ctrl/Cmd + [** treu el sagnat. Els canvis es desen automàticament després d’una pausa breu. **Tanca** desa els canvis pendents abans de sortir. Si falta un camp obligatori o falla el desament, el formulari es manté obert i mostra el problema. Això també s’aplica als esborranys d’habilitats; els desaments successius actualitzen la mateixa habilitat.

Les assignacions d’una habilitat es desen automàticament en canviar un selector. En obrir el formulari apareixen marcats els agents i les automatitzacions que ja utilitzen aquesta habilitat o la versió original. Es conserven les habilitats obligatòries i les que encara necessiten altres automatitzacions. El formulari d’assignació s’obre dins la targeta de l’habilitat seleccionada, amb el nom i la versió visibles. Només hi ha un formulari d’assignació obert alhora; el botó Tanca el tanca. La configuració mostra una sola personalització vigent per habilitat original, triada segons la modificació més recent del paquet. L’edició desa al mateix paquet; crear una segona personalització de la mateixa font retorna un conflicte en lloc de duplicar-la. Restaura l’original demana confirmació abans de substituir instruccions, eines i activació; desa a la mateixa habilitat personal i conserva les assignacions.

## Revisa els canvis abans d’aplicar-los {#review-changes}

En una pàgina, demana a l’Editor que destaqui les idees clau i tria **Només negretes**. Revisa els passatges seleccionats en ordre. L’objectiu és destacar entre el 15 i el 20 % de l’article. Aplica el canvi si conserva el text i el sentit. Si la selecció és ambigua, l’original queda intacte.

Si demanes a l’assistent que apliqui una plantilla a diversos registres, comprova la plantilla i les files abans de confirmar. Si la plantilla canvia, l’operació s’atura. Una fila modificada es marca com a conflicte i les altres es poden haver actualitzat. Actualitza la vista i torna-ho a provar només amb les files pendents.

## Resultat esperat {#expected-result}

L’agent seleccionat respon amb el context previst i mostra les capacitats disponibles.

## Si alguna cosa falla {#troubleshooting}

Un model pot conversar sense admetre eines. Davant errors d’autenticació, temps d’espera o eines absents, revisa proveïdor, model i habilitats per separat. Comprova el resultat d’una acció abans de donar-la per feta.

## Guies relacionades {#related-guides}

- [Processa un llibre i revisa’n les notes](resource-processing.md)
- [Pregunta sobre les fonts seleccionades](notebooks.md)
- [Preguntes freqüents i recuperació](troubleshooting.md)

## Perfils dels plugins <span id="perfils-dels-plugins" data-learn-alias=""></span> {#plugin-profiles}

Cada plugin d’IA té un perfil editable a la mateixa llista que els perfils personals, amb el nom del plugin que l’utilitza. Pots canviar-ne el model, les instruccions, les fonts i les habilitats, i triar-lo explícitament com a principal. Això no canvia quin perfil utilitzen les accions del plugin. Desactivar el plugin suspèn el seu bot i en conserva la configuració. Si falta el model o una habilitat necessària, l’acció ho indica sense substituir el perfil. Les execucions ja iniciades mantenen la configuració amb què van començar.

## Principal i participació en l’equip <span id="principal-i-participacio-en-lequip" data-learn-alias=""></span> {#primary-assistant-and-team-participation}

Amb l’equip actiu, el principal interpreta cada petició del xat amb la conversa i les fonts seleccionades, i tria l’especialista segons les seves habilitats, eines i disponibilitat. Pot respondre directament una salutació o un aclariment, o executar una tasca de la seva especialitat si cap especialista disponible té les habilitats necessàries. Els altres bots conserven el model, les instruccions i les habilitats de la seva fitxa; demanen ajuda només quan cal i abans d’executar eines. Els encàrrecs rebuts no es tornen a delegar. Les ordres que s’adrecen explícitament a un bot i les accions dels plugins conserven el seu executor.

El principal forma part de la mateixa llista i coordina l’equip quan hi ha bots que reben encàrrecs. A la fitxa de cadascun dels altres bots, **Participació en l’equip** permet triar:

- **Treballa pel seu compte**: Fa les seves tasques amb el seu model i les seves habilitats. No rep encàrrecs de l’equip ni li demana ajuda.
- **Rep encàrrecs de l’equip**: Continua fent les seves tasques amb el seu model. També pot rebre encàrrecs del principal, però no demana ajuda a l’equip.
- **Demana ajuda a l’equip**: Fa les seves tasques amb el seu model i només demana ajuda a l’equip quan necessita una altra especialitat. No rep encàrrecs del principal.
- **Rep encàrrecs i demana ajuda**: Fa les seves tasques amb el seu model. També rep encàrrecs del principal i pot demanar ajuda quan necessita una altra especialitat; no delega automàticament tota la feina.

La roda de configuració de cada fitxa obre el model, les instruccions, les fonts i les habilitats. Les especialitats es trien dins la mateixa fitxa. Les assignacions per tasca i els especialistes temporals són opcionals i s’obren a l’apartat avançat.

Les seleccions completes es desen automàticament. Si falten destinataris o permisos dels temporals, s’indica què queda pendent; tancar el formulari conserva l’última configuració completa. Retirar l’últim bot que rep encàrrecs desactiva la col·laboració. No cal tornar a activar els mateixos bots en un altre apartat. Només s’afegeix al principal l’habilitat de coordinació quan hi ha col·laboració.

Obre un tipus de tasca i marca un o diversos bots. Sense selecció, ho coordina el principal; si no hi ha destinataris, es mostra com afegir-los. Els models i les habilitats dels temporals també admeten diverses seleccions, amb un interruptor per opció. Són permisos disponibles, no tasques que s’executin totes alhora.

Amb el focus en el text o en un interruptor, les fletxes amunt/avall i les tecles de pàgina desplacen el formulari. Els camps de text i els desplegables conserven les seves tecles d’edició i selecció.



Les assignacions avançades i les rutes directes s’apliquen a la coordinació del principal i a les peticions d’ajuda dels altres bots. Les rutes directes associen operacions explícites amb llistes d’executors. Les altres peticions es planifiquen amb el model del director, que disposa de les descripcions de les capacitats i del context. El servidor comprova l’agent triat, les habilitats, els permisos i els límits; un agent més barat no substitueix silenciosament l’especialista seleccionat. El cost serveix per triar entre candidats quan no hi ha un executor concret. Un resultat vàlid es lliura sense una revisió addicional automàtica.

Per decidir l’executor, el coordinador rep un catàleg compacte, fins a quatre missatges recents abreujats i una descripció de les fonts seleccionades. L’especialista conserva la petició, l’historial i les seleccions originals. Les reformulacions clares del text anterior, com «ara fes-ho més formal», mantenen l’especialista sense tornar a planificar, sempre que el perfil, les capacitats, els permisos i les fonts continuïn sent vàlids. Les peticions ambigües o amb un objectiu nou es tornen a coordinar. Als detalls de la resposta pots consultar el consum separat de planificació, execució, síntesi i reparació. El cost desconegut no es mostra com a zero; els costos informats pel proveïdor es distingeixen de les estimacions. Les crides de planificació evitades no es compten com un estalvi monetari mesurat: cal comparar les mateixes tasques amb qualitat equivalent.

El pla té un màxim de quatre encàrrecs, dos especialistes temporals i dos encàrrecs de lectura simultanis. Les accions amb modificacions són seqüencials. Les operacions estructurades tenen vuit crides totals com a màxim, dins del pressupost del treball original. La reparació de format té un únic intent i no repeteix les accions. Només es replanteja automàticament treball de lectura; els efectes incerts requereixen revisió.

Autoritza explícitament els models i les habilitats disponibles per als temporals. No s’instal·len eines ni es concedeixen permisos nous. Els temporals pertanyen a una execució i no apareixen al selector general. A **Activitat**, pots revisar una proposta de conservació, editar-ne les instruccions reutilitzables i acceptar-la o rebutjar-la. Acceptar crea un perfil personal sense historial ni memòries; després el pots incorporar a l’equip. Rebutjar impedeix repetir la mateixa proposta.

Les confirmacions identifiquen l’executor. Aprovar una acció no autoritza altres accions. Reprendre reutilitza el pla i els encàrrecs completats; si una acció falla o el seu efecte és incert, no es repeteix automàticament. Cancel·lar el treball impedeix continuar els seus descendents. Els registres privats segueixen la retenció de l’execució.

El catàleg mostra valoracions independents per a Directiu, Tot terreny, Documentalista, Perit, Administratiu i Peó, amb evidències i proves pendents. La compatibilitat declarada no certifica la qualitat del català, les cites ni l’economia de delegació. Les etiquetes antigues es mantenen per compatibilitat, però no decideixen l’executor. Les proves automàtiques utilitzen proveïdors simulats; no executen avaluacions de pagament. Cal comparar qualitat i cost total sobre els mateixos casos abans d’ampliar les rutes.

A la configuració de cada agent, el camp opcional **Comanda** permet assignar una comanda única, com `/traductor`. Escriu `/traductor Tradueix aquest text…` al xat per enviar aquell torn directament a l’agent, amb el seu model, instruccions i habilitats, sense passar pel principal. La selecció habitual de la conversa no canvia. Les comandes no amplien els permisos i els agents desactivats no es poden invocar. Fes servir una lletra inicial i fins a 32 lletres sense accents, dígits, guions o guions baixos després de `/`; no es distingeixen majúscules i minúscules.

## Valoració dels perfils i dades pendents <span id="valoracio-dels-perfils-i-dades-pendents" data-learn-alias=""></span> {#role-assessments-and-missing-evidence}

Orientació, no certificació: mínim 60/100 i 60% de dades, amb requisits per paper. Intel·ligència, codi i capacitat agentiva es comparen amb el catàleg actual; context i velocitat saturen a 200.000 tokens i 100 tokens/s. Latència i preu puntuen amb 1/(1+x/2). El preu usa una barreja fixa de 4 tokens d’entrada per 1 de sortida; no és el cost real d’una tasca. No es dedueixen cites, català ni fiabilitat a partir del context.

Prem Actualitza per tornar a consultar les dades disponibles (es respecta la memòria cau del proveïdor). Si continuen absents, cal que la font publiqui la dada; no s’inventa ni es dedueix del nom o la mida del model.


Com verificar-ho: executar els mateixos casos sintètics amb Tot terreny, Directiu sempre actiu i Directiu amb rutes; validar el pla, els executors triats, les crides evitables i el cost total.

Com verificar-ho: provar instruccions en català i accions amb eines simulades; puntuar la qualitat lingüística, el compliment de les instruccions i el resultat de cada acció.

Com verificar-ho: fer preguntes sobre documents sintètics amb fragments i respostes coneguts; comprovar recuperació, cites exactes i cobertura de totes les fonts necessàries.

Com verificar-ho: resoldre problemes amb solució coneguda i casos sense informació suficient; mesurar encerts, contrast i reconeixement de la incertesa.

Com verificar-ho: extreure dades sintètiques amb resultat esperat i validar automàticament el contingut i l’esquema; executar procediments amb passos verificables.

Com verificar-ho: repetir transformacions amb sortida esperada i registrar encerts, temps i tokens; calcular el cost per tasca correcta, inclosos els reintents.

La columna Ús mostra només el perfil seleccionat i el seu percentatge; ordenar-la compara aquella puntuació, amb els valors desconeguts al final. Cost estimat i Proveïdor van a continuació. Sense filtre, ordenar Ús compara la millor puntuació disponible de cada model.

El panell Proves de perfils i estratègies de la comparativa permet triar agents habilitats i autoritzar cada execució amb consum real. Les proves per paper utilitzen 2–3 casos sintètics amb validadors deterministes. La comparació aplica els mateixos tres casos a Tot terreny, Directiu sempre actiu i Directiu amb rutes; inclou dues rutes conegudes i una resolució de fonts contradictòries amb dependències. Compara encerts, crides, intervencions evitables i cost; les dades absents no es consideren zero. És un laboratori aïllat que reutilitza l’elecció econòmica, sense eines de negoci. No és una certificació completa de llengua, recuperació extensa ni ús real d’eines.

Cada resultat conserva versió, data, model, proveïdor i comprovacions per cas dins de l’usuari i Vault originals. Les valoracions amb prou dades combinen 50% catàleg i 50% prova sintètica; les limitacions i mancances generals continuen visibles. Refresca la comparativa després de consultar els resultats. La prova té un límit global de 24 crides, fins a 512 tokens de sortida per crida; comparar les tres estratègies fa 17 crides. Les traces d’aquestes proves conserven només metadades. Cancel·la-les des d’Activitat. No canvien els models assignats.

Les propostes de conservació mostren les habilitats reutilitzables, les diferències de cobertura i model respecte dels agents existents i les execucions completades. No confonen completar una execució amb verificar tots els criteris particulars. Les instruccions permanents parteixen d’una plantilla d’habilitats registrades, sense copiar l’encàrrec; l’usuari pot revisar-les. Acceptar permet incorporar el nou perfil personal a l’equip. Una configuració equivalent existent evita una proposta duplicada. Rebutjar impedeix repetir la mateixa proposta.

Per resoldre una mida desconeguda, selecciona **Pendent de verificar** a la columna Paràmetres. **Consulta la font oficial** cerca una coincidència de versió exacta a les fitxes dels fabricants compatibles. Si la font no respon o no hi ha coincidència, la dada continua pendent. També pots registrar els milers de milions totals i actius, o una absència de publicació revisada, amb una font HTTPS i la confirmació explícita que has comprovat el model exacte. Les dades revisades manualment conserven la procedència i la data; no trobar una xifra no demostra que no estigui publicada. El servidor no visita els enllaços introduïts.

## Perfil LLM recomanat i plugins desactivats <span id="perfil-llm-recomanat-i-plugins-desactivats" data-learn-alias=""></span> {#recommended-llm-profile-and-disabled-plugins}

Cada fitxa mostra un perfil LLM recomanat i el motiu. El principal recomana Directiu; la resta considera les tasques del plugin, les habilitats assignades —incloses còpies personalitzades—, les especialitats i les assignacions de l’equip. Si hi ha diverses exigències, es mostra la més alta. Per exemple, la recerca bibliogràfica recomana Documentalista, el correu Administratiu i l’anàlisi complexa Perit. Sense una tasca reconeguda, l’orientació és Tot terreny. Consulta les evidències d’aquest perfil a la comparativa abans de triar un model. La recomanació no modifica el model assignat ni certifica la seva qualitat.

Desactivar un plugin deixa el seu bot inactiu i ocult a la llista i als selectors. Es conserven el model, les instruccions, les fonts i les habilitats per quan el reactivis. El bot es retira dels destinataris i les assignacions actives de l’equip; si era l’últim destinatari o el principal, la col·laboració queda desactivada. Si era el principal, tria’n un altre o reactiva el plugin. Les converses existents conserven el seu perfil i indiquen la indisponibilitat en lloc de canviar-lo automàticament.

## Nivell de raonament <span id="nivell-de-raonament" data-learn-alias=""></span> {#reasoning-effort}

Si el model d’OpenRouter admet triar l’esforç de raonament, la seva configuració mostra **Nivell de raonament**. Les opcions són les que admet aquell model. **Per defecte del model** conserva el comportament del proveïdor; **Mitjà** fixa explícitament aquest nivell. Més esforç pot augmentar el temps i els tokens consumits. El canvi es desa automàticament, només afecta aquest assistent i també s’aplica quan utilitza eines. En canviar de model, el nivell torna al valor per defecte del nou model.
