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
# Automatització i planificació

## Responsabilitat

El planificador executa les tasques configurades recurrents o d'una sola execució,
conserva l'historial i exposa
l'estat operatiu de la sincronització, publicació, ingestió, manteniment i
actualització de la planificació.

La funcionalitat d'automatitzacions conté la pantalla del planificador i la
conversió d'intervals. El centre de control conté el tauler operatiu, l'historial,
els membres i els diàlegs de directives. Les entrades de ruta es carreguen sota
demanda i els adaptadors compartits preserven identificadors, unitats, permisos i
payloads. Moure una pantalla no habilita tasques ni inicia treballs.

Les metadades, l'estat persistent i la frontera opcional de notificacions tenen
contractes tipats. El gestor valida les definicions heretades abans de construir
tasques d'execució i es manté dins del límit de mida de codi.

## Model de tasca

Cada definició té identitat estable, estat habilitat, planificació, operació,
configuració i política d'execució. L'historial registra inici, finalització,
estat, missatge i durada. Les definicions s'alineen amb les connexions abans
d'executar-se per evitar utilitzar integracions eliminades o equivocades.

## Flux d'execució

```mermaid
sequenceDiagram
    participant Clock as Rellotge del planificador
    participant Manager as Gestor de tasques
    participant History as Historial d’execucions
    participant Job as Tasca o habilitat del domini
    Clock->>Manager: Arriba l’hora de la tasca
    Manager->>Manager: Comprova l’activació i la política de solapament
    Manager->>History: Registra l’intent en curs
    Manager->>Job: Executa amb un context aïllat
    Job-->>Manager: Resultat o error controlat
    Manager->>History: Desa l’estat, el missatge i la durada
```

Les operacions han de ser idempotents quan es puguin repetir. El gestor controla
els solapaments segons la política de tasca i utilitza contextos nous de base de
dades o proveïdor. Després d'un reinici, reconcilia la configuració persistent.

L'arrencada nativa activa el planificador per defecte. Les proves deterministes
i els diagnòstics amb dades locals poden establir `GNOSI_DISABLE_SCHEDULER=1`
per comprovar API i interfície sense executar integracions pendents. Aquest
interruptor no modifica la configuració desada.

El gestor conserva el cicle de vida, la persistència, els solapaments i
l'historial; `task_handlers.py` conté el despatx i les operacions grans,
inclòs el manteniment acotat. Això permet reutilitzar l'execució amb tipatge
estricte sense acoblar-la al cicle de vida del fil del planificador.

