---
status: partial
last_verified: 2026-09-09
source_paths:
  - backend/app/errors.py
  - backend/app/lifespan.py
  - frontend/src/shared/api/useCalendarData.ts
  - frontend/src/features/calendar/page/useCalendarLocalSources.ts
  - frontend/src/features/calendar/page/CalendarPageWorkspace.tsx
  - backend/services/auth_service.py
  - backend/services/auth_public_surface.py
  - backend/config/directory_preparation.py
  - backend/services/active_vault_middleware.py
  - backend/domains/graph/cache_inputs.py
  - backend/domains/calendar/google.py
  - backend/domains/calendar/timing.py
  - backend/utils/request_profile.py
  - backend/services/meeting_reminders.py
  - backend/domains/media/roots.py
  - backend/domains/media/scan_cache.py
  - backend/domains/media/index_refresh.py
  - backend/domains/media/query.py
  - backend/domains/vault/media/routes.py
  - frontend/src/shared/api/media-browser.ts
  - frontend/src/features/media/browser/useMediaCollection.ts
  - frontend/src/features/media/browser/MediaGallery.tsx
  - frontend/scripts/native-preview.ts
  - frontend/vite.config.js
  - scripts/runtime/run_native_frontend.sh
  - frontend/src/shared/graph/viewer/useGraphViewerRenderer.ts
  - frontend/src/features/graph/page/useGraphPageController.ts
  - backend/app/factory.py
  - backend/domains/graph/nodes.py
  - backend/domains/graph/projection.py
  - backend/domains/vault/files/serving.py
  - frontend/src/shared/graph/viewer/graphViewerPhysics.ts
  - frontend/src/features/media/browser/useThumbnailVisibility.ts
  - backend/api/planning_routes.py
  - backend/api/vault_graph_routes.py
  - backend/domains/mail/routes/messages.py
  - backend/platform/files/on_demand.py
  - frontend/src/app/startup.ts
  - frontend/src/app/App.tsx
  - frontend/src/shared/plugins/usePlugins.ts
  - frontend/src/features/settings/global-settings/GlobalSettingsView.tsx
  - docs/engineering/operations/navigation-latency-observations-2026-09-08.json
tests:
  - backend/tests/test_app_async_boundaries.py
  - frontend/src/shared/api/useCalendarData.test.tsx
  - frontend/src/features/calendar/page/useCalendarSources.cache.test.tsx
  - frontend/src/features/calendar/page/CalendarPageWorkspace.test.tsx
  - backend/tests/test_auth_policy_singleflight.py
  - backend/tests/test_health_vault_independence.py
  - backend/tests/test_active_vault_async_singleflight.py
  - backend/tests/test_vault_identity_directory_reads.py
  - backend/tests/test_directory_preparation_cache.py
  - backend/tests/test_graph_input_revalidation.py
  - backend/tests/test_calendar_pending_credentials.py
  - backend/domains/calendar/tests/test_timing.py
  - backend/tests/test_request_profile.py
  - backend/tests/test_graph_request_timing.py
  - backend/tests/test_graph_response_compression.py
  - backend/tests/test_meeting_reminder_local_reads.py
  - backend/tests/test_media_tree_reads.py
  - backend/tests/test_media_persisted_entry_reads.py
  - backend/tests/test_media_index_refresh.py
  - backend/tests/test_component_read_responsiveness.py
  - frontend/src/shared/api/media-browser.test.ts
  - frontend/src/features/media/browser/useMediaCollection.test.tsx
  - frontend/src/features/media/browser/MediaCenter.test.tsx
  - frontend/tests/native-preview.test.ts
  - frontend/tests/vite-config.test.ts
  - frontend/src/app/startup.test.ts
  - frontend/src/app/App.pluginRecovery.test.tsx
  - frontend/src/app/App.loginPluginRecovery.test.tsx
  - frontend/tests/preview-asset-cache.test.ts
  - pipeline/tests/test_native_runtime_wrappers.py
  - frontend/src/features/graph/page/useGraphPageController.timeline.test.tsx
  - backend/tests/test_route_preparation.py
  - backend/tests/test_graph_request_timing.py
  - backend/tests/test_image_metadata_scheduling.py
  - frontend/src/shared/graph/viewer/graphViewerPhysics.test.ts
  - frontend/src/features/media/browser/Thumb.visibility.test.tsx
  - backend/tests/test_planning_storage_recovery.py
  - backend/tests/test_graph_response_compression.py
  - backend/tests/test_image_download_recovery.py
  - frontend/src/features/settings/global-settings/settingsController.test.tsx
  - frontend/src/features/media/browser/Thumb.recovery.test.tsx
---

# Load time review, 8 September 2026

**The 0.5 s target for loading every screen with data remains unmet.**
Testing resumed on the unlocked Mac using the native backend and the embedded browser.
HTTPS works with local certificate verification. HTTP returns a 307 redirect to HTTPS on the same port, 5173.

## 9 September follow-up on shorter initial queues and slow full loads <span id="fase-del-9-de-setembre-cua-inicial-reduida-carrega-completa-encara-lenta" data-section-alias=""></span>

The 0.5 s target applies to the data each screen needs, including on first open.
**Progress remains partial. The measurements do not establish a sufficient overall improvement.**
The fixes are active and validated, and audit cleanup is complete.
The latest direct opens took 22.128 s for the graph and 16.081 s for the calendar.
Warm loads took 7.447 s for the graph and 5.392 s for fresh calendar data.
The calendar showed previously loaded data in 398 ms. That figure measures a different outcome.
The initial 63.577 s reading and the 8 September series remain in the historical record.
Uncontrolled comparisons cannot establish causation.

The previous empty-browser-cache run involved 121 built assets.
Of these, 115 started before the first API requests were dispatched.
The health and spaces requests began at 1,709 ms, but `requestStart` came at 6,553 ms.
The queue accounted for 4,843 ms, with zero time in DNS, connection setup and TLS.
This establishes a delay before service began. It does not identify a specific HTTP/2 stream limit.

Two changes are active. The browser gets a turn to dispatch the first requests before loading
the routes and shell, without waiting for responses. The build groups 51 small shell icons explicitly.
Built assets retain immutable caching. The manifests show how the static dependency graph changed.

| Static build graph | Before | After |
| --- | ---: | ---: |
| Entry and bootstrap chunks | 84 | 36 |
| Entry and bootstrap bytes | 538,828 | 529,350 |
| Chunks including Calendar | 112 | 64 |
| Bytes including Calendar | 963,474 | 952,874 |
| Import cycles across manifest | 0 | 0 |
| Individual dynamic icon entries | 1,546 | 1,546 |

The dynamic catalog and heavy editors still load later.
Activity and Heart, already static imports, occupy separate chunks of 329 and 353 B
outside the group. That accounts for the 36 chunks instead of the expected 34.
All 67 tests, type checks, ESLint and the full 55.83 s build passed for this activation.

