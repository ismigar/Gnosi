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

# Integracions i connectors

## Responsabilitat

Les integracions connecten comptes d'usuari i sistemes externs. Els connectors
amplien Gnosi amb contribucions declaratives i comportament executable acotat.
Els servidors MCP aporten eines d'agent a través d'un límit de protocol separat.

La frontera HTTP d'integracions està tipada estrictament sense canviar els
payloads públics. Les proves de connexió Mail i DAV validen les credencials de
text obligatòries abans d'obrir sockets. Les URL DAV poden apuntar a xarxes
privades autoallotjades com Nextcloud, però es bloquegen loopback, link-local,
multicast, adreces reservades i no especificades.

## Selecció del proveïdor del compte

La configuració reconeix els dominis exactes coneguts de Google, Microsoft, iCloud,
Yahoo i AOL tan bon punt s'introdueix una adreça completa, ignorant els espais
exteriors i les majúscules del domini. Els dominis coneguts mostren només el botó
per continuar amb el seu proveïdor i no pregunten si el compte és de Google.
Els dominis desconeguts conserven la selecció explícita i la configuració manual,
inclosos els comptes de Google Workspace. La detecció no inicia l'autenticació
ni modifica els servidors: continuar requereix una acció explícita. La icona i el
text de cada botó queden centrats junts com un únic grup, també quan les
traduccions ocupen més d'una línia.

## Persistència de les integracions

El gestor d'integracions desa la configuració no secreta dels comptes i les
referències a secrets a les dades locals. Cada màquina reconnecta els comptes
independentment. Les API de Configuració mostren l'estat de connexió emmascarat,
validen la configuració, proven la connectivitat, trien valors predeterminats
i desconnecten proveïdors sense exposar tokens en brut.

Els callbacks OAuth de Google i Microsoft creen o actualitzen registres de
proveïdor. Els adaptadors IMAP, SMTP, CalDAV, Notion i similars
normalitzen la seva configuració al registre comú d'integracions quan és possible.

OAuth de Google manté els verificadors PKCE pendents en un mapa d'estat amb
una vigència de deu minuts. L'estat del callback es consumeix una sola vegada,
abans d'intercanviar tokens o cancel·lar; es rebutgen els estats absents,
caducats o reutilitzats. Només `GET /api/auth/google/callback` queda exempt del
requisit de sessió de l'app, perquè el navegador del sistema no comparteix la
galeta de l'escriptori. PKCE i la validació de l'estat pendent continuen sent
obligatoris; l'inici de sessió, l'estat i la salut continuen protegits.

L'escriptori intercepta la navegació fiable d'accés a Google sense substituir
Configuració. Electron resol la redirecció local autenticada amb `ClientRequest`,
valida la destinació d'autorització de Google i obre el navegador del sistema.
El correu ja introduït a Configuració es passa com a `login_hint`; els paràmetres
opcionals `desktop=true` i `ui_locales` seleccionen una pàgina de resultat
localitzada amb `no-store` i `no-referrer`. Els clients web conserven la
redirecció al frontend. Tornar a Configuració actualitza els comptes sense
esborrar els camps pendents. La configuració i els comptes continuen tipats al
límit de l'adaptador; Pydantic valida les respostes d'estat i salut, amb
excepcions de tipatge limitades a les crides sense tipatge del SDK de Google.

L'adaptador Google People concreta les respostes de descobriment com a
registres de contacte de Gnosi, renova i desa tokens d'accés mitjançant el
gestor d'integracions, preserva les actualitzacions amb ETag i normalitza
noms principals, adreces, organitzacions, fotos i marques temporals del
proveïdor. Els objectes SDK sense tipatge queden confinats a l'adaptador i
no travessen les seves funcions de servei tipades.

OAuth de Microsoft aplica la mateixa regla d'estat acotat: els estats
d'autorització generats caduquen al cap de deu minuts i es consumeixen abans
de l'intercanvi de tokens. El JSON del token i del perfil Graph es concreta
dins de l'adaptador de ruta; el mapatge d'estat es valida amb Pydantic i els
gestors de redirecció tenen tipus explícits. Això bloqueja la configuració
obsoleta abans de fer crides de xarxa i conserva la forma històrica del compte
de correu sense canviar redireccions ni OpenAPI.

El MCP allotjat de Notion utilitza registre dinàmic de clients OAuth 2.1 i
PKCE. El límit tipat valida els objectes de descobriment i registre, exigeix
un identificador de client retornat, preserva l'origen del frontend iniciador
i desa els valors d'accés, renovació, client i estat pendent només mitjançant
les operacions d'IntegrationManager que gestionen secrets. La desconnexió
elimina els tres registres OAuth de Notion.

## Responsabilitats del backend i compatibilitat

El domini de configuració gestiona les 23 operacions HTTP de connectors
integrats i de tercers. `backend/domains/configuration/api/plugins.py` tradueix
les peticions HTTP; `plugin_lifecycle.py` gestiona l'activació segons dependències
i les transicions d'execució; `plugin_models.py`, els contractes Pydantic; i
`plugin_state.py` és l'únic responsable dels bloquejos per procés i del magatzem
d'estat normalitzat de cada vault.

El paquet tipat `backend/domains/plugins/` és responsable de validar els
manifests, contenir les rutes d'instal·lació, preparar i revertir els ZIP,
exportar paquets de manera determinista, normalitzar permisos i executar el
sandbox Node amb JSON per línies. Els mòduls històrics
`backend/services/plugin_system.py` i `plugin_sandbox.py` continuen sent façanes
primes. Són els únics propietaris de les constants compatibles, el registre de
gestors del host injectats, la ruta del runner i els punts de substitució
tardana; l'estat del lifecycle i del sandbox no es duplica entre les capes.

