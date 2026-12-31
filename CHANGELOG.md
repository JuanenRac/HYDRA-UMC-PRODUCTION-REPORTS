# Changelog

All notable changes to this project are documented here.

## [Unreleased]

## [0.2.7] - Report screenshots and more tests of the scheduled reports

- READMEs: the safety note says which real machines motion commands have moved (a 3D printer and a pick and place machine, not a CNC or a laser).

### Added

- Screenshots in the README, in the eight languages, of the HTML export of the OEE and availability reports, and `tools/capture_screenshots.py`, which takes them from made-up data.
- More tests of the scheduled reports and of the report builders, with no network: every refusal of the configuration, the folder check against its manifest, the command line, and the windows that the data lake sums itself.

### Changed

- The README files in the eight languages state the current number of automated tests, 444.
- The identity module is the current shared copy.
- The SDK is pinned to its release 0.8.0.2: every reference to HYDRA-UMC-SDK in this repository names the tag v0.8.0.2.
- The copy of the document policy takes the canonical text of the SDK: a `package.json` that does not hold what is expected is refused with a message instead of raising.
- The lock of the shared tools records the current text of the shared files.
- The lock of the shared tools records the current text of `tools/status_lights.py` and `tools/universal_readme_check.py`.
- The name and e-mail of the author are now in the file headers.

## [0.2.6] - Hardening and fixes

- **The SDK is pinned to its release 0.8.0.1:** every reference to HYDRA-UMC-SDK in this repository (dependency pins, workflow downloads and the lock file where there is one) names the tag v0.8.0.1.
- **The shared project tool is refreshed:** `doctor` counts a CHANGELOG note written right under the version heading, and the ecosystem release check reports a clear problem when `repositories` is not a list.
- **The README is regenerated from its source:** the iOS app is listed as SwiftUI in the related repositories, in the eight languages.

- **The shared tool lock no longer names the removed workflow:** `tools/shared_tools.lock.json` drops `dashboard-dispatch.yml`, which is not part of the repository any more.

- **No workflow runs on a timer any more:** the scheduled triggers (and the notice sent to the central dashboard, where there was one) are removed, so GitHub Actions only works on the software of this repository when it changes or when a person starts it.

## [0.2.5] - Hardening and fixes

- **The SDK is pinned to its release 0.8.0.0:** every reference to HYDRA-UMC-SDK in this repository (dependency and workflows) names that tag.

- **A token is no longer sent on to another address by a redirect:** requests that carry a credential followed a `3xx` answer and took the `Authorization` header with them, even to another host. A redirect is now an error: give the final address in the configuration.

- **A web page can no longer use this service through the browser of its own machine:** with no token configured, a page opened on the same computer could point its domain at 127.0.0.1 (DNS rebinding) and read from and post to the API. While the service listens on loopback with no token, a request whose `Host` or `Origin` header does not name this machine now gets `421`; `HYDRA_UMC_PRODUCTION_REPORTS_ALLOWED_HOSTS` lists other names to accept (comma separated). A service with a token is not affected.

- **A number too large for a float is refused instead of failing with an overflow:** every check of a finite number now goes through one helper, and a test keeps `math.isfinite` from being called anywhere else in the package.

## [0.2.4] - OEE exports say how they were calculated and a higher coverage floor

- **The coverage floor of the tests follows the measured value:** it goes from 85 to 92 percent, so a drop in the coverage of the tests is caught by the CI.

- **An exported OEE says how it was calculated:** the CSV and HTML of the OEE (also the scheduled ones) add `method` (`events` or `aggregate`), `plannedTimeS` and `idealCycleTimeS`; `exportVersion` is 3. A reader that counts columns by position must look at it.

## [0.2.3] - Named time zones, cut dispatcher answers and secret files with a byte order mark

- **Token and password files saved with a byte order mark are read:** a file written by an editor of Windows as "UTF-8 with BOM" kept the mark in front of the secret, so the credential was refused or could not be sent in a header. The mark is dropped now; a file in another encoding (UTF-16) is refused with a clear message. The same holds for the identity key file of the server (shared module of the SDK).
- **A cut answer of the job dispatcher is a message:** a robot registry or a job list cut in the middle ended the report with an unhandled error instead of saying what could not be read.

- **Reports follow the local clock of a named time zone:** a request takes `timezone` (an IANA name such as `Europe/Madrid`) and the scheduled reports take a `timezone` key, in place of the fixed offset. Days and shifts begin at local wall-clock hours, so the day a clock change happens is really 23 or 25 hours long and the report plans exactly that much time; the fixed offsets keep working unchanged, and giving both is refused. A new `tzdata` dependency carries the zone rules on systems without them.
- **The timezone offset is limited to what exists:** `tzOffsetMinutes` of a request and `timezone_offset_minutes` of the scheduled reports must lie between -840 and 840 minutes (UTC-14 to UTC+14); a larger value is refused with the reason instead of moving the window by days.