The cold test on port 5187 showed queues of 13/12 ms, with only nine assets preceding
initial dispatch. The spaces API returned 401, **excluding this run from functional calendar measurements**.
The first activation at `localhost` also returned 401 and showed configuration recovery
with queues of 3/3 ms. This too was an incomplete load.
The data-enabled run at `127.0.0.1:5173` showed initial queues of 57/56 ms and 73 built assets,
29 reused. The server took 47.181 s for calendars and 51.897 s for events.
Dispatch and fragmentation improved measurably. This series cannot establish a faster full screen.
Frontend activation took 66.1 s, recorded separately from navigation.
The temporary instance on port 5187 was removed.
The authentication method for this data access was unverified.

A **subsequent** 15 s native profile yielded 1,346 samples per thread.
Exclusive counts avoid adding parent and child frames together.
The main thread spent 55.35% of samples waiting for events and 35.59% in GIL contention.
One worker combined Python runtime activity with file reads.
Two threads waited on SSL reads throughout the window. Their requests remain unidentified.
All 21 health checks returned 200, with a median of 175 ms and a range of 10–779 ms.
The profile reported 406.1 MB of process memory and a peak of 472.1 MB.
**The cause of the earlier 51.897 s delay remains unknown.** Assigning it to the GIL,
the operating system or these sockets would require more evidence.

Invalid session cookie recovery is active. The 18 isolated tests, type checks and ESLint passed.
The Vite build took 1 min 9 s with zero import cycles, and activation took 52.0 s.
No browser run exercised a real invalid session. The evidence establishes neither a fix
for the current blockage nor a measured latency improvement.

Temporary classification of 401 responses at `localhost` confirmed `authentication_required`
at `/api/vaults` and `/api/vault/plugins`, while `/api/auth/me` reported `anonymous`.
**There was no evidence of an expired session.** No logout occurred and no credentials were read.
An anonymous request had reached data requiring authentication.
The `authenticationRequired` change in `usePlugins` and App displays Login when
the plugin catalog requires authentication, even if the health snapshot suggests otherwise.
The initial 17 tests, targeted type check, ESLint for the four reviewed files and the 67 s build
passed with the required size limits. This build has 531,032 B of static startup assets
and 954,556 B with Calendar. It retains 36/64 chunks, zero cycles and 1,546 dynamic icon entries.
An additional App integration test confirmed that signing in to the same space reloads plugins
and leaves Login. This test and its ESLint check passed. The frontend activated in 74.2 s
with verified TLS. At `https://localhost:5173/@vault/calendar` the browser showed Login
and the configuration error was gone. No calendar was loaded and no temporary instrumentation remained.
This verifies recovery of the login screen only. There was no live sign-in or sign-out
and no credentials were read.

Before the timing instrumentation described below, **96 unique tests had passed** in this session.
The partial suites overlap. The subsequent calendar suite is recorded separately
without inferring a new unique total.

The team installed py-spy 0.4.2 to identify Python functions.
Capture requires privileges. `sudo -n` confirmed a password was required.
The macOS authorization dialog for a 15 s capture without local variables timed out after 120 s.
**No capture was made or saved** (`saved=false`). No passwords were read.
There is no outstanding capture to analyze and no basis for a causal conclusion from this attempt.

Diagnostics continued without administrative authorization.
Calendar and event routes now offer opt-in `Server-Timing` instrumentation
enabled by `X-Gnosi-Calendar-Timing: 1`. It reports durations for queueing, credential resolution
and HTTP without revealing credentials or calendar content. It propagates only the `CalendarTiming`
context, leaving space and authentication contexts and query results unchanged.
These inclusive timings can overlap. **Do not add them** to reconstruct the total.
`cal_total` excludes middleware and response validation, so it covers only part of the HTTP duration.

All 35 calendar tests passed, including 9 new and 26 existing tests.
The 9 new tests passed again after context propagation was narrowed.
This rerun adds no unique cases. Ruff passed for 7 files, mypy for 6 source files
and the selected diff passed whitespace checks. Backend activation took 178.8 s,
separate from interface load time. The subsequent calendar run at the loopback address
used data access and a temporary instrumented frontend copy.
All HTTP responses were 200, with one calendar, two events and no errors.
Fresh data became visible at **10,557 ms**. The events request finished at 10,445 ms.
Health and spaces took 976 and 1,178 ms with a 4 ms queue.
The browser loaded 73 built assets, 25 from cache, transferring 322,304 B.

| Request | HTTP duration | Server wait | Browser queue |
| --- | ---: | ---: | ---: |
| Calendars | 6,037 ms | 5,991 ms | 44 ms |
| Events | 7,244 ms | 7,193 ms | 45 ms |

| `Server-Timing` phase | Calendars (ms) | Events (ms) |
| --- | ---: | ---: |
| `cal_total` | 5,303.319 | 6,492.143 |
| Worker queue | 9.221 | 46.336 |
| Integrations | 2.905 | 142.198 |
| Calendar and event reads | 2,215.899 | 6,327.889 |
| Database filtering of hidden calendars | — | 5.467 |
| Credentials | 824.473 | 692.416 |
| Service (`cal_service`, inclusive phase) | 1,406.349 | 1,210.476 |
| Provider HTTP | 744.555 | 1,048.494 |

Overlapping inclusive phases cannot partition the total.
Some local intervals and the gap between server wait time and `cal_total` remain unexplained.
The earlier 47–52 s wait did not recur. This diagnostic instrumentation cannot establish
an end-to-end speedup. The cause of the spikes remains open.

In-process Python sampling is implemented in `backend/utils/request_profile.py`
with calendar and graph entry points. Enable it for the graph with `X-Gnosi-Graph-Profile: 1`.
For calendar events use both `X-Gnosi-Calendar-Profile: 1` and `X-Gnosi-Calendar-Timing: 1`.
Only one sampler runs at a time, for up to 15 s at 20 Hz. It watches the main thread
and explicitly registered workers. It aggregates normalized code paths, function names
and line numbers only. It reads no local or global variables, arguments, thread names
or user content. It excludes mail tracing and requires no administrator privileges.

The `/tmp/gnosi-request-profile-<id>.json` file has permissions `0600` and stores
up to 256 stacks of at most 32 frames, plus the PID and monotonic start time.
It saves automatically after 15 s even if the request is still pending.
Shutdown waits at most 250 ms. If the file exists when the route finishes,
the response supplies its identifier in `X-Gnosi-Request-Profile-Id`.

The new suite passed **35 tests** covering the sampler (6), calendar timing (9),
graph requests (6) and compression (14). Ruff passed for 6 files and mypy for 4.
The suite overlaps previous suites, so adding its full count would double-count cases.
The latest backend activation took 199.3 s, measured separately from UI load time.
A temporary audit frontend copy was ready. The measurement tool was also corrected
to include prefetched requests that start before a click and finish after it.