La integració de Notion és propietat de `backend/domains/notion`. Els mòduls
tipats separen la conversió de la importació REST, la recreació de vistes
incrustades, les fases del clon exacte, la descoberta del workspace, la
persistència de fitxers i registre de la ruta i la verificació de només lectura.
`backend/api/notion_routes.py` conserva la traducció HTTP i l'estat de progrés
del clon. Els tres camins històrics
`backend/services/notion_{importer,clone,view_recreator}.py` són façanes de
compatibilitat explícites: els imports, les globals i els punts de substitució
monkeypatch amb vinculació tardana continuen disponibles, mentre que la
implementació canònica resideix al paquet de domini.
Les preferències d'importació de Notion exigeixen l'arrel `LOCAL_DATA`
configurada; les dependències de clonació i verificació utilitzen directament
l'accessor tipat opcional del vault actiu, sense tornar a forçar-ne el tipus
a cada ruta. L'ordre, els mètodes, els camins, els esquemes de payload, les
descripcions i el document OpenAPI determinista de Notion es mantenen byte a byte.

`backend/api/vault_routes.py` continua sent una façana temporal de composició
per als imports antics. Injecta col·laboradors de rutes, persistència, execució,
selecció de models i bloquejos de mutació, i reexporta els models i gestors
històrics. Els punts de càrrega, desament, cicle de vida, model de resum i
bloquejos de mutació continuen sent substituïbles dinàmicament per connectors
i proves. Alguns mòduls de pàgina extrets encara importen aquesta façana
dinàmicament, i els límits de pàgines i registre mantenen excepcions al tipatge.
Eliminar aquestes dependències antigues continua pendent; passar una comprovació
estricta de tipus no demostra una separació tipada completa. L'ordre de rutes,
els camins, els mètodes, els codis d'estat, els esquemes de payload, els
identificadors d'operació i el contracte OpenAPI generat es mantenen congelats
durant aquesta migració estructural.

El domini de connectors i el dispatcher comparteixen un contracte tipat de
gestor del host amb dos arguments: arguments acotats i identificador del
connector que crida. La façana històrica del sandbox conserva la seva anotació
pública introspectable d'un sol argument per compatibilitat i l'adapta una
única vegada al punt intern d'injecció. Les proves de contracte congelen aquesta
signatura. Els RPC de Vault importen sota demanda els responsables canònics
de pàgines, registre i configuració, evitant cicles i eliminant crides a la
façana dinàmica de compatibilitat.

El capturador web integrat manté pura la lògica de mapatge. Les columnes de
destinació es resolen per identificador immutable, nom actual o àlies antic;
les exclusions explícites es distingeixen de la detecció automàtica de rols.
Només s'accepten camps desats que es puguin demanar a l'usuari, els valors de
l'extensió es converteixen segons el tipus d'esquema i les columnes obsoletes
o derivades es descarten abans del límit normal d'escriptura de Vault.

## Cicle de vida dels connectors

```mermaid
stateDiagram-v2
    state "Detectat" as Discovered
    state "Validat" as Validated
    state "Instal·lat" as Installed
    state "Activat" as Enabled
    state "Desactivat" as Disabled
    state "Eliminat" as Removed
    [*] --> Discovered
    Discovered --> Validated
    Validated --> Installed
    Installed --> Enabled
    Enabled --> Disabled
    Disabled --> Enabled
    Installed --> Removed
    Disabled --> Removed
```

Els paquets de connectors declaren identitat, versió, compatibilitat, permisos,
contribucions i informació d'integritat. La instal·lació valida les rutes,
l'estructura del manifest, les signatures quan es requereixen i els efectes
declarats. Activar reconcilia idempotentment la configuració gestionada, els
perfils d'IA, les habilitats o les eines. Desactivar suspèn les contribucions
gestionades i preserva les personalitzacions de l'usuari.

La capa de composició de configuració de Vault consumeix directament els tipus
de retorn estrictes dels serveis d'estat, cicle de vida i resum dels connectors.
Conserva punts de façana de vinculació tardana per a proves i extensions, però
ja no força el tipus de l'estat tipat: els contractes de persistència i
actualització en execució tenen un únic responsable. Les transicions dels
connectors integrats no resolen cap ruta de fitxers. La validació de manifests
de tercers resol sota demanda el directori de connectors del vault actual,
només després d'identificar una destinació externa. Això manté deterministes
la selecció de vault de la petició i les crides aïllades de cicle de vida.

Les capacitats secundàries integrades utilitzen el mateix límit de cicle de
vida per vault. El registre autoritatiu declara dependències, rutes, superfícies
d'interfície i destinacions de Configuració. La versió 2 de l'esquema
`.gnosi/plugins.json` desa les llistes explícites `enabled_builtin` i
`enabled_third_party`, conservant `disabled` per als clients antics. Migrar
des d'un esquema antic o absent és atòmic i idempotent: resources comença activat,
les altres capacitats opcionals comencen desactivades i es conserven la configuració, els permisos
i els registres desconeguts compatibles amb versions futures.

Els canvis passen pel contracte general `POST /api/vault/plugins/{id}/lifecycle`.
Un canvi amb prerequisits o dependents activats retorna primer un conflicte
estructurat; un administrador confirma després l'activació agrupada o en
cascada. Les rutes desactivades fallen abans d'executar la implementació i
les tasques externes programades consulten el mateix registre. El manteniment
bàsic, Markdown, les vistes de calendari de bases de dades, els camps de
contactes, els adjunts multimèdia i els dibuixos no depenen d'aquests connectors.

La secció Connectors de Configuració gestiona instal·lació, activació,
concessió de permisos, actualitzacions i eliminació. Les capacitats actives
es configuren a Connexions, Coneixement o Avançat. L'acció de configurar obre
directament la destinació; les capacitats sense configuració global no creen
pàgines buides.