- **The cache of aggregates has a lock:** the server answers up to four reports at once with one client, and the cache of the client is now read, written and trimmed under a lock, so a full cache can no longer fail a report with a server error and the hit and miss counters add up. Tests that fail without the lock.

## [0.2.2]

- **Comments describe what the code does, not what it used to do:** the notes of `datalake_client.py`, `reports.py` and four tests say the present behaviour and the reason for it. Comments only: no behaviour changes.
- **The SDK pin and the shared tools are up to date:** the SDK dependency names the newest release tag, and the shared tools are the canonical copies again.
- **The unit finds the Python SDK it imports:** the unit had only its own `src` on the `PYTHONPATH`, so a service that imports `hydra_umc_sdk` started and died with `ModuleNotFoundError` when the SDK was not installed system-wide. It now also lists `/opt/hydra-umc/sdk-python`, the folder where the installer of the operating system package puts the SDK. `tests/test_unit_sdk_path.py` (4 tests) fails when the code imports the SDK and the unit does not list the folder.
- **Tests for the start-up refusals, the intake configuration, the contract reader and the identity tokens:** they need no SDK and no data lake, so they run in the plain CI (coverage of the package from 77% to 87%, `tests/test_startup_intake_and_identity_edges.py`).
- **A coverage job with a floor and a simulation bench:** CI measures line and branch coverage and fails below the floor; `tests/test_simulation_bench.py` runs the real report server against a simulated data lake with a synthetic shift (fixed seed) and nine failure scenarios (`docs/SIMULATION.md`). The evidence of the project is now `simulator`.
- **A breakdown of the planned time into losses (`GET /reports/oee/losses`):** next to the OEE report, the seconds that went to availability loss (no cycle running), speed loss (slower than the ideal cycle time) and quality loss (parts that were not good), and the productive seconds, which equal the planned time times the OEE; the four add up to the planned time, a report with more operating time than planned is capped and marked `consistent: false`. `losses.py`, `docs/API.md`, `tests/test_losses.py` (11 tests).
- **README: the platform statement:** a note says that where the README speaks of the CM5 it means the pilot bench that runs today, and that the target platform of HYDRA-UMC, an NVIDIA Jetson Orin NX 16 GB, is a design that has not been built or tested.
- **A Dockerfile of its own:** the service can run as a container like the rest of the family (non-root user, a `/data` volume, every interface inside the container, the bearer token only from `PRODUCTION_REPORTS_TOKEN`, a health check that only opens the port because `GET /health` is closed by default). `tests/test_dockerfile.py` keeps it in step with the package script, the systemd port and the files it copies.

- Build version synchronized with `hydra-umc.project.json` and the repository-native version source.

## [0.2.1] - The build test of the repository compiles only on CI or when allowed: for the stacks that compile (rust, go, android, flutter, firmware-c), tools/buildtest.py prints BUILDTEST=SKIPPED with exit status 2 on a plain PC, never a...

- **The build test of the repository compiles only on CI or when allowed:** for the stacks that compile (`rust`, `go`, `android`, `flutter`, `firmware-c`), `tools/build_test.py` prints `BUILD_TEST=SKIPPED` with exit status 2 on a plain PC, never a pass; `ALLOW_LOCAL_BUILD=1` allows it and a CI runner always may. The `python` and `node` stacks are not locked.

## [0.2.0] - With the identity of HYDRA-UMC-SERVER on, nothing is open: GET /stats and GET /health ask for an identity too, a token whose expiry is not a finite number or that was issued in the future is refused, and python -m... (and 4 more changes)

- **With the identity of HYDRA-UMC-SERVER on, nothing is open:** `GET /stats` and `GET /health` ask for an identity too, a token whose expiry is not a finite number or that was issued in the future is refused, and `python -m hydra_umc_production_reports.server_identity probe --port PORT --key-file FILE` is the probe of a container (it signs a short-lived token of its own with the key file). Without the switch nothing changes.