The live plugin check showed 39 controls, all enabled. Controls appeared at 185 ms
and data at 710 ms. The catalog took 489 ms and installed plugins took 504 ms,
both with HTTP 200. The graph still showed a loading indicator at 29,395 ms.
A later DOM reading showed 9 `canvas` elements, no loading indicator and no errors.
The finish time was missed. This confirms the visual outcome but **leaves the exact graph load time unknown**.

A separate run with the sampler active showed the first visible graph result
at **19,949 ms**, with 9 `canvas` elements, no errors and no loading indicator.
`/api/graph` took 16,513 ms, including 16,363 ms of server wait and 109 ms
in the browser queue. This reading is independent of the previous untimed completion.

| Graph phase | Inclusive time (ms) |
| --- | ---: |
| `graph` | 15,288.924 |
| `node_cache_load` | 6,254.548 |
| `revalidate` | 3,526.171 |
| `input_sidecars` | 2,399.317 |
| `input_contacts` | 1,287.776 |
| `pages` | 1,406.984 |
| `edges` | 1,698.292 |
| `verify_inputs` | 1,939.740 |
| `json` | 442.212 |
| `gzip` | 486.480 |

The capture `/tmp/gnosi-request-profile-ox2798gk.json` from process 64601 completed
without administrator rights. It contained 39 samples in a window of up to 15 s,
33 aggregated stacks and no discarded stacks. The 50 ms interval was nominal.
The actual rate varied. The main thread showed the uvloop runner in 37 of 39 observations.
Its internal C execution is opaque to this capture, which **cannot distinguish idle time from work in C**.
Workers yielded 6 observations of `managed_metadata` reads or `stat` calls, 4 SQL reads
and 2 JSON cache decodes. Multiplying counts by 50 ms cannot establish durations.
The table also shows inclusive times that cannot be summed as parts of the total.

The subsequent calendar capture `/tmp/gnosi-request-profile-876xneks.json` from process 64601
contained 34 samples, 19 aggregated stacks and no discarded stacks.
All 34 main-thread observations again showed the C runner, leaving idle time and native work indistinguishable.
Worker observations included waits for the task coordinator (31), the calendar cache lock (12),
pending credential resolution (5) and legacy Google cache autodetection in `_retrieve_discovery_doc` (5).
These counts can overlap. They cannot be treated as seconds or added to reconstruct the total.

In this run the calendar UI appeared at **16,653 ms**.
Calendars took 10,523 ms with 88 ms in the queue and 10,431 ms waiting for the server.
Events took 11,637 ms with 96 ms in the queue and 11,539 ms waiting.

| `Server-Timing` phase | Calendars (ms) | Events (ms) |
| --- | ---: | ---: |
| `cal_total` | 7,426.349 | 8,582.591 |
| Worker queue | 96.196 | 2.795 |
| Integrations | 98.037 | 209.282 |
| Calendar and event reads | 7,308.173 | 8,252.931 |
| Database filtering of hidden calendars | — | 124.246 |
| Credentials | 1,763.370 | 1,791.605 |
| Service (`cal_service`, inclusive phase) | 4,415.920 | 4,029.862 |
| Provider HTTP | 2,604.519 | 967.321 |

These phases remain inclusive. The capture leaves the gap relative to HTTP duration
unexplained, and timings still vary between runs.

Two targeted fixes decode cached JSON with `pydantic_core` and a standard library fallback,
and prevent repeated metadata cache evictions during K2/N3 passes above 512 sidecars,
keeping capacity at 512. The current sidecar count **remains unconfirmed**.
A synthetic decoder test showed about 40% less CPU use with variable elapsed time.
It cannot establish how much of the 6.25 s in `node_cache_load` was parsing.
A third fix makes Google client `build` use `cache_discovery=False` and `static_discovery=True`.
Local `discovery.py` confirms that cache autodetection preceded the bundled document read.
That path appeared in the capture, justifying removal of the unnecessary lookup.
The evidence does not explain the entire wait.

The 80-test suite first returned 75 passes and 5 fixture failures, 4 from a scan context manager
and 1 from a mock parameter. After fixture corrections, all 35 cases in the two affected files
passed on rerun, including the 5 failures. The final count is **80 unique passing cases**.
Counting reruns would inflate it to 110. Ruff passed for 7 files, mypy for 3 and the diff check passed.
All three fixes were stable and validated. Final backend activation took 185.3 s,
measured separately from page loads.

The first direct opens with all three fixes active used `Server-Timing` only, without stack sampling.
The browser had already cached 64 of 64 built assets for the graph and 73 of 73 for the calendar.
Transfers for those assets totaled zero bytes. These are warm asset cache measurements.

| Final direct open | Graph | Calendar |
| --- | ---: | ---: |
| First visible result | 22,128 ms | 16,081 ms |
| Fresh data | — | 16,081 ms |
| Required requests finished | — | 15,882 ms |
| Health | 1,310 ms | 133 ms |
| Spaces | 2,894 ms | 534 ms |
| Initial health and spaces queue | 2 ms | 2 ms |

The graph finished without errors or a loading indicator.
Its request returned HTTP 200 in 13,856 ms, including 13,746 ms waiting for the server
and 3 ms in the queue. Loading the node cache took 338.287 ms, including 16.732 ms
for reading, 220.779 ms for parsing and 3.579 ms for hashing.
The earlier 6,254.548 ms observation used different conditions and active sampling.
**This comparison cannot establish a causal improvement in overall load time.**

| Final graph phase | Inclusive time (ms) |
| --- | ---: |
| `graph` | 11,136.317 |
| `revalidate` | 4,772.679 |
| `input_sidecars` | 1,158.005 |
| `input_contacts` | 1,427.903 |
| `input_suggestions` | 146.737 |
| `pages` | 1,011.945 |
| `edges` | 1,208.925 |
| `project` | 1,849.321 |
| `verify_inputs` | 1,459.192 |
| `json` | 1,235.445 |
| `gzip` | 378.968 |

Listing calendars took 13,387 ms, with 8 ms in the queue and 13,377 ms waiting for the server.
Events took 14,252 ms, with 24 ms in the queue and 14,227 ms waiting for the server.

| Final `Server-Timing` phase | Calendars (ms) | Events (ms) |
| --- | ---: | ---: |
| `cal_total` | 10,494.416 | 11,513.481 |
| Worker queue | 0.899 | 87.681 |
| Integrations | 227.858 | 177.671 |
| Calendar and event reads | 9,827.250 | 11,247.108 |
| Database filtering of hidden calendars | — | 118.618 |
| Credentials | 394.340 | 443.186 |
| Service (`cal_service`, inclusive phase) | 5,402.739 | 5,660.345 |
| Provider HTTP | 4,009.729 | 899.131 |