El comportament executable dels connectors passa per un sandbox amb entorn
restringit i temps d'espera. Els connectors no reben l'entorn complet del host
ni accés arbitrari als secrets.

L'accés directe a la xarxa continua desactivat als dos entorns dels connectors.
Concedir la capacitat `network` només exposa el RPC del host, que rebutja
destinacions privades i limita mètodes, redireccions, temps i mida de resposta.
Els marcs de la interfície mantenen `connect-src 'none'`; el pare crida el
mateix límit del backend després de comprovar els permisos declarats i concedits.

Els connectors de tercers poden declarar el permís addicional `ui:settings` i
cridar `gnosi.registerSettingsPanel(...)`. Els panells actius amb permís apareixen
al grup dinàmic Extensions, es renderitzen dins del sandbox iframe existent
d'origen opac i desapareixen quan el connector es desactiva, es revoca o
s'elimina. Llegir o escriure la configuració pròpia requereix, a més, el permís
`settings` existent. L'API del host es manté a la versió major 2.

El pont d'interfície es divideix en un host tipat, adaptadors de mètodes
protegits per permisos, gestió del cicle de vida dels marcs i un runtime
TypeScript independent del sandbox. Aquest només se serialitza després de
compilar; les proves també executen la sortida minificada de Vite per evitar
que dependències capturades del host trenquin l'iframe. Tots dos costats
verifiquen la finestra emissora, no només el marcador de missatge o l'origen
opac. Es descarten respostes de marcs retirats o generacions anteriors del
document; les mutacions no es reprodueixen mai en un document substitut.

Moure un iframe actiu amb inserció DOM ordinària recarrega el document. El
host de Configuració utilitza moviment que preserva l'estat quan està disponible,
o espera que el panell es registri de nou abans de renderitzar. La neteja de
muntatge pertany a una instància de panell; actualitzar la instantània de
contribucions no remunta un panell inalterat. Les proves cobreixen els dos
moviments, denegacions de permisos, respostes obsoletes i registres repetits.
La QA amb navegador real també ha de comprovar obrir, tancar, reobrir i
substituir el connector contra una API de prova aïllada.

## Distribució al marketplace

L'índex oficial de connectors i la signatura separada es publiquen com a
artefactes de GitHub Release. Instal·lar des del catàleg remot requereix un
índex signat de confiança; cada paquet seleccionat exigeix integritat SHA-256
i una signatura separada Ed25519 de confiança. La procedència instal·lada
registra l'URL d'origen, la suma de verificació i l'editor verificat. La
instal·lació ZIP local continua disponible per desenvolupar, però comença
desactivada i sense permisos concedits.

El JSON del catàleg, l'estat per vault, els permisos i el magatzem local de
confiança es normalitzen als seus límits dinàmics abans d'arribar als serveis
tipats de cicle de vida i signatura. Els camps desconeguts compatibles amb
versions futures es preserven; els mapes de claus malformats es recuperen
com una col·lecció buida de claus d'usuari sense substituir la confiança inclosa.

Els connectors instal·lats es poden exportar com a ZIP deterministes. L'enviament
públic és una operació administrativa adreçada a un intermediari de moderació
configurat explícitament; Gnosi no incorpora mai un token d'escriptura de
GitHub. L'intermediari posa el paquet en quarantena i només el publica després
de la CI i la revisió humana.

## Límit MCP

Els servidors MCP configurats són processos independents o endpoints remots.
L'arrencada descobreix els esquemes d'eines i els normalitza al catàleg d'agent.
Els reintents i la gestió de `Retry-After` són acotats. La fallada d'un servidor
es registra sense descartar les eines dels servidors que funcionen.

## Exemples i integracions complementàries

El repositori inclou exemples d'empaquetatge de connectors, l'extensió de citacions de LibreOffice i un auxiliar de citacions de
Word. Són clients separats amb contractes acotats de backend; no comparteixen
automàticament l'accés als seus fitxers ni a les credencials.

## Invariants

- Els secrets d'integració es mantenen fora de Git i del vault sincronitzat.
- Desconnectar elimina o revoca coherentment la referència local de credencials
  i els valors predeterminats seleccionats.
- Els valors gestionats pel connector i per l'usuari es mantenen distingibles.
- L'extracció d'arxius i les rutes dels connectors no poden sortir de l'arrel d'instal·lació.
- La compatibilitat i els permisos es validen abans de l'activació.
- Els índexs oficials i els paquets remots es rebutgen si falten metadades d'integritat.
- Els sockets directes dels connectors i les connexions del navegador no eludeixen mai el RPC del host.
- Una capacitat desactivada no pot iniciar rutes, sincronitzacions, automatitzacions ni efectes externs nous.
- Desactivar o migrar mai no elimina dades, configuració, credencials ni perfils dels connectors.
- L'origen i l'efecte de les eines MCP es mantenen visibles després de normalitzar el catàleg.

## Contracte de cerca i editor de codi per als connectors d’interfície

L’entorn aïllat d’interfície amb origen opac exposa aquests mètodes additius de l’API v2:

| Mètode | Permís | Comportament |
|---|---|---|
| `gnosi.vault.search(query, {offset})` | `vault:read` | Utilitza la mateixa API de cerca de contingut complet que la interfície del Vault. Retorna coincidències amb context i paginació. Les peticions queden fixades al compte, espai de treball i Vault actius; canviar de context les cancel·la i rebutja resultats obsolets, també si el canvi es fa en una altra pestanya. El connector no pot indicar un altre Vault. |
| `gnosi.editor.getSelection()` | `vault:read` | Retorna `vaultId`, `documentId`, `sessionId`, `documentVersion`, `selectionVersion`, `readOnly`, `mainIndex` i `ranges` (`from`, `to`, `text`) de l’editor de codi Markdown actiu. Falla si no hi ha cap editor actiu. |
| `gnosi.editor.replaceSelection(text, snapshot)` | `vault:write` | Substitueix cada selecció actual en una sola transacció que es pot desfer. La instantània ha de coincidir amb el Vault, la pàgina, la sessió, la versió del document i la versió de selecció actuals. Es rebutgen pàgines bloquejades, seleccions canviades i instantànies obsoletes. La persistència segueix el camí normal d’esborrany i autoguardat. El text inserit té un límit total d’un milió de caràcters. |