- **Receiving the production events (off by default):** `POST /events/production` takes one `ProductionEvent` per request (the job dispatcher sends them with `-production-events-url`), checks it with the contract of the SDK, keeps the last ones (bounded; `--events-file` keeps them across restarts) and counts a retried message once. It needs an identity (`--token` or a signed token of HYDRA-UMC-SERVER with `--identity-key-file`), answers `413` over `--events-max-bytes` and `429` over `--events-rate-per-minute`, and does not exist unless `--accept-production-events` (or the file of `--events-config`) turns it on. `GET /reports/oee/events` builds the OEE of a source from those events. This replaces the note that no project produced the events.
- **The signed token of HYDRA-UMC-SERVER as the identity of a caller (off by default):** `--identity-key-file` (or `HYDRA_UMC_PRODUCTION_REPORTS_IDENTITY_KEY_FILE`) names the file with the signing key; a valid token is then accepted, a reader needs any role and a writer `admin` or `operator`, and nothing is open, `GET /health` and `GET /metrics` included.
- **Change of behavior: `GET /health` is closed by default:** it used to answer `{"status": "ok", "name": ...}` to anybody, without a token; it now answers `404` unless the operator opens it with `--health-open` (or `HYDRA_UMC_PRODUCTION_REPORTS_HEALTH_OPEN=1`). Open, it uses the common route of the family (`health_route.py`): `{"status": "ok", "service": "hydra-umc-production-reports", "version": ...}` (the `name` key is gone) on loopback, and for any other caller only with the bearer token (`401` otherwise). A probe that relied on the old open route must open it (the installer of the OS already does) or read `GET /stats`, which is what the service registry points at.
- **Waiting time in the queue per cell.** With `--job-dispatcher-url`, `GET /reports/oee/fleet?groupBy=cell` also returns `queueWait`: for the jobs submitted inside the window and already given to a robot, the wait from submission to assignment grouped by the cell of that robot (jobs, mean, 95th percentile and maximum in seconds), the number of jobs still waiting and the cell that waits most. It reads the job timestamps of HYDRA-UMC-JOB-DISPATCHER (`GET /jobs`, at most 20,000 jobs, more is refused); a dispatcher that cannot be read leaves `queueWait` empty with the reason in `queueWaitError`, and the OEE is unchanged. 4 tests.

## [0.1.9] - Scheduled daily and weekly reports with systemd timers and a checked manifest, and availability from explicit up and down events

- **Daily and weekly reports written to disk by a systemd timer.** `python -m hydra_umc_production_reports.scheduled --config FILE --period daily|weekly` builds, for every source in a JSON configuration file, the OEE and the availability of the last complete day or week and writes them as CSV and/or HTML into `output_dir/<period>/<day>/`, with a `manifest.json` that records the sha256 of every file, the formula versions, the input fingerprints and the provenance of each report; `--verify FOLDER` checks the files against it. The job is off until `enabled` is true in the file, one failing source does not stop the others (exit code 1, the failure is in the manifest), and every tunable value lives in the file. Example units (`systemd/hydra-umc-production-reports-{daily,weekly}.{service,timer}.example`) and an example configuration are included; nothing installs them. 11 tests.

- **Availability from explicit up/down events.** `GET /reports/availability?mode=state` (and `mode: state` in the scheduled job) reads a series whose value is 1 (up) or 0 (down), written when the state changes, instead of inferring downtime from gaps; the last event before the window gives the state when it opens (`lookbackMs`, default 7 days). Time with no event to say what the state was is reported as `unknown_ms` and counts as downtime, so the figure is never better than what the events prove. Without `mode` the answer is the one it always was.

- **`GET /metrics` in the text format of Prometheus:** the version, the uptime, the responses by class of status (2xx to 5xx) and the health, the aggregate of the checks of the service; only numbers about the service, never a path, an address, a token or a body. Behind the bearer token when the service has one. The code is the canonical `service_metrics.py` of HYDRA-UMC-SDK, copied byte for byte. 4 tests against a real server.

- **OEE of a fleet by cell.** `GET /reports/oee/fleet` with `groupBy=cell` adds `byCell` (the sources, the failed ones, the combined OEE and the bottleneck of each cell) and `cellBottleneck` (the cell with the lowest OEE and the factor that pulls it down). The cell of each robot comes from the `cells` parameter (`robot-1:cell-a,robot-2:cell-b`) or, when the service starts with `--job-dispatcher-url` (and `--job-dispatcher-token-file`), from the `location` of the robot registry of HYDRA-UMC-JOB-DISPATCHER. A source without a cell goes to `unassigned` and is never dropped. Without `groupBy` the answer is the one it always was.
## [0.1.8] - Production events of the shared contract

- **Production events of the shared contract:** `contract_events.py` validates the finished cycles published as `ProductionEvent` with the contract of HYDRA-UMC-SDK (closed schema, a real date-time, `good` a boolean, a cycle time above 0 and at most one week) and turns them into the events of the OEE: `event_from_contract`, `split_contract_events` (the valid ones and the position and reason of each refused one) and `oee_from_contract_events` (one refused event refuses the whole report, nothing is dropped silently). The SDK is an optional extra, `pip install "hydra-umc-production-reports[contract]"`; without it the functions say so. The reports built from the data lake are not changed. 17 tests.