These phases overlap and must be read separately. `cal_service` includes the access layer,
the discovery import before nested credential resolution and client construction.
**It does not isolate `build`.** The full interval of roughly 5.5 s cannot be attributed
to constructing the client. Significant server waits remain, with no demonstrated
overall improvement or attainment of the 0.5 s target.

During final navigation with data already loaded, the graph became visible at **7,447 ms**,
with 9 `canvas` elements, no errors and no loading indicator.
The API returned HTTP 200 in 6,410 ms, including 8 ms in the queue
and 6,319 ms waiting for the server.

| Warm graph phase | Inclusive time (ms) |
| --- | ---: |
| `graph` | 4,305.445 |
| `revalidate` | 4,162.823 |
| `input_sidecars` | 1,075.912 |
| `input_contacts` | 943.582 |
| `input_suggestions` | 50.621 |
| `json` | 1.938 |
| `gzip` | 0.063 |

The warm calendar showed two events at **398 ms**. Fresh data arrived at **5,392 ms**,
with required requests finishing at 5,372 ms. Calendars took 4,963 ms and events 5,048 ms.
All APIs returned HTTP 200 without errors. Visibility and freshness remain separate measures.

The final view was the monthly calendar at the accessible `127.0.0.1` address
without the audit query, showing 24 events in one month with no alerts, status indicators,
Login or instrumentation. The earlier `localhost` check correctly showed Login.
No authentication actions were taken. Cleanup restored the native copy's HTML,
removed the temporary timing script and deleted only the two captures created,
`ox2798gk` and `876xneks`. Temporary work and runtime artifacts were cleared.

The final transport check confirmed HTTPS at `localhost` with HTTP 200,
successful TLS verification (`verify=0`), `no-cache` HTML and no instrumentation.
HTTP redirected with 307 to `https://localhost:5173/`.
A built asset returned 200 with `public, max-age=31536000, immutable`.
Observed swap use of 18,739.81 MiB (18.30 GiB) provides system context
but **cannot establish causation** for load times. A later `vm_stat` reading
over 5.02 s with 16 KiB pages confirmed active swapping, with 85.73 MiB/s in,
81.97 MiB/s out, 277.09 MiB/s compressed and 318.46 MiB/s decompressed.
This establishes activity in that interval without explaining all endpoint latency.
Other applications continued running. Reusing immutable schema text emerged as a possibility.
It remains unimplemented and unproven as a major cost. Authorization is no obstacle.

### Phase closeout with verification complete and the target partially met <span id="tancament-daquesta-fase-verificacio-completada-objectiu-parcial" data-section-alias=""></span>

- Invalid session recovery passed tests, type checks, ESLint, build and activation.
  A live invalid session remains untested.
- App handling of the server authentication signal passed build, size limits,
  type checks, 17 initial tests, one integration test, activation and the browser Login check.
  ESLint also passed for the new test.
- Opt-in calendar timing passed implementation review, tests, Ruff, mypy,
  activation and live measurement with data access.
- Opt-in in-process Python sampling passed implementation review, 35 suite tests,
  Ruff, mypy, activation and graph and calendar captures. Unexplained local intervals remain open.
- The JSON decoding, metadata cache admission and static Google discovery fixes passed
  80 unique tests, Ruff, mypy, diff and activation checks. Verification covered direct
  first opens without sampling and subsequent warm navigations.
- HTTPS transport, HTTP redirection and immutable asset caching were verified.
- Temporary audit items were cleared and the monthly view restored.
  Overall latency remains above 0.5 s, leaving the target partially met.

## Addressing delays at the usual address <span id="correccio-de-les-esperes-observades-a-ladreca-habitual" data-section-alias=""></span>

The regular service at `https://localhost:5173` now serves an independent build copy
with the same API and certificate. Navigation bypasses the development transformation tools.
Development mode remains available explicitly. The snapshot includes linked files,
retains assets during other builds and disappears when its owning process stops.

This pass removed other repeated work.

- Concurrent requests resolving a space identity await the same asynchronous task.
  Followers leave threads free. Checking an existing folder skips creation.
- The public health route answers with the global startup snapshot, skipping space
  resolution from the cookie, header or query. This exemption covers only that exact
  GET route. All other routes retain resolution and access controls.
- Access policy autodetection shares an in-flight read. HTTP followers wait on the
  asynchronous loop. Expiry remains five seconds from the start. A reset retires the
  prior generation. Explicit variables are checked again before returning.
  Explicit DB sessions still perform a fresh check and errors still require authentication.
- Configuration directory setup reuses successful checks for 30 seconds for up to 256 paths.
  Errors and selection changes retain retries. Direct path reads retain repair behavior.
- The graph revalidates sources after 30 seconds and keeps the encoded response
  when they are unchanged. The persistent node cache verifies the semantic revision
  and digest of the actual JSON. Only complete reads can certify it. Small valid
  sidecars are reused after identity and timestamp checks. Errors are discarded.
- The browser requests the global index only for field filters that need it,
  with separate queries per space. Sigma receives the projection and filters
  before indexing. The initial date no longer immediately restarts graph physics.
- Photos validates all 57,150 persisted entries and prepares paths only for selected items.
  Filtering and sorting still traverse all data when needed. The tree shares concurrent reads
  and caps directory scans at four globally. Completed results expire between requests.
- Google Calendar shares only an in-progress credential read for the same account
  and revision. Each consumer builds its own client. Reading the local reminders path
  skips space configuration loading and directory preparation.
- Calendar keeps a full local source snapshot per space and revalidates it on every open.
  Available events appear during the refresh, accompanied by an activity indicator.
  A partial response preserves the last complete snapshot. Errors remain visible with a retry option.
  A first partial response can show useful notes. Queries, reminders and late invalidations
  stay separate per space. The external freshness interval remains 30 seconds.

The final 36 calendar tests covered an actual FullCalendar remount with four deferred responses,
stale data in the same range, partial errors, space changes and late mutations.
They passed after replacing a cancellation API missing from jsdom with a controller
that cleans up listeners and timers.

Validation covered 35 calendar, reminder and identity tests, 29 Photos tests and 32 graph UI tests.
The two timeline tests were repeated after the final adjustment to their waits.
Graph persistence and revalidation suites also passed, along with 124 startup script tests,
18 native snapshot tests and 21 Vite configuration tests.
Full UI type checking, ESLint, mypy for the modified modules and the build with contract
and size checks all passed. Initial static size remained 538,828 B.
The latest suite added 116 access policy, health and routing checks.
Mypy also passed for the three modules involved.

### Calendar verification with data continuity <span id="comprovacio-del-calendari-amb-continuitat-de-dades" data-section-alias=""></span>