Llegiu la selecció just abans d’una transformació asíncrona i passeu la mateixa instantània en substituir-la. Si es rebutja, obteniu una selecció nova i deixeu que l’usuari decideixi si vol repetir la transformació. No reintenteu automàticament sobre una selecció canviada. Els editors es desregistren quan la pàgina queda inactiva o es desmunta; els canvis de compte, espai de treball i Vault invaliden les capacitats, encara que es torni al context anterior. Un editor muntat conserva el seu context original quan es reactiva.

L’iframe conserva `sandbox="allow-scripts"` sense `allow-same-origin`; els mètodes transmeten dades serialitzables pel pont de missatges existent amb comprovació de permisos. No exposen el DOM del pare ni la instància CodeMirror. Els connectors d’editor enriquit i la compatibilitat binària amb connectors arbitraris d’Obsidian queden fora d’aquest contracte.

## Aspectes que cal verificar

Executeu proves de manifest, signatura, sandbox, curses d'estat, contribucions
d'IA, encaminament MCP, reintents i connectors. Les proves d'integració reals
utilitzen comptes de prova dedicats i no han de modificar involuntàriament
dades de producció.

El [plugin Genogrames](genograms.md), opcional per Vault, afegeix taules familiars enllaçades, vistes SVG i exportació local a SVG/PNG/PDF, sense serveis externs ni IA.

Per al registre del correu de Microsoft a l’escriptori i el consentiment institucional, consulteu la [guia de configuració de Microsoft](../microsoft-mail-setup.md).

## Catàleg i moderació de plantilles de Vault

En mode personal, Configuració → General → Estructura de fitxers → Vaults → Des del repositori obre el catàleg verificat. La cerca, els filtres per categoria i les previsualitzacions de contingut ajuden a triar una plantilla; la instal·lació crea un Vault nou. Publicar plantilla obre un inventari cercable dels fitxers inclosos, les exclusions i les possibles dades sensibles. Refrescar l’inventari esborra l’acceptació anterior.

El generador prepara Research Starter Workspace 2.1.0, Study Workspace 1.0.0 i Project Workspace 1.0.0 en català, anglès, castellà i francès. Els paquets generats només estan disponibles després de la signatura oficial i la publicació; instal·lar la interfície no publica els fitxers del catàleg.

El panell privat de moderació posa els enviaments en quarantena i registra una aprovació o un rebuig definitius. Les plantilles de Vault aprovades ofereixen un comprovant vinculat al ZIP exacte mitjançant SHA-256 i mida. L’operador de publicació descarrega tots dos des del panell autenticat, executa `python -m extensions.marketplace.reviewed_templates` i passa `--reviewed-dir` al generador del catàleg. La validació rebutja arxius insegurs, identitats discrepants, credencials i identificadors de plantilla duplicats abans de carregar la clau oficial. Els comprovants són registres d’auditoria, no aprovacions criptogràfiques: només s’accepten pel procés de manteniment de confiança. Aprovar no signa ni publica; els complements tenen un procés de publicació separat.


## Contracte d’activació dels mòduls opcionals

L’activació és per vault. Desactivar retira la interfície opcional i rebutja
noves peticions protegides; conserva la configuració i les dades locals. La feina
ajornada ha de conservar el vault d’origen i comprovar l’estat vigent abans d’una
operació externa. Una petició ja enviada al proveïdor no es pot desfer: la
cancel·lació es produeix al següent límit segur, sense eliminar dades locals.

Els callbacks de desament de Calendar ara comproven l’activació abans de
programar i executar la tasca, i abans del patch de l’esdeveniment a Google.
IMAP IDLE comprova l’estat vigent de Mail en iniciar, reiniciar després de canviar
credencials i reconnectar; inici i aturada comparteixen un bloqueig, i la
reconciliació ignora respostes d’activació antigues. Els workers pendents reben
un senyal d’aturada. Una sessió IDLE existent pot trigar fins al timeout del socket
(actualment 60 segons) a sortir d’una lectura bloquejant; no es permet cap nova
reconnexió mentre el mòdul està desactivat.

La matriu recull els controls d’entrada revisats i les excepcions del nucli
compartit. No certifica cada implementació de proveïdor ni cada tasca programada
prèviament. La configuració compartida de comptes, OAuth i les proves explícites
de connexió continuen disponibles independentment de l’activació; no han de
reactivar workers opcionals silenciosament. Les referències i la lectura formen
part de la promesa de recerca, tot i que la ruta de recursos actual utilitza
l’interruptor del mòdul integrat.

| Capacitat | Frontera revisada |
|---|---|
| `genograms` | Endpoint del graf i interfície; les relacions genèriques són del nucli. |
| `daily-notes` | Endpoint de creació i interfície; crear pàgines normals és del nucli. |
| `tags-page` | Paleta i vistes; les metadades i lectures agregades d’etiquetes són del nucli. |
| `page-comments` | Endpoints de comentaris i interfície. |
| `share-links` | Controls de creació, gestió i lectura pública de comparticions. |
| `canvas-cards` | Interfície de targetes; dibuixos i adjunts són del nucli. |
| `web-clipper` | Control d’estat a l’endpoint públic de captura. |
| `project-planning` | Router i interfície. |
| `resources` | Router i interfície; activat per defecte, frontera de recerca conservada. |
| `feeds-reader` | Router, scheduler de feeds/butlletins i catàleg de fonts. |
| `translation` | Endpoints de traducció i interfície. |
| `contacts` | Router, scheduler i catàleg; els camps genèrics són del nucli. |
| `mail` | Router, scheduler, catàleg i lifecycle IDLE amb estat vigent. |
| `calendar` | Router, scheduler, catàleg i sincronització ajornada; les vistes de bases de dades són del nucli. |
| `social-publishing` | Router, scheduler de publicació i interfície; els adjunts ordinaris són del nucli. |
| `notion-import` | Routers d’importació/OAuth i catàleg de fonts. |
| `ai-platform` | Routers d’IA, superfícies globals i scheduler; la feina en curs pot acabar. |
| `llm-wiki` | Prerequisit d’IA, transició de lifecycle i scheduler de manteniment. |
| `grounded-notebooks` | Prerequisit d’IA, router i superfícies globals. |
| `automations` | Rutes del scheduler i tasques governades; fórmules i regles locals són del nucli. |