## [0.1.7] - Reports of windows that do not fit in one query, a cache of the aggregates, the fleet OEE and the universal README

- **Reports of windows that do not fit in one query.** A report asks the data lake how many points the window holds (`GET /aggregate`). A window above the cap of 200,000 points is no longer refused: the OEE is built from the totals the data lake adds up (`method` is `aggregate`; the sums are the same, the cycles are not paired and `unmatched_count` is the difference between the two counts) and the availability from the buckets that hold points (exact to one bucket, never longer than the real gap; refused when the resolution is coarser than the gap threshold). A data lake without `/aggregate` is read point by point as before.
- **Cache of the aggregates.** The answers of `/aggregate` are kept in memory, keyed by source, kind, field, reducer, bucket, window and the fingerprint of the series (from `GET /series`); they are reused for `--cache-ttl-seconds` (default 30, or `HYDRA_UMC_PRODUCTION_REPORTS_CACHE_TTL_SECONDS`) and then renewed only if the series changed. `0` checks every time; `--no-cache` keeps nothing. Tested against the real data lake package as well as against a stand-in.
- **`GET /reports/oee/fleet`:** the OEE of several sources over one window, with the report of each, the combined figures of the group (all the operating time over all the planned time, all the good parts over all the parts) and the bottleneck, which is the source with the lowest OEE and the factor that pulls it down. A source without data is listed with its reason and does not hide the others.
- **README in the universal layout:** the README and its seven translations follow the layout that the four families share (22 sections in a fixed order), with an architecture picture and a repository-structure picture drawn from `docs/architecture.json` and `docs/structure.json`; the CI validator checks both pictures and the file tree.

- **The layout of the README is checked in the CI:** the validator runs `tools/universal_readme_check.py` and lists, as a warning, what differs from the universal layout of the README.

## [0.1.6] - The data lake client sends the bearer token the data lake asks for (`H

- The data lake client sends the bearer token the data lake asks for (`HYDRA_UMC_DATALAKE_READ_TOKEN`, else `HYDRA_UMC_DATALAKE_TOKEN`, each also as a file `..._FILE`); with none set it sends no header, as before.
- Building no longer changes the version; raising it is the explicit `bump` command (`python tools/hydra_project_tool.py bump`). The build scripts only report the version they built, and CI fails if a build script runs a bump.
- The build and run scripts use the Python of the `.venv` directly instead of an activate script, and create the venv with the `py` launcher when there is one; CI fails if a script activates a venv.
- The banner follows the animated style of the ecosystem banners, with the name, the kind and the technologies of the project.
- Added `tools/hydra_project_tool.py`: the same `validate`, `test`, `version`, `status` and `bump` commands in every repository. The checks run with `HYDRA_UMC_CI=1` and fail if the version changes; only `bump` changes it.

## [0.1.5]

- Maturity is functional: nothing here has been verified on real hardware yet.
- The READMEs say, in the eight languages, what is planned and what has only been tested against fakes, emulators or fixtures, and carry a short safety and security status note.

## [0.1.4] - Reports that refuse bad numbers, do not double-count a boundary and say what they dropped

- **Non-finite numbers are refused.** `plannedTimeS=nan` produced `NaN` availability and OEE (and `NaN` is not JSON), `expectedIntervalMs=nan` or `inf` with no samples at all reported 100% availability for a machine that sent nothing, and `gapFactor=nan` or `-1` did the same or the opposite. Planned time, ideal cycle time and expected interval must be finite and greater than 0, `gapFactor` finite and at least 1, and responses are written with `allow_nan=False`, so a bad value can no longer leave as a number that is not JSON.
- **A DATALAKE that fails halfway no longer closes the connection on the caller.** A timeout or reset while the answer was being read, a hang-up with no answer, or a body that is not JSON escaped as a bare exception (no retry, no answer, or a `400`). Those are retried like any network failure and then reported as `502`; any other failure answers `500`.
- **Windows are `[start, end)`.** The query asked DATALAKE for the end inclusive, so a cycle exactly on a shift boundary counted in two consecutive reports and shift totals exceeded the day. A sample at `end` now belongs to the next window only. `end` must be after `start` (`400`, instead of "no data found").
- **Inconsistent input is flagged.** `inconsistent_input` is `true` when the cycles add up to more operating time than the planned time, or the planned time is longer than the window: availability is capped and the product understates the real figure.
- **Cycles that share a millisecond are paired in order,** instead of every `good` of that millisecond taking the last cycle time. Cycle times with no result are counted too, and a `good` that is not exactly 0 or 1 (a `NaN` counted as a good part) is discarded and counted.
- **The fingerprint really is order-independent** when events share a timestamp.
- **The exports show what was dropped.** CSV and HTML carry `unmatched_count` and `inconsistent_input` (`exportVersion` 2), and the HTML page carries the provenance. The CSV formula guard also covers cells that start with spaces, `|`, `%` or a line break.
- **Shifts are wired in.** `day=YYYY-MM-DD` (and `shift=`, `shiftLengthHours`, `firstShiftStartHour`, `tzOffsetMinutes`) derive the window and, by default, the planned time, so reports of a plant agree on where a shift begins. Shift lengths are computed in whole minutes: five shifts of 4.8 h are valid (floating point rejected them).
- **Access and load.** The API listens on loopback by default; another address needs `--token` / `PRODUCTION_REPORTS_TOKEN` or `--allow-anonymous`, and the process refuses to start otherwise. Only `--max-concurrent-reports` reports (default 4) are built at once, with `503` beyond that. `GET /health` is open; the systemd unit gains `PrivateDevices=true` and an optional environment file for the token.
- A workflow checks out HYDRA-UMC-DATALAKE and runs the real-DATALAKE chain tests that were skipped in CI. The README and `docs/API.md` document `format=html`, the shift parameters and the new fields, the diagram marks PDF, templating and delivery as planned, and the note on who produces `production_event` no longer names a dispatcher that keeps no timestamps. 122 tests.