| Component | Visible with available data | Full refresh |
| --- | --- | --- |
| Calendar, three reopens | 0.306 / 0.210 / 0.212 s | 0.658 / 0.639 / 1.744 s |
| Full graph | 1.618 s | 1.618 s |
| Installed plugins | 0.179 s | 0.421 s |
| Planning, 67 controls and 834 options | 0.843 s | 0.843 s |
| Photos with current index, 50 items and three visible images | 0.525 s | 0.525 s |

Reopening Calendar showed events while sources refreshed, with two events in the daily view
and 24 in the monthly view. The first document open took 8.084 s and is recorded separately.
About 1.6 s of the two initial requests elapsed before `requestStart`.
That time falls outside backend service time and its cause remains unproven.
The form measurement requires every option. Empty controls at 0.193 s marked only partial loading.

This test exposed another specific limit in Photos. The previous index expired around 21:57
after 24 hours. Reindexing 57,150 entries under the same index key took 113.6 s
and finished at 22:04:03. Row validation passed and the key was unchanged.
The synchronous scan at expiry caused the blockage. The first browser visit to Photos
is recorded as incomplete. The 0.525 s sample came after reindexing.

The series retains the full 22.384 s graph spike. Several configuration and data requests
waited about 21 s. Another graph attempt was abandoned before the API response and is marked incomplete.
During review the graph changed from 2,509 nodes and 7,250 edges to 3,237 and 7,244 respectively.
The digest changed and a rebuild was verified. The 11.321 s request therefore cannot measure
reuse of unchanged data. Earlier revalidation without changes took 1.756 s.
The origin of the data change was outside the investigation.
A single memory observation cannot explain the spikes.

The mail account remained out of scope. The following historical series span multiple activations.

### Fix for daily Photos index expiry <span id="correccio-de-la-caducitat-diaria-de-fotos" data-section-alias=""></span>

After 24 hours the Photos route now returns the last complete index and delegates refresh
to two workers, allowing at most eight running or pending tasks.
Requests for the same key share a task. A library without an index still needs
a complete first scan before data can appear.

The UI signals the refresh, keeps photos visible on failure and allows retry after
the stated interval. It checks the result every five seconds up to 60 times.
Changing space, folder or filter cancels reads for the previous selection.
If the index changes during pagination, the UI retrieves and replaces the entire
loaded set to keep versions separate. A position cursor independent of returned items
allows progress even when some files have disappeared.

Only complete scans can publish a full index. Persistence is atomic and invalidation
prevents an older task from republishing. A complete scan remains available in memory
if the cache write fails. Historical indexes retain their format and pass structural validation.
The old format cannot establish retrospectively whether a scan was complete.

Final validation passed **70 server and 45 UI tests**, mypy on five modules,
type checks for affected files and dependencies, and ESLint.
The two header and cursor tests ran again after the last type adjustment.
The final build passed in 50.72 s with contract, language and size checks.
Initial static size remained 538,828 B. Isolated data covered expiry, slow scans,
errors and invalidations. The live index was left intact without forcing expiry
to repeat the 113.6 s scan.

The fix was activated in the native server and built UI with verified HTTPS.
The live HTTP query returned 50 of 57,150 items, `fresh` status, a revision and
cursor 50 in 0.702 s. Visual verification showed all 50 cards and the three visible
images loaded without errors.

| Final check after activation | Visible with data | Full refresh |
| --- | --- | --- |
| Photos, first document open | 29.128 s | 29.128 s |
| Calendar, first visit this session | 19.976 s | 19.976 s |
| Photos, reopen | 1.982 s | 1.982 s |
| Calendar, reopen | 0.484 s | 6.160 s |

This pass confirms functionality. **General latency spikes remain unresolved.**
The initial health request included 3.712 s before `requestStart` and 8.332 s to first byte.
The spaces catalog took 11.570 s from `requestStart` to first byte.
Photos reads began at 20.734 s. First calendar load took 5–7 s for local sources
and 16–18 s for external reads. The record retains the slow results alongside faster reopens.
As intended, the reopened calendar showed previous data during refresh.

A later read-only check returned six 200 health responses in 104–361 ms directly
and 189–857 ms through the frontend, including 55–708 ms of TLS negotiation.
The eight-second wait did not recur. The Mac showed 19.18 GiB of swap,
60–64 MiB free memory and 7.1–7.5 GiB in the compressor.
Between readings, swap-ins increased by 5.58 GiB and swap-outs by 4.98 GiB.
Those differences cover the interval between samples and cannot be read as per-second rates.
Memory pressure is consistent with system-wide pauses. The observations neither establish
the cause of the spikes nor identify another specific code fix.

Cleanup removed temporary instrumentation and restored the built document.
HTTPS returned 200 with successful certificate verification.
HTTP returned 307 to HTTPS, preserving path and query.
The final document contained neither the development client nor the timing script.
Reloading the clean address cleared the browser's audit attribute.

## Follow-up on server stalls and reloads <span id="continuacio-bloquejos-del-servidor-i-recarregues" data-section-alias=""></span>

A 30-second native capture during calendar loading collected 51 successful health responses
with a median of 32 ms and a maximum of 853 ms. The main thread waited for network events
in 1,674 of 2,644 samples. GIL waits also occurred. The earlier long pause did not recur.
Nested stack frames overlap in time and cannot be summed.

Synthetic tests demonstrated two sources of blocking. Synchronous error reporting
could hold the main thread while writing files, accessing SQLite or invoking native
notifications. Deferred scheduler startup also performed I/O there.
Both operations now run on a worker. Startup cancellation waits for the worker
to finish before stopping the scheduler, preventing a start after shutdown.
Space context and the 500 response without private content are preserved.
All 14 tests and mypy for both modules passed. The changes are active.
The cause of the previous spike remains unproven.

Reloading Calendar on the earlier version issued **121 built asset requests**.
The browser reported transfers for every request, totaling 36,300 B transferred
and 1,488,184 B of decoded content. The initial asset returned `Cache-Control: no-cache`.
Calendar showed two events at 10.838 s. The last required read finished at 10.613 s.

The build now includes the Vite manifest. The server matches its hashed assets exactly.
Only these public files qualify for immutable caching on GET/HEAD with 200, 206 or 304 responses.
HTML, APIs, missing assets, other methods and rewrites to HTML remain excluded.
Content changes produce a new URL. Older snapshots without a manifest retain the previous policy.
All 45 tests passed, including a real Vite integration, as did affected file type checks and ESLint.

The version was activated with verified HTTPS. The full build passed in 13.15 s.
The final header guard change affects only middleware loaded at preview startup.
After this adjustment, verification repeated all 45 tests, including two real minimal builds,
along with type checks and ESLint.