## Gestió de webs

El connector opcional `web-publishing` afegeix un gestor de diversos webs a `/websites` i operacions per vault a `/api/vault/sites`. La configuració editorial se sincronitza; les dades privades i les credencials es guarden al dispositiu o al servidor configurat. Cal seleccionar explícitament els camps, el cos i els adjunts públics. Les versions revisades es generen amb Astro i Pagefind; els formularis, els subscriptors i les cues de butlletins utilitzen un servei PHP/SQLite separat. La producció requereix una destinació configurada per separat i paràmetres privats d’enviament; les previsualitzacions capturen sempre correus sintètics sense enviar-los realment. Consulteu la `extensions/web-publishing/README.md`.

La publicació d’un registre pot incloure tots els seus descendents de la mateixa taula. Per defecte, `subitem_ids` és buit. Si els descendents seleccionats canvien o una font n’exclou algun, la revisió s’atura abans de publicar. La retirada només afecta el registre seleccionat.

Els menús de publicació utilitzen les metadades existents de l’índex sense llegir cossos; si l’índex no està disponible, la descoberta es limita al registre o la taula demanats. Les previsualitzacions i revisions de publicació des de la taula localitzen les entrades de les fonts natives actives, enumeren de nou les carpetes de les taules i l’espai antic de notes a l’arrel, i segueixen les identitats de traducció necessàries. L’índex de pàgines només ajuda a localitzar-les: els originals seleccionats es tornen a llegir abans d’utilitzar-ne la identitat, pertinença, privacitat o contingut. No es llegeixen els cossos dels dominis imbricats aliens al web. Cada instantània queda vinculada al vault, web i selecció coberta; les comprovacions posteriors al renderitzat, la confirmació i l’activació en cua conserven lectures actualitzades independents i rebutgen fonts absents o duplicades. Si manca el localitzador, les pàgines directes i els originals de traduccions es poden trobar pel nom propi del fitxer llegint només les metadades inicials de manera acotada, sense consumir cossos aliens. Una fila seleccionada absent no amplia aquesta cerca de metadades.

Als vaults al núvol de macOS, tota la construcció de la previsualització local del web s’executa en un procés fill propi, separat de les tasques Python de fons. Conserva les dues lectures actualitzades de les fonts i les comprovacions de confirmació. El procés només accepta previsualitzacions, fixa l’arrel autoritzada del vault i limita els canals de petició i resposta, amb senyals de vida i un termini de construcció. Si desapareix el procés pare, finalitza el seu grup, inclosos el renderitzador i el PHP de previsualització. En obrir des del Finder, busca PHP primer al PATH habitual i després a les ubicacions estàndard de Homebrew, sense modificar el PATH de l’app.

Una memòria cau privada i limitada de metadades interpretades s’autentica amb una clau privada de l’espai i queda vinculada al format del parser. Cada consulta requereix una nova lectura confinada del Markdown original i el seu SHA-256; qualsevol canvi es torna a interpretar. Les entrades contenen metadades serialitzades, mai contingut públic ni permisos de publicació. Una memòria cau malmesa, redirigida o inaccessible fa servir la interpretació de les fonts. La confirmació continua reconstruint i comprovant les fonts actuals de manera independent.

La previsualització reutilitza com a màxim 64 descriptors inicials de carpeta; cada fitxer conserva una comprovació final nova de la ruta sense seguir enllaços. Els adjunts revisats es verifiquen per hash i s’incorporen a la construcció d’HTML i cerca ja completada, evitant una còpia intermèdia al directori públic d’Astro.

En crear un web es pot començar en blanc o importar des d’una URL pública. L’operació `POST /api/vault/sites/import/preview`, reservada a administradors, recorre un nombre limitat de pàgines HTML del mateix origen i desa les imatges ràster validades en una còpia privada del dispositiu que caduca. Cada petició i redirecció valida les adreces públiques i fixa l’adreça de connexió mantenint la identitat del servidor i del certificat. Se n’exclouen les credencials, les xarxes privades, els scripts i els formularis originals. La revisió mostra les rutes, els idiomes, el nombre d’imatges i els avisos sobre contingut parcial o incompatible. Amb `POST /api/vault/sites/import/create` se seleccionen explícitament pàgines d’aquesta mateixa còpia, vinculada al propietari i al vault, i es crea un web editable amb una destinació local. Es conserven les rutes originals i les pàgines d’entrada per idioma; els enllaços fora de la selecció continuen apuntant al web d’origen. La importació HTML pública no migra bases de dades del CMS ni funcions del servidor o de JavaScript. L’adaptador del pilot es manté per als webs existents.