## [0.1.3] - CSV formula guard, idle connections dropped, Portuguese README

- **Spreadsheet formula injection in the CSV export:** the source id and the filter values written into the CSV come from the request or from a device, so a source id such as `=HYPERLINK("http://...","click")` was written verbatim and ran as a formula when the file was opened in Excel, LibreOffice or Google Sheets (CWE-1236). A free-text cell that starts with `=`, `+`, `-`, `@`, a tab or a carriage return now gets a leading apostrophe; numbers are never touched (a negative value legitimately starts with `-`) and an ordinary export is byte-for-byte what it was.
- **Idle connections are dropped:** the HTTP handler had no connection timeout, so a client that opened a connection and sent nothing held a handler thread forever. A silent client is now dropped after 15 seconds; the limit covers socket I/O only, never the time a report takes to compute.
- **Tests:** new tests cover the formula guard (a hostile source id and filter values, and that an ordinary CSV is unchanged) and the dropped idle connection, 89 in total.
- **Docs:** the README says `export.py` also writes a self-contained HTML page (it only claimed CSV), documents the formula guard and corrects the test count, and a README in Portuguese (`README_por.md`) joins the other translations.

## [0.1.2] - Reports say where their numbers came from

- OEE and availability reports built from DATALAKE now carry a `provenance` block: source,
  series kind and fields, the time window, how many samples were used and the version of
  this program that computed it (it appears in the API JSON). CSV exports add `pointsUsed`
  and `generatorVersion` rows when it is present. A report computed directly, without a
  source, has no provenance and its CSV is unchanged.

## [0.1.1]

- Added a real HTML export option for both OEE and availability reports (`GET .../export?format=html`), alongside the existing CSV/JSON output: a single self-contained page with an embedded, hand-generated SVG chart (a bar chart of Availability/Performance/Quality/OEE, or a downtime timeline for availability) and no external JS/CSS dependency of any kind, consistent with this project's own existing avoidance of heavy dependencies.

## [0.1.0] - An unvalidated cycle time, and an incomplete cycle disappearing silently

- `compute_oee()`'s `sum(e.cycle_time_s for e in events)`
  accepted any float, including negative or non-finite (NaN/Infinity)
  values, with no per-event check. A single bad reading (real
  clock-skew/sensor error, or a loosely-typed loader letting NaN/
  Infinity through) could make `operating_time_s` itself negative or
  non-finite - `availability` is never clamped on its lower bound, so
  this silently produced a nonsensical report instead of the honest
  `OEEError` this function already raises for every other
  unrepresentable input. Now every event's `cycle_time_s` is validated
  as a finite, non-negative real number first.
- `oee_from_datalake()`'s own `unmatched` counter (a "good"
  reading with no matching "cycleTimeS" at the same timestamp - a real,
  incomplete cycle) only ever surfaced inside the `ReportError` message,
  reachable only when EVERY cycle failed to match. A partial mismatch
  (some cycles complete, some not) silently computed a real, successful
  `OEEReport` from fewer events than actually existed, with no trace
  that any were dropped. `OEEReport` gains a new `unmatched_count` field
  (defaults to `0` for `compute_oee()`'s own direct callers, which have
  no concept of it) - `oee_from_datalake()` now attaches the real count
  to every report it returns, successful or not.
- 4 new regression tests.

## [0.0.9] - C09/F04: a real Telemetry-Collector -> Datalake -> Production-Reports chain test