| Calendar document | Data and full refresh | Built assets reused | Bytes transferred for these assets |
| --- | --- | --- | --- |
| Before the new policy | 10.838 s | 0 of 121 | 36,300 B |
| First receipt of new headers | 4.852 s | 0 of 121 | 497,910 B |
| Subsequent reload | 1.178 s | 121 of 121 | 0 B |
| Second subsequent reload | 1.218 s | 121 of 121 | 0 B |

All three final visits showed two events and no errors. Direct measurements confirmed
reuse of all 121 assets with zero transfer. Total duration includes data access.
The events API went from 2.365 s to 0.199 and 0.224 s on the two reloads with cached data.
The new policy alone cannot account for the entire improvement.
The historical 29 s spike remains unresolved and the general 0.5 s target remains unproven.

Instrumentation was removed. The usual address stayed open on the monthly view
with 24 events, no errors and no pending updates. HTTPS and the redirect passed rechecks.
HTML retained `no-cache` and built assets retained the immutable policy.

## Further startup, graph and photo improvements <span id="millores-addicionals-arrencada-graf-i-fotos" data-section-alias=""></span>

The following sections are historical. The latest check on remaining spikes
appears under “Follow-up on server stalls and reloads”.

The mail account remained **out of scope** at the user's request.
The following improvements were implemented and validated. The general 0.5 s target remained open.

- Startup prepares routes without generating API documentation in advance.
  A test of the actual app with temporary data spent 10.187 s preparing routes.
  Subsequent schema generation added 16.635 s. The service can now become available
  before that second step. All 452 paths and the schema content match the published
  contract exactly. Permissions, request and response validation and legacy router
  compatibility are preserved.
- The graph reuses the schema for pages without a table and computes each group
  color once. Physics builds D3 data directly, eliminating an extra Graphology copy.
  Synthetic preparation time fell from 28.38 to 5.01 ms for 1,000 nodes and from
  73.34 to 14.33 ms for 5,000 nodes, a 5.1–5.7-fold speedup.
  This measures preparation alone. Full screen loading requires separate testing.
- Photos checks path containment, type and metadata off the main loop under the
  existing concurrency limit. FileResponse reuses the same metadata read.
  The gallery retains all items, shares one observer with a 160 px margin and
  avoids cumulative animation delays. Original sources, error recovery and
  containment checks remain intact.

The first graph API call observed before the changes took 27.820 s.
After restart it took 10.475 s with the same 2,509 nodes and 656,492 compressed bytes.
Immediate repeats took 186 and 26 ms. Load varied, **preventing a controlled causal comparison**.
Optional `X-Gnosi-Graph-Timing: 1` instrumentation returns aggregate timings and counts only.
That first request spent 4.700 s loading cache, 2.163 s on pages, 1.414 s on JSON
and 0.530 s on compression. A later warm read of the same cache (2.97 MB, 1,884 entries)
took 2 ms to read and 72 ms to parse. This leaves much of the initial wait unexplained.

### Visual check of the new build <span id="passada-visible-de-la-nova-compilacio" data-section-alias=""></span>

| Check | Time to complete content |
| --- | --- |
| Graph, three navigations with other checks running | 17.679 / 7.962 / 11.581 s |
| Graph after the other checks finished | 8.149 s |
| Visible photos, three navigations | 6.677 / 0.985 / 0.588 s |
| Photos and full folder tree | 6.677 / 1.671 / 0.736 s |
| Full calendar document, day view | 16.595 / 4.627 s |

The 596 × 784 px viewport showed three photos and one non-photo card among 50 items.
The five image requests per navigation included sources near the visible boundary.
The earlier run with 19 visible photos had different conditions.
One initially off-screen photo was opened and closed. After scrolling, 15 images
had loaded without errors or pending recovery. The daily calendar showed both events.
Selecting the month showed all 24 events. A reused graph shown before the new response
was excluded from fresh-data measurements.

Swap use on the Mac reached 19.8 GB. The initial readings coincided with checks
for other tasks. Those checks had finished by the last graph measurement,
although other applications remained active. First load was **still unstable**.
This pass cannot establish a general improvement in visible load times.

Validation passed 70 distinct backend tests and 52 frontend tests, full frontend
type checks, mypy for the seven modified modules, ESLint and the build with size limits.
The 10 final compatibility and lifecycle tests count toward the 70 backend tests.
Initial static size remained 538,828 B.

Documentation checks validated 31 reviewed pages and nine generated pages.
`diff --check` passed. The temporary preview was stopped and removed.
Gnosi remained on HTTPS 5173 with a verified certificate, HTTP→HTTPS 307
and the monthly calendar showing 24 events with no alerts or pending loads.
The usual page contained no temporary instrumentation.

## Previous results for the five areas <span id="resultat-anterior-dels-cinc-punts" data-section-alias=""></span>

| Area | Change and final evidence | Remaining limitation |
| --- | --- | --- |
| 1. Planning and Photos | History available without errors. All 19 of 19 visible photos loaded, including a 503→200 recovery. | Files outside the viewport were not individually checked. |
| 2. Data waits | Graph compression, shared reads and compact selectors. Mail and pagination display each available account and retain explicit errors. | One mail account still times out during connection and remains unavailable. |
| 3. First load | Overlapping preparation, shared requests and explicit recovery after a catalog timeout. | Startup varies. One full table open took 5.20 s for data and controls. |
| 4. Functional coverage | 19 settings sections, two tables, a custom page and dashboard, main dashboard, plugin editors and article, mail and notebook details. | Representative coverage excludes some records, views and disabled plugins. |
| 5. Repeated acceptance | Three full loads each of calendar, graph and reader with minimum, median and maximum separate from initial observations. | The general 0.5 s limit fails. |

## Final build measurements <span id="mesures-de-la-compilacio-final" data-section-alias=""></span>

| Component | Complete samples | Minimum | Median | Maximum |
| --- | ---: | ---: | ---: | ---: |
| Calendar | 3 | 0.685 s | 0.806 s | 3.525 s |
| Graph | 3 | 2.289 s | 2.429 s | 6.004 s |
| Reader | 3 | 0.907 s | 1.133 s | 1.225 s |

One calendar attempt was abandoned before events arrived and excluded from the sample.
These samples are too small for percentile estimates. No tests or compilers for this review
were running during the measurements. Other applications remained active under memory pressure.
Conditions differed from the first series, preventing a controlled comparison.

Additional readings included Planning at 0.425 s, the plugin catalog at 0.293 s
and Planning settings at 1.54 s with seven enabled dropdowns and 834 options.
Visible photos took 5.688 s. Two tables with 12 and 19 rows took 5.195 s (full open)
and 1.952 s (navigation) respectively. Both readings establish data and controls.
Thumbnail coverage remains unverified.