La connexió admet qualsevol proveïdor amb accés a ordres SSH. Es pot fer servir un agent SSH, una clau concreta o una contrasenya desada només al gestor de credencials del sistema. Cada contrasenya està vinculada al vault, al web, a la destinació, al servidor, al port i al compte remot; es desa explícitament i només se n’indica si està configurada. Les transferències es poden fer per SSH o SFTP, amb la verificació del servidor que fa el sistema. En SFTP els fitxers s’escriuen primer a l’espai privat de la destinació i es comprova la seva integritat per SSH i PHP abans d’activar la versió. La prova de connexió diferencia l’accés SFTP dels requisits de publicació SSH, PHP i SQLite.

Després de verificar l’activació, les publicacions per SSH i Pangea conserven la versió remota actual i la que estava activa just abans, per web i destinació. La neteja s’executa sota el bloqueig de publicació i verifica els manifests abans d’eliminar versions antigues. Preserva els serveis privats, les dades d’usuari i els altres espais. Les càrregues en curs es registren amb un marcador privat sota el mateix bloqueig, i els elements incomplets desconeguts es conserven. Si la neteja falla, el web nou continua actiu i la tasca completada mostra `release_retention_pending`; la pròxima publicació torna a intentar la neteja. Es pot restaurar qualsevol de les dues versions conservades. L’historial i els paquets locals es mantenen.

Els formularis permeten editar l’ordre, el tipus, les opcions i l’obligatorietat dels camps, així com les etiquetes, les ajudes, els exemples, la introducció, el botó, la confirmació i la privacitat per idioma. També es poden personalitzar els textos de consentiment, l’enllaç de privacitat i els missatges d’error, amb textos predeterminats si es deixen buits. Les opcions mantenen els valors admesos i en poden traduir les etiquetes. El formulari de reintent PHP conserva els textos, les ajudes i els valors introduïts sense JavaScript. Els formularis originals del web importat s’ometen fins que se’n configuren de nous. `privacy_urls` defineix destinacions de privacitat per idioma tant al web estàtic com als reintents PHP, amb `privacy_url` com a alternativa compatible. Aquests enllaços utilitzen la validació d’URL i els límits d’exportació de fitxers pujats existents.

Formularis també permet editar `newsletter_privacy_text` per idioma del web mitjançant el mateix autodesat. El butlletí públic mostra aquest avís de primera capa com a text escapat abans del consentiment, al costat de l’enllaç de privacitat localitzat. Les configuracions antigues buides conserven la disposició. `newsletter_names_required` manté per defecte els noms obligatoris; desactivar-lo fa opcionals tots dos camps al web i al servei privat, però manté obligatoris el correu i el consentiment. Els noms opcionals parcials es desen provisionalment fins que la doble confirmació verifica l’adreça; els noms malformats es rebutgen. Els honeypots de contacte i subscripció queden fora de la navegació assistida i es verifiquen al servidor: només s’accepta l’absència del camp `website` o la cadena buida. Els valors zero emplenats i els tipus malformats es descarten sense crear registres ni correus, abans de consumir el límit d’enviaments legítims. No es carrega cap CAPTCHA ni servei de seguiment de tercers.

Els títols de bloc utilitzen `heading_level` (H1–H6, H2 per defecte). El formulari omet el seu títol quan repeteix el de la pàgina o del bloc que el conté; els formularis incrustats amb un títol diferent el conserven.

Els blocs de contingut seleccionat, col·leccions i col·laboradores permeten configurar enllaços al final, com ara un enllaç a la llista completa. Reutilitzen l’editor d’enllaços per idioma, la validació segura d’URL i els límits d’exportació de fitxers pujats. Els articles creats a Pàgines s’afegeixen a l’RSS general del seu idioma, igual que les noves fonts seleccionades dels webs migrats. Les pàgines estàtiques, els esborranys i les substitucions de pàgines estàtiques importades en queden fora; els identificadors importats i els feeds de cada font es mantenen estables.

Els errors de validació del catàleg es mostren sense amagar els webs existents ni impedir editar pàgines manuals. La publicació continua exigint una revisió correcta i la validació de les fonts.

La importació de Temenos conserva les URL dels adjunts públics, els anys de publicació, els materials, les destinacions de les col·laboradores i els botons per compartir. Les traduccions en esborrany s’exclouen abans de recopilar-ne els adjunts exclusius. Les lectures de portada mantenen l’ordre configurat, amb una única versió en l’idioma original quan falta una traducció. El catàleg importat mostra només identificadors públics i idiomes disponibles; es pot retirar un idioma o una aparició en una col·lecció sense modificar la nota original. Les pàgines retirades i els seus àlies retornen HTTP 410 i continuen retirats en publicacions posteriors; restaurar la versió elimina aquesta marca. La navegació del mapa XML i dels RSS utilitza la destinació seleccionada, mentre que els enllaços canònics HTML conserven l’origen de producció.

Es conserven les URL RSS de seccions i etiquetes, els àlies XML, els GUID, les dates i les descripcions completes dels ítems; la navegació dels fluxos continua dins de la destinació seleccionada.

Els controls de tipografia utilitzen el selector compartit amb cerca i mostren cada opció amb la seva font. L’endpoint `/api/vault/sites/{site_id}/theme/font`, restringit a editors, serveix només fitxers locals WOFF/WOFF2/TTF/OTF seleccionats o pujats explícitament al mateix web, sense memòria cau i amb comprovació del vault o de la importació. Les mostres utilitzen noms de família aïllats i es retiren quan canvia el context o es tanca el panell; no modifiquen els estils de Gnosi. Les mostres carreguen com a màxim 24 famílies i 16 MB, després d’una pausa de 200 ms; els canvis aliens no les tornen a carregar.

La configuració dels webs es desa automàticament amb el desador d’esborranys i l’indicador d’estat compartits. Les escriptures es fan en sèrie, les respostes anteriors conserven les edicions noves i les revisions s’actualitzen després de confirmar el desament. La revisió i la publicació esperen els canvis pendents; els errors conserven l’esborrany i permeten reintentar-lo. La configuració privada i les connexions també es desen soles; publicar i enviar campanyes continuen sent accions explícites.