Every real stage of this chain had its own isolated test, but none of
them proved the FULL real path together - and this repo's own
`tests/fake_datalake.py` was itself part of the gap: a real HTTP server,
but a hand-written reimplementation of `HYDRA-UMC-DATALAKE`'s own query
contract, not the real thing.

New `tests/test_real_telemetry_to_report_chain.py` starts the REAL
HYDRA-UMC-DATALAKE package (a real sibling checkout, skips if not
present), ingests real samples using the exact real sourceId/kind/
timestamp/fields shape HYDRA-UMC-TELEMETRY-COLLECTOR's own
`sink/datalake.go` sends (confirmed by reading it directly), then runs
this repo's own real `availability_from_datalake()` against that real,
live-queried data: a real 40s gap in arrival becomes a real reported
downtime period, continuous arrival reports full availability, and a
source that never reports at all is honestly reported as fully down for
the whole window - not each repo trusting the other's own unit tests in
isolation.

Verified: full pytest suite (68/68, 4 new), `tools/ci_validate.py` PASS.

## [0.0.8] - removed private-document references

- **Removed dangling private-document references:**
  `mejoras_futuras.txt` is a real, tracked, public file in this repo -
  but every one of its 12 cross-references (`CHANGELOG.md` x3, README in
  all 7 languages, `reports.py`, `shift.py`) required the reader to jump
  elsewhere for a short reason that fits the sentence itself. Each site
  now states its own reason inline; `mejoras_futuras.txt` stays as the
  one place all deferred items are written up in full, its own header no
  longer claims references that don't exist inline anymore, and it is
  now listed in the README's own directory structure (all 7 languages)
  so it stays discoverable.
- **`datalake_client.py`'s `DatalakeClient` now retries a transient
  network failure** (`max_attempts=3` by default, with a short delay
  between attempts) - found on code review: it had a timeout but
  no retry, so one network hiccup (a dropped connection, a momentary DNS
  blip, DATALAKE mid-restart) failed an
  entire report (daily/weekly/monthly) instead of retrying before
  surfacing the `DatalakeError` that already exists. Only a transient
  `URLError` is retried - a real HTTP response DATALAKE itself sent is
  never transient in that sense and still raises immediately. New
  regression tests prove the retry against a real socket (a genuine
  `ConnectionRefusedError` on the first attempt, a real server brought up
  before the second) and that an HTTP error is never retried.
- **`main.py`**'s `--addr` flag now defaults to `127.0.0.1` instead of
  `0.0.0.0` - an unqualified default binds every interface, and this HTTP
  API (`GET /reports/oee`, `GET /reports/availability`, `GET /stats`) has
  no authentication of its own. The real CM5 deployment was never exposed
  (`systemd/hydra-umc-production-reports.service` already pinned
  `--addr 127.0.0.1` explicitly, precisely because the code default was
  unsafe), but running the binary directly without `--addr` - local dev,
  a manual invocation - listened on every interface by default. Same
  class of bug already fixed in HYDRA-UMC-DATALAKE/ANOMALY-DETECTOR and
  HYDRA-UMC-TELEMETRY-COLLECTOR.
- Rejects repeated query parameters with `400`. Report inputs such as
  `sourceId`, time boundaries and metric fields can no longer be silently
  selected from a duplicated URL value.
- **`.github/workflows/ci.yml`** - the real `tests/` pytest suite is now
  actually installed and run in CI. The baseline workflow's Python
  handling previously only compile-checked (`py_compile`) every `.py`
  file and validated the manifest/docs - it never ran `pytest`, so a
  regression in `tests/` could be merged without CI ever failing.
  CI-only fix, no runtime code changed, no version bump.

---

## [0.0.7]

- **Fixed a real bug found on code review: report
  windows could be silently truncated with no signal at all.**
  `oee_from_datalake()`/`availability_from_datalake()` used to call
  `DatalakeClient.query()` with its own default `limit=10000` and never
  checked whether that limit was actually hit. `HYDRA-UMC-DATALAKE`'s own
  `store.py` orders every query ascending by timestamp, so a
  limit-truncated result silently keeps only the EARLIEST rows in the
  window and drops the rest - a real source reporting once a second
  blows through 10000 points in well under 3 hours of a real 24h shift,
  and the resulting OEE/Availability report looked like a real, complete
  number computed from the requested window while actually covering only
  a fraction of it. New `_query_all_or_raise()` (queries with a real
  200,000-point headroom and raises a clear `ReportError` naming exactly
  what happened if that cap is reached) replaces the raw `client.query()`
  calls in both report functions - a truncated window now fails loudly
  instead of silently returning a wrong-but-plausible number. 3 new
  tests (2 confirming the honest failure, 1 confirming a real, non-
  truncated result is never falsely flagged) - `tests/fake_datalake.py`
  gained real `limit` handling (it previously ignored the parameter
  entirely) so the fake server's own behavior actually matches
  DATALAKE's real `LIMIT` semantics.