Mail showed messages from available accounts at 3.195 s and 1.479 s in two navigations.
Their counts were available at 3.274 s and 3.196 s. The remaining account was explicitly
unavailable at about 21–22 s, with a 503 for counts and a provider error for the list.
The 20 visible messages from other accounts remained on screen.
These readings measure **partial availability**. Full loading across all accounts remained incomplete.

An article body appeared at 0.223 s. An existing notebook detail view showed content
and 68 controls at 2.494 s. The catalog contained two notebooks.
An already-read message returned details in 0.780 s and rendered its body in an iframe.
The click left the timer running, so no full navigation time is attributed to it.
The main dashboard showed content and 56 controls at 1.928 s.
“Configure” in Automations opened AI → Automations with seven controls and no blank screen.

Full frontend type checks, the final build and size limits passed.
The build validated the API, four languages, release notes and 14 Vite configuration cases.
Initial static size was 538,828 B and mail was 727,009 B.
The latest regressions passed, covering five plugin tests, five Planning settings tests,
16 mail listing and pagination tests and 27 backend tests of availability and list independence.
Other suites are detailed below. Documentation validation covered 31 reviewed and nine generated pages.

Instrumentation was removed and the temporary preview on port 5174 stopped.
The regular application stayed open on HTTPS port 5173 with the calendar showing 24 events,
no pending load and no alerts.

## Earlier observations <span id="observacions-anteriors" data-section-alias=""></span>

The following sections document the baseline and intermediate checks.
The final results above take precedence over the issues recorded at these stages.

## Measurement method <span id="com-sha-mesurat" data-section-alias=""></span>

The review observed real navigation, network responses and rendered content changes.
Temporary instrumentation recorded counts and timings only.
A blank screen, skeleton, stale in-memory data or a form awaiting values could not qualify
as a complete load. Empty accessibility announcers were excluded from blocked loading indicators.

The built column represents a temporary local preview on port 5174 using the same backend.
These are session observations. Cache conditions varied and the results cannot support
percentiles or a controlled comparison. Browser data and preferences may differ between ports.
Tests and builds for this review were idle during measurements.
The second series coincided with checks for another task and memory pressure, as detailed below.

## Observed results <span id="resultats-observats" data-section-alias=""></span>

| Screen or action | Development, 5173 | Built, 5174 | Evidence |
| --- | ---: | ---: | --- |
| Calendar, repeat reload | 3.09 s | 2.23 s | Two events visible and load complete. |
| Calendar, first observed load | 34.58 s | 7.02 s | Initial performance varied. Startup conditions differed. |
| General settings | ≥2.12 s | ≥0.88 s | Last required response. The first form appeared earlier. |
| Plugin catalog | 0.83 s | 0.44 s | Catalog and installed plugins loaded. Only this built observation met 0.5 s. |
| Planning plugin settings | 4.17 s | 0.77 s | Seven enabled dropdowns with 834 options. |
| Mail | 6.25 s | 5.91 s | Updated list. Final labels finished at 6.30 s and 6.79 s respectively. |
| Graph | 5.99 s | 6.40 s | Renderer present without a loading indicator. Drawing verified visually in the native session. |
| Dashboard | ≥1.83 s | No repeat | Last reads. Initial content appeared at 1.39 s. |
| Knowledge catalog | ≥2.33 s | ≥1.10 s | Includes reading Wiki settings. |
| One existing table | Unsampled | 3.53 s | Content with 12 rows and further reads until 9.88 s. Other tables require separate checks. |
| Reader | No repeat | 4.22 s | Article list rendered. Article bodies remained closed. |
| Notebooks | No repeat | 0.91 s | Screen showed catalog data. |
| Bibliographic search | No repeat | ≥2.15 s | Read saved searches without running an external search. |
| Social | No repeat | 4.83 s | Both lists loaded. Images observed up to 5.14 s. |
| Contacts | No repeat | 0.63 s | List rendered. Images and fallbacks up to 1.02 s. Keyboard access verified. |
| Main Planning screen | No repeat | Error | Alert at about 13.09 s. History reads returned 500. |
| Photos | Issue | No repeat | Nine items eventually showed “Not downloaded” after retries with 503. |

Repeated requests to one path alone cannot establish duplication.
Mail, for example, can query different accounts. Private parameters were discarded,
preventing a claim that the requests were identical. Off-screen lazy-loaded images
were excluded from the error count.

## Five starting points <span id="els-cinc-punts-de-partida" data-section-alias=""></span>

1. **Resolve functional issues.** Baseline and work log reads failed in `PlanningStore.history`
   while reading history with `OSError: [Errno 11] Resource deadlock avoided`.
   File availability must be handled without replacing history with empty data.
   Photos requires verification and completion of pending file downloads.
   Logs confirm download requests and 503 responses, leaving completion unverified.
2. **Reduce data waits.** In the built session, remote mail reads took about 3.6–4.8 s,
   the graph request 4.85 s and Reader articles 3.42 s. Settings still waited for
   configuration reads, and the Planning form exceeded 0.5 s despite the smaller response.
3. **Stabilize first load.** Repeat calendar loads were faster than the first observed load.
   Separate initialization, catalog reading, external service response and rendering
   before attributing delays to the browser or memory pressure on the Mac.
4. **Complete functional coverage.** Remaining checks included representative individual pages,
   more tables and views, custom dashboards, other settings and plugin editors, notebook,
   article and email details, and compact navigation with a mouse.
   Data dropdowns and Contacts worked from the keyboard. Pointer attempts needed a dedicated
   check to distinguish application issues from automation issues.
5. **Repeat acceptance after changes.** Measure first and repeat loads with current data
   and usable controls, then obtain timing distributions. A single 0.44 s plugin catalog
   observation cannot establish achievement of the general target.

## Earlier changes and validation <span id="canvis-previs-i-validacio" data-section-alias=""></span>

Local and external calendar loading already overlapped.
Planning settings requested page references with identifier and title.
For the 793 measured records the combined response fell from 1,130,202 to 67,381 bytes
(94.04% smaller) while preserving identifiers, titles and filtering.
The preceding UI measurements show that a smaller response alone cannot guarantee
the time budget for the full screen.

Earlier validation of the calendar change included 17 component tests, type checking,
lint and a build with size limits. This review adds browser checks.
Performance acceptance and a full application suite require separate evidence.

## Second intervention across the five areas <span id="segona-intervencio-els-cinc-punts" data-section-alias=""></span>

Three independent reviews covered Planning recovery, Photos availability and graph/mail reads.
Integration added navigation, settings, startup and joint validation.

### Fixes included <span id="correccions-incorporades" data-section-alias=""></span>

- Planning retains an explicit error for an unreadable existing file, preserving history.
  Temporarily pending reads request recovery from the provider and retry within a limit.
  Queries and provisional data remain separate per vault. Actual project selection precedes
  calendar and baseline reads.