Les notificacions operatives i d'usuari es despatxen per una frontera de
plataforma independent del proveïdor (`backend/platform/notifications.py`) amb
preferències per dispositiu, horari silenciós, interruptors per categoria i
deduplicació (`notification_settings.py`), més un flux Server-Sent Events per
espai de treball (`GET /api/system/notifications/events`,
`backend/domains/system/notification_routes.py`, revisió d'esquema `mgmt_0008`).
La persistència en base de dades i Markdown per dispositiu continua disponible
a tots els hosts; a Electron Desktop, el procés principal
(`desktop/native-notifications.js`) se subscriu directament al flux SSE local
per lliurar notificacions natives a macOS, Windows (`AppUserModelId`) i Linux
amb navegació directa en fer clic i retenció opcional a la safata del sistema
de Windows/Linux (`tray_on_close`), mentre que les sessions de navegador usen
la campana de notificacions de la barra lateral amb opció de notificacions web.
`task_reminders` escaneja pàgines indexades del Vault amb venciments o
recordatoris programats juntament amb `meeting_reminders`, avisos localitzats
de finalització o error del planificador, torns o aprovacions llargues de
l'agent IA i avisos opcionals de correu IMAP IDLE. Els logs Markdown viuen sota
`GNOSI_DATA_DIR`, mai dins d'un Vault sincronitzat al núvol, i la fallada d'un
canal no bloqueja els altres. L'antic camí de l'habilitat de notificacions és
una façana de compatibilitat.

## Sincronització acadèmica i actualitzacions de revisions

`academic_repository_sync` és un treball persistent i reprenable per als índexs
OAI locals. Conserva cursor, recomptes, error, cancel·lació i darrera sincronització
correcta fora de la petició. Un administrador inicia la primera recol·lecció;
després, la tasca incremental diària continua des del darrer punt complet i
aplica les marques d'eliminació OAI.

Les estratègies desades poden programar `academic_review_update`. Cada execució
reprodueix l'estratègia versionada, registra activitat i errors parcials per font
i afegeix només candidats amb una identitat nova per a aquella revisió. La
propera execució es desa amb la configuració de la revisió.

La cua obre SQLite al directori local `LOCAL_DATA` del dispositiu encara que
la configuració del Vault estigui pendent de descàrrega. Els adaptadors validen els payloads abans de despatxar-los i
rebutgen registres sense una funció executable. La sincronització de contactes
passa explícitament base de dades, workspace i integració per evitar confondre
els arguments.

Els treballs acadèmics resolen el Vault actiu abans d'accedir a literatura. Sense
Vault, registren una omissió estructurada considerada correcta, amb zero treballs, en lloc de construir
`Path(None)`. La recuperació de la cua del Reader comprova que el document del
treball del proveïdor encara existeix abans de reclamar-lo; els registres orfes
es rebutgen una vegada i no creen fils que fallaran repetidament.

## Automatitzacions del Vault

Les regles combinen desencadenants, condicions i accions. Les fórmules i els
rollups s'avaluen de manera determinista, no com a codi arbitrari. Les accions
externes o destructives mantenen els mateixos límits d'autorització i confirmació
que les accions interactives.

## Treball autònom de qualitat

Les tasques programades poden diagnosticar, generar informes o aplicar canvis
dins del seu àmbit. La programació no amplia els permisos sobre fitxers, secrets,
Git o publicacions.

## Límit del manteniment per dispositiu

`system_maintenance` buida la memòria cau de l'aplicació i trunca únicament el
fitxer ordinari `logs/gnosi.log`, amb un sol enllaç físic, sota el
`GNOSI_DATA_DIR` canònic, només si és el `LOG_FILE` configurat.
Conserva l'inode perquè el logger continuï escrivint.
Ni els directoris ni el fitxer poden ser enllaços simbòlics. Si el camí és invàlid
o la plataforma no disposa d'operacions segures relatives a un directori, omet la
neteja de disc.

No neteja codi font, bytecode, logs configurats en altres ubicacions, bústies
privades del workspace, bases de dades, secrets, documents del Vault ni carpetes
sincronitzades. Els comptadors heretats de bústia, temporals i bytecode es
conserven amb valor zero. Retirar checkouts antics és una operació separada i
revisada del workspace, no una tasca programada de l'aplicació.

## Generació diària d'àudio

El servei de pòdcast del Reader selecciona model i idioma amb contractes tipats,
limita els treballadors TTS per frase i substitueix l'MP3 atòmicament. Captura el
Vault seleccionat abans de començar i rebutja l'arrencada sense Vault actiu,
per evitar escriure la sortida en una ruta local ambigua.

El planificador, **Executa ara** i el Reader comparteixen un episodi diari per
Vault i àmbit autoritzat. Gnosi desa al dispositiu l’episodi i el límit de la
finestra de 24 hores abans de carregar els fitxers del núvol. Si en falta un,
l’episodi queda en espera. El planificador comprova les feines recuperables en
arrencar i a cada cicle. El tauler i el Reader poden mostrar el fitxer, el
proveïdor, el motiu i l’hora del proper intent.

En reprendre’s, l’episodi aprofita les entrades, els resums parcials, el guió i
l’enregistrament que ja s’han desat. Abans de publicar l’MP3 amb la data,
Gnosi registra la intenció de publicar i l’empremta del contingut. Si es reinicia
després de canviar el nom del fitxer, comprova l’MP3 i tanca el mateix episodi.

## Invariants

- Les tasques deshabilitades o invàlides no s'executen.
- Cada execució té un resultat persistent a l'historial.
- Els reintents no dupliquen efectes externs sense una estratègia d'idempotència.
- Eliminar o reassignar connexions actualitza les planificacions dependents.
- Les zones horàries tenen semàntica explícita.
- Les excepcions no interrompen el bucle del planificador.
- Els treballs no reutilitzen sessions de base de dades d'una petició.
- Cancel·lar una recol·lecció OAI conserva el cursor per reprendre-la.
- Repetir una revisió no duplica resultats ja identificats.

## Verificació

Comproveu configuració, connexions, intervals, historial, solapaments, zones
horàries, reintents, represa i cancel·lació OAI, marques d'eliminació, detecció de
nous resultats i confinament del manteniment. Executeu també les proves
d'automatització de Playwright i una integració representativa de principi a fi
amb dades sintètiques o un compte de proves.

## Centre d’activitat unificat

El tauler conté les programacions, l’historial d’execucions i les aprovacions
pendents. Distingeix les automatitzacions personals d’habilitats dels serveis
de manteniment i integració del sistema. La configuració conserva models, agents,
habilitats i eines; les antigues pestanyes d’operacions redirigeixen al tauler.
La ruta independent del planificador redirigeix a les programacions del sistema.

Les programacions personals admeten intervals, hores locals diàries i dies de la
setmana seleccionats, amb zona horària IANA explícita. Una hora inexistent al canvi
de primavera s’avança segons el salt; una hora ambigua a la tardor s’executa només
a la primera ocurrència. Editar altres camps conserva la propera execució. La
migració additiva `automations_0002` conserva els intervals existents i afegeix
una resposta final de mida limitada a l’historial.

L’historial relaciona definicions i execucions dins del vault, espai i usuari actuals.
La paginació i el límit dels filtres a les pàgines carregades són visibles. L’historial
del sistema, els treballs en segon pla i les execucions personals tenen orígens
diferenciats. El distribuïdor intern queda ocult fins a activar l’activitat tècnica.
Els detalls tradueixen missatges genèrics sense afirmar que s’ha fet feina quan
el registre no ho confirma. L’enllaç de programació obre el servei concret; les
referències i els missatges originals són desplegables, etiquetats i copiables.
Els errors es distingeixen dels resultats buits. Eliminar una automatització conserva
les files desades d’historial però les exclou d’aquesta consulta personal conjunta;
és un historial operatiu, no un arxiu permanent d’auditoria.

### Lliurament de notificacions natives al Mac

Electron fa el primer intent. Si el sistema indica que el lliurament ha fallat, el pont de l’escriptori ho intenta una sola vegada per una via alternativa del macOS. Passa el text com a arguments, respecta el mode silenciós i manté l’avís original al registre de Gnosi. La via alternativa no permet obrir l’element directament. El servidor continua encaminant els avisos dins de l’espai de treball corresponent.