## [0.0.6] - Real CM5 deployment

- **`systemd/hydra-umc-production-reports.service`** (new) - loopback-only
  unit for `HYDRA-UMC-OS/provisioning/install_production_reports.sh`
  (new, that repo), same real "copy src/ + PYTHONPATH" shape as
  `install_datalake.sh` - this repo is genuinely stdlib-only Python (a
  real `ThreadingHTTPServer`, no third-party runtime dependency). `--addr`
  pinned to `127.0.0.1` in the unit, overriding this module's own `0.0.0.0`
  default, for consistency with every other internal-only API already on
  this CM5. Real gap found checking the ecosystem against actual CM5 hardware: the real OEE/availability reporting engine had never been
  installed anywhere.

## [0.0.5] - Fixed a real version-mirror drift

- **`src/hydra_umc_production_reports/__init__.py`**'s `__version__` had
  fallen one real build behind `pyproject.toml`/the manifest - running
  only `bump_manifest_version.py` (which only touches its declared
  `native_version.file`, pyproject.toml) without this repo's separate
  `bump_version.py` (the one that keeps `__init__.py` mirrored) leaves
  the two drifting apart. Fixed via the real, intended sequence
  (`bump_version.py` then `bump_manifest_version.py --sync`).

## [0.0.4] - Real ecosystem live-status opt-in

- **`hydra-umc.project.json`** declares its real `service.port` (8099)
  and `health_path` (`/stats`) - HYDRA-UMC-SERVER's ecosystem status
  endpoint now does a real HTTP GET against it (expecting 2xx) instead
  of only reporting static manifest metadata.

## [0.0.3] - Shift/day boundaries, versioned formulas with real traceability, reproducible CSV export

- **`shift.py`** (new) - a real, single source of truth for where a shift or calendar day starts/ends, so two reports can't silently disagree about the window they both claim to describe (the exact risk flagged in review). `day_window_ms()`/`ShiftSchedule`/`shift_window_ms()`/`shift_index_for_timestamp()`: real UTC-ms boundaries for a fixed timezone offset (DST intentionally not handled), a real night shift correctly crossing midnight into the next calendar day, and a real inverse lookup (which day/shift a timestamp falls into) proven to round-trip through every shift of a schedule.
- **Real formula versioning + input traceability** (`oee.py`/`availability.py`) - every `OEEReport`/`AvailabilityReport` now carries `formula_version` (`"oee-v1"`/`"availability-v1"`, bumped only if the formula itself changes) and a real `input_fingerprint` - a sha256 over the exact, order-independent input data (production events / sample timestamps) that produced it. Two reports built from the same real data always get the same fingerprint; any real difference in the input changes it. Both fields are additive on `GET /reports/oee`/`GET /reports/availability`.
- **`export.py`** (new) + **`GET /reports/oee/export`**, **`GET /reports/availability/export`** - a real, byte-for-byte reproducible CSV rendering of either report: fixed field order, fixed float formatting, and a header recording the real range (`sourceId`/`startMs`/`endMs`) and any filters, so the file is self-describing even detached from the request that produced it. Calling either export endpoint twice with identical parameters against identical DATALAKE history returns identical bytes - proven by a real test, not assumed.
- 27 new tests (`tests/test_shift.py`, `tests/test_export.py` new, plus additions to `test_oee.py`/`test_availability.py`/`test_api.py`) = 57 total.
- Real verification beyond the test suite: ran a real `ReportsServer` against a real (fake) DATALAKE, fetched both the JSON and CSV-export forms of a real OEE report over an actual socket, and confirmed the two CSV fetches were byte-identical.
- What's still not real, on purpose: plant/cell authorization before querying aggregates, PDF export, and DST-aware timezones.

## [0.0.2] - Real OEE/availability reporting, real integration with HYDRA-UMC-DATALAKE