Els correus capturats es poden llegir des de la cua amb les operacions privades `captured_get` i `captured_apply`, reservades a administradors. Les captures han de coincidir amb la cua del lloc i el destinatari fictici; els enllaços es validen contra la destinació i els tokens vinculats al correu. Llegir no executa accions; la vista HTML desactiva navegació i recursos remots. Els formularis explícits de prova a Gnosi utilitzen la mateixa operació de confirmació, preferències i baixa que el POST públic. El correu real i la producció continuen desactivats; els enllaços externs al pilot conserven l’autenticació HTTP.

Els esborranys de butlletí es desen automàticament per web i destinació a la taula privada `newsletter_drafts`, amb control de revisions. El recurs d’administració `/sites/{site_id}/newsletter` ofereix només títol, URL, idioma i extracte de la versió publicada activa. La revisió compon una plantilla de resum o lectura destacada amb introducció i fins a 20 pàgines úniques ordenades, HTML escapat, text equivalent i enllaços a la destinació publicada. Una publicació modificada, una entrada retirada o un altre idioma exigeixen revisar la selecció. Es mantenen el sanejament PHP, el tema del correu i la revisió de destinataris abans de posar-lo a la cua explícitament. Editar invalida la revisió. També hi ha mode HTML/text manual. Els esborranys queden fora del vault, dels fitxers públics i de la restauració del web.

Cada connexió SSH del servei privat de Pangea permet fins a tres intents davant de desconnexions transitòries anteriors a qualsevol contrasenya o ordre. Les sessions se serialitzen fins al tancament del procés SSH; l’espera, l’autenticació, les pauses i les ordres comparteixen un únic termini de 45 segons. Si persisteix un tall de transport identificat, les consultes (estat, llistes, exportacions i correus capturats) es poden reiniciar una vegada automàticament dins del mateix termini i torn de connexió. Els errors de clau d’host, autenticació, permisos, servei o resposta invàlida no activen aquesta recuperació. Les modificacions, les previsualitzacions de campanyes, els enviaments a la cua i les accions sobre enllaços capturats no es repeteixen després d’una resposta incerta. Vegeu `backend/domains/sites/bounded_bridge.py`, `backend/domains/sites/pangea.py` i les proves de recuperació.

Logo, favicon i tipografies es trien pujant fitxers (màxim 4 MB); les imatges mostren una miniatura amb transparència. `POST /api/vault/sites/{site_id}/theme/assets` rep els fitxers amb accés restringit a editors. Les referències es desen automàticament. El selector cerca tipografies del sistema i WOFF/WOFF2/TTF/OTF propis; les fonts del sistema poden variar segons el dispositiu. Els uploads estan aïllats per web i només es publiquen en seleccionar-los. Webs obre la configuració sense esperar el catàleg, que es carrega a Continguts o Pàgines i es reutilitza fins a refrescar.

Les sessions SSH/Suweb acotades de Webs normalitzen una còpia dels paràmetres de connexió del controlador extern mantingut. Un `WORKING_DIRECTORY` explícit té prioritat; altrament, el valor històric de `DRUPAL_PATH` aporta el directori de treball. Els paràmetres originals no es modifiquen. Aquesta compatibilitat del transport no habilita la sincronització de contingut Drupal.

La barra ofereix **Gestiona els allotjaments** i **Elimina el web**, amb confirmació. La pestanya Allotjaments permet afegir i eliminar connexions locals o SSH, inclosa l’última. `DELETE /api/vault/sites/{site_id}?revision=N` exigeix un administrador i la revisió actual. L’eliminació conserva els continguts del vault, els fitxers publicats al servidor i l’historial privat; atura els servidors locals i les previsualitzacions, i indica al procés local que s’aturi. Les publicacions pendents o un bloqueig de publicació impedeixen eliminar fins que es resolguin. Les previsualitzacions i tasques noves comproven de nou la configuració dins la transacció abans de registrar-se.

Les versions anteriors continuen visibles després d’eliminar-ne l’allotjament. L’acció de restauració se substitueix per una etiqueta d’allotjament eliminat; el backend comprova de nou la configuració actual amb el bloqueig de publicació i retorna un conflicte controlat sense activar una versió òrfena.


L’editor de Pàgines ofereix un llenç de blocs seleccionables, previsualització d’escriptori/mòbil, ordenació amb ratolí i teclat, desfer/refer i amplada, alineació i espaiat per bloc. El text nou reutilitza l’editor enriquit Markdown. Les pàgines estàtiques importades es projecten en lectura: incorporar-ne una crea una substitució editorial explícita que conserva la còpia original, l’idioma i l’URL. Les files clares de text/imatge es converteixen en blocs dividits; les composicions complexes conserven l’HTML i permeten editar-ne el text. La previsualització HTML queda aïllada sense scripts ni càrrega externa. El renderer públic saneja l’HTML i conserva les columnes estàtiques, separades de les imatges de blog a tota amplada. Publicar continua sent explícit. Webs habilitat es mostra al final del menú; el botó d’opcions ocultes només apareix si en queden.

La configuració de xarxes socials del peu ofereix una icona amb nom i un camp URL per a cada xarxa disponible, i conserva els enllaços personalitzats per separat. Una URL buida oculta la xarxa. El peu publicat mostra icones de color primari amb noms accessibles i tooltips; els enllaços específics d’un idioma segueixen l’idioma de la pàgina.

El peu conté la subscripció, una fila adaptable de columnes i una fila més petita amb copyright i textos legals. La disposició automàtica situa Mapa/RSS a l’esquerra, els enllaços de col·laboració al centre i les xarxes a la dreta. Navegació i idiomes ofereix un editor del peu: activa la personalització, afegeix o ordena columnes, configura’n idioma/alineació i compon blocs a tot l’ample o dins de cada columna amb l’editor visual de pàgines. Textos, imatges, galeries, contingut seleccionat, col·leccions, formularis i botons comparteixen les garanties d’arxius i exportació; els blocs Enllaços, Xarxes socials i Butlletí utilitzen la configuració del web. El copyright i els enllaços legals adjunts són editables. Els blocs repetits tenen identificadors propis; una disposició explícitament buida es manté buida.