- Photos distinguishes a pending download from a confirmed failure. The thumbnail
  retrieves bytes without a second download, cancels on exit and offers retry for confirmed errors.
  Availability is verified by reading the file directly. Allocated block counts are insufficient.
- The graph shares concurrent rebuilds of the same vault, skips rereading the registry
  on cache hits and compresses off the server's main loop.
  Mail separates folder count connections from message listing and requests only the headers it uses.
- Settings loads tables and databases concurrently, keeping the available result if one read fails.
  Reader reuses the list date formatter. Startup overlaps server health and route preparation.
- An overlay blocking mouse access to compact-mode shortcuts was corrected.
  “Configure” in Automations now opens AI → Automations. Previously it selected a missing
  section and left settings blank.
- The native service avoids automatically reinstalling dependencies on restart
  when another task changes the project manifests.

### Additional coverage <span id="cobertura-addicional" data-section-alias=""></span>

All 19 available settings sections opened in the browser without loading alerts.
Daily Notes showed two dropdowns with 18 options, Web Capture four with 55 options
and Wiki 45 controls with 238 options. No values changed and no plugins were enabled.
Genograms and Notion Import remained disabled in the catalog and outside live coverage.
The mouse check confirmed Contacts access after the overlay fix.
Further component content checks and final measurements follow below.

Additional tests included 43 lifecycle and navigation cases for pages, tables and
embedded views using real renderers, 23 settings cases including an actual Automations
click without writes, 20 startup and request grouping cases, 12 Reader cases,
17 Photos cases and 12 Planning cases including a vault change with pending responses.
The 14 compression tests also cover 406 rejection when the client accepts no available encoding.
Backend recovery and mail/graph tests appear in the three work reports.
Ruff and mypy passed on the ten integrated backend files.

The first full frontend type check passed. A later repeat found two errors in concurrent
genogram work. Integration was coordinated with that work, and the final build is recorded separately.
Earlier results cannot establish the state of files modified later.

### Observed build and startup <span id="compilacio-i-arrencada-observada" data-section-alias=""></span>

The build before the last mail and plugin fixes passed the API contract and boundary checks,
four languages, release notes, 14 Vite configuration tests and size limits.
Uncompressed sizes were 21,521 B for entry, 83,336 B for the initial request,
538,770 B for the initial static set, 724,853 B for mail, 960,269 B for calendar
and 1,375,866 B for the largest chunk. The limits stayed unchanged.

Both native services restarted and eventually returned 200. HTTPS verified the certificate
and HTTP returned a 307 redirect to HTTPS. Backend startup took several minutes while
checks for other work were active. A one-second sample found a worker in Pydantic
and garbage collection, consistent with OpenAPI preparation.
One sample cannot explain the entire wait. Global memory settings remained unchanged.

A separate temporary build copy prevented file changes during testing.
The first observations of the second intervention coincided with concurrent load,
precluding a controlled comparison with earlier figures.
Even backend health and native HTML took 5.44 s and 4.25 s respectively.
External providers alone cannot account for these waits.

Planning recovered both history reads, with a pending 503 followed by 200 and no final alert.
Photos showed 16 successful visible images, two pending and one visible failure.
Recovery was partial. Full download completion remained unconfirmed.

### Distribution under concurrent load <span id="distribucio-de-les-observacions-sota-carrega-concurrent" data-section-alias=""></span>

Full reloads and menu navigation were measured separately.
Timing ends at the first frame with content after the required responses,
excluding periodic reminders arriving once the screen is usable.
These small samples from a resource-constrained session cannot establish a 95th percentile
or estimate performance on an idle machine.

| Component | Navigation samples | Minimum | Median | Maximum | Status |
| --- | ---: | ---: | ---: | ---: | --- |
| Calendar | 3 | 2.734 s | 3.626 s | 18.118 s | 24 events without alerts. |
| Reader | 3 | 8.458 s | 9.348 s | 9.769 s | 500 articles rendered. |
| Planning | 2 | 0.677 s | — | 5.665 s | History recovered without alerts. |
| Graph | 2 complete | 5.620 s | — | 17.650 s | Nine drawing surfaces without pending loads. One other sample establishes only an API response at 45.95 s. |
| Mail | 3 before the final fix | — | — | — | A silent fallback and a 500 count response left freshness unverified. |

Separate full reloads took 14.898 s for Calendar and 18.359 s for Planning,
including 503→200 history recovery for Planning.
These results **establish neither a general improvement nor compliance with the 0.5 s limit**.
Observations without private content are saved in
[navigation-latency-observations-2026-09-08.json](navigation-latency-observations-2026-09-08.json).

### Further issues found during coverage <span id="incidencies-addicionals-descobertes-durant-la-cobertura" data-section-alias=""></span>

A favorite page and a custom dashboard opened with editor and content, without errors
or pending load indicators. A subsequent table open stalled during startup.
No JavaScript error was recorded. Reload received health at 28.3 s and the vault catalog
at 47.6 s. Authentication and plugin reads then timed out after 10 s.
The code ignored the catalog's `loadError` and kept displaying “Loading” indefinitely.
Explicit recovery was added at both points where features wait for plugin state.
This table attempt was excluded from successful functional validation.

Mail review confirmed that an IMAP failure could become a cached empty list with status 200.
The UI also waited for all counts before showing those already available.
The fix preserves explicit errors, keeps failures out of the cache, publishes available accounts
and identifies pending or unavailable accounts without turning them into zero counts.
The outer limit is 30 s. Microsoft GETs also have a 20 s connection limit.
Observed durations of about 25 s do not imply an exact 25 s timeout setting.

The last mail fix passed 38 backend tests and 7 frontend tests.
Documentation validation passed for 31 reviewed and 9 generated pages.
Final joint validation and catalog recovery are recorded separately.
Previous captures cannot verify these last changes.

### Closing the detected regressions <span id="tancament-de-les-regressions-detectades" data-section-alias=""></span>

Catalog recovery passed five tests covering timeout, an actual retry click,
rejection, authentication enforcement and vault switching with pending reads or mutations.
Responses and rollbacks from a previous vault no longer apply to the current one.
The Planning settings controller passed five cases. Table and reference reads cancel
and restart on a vault change even when table identifiers match.

Mail counts share only reads from the same generation. Invalidation by a user action
prevents reuse or publication of the previous result. All 27 combined availability
and list independence tests passed along with Ruff and mypy on both files in this last fix.
Pagination shows each account as it responds and preserves cursor, messages and selection
when another account fails. Retry queries only failed pages. All 16 listing, action and data
tests passed, including the two new HTTP and provider error cases.

The native server restarted with these changes. Health and HTTPS returned 200,
certificate verification passed and HTTP redirected to HTTPS with 307.
The Mac had about 18.3 GiB of swap in use. Subsequent measurements reflect a busy machine.
The user's applications and virtual machines stayed running.