- **`src/hydra_umc_production_reports/oee.py`** - real, standard industrial OEE formula (Availability x Performance x Quality), computed from a real list of `ProductionEvent` records. `Performance` and `Availability` are explicitly clamped to `[0, 1]` so noisy/optimistic inputs (a real cycle running faster than a conservative "ideal" figure, or operating time exceeding a mis-set planned window) never report a misleading >100%. Raises `OEEError` for real, unrepresentable inputs (zero events, non-positive planned time or ideal cycle time) instead of returning a misleading number.
- **`src/hydra_umc_production_reports/availability.py`** - real machine-availability estimation from ANY existing telemetry stream already sitting in HYDRA-UMC-DATALAKE (not requiring a special schema): a gap between consecutive sample timestamps larger than `expected_interval_ms * gap_factor` (default `gap_factor=3.0`, tuned so ordinary jitter isn't misclassified as an outage) counts as real downtime, including leading/trailing gaps against the query window's own edges.
- **`src/hydra_umc_production_reports/datalake_client.py`** - a real HTTP client (stdlib `urllib`, no new runtime dependency) for HYDRA-UMC-DATALAKE's actual `GET /query` API. Deliberately does NOT import DATALAKE's Python package directly even though both sit in the same dev environment - real HTTP is the real, decoupled integration seam matching how separate repos/services would actually talk in production.
- **`src/hydra_umc_production_reports/reports.py`** - the real orchestration layer tying `datalake_client.py` to `oee.py`/`availability.py`, making this project's own "built from HYDRA-UMC-DATALAKE history" claim actually true. Defines and documents this project's own v0 convention for a `production_event` DATALAKE sample (`kind="production_event"`, fields `"good"` and `"cycleTimeS"` written together at the same timestamp) - explicitly noted as this project's own invention, not an established ecosystem-wide schema; no other project writes this kind yet (HYDRA-UMC-JOB-DISPATCHER would be the real future source, once it's wired to report completions this way). `oee_from_datalake()` queries both fields separately and joins them by exact-timestamp match, honestly counting and reporting any unmatched `"good"` readings instead of defaulting a missing cycle time to 0s.
- **`src/hydra_umc_production_reports/api.py`** - real `http.server`-based HTTP API (same convention as HYDRA-UMC-DATALAKE's and HYDRA-UMC-ANOMALY-DETECTOR's own `api.py`): `GET /reports/oee`, `GET /reports/availability`, `GET /stats`. Every report request makes a real live call to a running HYDRA-UMC-DATALAKE instance - this project holds no store of its own, it is a real-time query+compute layer over its parent's data.
- **`src/hydra_umc_production_reports/main.py`** - rewritten around `--datalake-url` (default `http://localhost:8095`), `--addr`, `--port`, starting a real `ReportsServer`.
- **Real cross-service integration verified end-to-end**: a real HYDRA-UMC-DATALAKE instance was started, seeded via real HTTP POSTs to `/ingest` with both `production_event` and `motor_temp`-shaped samples (the same shape HYDRA-UMC-TELEMETRY-COLLECTOR's own new `DatalakeSink` writes), and this project's real HTTP API was hit for real - `GET /reports/oee` and `GET /reports/availability` returned correct, hand-checkable numbers computed from data that traveled over a real socket the whole way, not from data handed directly to Python objects.
- **28 new tests** across `tests/test_oee.py`, `tests/test_availability.py`, `tests/test_datalake_client.py`, `tests/test_reports.py` and `tests/test_api.py` (30 total with the 2 pre-existing) - including real round-trips against a real (if fake, `tests/fake_datalake.py`) HTTP server implementing HYDRA-UMC-DATALAKE's actual `/query` contract, and real HTTP round-trips against a real `ReportsServer`.
- **`build.sh`/`build.bat`** - now install with dev extras and run the real test suite as their final step (matching HYDRA-UMC-DATALAKE/HYDRA-UMC-ANOMALY-DETECTOR's own build scripts); `build.sh`/`build.bat`/`run.sh`/`run.bat` no longer auto-close their window on completion.
- Removed unused empty `docs/`, `images/`, `scripts/`, `build/` scaffold folders - all real source now lives under `src/`.

## [0.0.1] - Initial scaffolding

- **`src/hydra_umc_production_reports/main.py`** - minimal real entry point. No reporting logic yet - shift/OEE/production-run report generation over HYDRA-UMC-DATALAKE's own telemetry lands in a later pass.
- **`pyproject.toml`** - packaging metadata, no runtime dependencies yet.
- **`bump_version.py`** - ecosystem-standard version bump script.
- **`build.sh` / `build.bat`**, **`run.sh` / `run.bat`** - venv creation, editable install, compile-check, and entry-point execution.

## Earlier history

### Documentation - Real HTTP API reference

- **`docs/API.md`** (new) - every real endpoint (`GET /reports/oee`,
  `GET /reports/availability`, `GET /stats`) documented from the actual
  handler code in `api.py`: required query params, real example
  responses with every field's exact meaning (from `oee.py`/
  `availability.py`), and the `502` vs `400` error distinction (DATALAKE
  unreachable vs. bad input). Cross-checked field-by-field against
  `tests/test_api.py`'s real assertions (12/12 tests passing).
  Documentation-only - no code changed, no version bump.

---