Les targetes de Webs mostren el contingut per defecte. Els components poden demanar una targeta plegable explícitament; les subseccions es continuen plegant independentment sense desmuntar els esborranys ni les pujades en curs. Les pàgines admeten files amb una a quatre columnes; cada columna té text amb format, inserció d’imatges i els controls dels blocs existents. Les files i columnes es poden ordenar i eliminar, amb desfer i refer a nivell de pàgina. Tots els canvis de contingut i disposició es desen automàticament amb l’escriptor serialitzat del web, també després de plegar o canviar de pestanya. Els blocs plans i l’HTML importat es conserven fins que s’editen explícitament. Al web, les columnes tenen la mateixa amplada en escriptori i s’apilen en mòbil. Les subseccions plegables surten plegades per defecte; desplegar-les o plegar-les no interromp l’autodesament. Les targetes de Resum es mantenen obertes. Continguts i Pàgines mostren els controls directament, sense un desplegable exterior redundant.

CSS avançat mostra els fulls empaquetats de base, plantilla i disposició com a capes editables separades, a més del CSS addicional. Sense substitució es fa servir l’original; una substitució buida elimina la capa. Els canvis es desen automàticament per web i permeten restaurar l’original. La publicació valida cada capa i genera un fitxer CSS amb hash del contingut abans de les regles del tema i les pàgines. El gestor tipogràfic permet seleccionar fonts del sistema o importades, detectar les dades dels fitxers i afegir fonts del catàleg de Google Fonts i Fontsource. Una URL de mostra, selecció o CSS de Google Fonts importa les variants normal i negreta sense escriure noms ni rutes. Les descàrregues reutilitzen el lector públic amb adreça fixada i límits; el CSS del proveïdor només s’analitza i no es publica. Les fonts es desen com a fitxers locals immutables del web i se seleccionen amb el desament automàtic existent. El catàleg enllaça l’origen i la llicència; els visitants utilitzen els fitxers publicats localment.

Webs separa Configuració (identitat, idiomes i redireccions), Menús (navegació i enllaços legals) i Blocs i regions (disposició comuna). Els grups SiteRegion utilitzen el mateix editor SiteBlock de les pàgines i es poden situar a la capçalera, abans o després del contingut i al peu, amb un idioma opcional. Els blocs comuns es desen una sola vegada per web i envolten cada pàgina; els blocs de pàgina continuen sent locals. Es conserven les accions de capçalera, columnes del peu, butlletí i perfils socials existents. Les regions reutilitzen l’autodesat serialitzat, exportació de fitxers, validació de CSS i renderitzador. El catàleg carrega mostres tipogràfiques aïllades només per a opcions visibles, amb dues peticions simultànies i un endpoint autenticat i limitat que no importa res al vault.

Aparença agrupa la paleta de marca, els colors generals i les assignacions de capçalera, cos, peu i botons. El color secundari de marca i el text atenuat són independents. Les assignacions poden heretar, referenciar un color de la paleta, seleccionar blanc/negre o utilitzar un color personalitzat; les referències continuen vinculades després d’editar la paleta i l’autodesat conserva els altres tokens i fitxers del tema. Els logos no es recoloren: el fons de la capçalera ha de mantenir-ne les formes visibles. Les assignacions regionals explícites habiliten una capa CSS `appearance` entre components i ajustos de pàgina/bloc; el parser CSS situa les regles antigues sense capa a components, conservant el text desat dels fulls. Sense assignacions regionals es manté el comportament anterior i CSS avançat continua sent la capa final. Vegeu `frontend/src/features/websites/WebsiteColors.tsx`, `extensions/web-publishing/renderer/src/lib/color-tokens.json` i `backend/domains/sites/stylesheets.py`.

Les lectures dels Markdown, registres i adjunts seleccionats toleren la hidratació transitòria del núvol repetint la lectura completa o la còpia limitada un màxim de tres vegades. Cada intent fixa l’origen resolt i comprova la identitat del descriptor i del camí i el nombre de bytes; descarta les dades inestables i les còpies temporals. Els canvis persistents, els enllaços fora de l’arrel autoritzada i els fitxers massa grans continuen sent errors. Una discrepància amb el hash d’un adjunt revisat és definitiva, i una edició real després de revisar-lo rebutja la confirmació abans de canviar la selecció pública o crear una tasca. Aquesta recuperació no repeteix cap mutació de publicació.

## Estadístiques del web

La pestanya Estadístiques llegeix el resum mensual públic de Webalizer/AWFFull de cada web mitjançant `GET /api/vault/sites/{site_id}/statistics`. La configuració opcional `statistics_url` utilitza per defecte `/webalizer/` a l'origen del web. S'apliquen les comprovacions d'accés d'editor i de Vault; les respostes no es desen en memòria cau. Les lectures HTTP públiques reutilitzen el transport amb l'adreça fixada, rebutgen adreces privades i redireccions cap a aquestes adreces, i limiten la petició a vint segons i un MiB. L'HTML remot es transforma en comptadors mensuals i mai no es renderitza a l'aplicació.

El panell ofereix un selector de mes, targetes de visites, pàgines, peticions, clients i transferència, un gràfic de visites i una taula d'historial accessible. Mostra la data d'actualització de la font i l'hora de consulta. Els mesos actuals són parcials, els clients del servidor no són persones úniques i les dades poden incloure robots. Els informes incompatibles o inaccessibles mostren un error visible amb l'opció d'actualitzar, en lloc de totals de zero.
