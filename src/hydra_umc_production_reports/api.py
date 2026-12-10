# =============================================================================
# HYDRA-UMC-PRODUCTION-REPORTS - src/hydra_umc_production_reports/api.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0 - see LICENSE
# =============================================================================
"""Plain JSON/HTTP surface (stdlib http.server) - same convention as
HYDRA-UMC-DATALAKE's and HYDRA-UMC-ANOMALY-DETECTOR's own api.py in this
family. Both endpoints below make a real live call to a running
HYDRA-UMC-DATALAKE instance per request - this project has no store of
its own, it is a real-time query+compute layer over its parent's data.
"""
from __future__ import annotations

import hmac
import json
import math
import threading
from dataclasses import asdict
from datetime import date
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlparse

from . import __version__
from .contract_events import ContractEventError
from .event_intake import ProductionEventStore, RateLimiter
from .health_route import HealthRouteMixin
from .losses import compute_loss_breakdown
from .oee import compute_oee
from .server_identity import accepts
from .service_metrics import MetricsHandlerMixin
from .availability import AvailabilityError
from .datalake_client import DatalakeClient, DatalakeError
from .export import export_availability_csv, export_availability_html, export_oee_csv, export_oee_html
from .oee import OEEError
from .cells import CellMapError, dispatcher_jobs, group_by_cell, parse_cell_map, queue_wait_by_cell, robot_cells
from .reports import DEFAULT_STATE_LOOKBACK_MS, ReportError, availability_from_datalake, availability_from_states_datalake, fleet_oee_from_datalake, oee_from_datalake
from .shift import ShiftError, ShiftSchedule, day_window_ms, shift_window_ms
from hydra_umc_production_reports.finite import is_finite
from hydra_umc_production_reports.host_guard import HostGuardMixin

# How many reports may be built at the same time. Each one can bring up to
# two queries of 200,000 points into memory, so an unbounded number of
# concurrent requests is an out-of-memory risk for the process and a load
# spike for DATALAKE. A request that finds every slot busy answers 503.
DEFAULT_MAX_CONCURRENT_REPORTS = 4


def _json_default(o: object) -> object:
    return asdict(o) if hasattr(o, "__dataclass_fields__") else str(o)  # type: ignore[call-overload]


def _write_json(handler: BaseHTTPRequestHandler, status: int, payload: object) -> None:
    # allow_nan=False: a NaN or infinity must fail loudly here, not leave as
    # "NaN" - which is not JSON and breaks strict clients.
    body = json.dumps(payload, default=_json_default, allow_nan=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _write_csv(handler: BaseHTTPRequestHandler, status: int, csv_text: str) -> None:
    body = csv_text.encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "text/csv")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _write_html(handler: BaseHTTPRequestHandler, status: int, html_text: str) -> None:
    body = html_text.encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "text/html; charset=utf-8")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def _write_error(handler: BaseHTTPRequestHandler, status: int, message: str) -> None:
    _write_json(handler, status, {"error": message})


def _query_params(handler: BaseHTTPRequestHandler) -> dict[str, str]:
    parsed = urlparse(handler.path)
    values = parse_qs(parsed.query, keep_blank_values=True)
    repeated = sorted(key for key, value in values.items() if len(value) != 1)
    if repeated:
        raise ValueError(f"query parameters must occur exactly once: {repeated}")
    return {key: value[0] for key, value in values.items()}


class ParamError(ValueError):
    """A request parameter that is missing or has a value no report can use."""


def _number(params: dict[str, str], name: str, *, minimum: float | None = None, positive: bool = False) -> float:
    """One finite number parameter. `float("nan")` and `float("inf")` parse
    happily, and every comparison with NaN is false, so a bare `<= 0` check
    downstream lets them through into the report."""
    raw = params[name]
    try:
        value = float(raw)
    except ValueError:
        raise ParamError(f"{name} must be a number, got {raw!r}") from None
    if not is_finite(value):
        raise ParamError(f"{name} must be a finite number, got {raw!r}")
    if positive and value <= 0:
        raise ParamError(f"{name} must be greater than 0")
    if minimum is not None and value < minimum:
        raise ParamError(f"{name} must be at least {minimum}")
    return value


def _integer(params: dict[str, str], name: str) -> int:
    raw = params[name]
    try:
        return int(raw)
    except ValueError:
        raise ParamError(f"{name} must be a whole number, got {raw!r}") from None


def _window(params: dict[str, str]) -> tuple[int, int, float | None]:
    """The report window as (start_ms, end_ms, planned seconds the shift
    implies). Either `start` and `end` (epoch ms) are given, or `day`
    (YYYY-MM-DD) with an optional `shift` index: the window then comes from
    the shift schedule (`shiftLengthHours`, default 8; `firstShiftStartHour`,
    default 0; `tzOffsetMinutes`, default 0 - a fixed offset east of UTC; or
    `timezone`, an IANA zone name that follows the local clock and its changes),
    so every report of a plant agrees on where a shift begins and ends."""
    if "day" in params:
        if "start" in params or "end" in params:
            raise ParamError("give either start and end, or day (with an optional shift), not both")
        try:
            day = date.fromisoformat(params["day"])
        except ValueError:
            raise ParamError(f"day must be YYYY-MM-DD, got {params['day']!r}") from None
        offset = int(_number(params, "tzOffsetMinutes")) if "tzOffsetMinutes" in params else 0
        zone_name = params.get("timezone") or None
        if zone_name and "tzOffsetMinutes" in params:
            raise ParamError("give either timezone or tzOffsetMinutes, not both")
        try:
            if "shift" in params:
                schedule = ShiftSchedule(
                    shift_length_hours=_number(params, "shiftLengthHours", positive=True) if "shiftLengthHours" in params else 8.0,
                    first_shift_start_hour=_number(params, "firstShiftStartHour", minimum=0) if "firstShiftStartHour" in params else 0.0,
                    timezone_offset_minutes=offset,
                    timezone_name=zone_name,
                )
                index = _integer(params, "shift")
                if not 0 <= index < schedule.shifts_per_day:
                    raise ParamError(f"shift must be between 0 and {schedule.shifts_per_day - 1}")
                start_ms, end_ms = shift_window_ms(schedule, day, index)
            else:
                start_ms, end_ms = day_window_ms(day, timezone_offset_minutes=offset, timezone_name=zone_name)
        except ShiftError as e:
            raise ParamError(str(e)) from e
        return start_ms, end_ms, (end_ms - start_ms) / 1000
    for name in ("start", "end"):
        if name not in params:
            raise ParamError(f"missing required params: ['{name}'] (or 'day')")
    start_ms, end_ms = _integer(params, "start"), _integer(params, "end")
    if end_ms <= start_ms:
        raise ParamError("end must be after start")
    return start_ms, end_ms, None


class Handler(HostGuardMixin, HealthRouteMixin, MetricsHandlerMixin, BaseHTTPRequestHandler):
    server: "ReportsServer"
    _oee_inputs: tuple[float, float]  # the planned time and the ideal cycle time of the report just built
    metrics_service = "hydra-umc-production-reports"
    metrics_version = __version__

    # Seconds a client may stay silent on its connection before the server
    # drops it, so a client that connects and sends nothing cannot hold a
    # handler thread forever. Socket I/O only; never the time a report takes.
    timeout = 15.0

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        pass  # quiet by default, same reasoning as this family's other api.py files

    def _authorized(self) -> bool:
        token = self.server.token
        if self.server.identity_key is not None:
            return accepts(self, token or "", self.server.identity_key)  # the identity of HYDRA-UMC-SERVER is on: nothing is open
        if not token:
            return True
        header = self.headers.get("Authorization", "")
        if not header.startswith("Bearer "):
            return False
        return hmac.compare_digest(header[len("Bearer "):].strip().encode("utf-8"), token.encode("utf-8"))

    def do_GET(self) -> None:  # noqa: N802
        # GET /health is closed (404) unless the operator opened it; open, it answers loopback, or a caller with the bearer token.
        if self.server.identity_key is not None:
            if not self._authorized():
                self._write_unauthorized()  # with the identity of the SERVER on, not even the health path is open
                return
            presented = self.headers.get("Authorization", "")[len("Bearer "):].strip()
            if self.serve_health(presented):  # already authorized: the presented credential stands for the token of the health route
                return
        elif self.serve_health(self.server.token):
            return
        if self.serve_metrics(authorized=self._authorized()):
            return
        path = urlparse(self.path).path
        if not self._authorized():
            self._write_unauthorized()
            return
        try:
            self._route(path)
        except Exception as e:  # noqa: BLE001 - whatever went wrong, the caller gets an answer, not a closed socket
            try:
                _write_error(self, 500, f"internal error: {type(e).__name__}")
            except OSError:
                pass

    def _write_unauthorized(self) -> None:
        self.send_response(401)
        self.send_header("WWW-Authenticate", "Bearer")
        body = b'{"error": "a valid Authorization: Bearer token is required"}'
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self) -> None:  # noqa: N802
        """`POST /events/production`: one ProductionEvent of the contract, only when the operator turned the intake on."""
        self.close_connection = True  # an answer sent before the body was read must not leave the rest of it on the connection
        path = urlparse(self.path).path
        events = self.server.events
        if path != "/events/production" or events is None:
            _write_error(self, 404, "not found")
            return
        if not self._authorized():
            self._write_unauthorized()
            return
        try:
            self._receive_event(events)
        except Exception as e:  # noqa: BLE001 - whatever went wrong, the caller gets an answer, not a closed socket
            try:
                _write_error(self, 500, f"internal error: {type(e).__name__}")
            except OSError:
                pass

    def _receive_event(self, events: ProductionEventStore) -> None:
        wait = self.server.event_limiter.take() if self.server.event_limiter else 0.0
        if wait > 0:
            body = b'{"error": "too many events; slow down"}'
            self.send_response(429)
            self.send_header("Retry-After", str(max(1, math.ceil(wait))))
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.headers.get("Content-Type", "").split(";", 1)[0].strip().lower() != "application/json":
            _write_error(self, 415, "the body must be application/json")
            return
        raw_length = self.headers.get("Content-Length", "")
        if not raw_length.isdigit():
            _write_error(self, 411, "Content-Length is required")
            return
        length = int(raw_length)
        if length > self.server.event_max_bytes:
            _write_error(self, 413, f"the event must not be bigger than {self.server.event_max_bytes} bytes")
            return

        def refuse_constant(name: str) -> float:
            raise ValueError(f"{name} is not a valid JSON number")

        try:
            payload = json.loads(self.rfile.read(length), parse_constant=refuse_constant)
        except (ValueError, UnicodeDecodeError) as e:
            _write_error(self, 400, f"the body is not valid JSON: {e}")
            return
        if not isinstance(payload, dict):
            _write_error(self, 400, "the body must be one JSON object")
            return
        try:
            fresh = events.add(payload)
        except ContractEventError as e:
            _write_error(self, 400, f"refused by the ProductionEvent contract: {e}")
            return
        _write_json(self, 202, {"accepted": True, "duplicate": not fresh})

    def _handle_oee_events(self, params: dict[str, str]) -> None:
        """OEE of one source from the events that were POSTed to this service (not from DATALAKE); the window and the times are as in /reports/oee."""
        required = {"sourceId", "idealCycleTimeS"} | (set() if "day" in params else {"plannedTimeS"})
        missing = required - params.keys()
        if missing:
            _write_error(self, 400, f"missing required params: {sorted(missing)}")
            return
        try:
            start_ms, end_ms, shift_planned_s = _window(params)
            planned = _number(params, "plannedTimeS", positive=True) if "plannedTimeS" in params else shift_planned_s
            ideal = _number(params, "idealCycleTimeS", positive=True)
            found = self.server.events.events(params["sourceId"], start_ms, end_ms)  # type: ignore[union-attr]
            report = compute_oee(found, planned_time_s=planned, ideal_cycle_time_s=ideal)  # type: ignore[arg-type]
        except (ParamError, OEEError, ValueError) as e:
            _write_error(self, 400, str(e))
            return
        _write_json(self, 200, {"source": "events", "events": len(found), "report": report})

    def _route(self, path: str) -> None:
        try:
            params = _query_params(self)
        except ValueError as error:
            _write_error(self, 400, str(error))
            return
        if path == "/stats":
            stats: dict[str, object] = {"datalakeUrl": self.server.client.base_url}
            if self.server.events is not None:
                stats["productionEvents"] = {"stored": self.server.events.count(), "sources": len(self.server.events.sources())}
            _write_json(self, 200, stats)
            return
        routes = {
            "/reports/oee": self._handle_oee,
            "/reports/oee/export": self._handle_oee_export,
            "/reports/oee/fleet": self._handle_oee_fleet,
            "/reports/oee/losses": self._handle_oee_losses,
            "/reports/availability": self._handle_availability,
            "/reports/availability/export": self._handle_availability_export,
        }
        if self.server.events is not None:
            routes["/reports/oee/events"] = self._handle_oee_events
        handler = routes.get(path)
        if handler is None:
            _write_error(self, 404, "not found")
            return
        # Each report can bring two big queries into memory: only a few at a time.
        if not self.server.slots.acquire(blocking=False):
            _write_error(self, 503, "too many reports are being built right now; retry shortly")
            return
        try:
            handler(params)
        finally:
            self.server.slots.release()

    def _build_oee_report(self, params: dict[str, str]):
        """Shared real query+compute for both the JSON and CSV-export OEE
        routes, so they can never disagree about what was actually asked
        for. Writes the real error response itself and returns None on
        any failure - callers must check for that before proceeding.
        Returns (report, start_ms, end_ms)."""
        required = {"sourceId", "idealCycleTimeS"}
        if "day" not in params:
            required |= {"plannedTimeS"}
        missing = required - params.keys()
        if missing:
            _write_error(self, 400, f"missing required params: {sorted(missing)}")
            return None
        try:
            start_ms, end_ms, shift_planned_s = _window(params)
            if "plannedTimeS" in params:
                planned_time_s = _number(params, "plannedTimeS", positive=True)
            else:
                planned_time_s = shift_planned_s  # type: ignore[assignment]  # a shift or a day: the whole of it is planned
            ideal_cycle_time_s = _number(params, "idealCycleTimeS", positive=True)
            report = oee_from_datalake(
                self.server.client,
                source_id=params["sourceId"],
                start_ms=start_ms,
                end_ms=end_ms,
                planned_time_s=planned_time_s,
                ideal_cycle_time_s=ideal_cycle_time_s,
            )
            self._oee_inputs = (planned_time_s, ideal_cycle_time_s)
            return report, start_ms, end_ms
        except DatalakeError as e:
            _write_error(self, 502, f"could not read from DATALAKE: {e}")
            return None
        except (ParamError, ReportError, OEEError, ValueError) as e:
            _write_error(self, 400, str(e))
            return None

    def _handle_oee_losses(self, params: dict[str, str]) -> None:
        """The OEE report plus where the planned time went (see losses.py): the report is the one `GET /reports/oee` gives for the same parameters."""
        built = self._build_oee_report(params)
        if built is None:
            return
        planned_time_s, ideal_cycle_time_s = self._oee_inputs
        try:
            losses = compute_loss_breakdown(built[0], planned_time_s=planned_time_s, ideal_cycle_time_s=ideal_cycle_time_s)
        except OEEError as e:
            _write_error(self, 400, str(e))
            return
        _write_json(self, 200, {"report": built[0], "losses": losses.to_dict()})

    def _handle_oee(self, params: dict[str, str]) -> None:
        built = self._build_oee_report(params)
        if built is None:
            return
        _write_json(self, 200, built[0])

    def _handle_oee_fleet(self, params: dict[str, str]) -> None:
        """OEE of several sources over one window and of the group: `sourceIds` is a comma-separated list; the rest is as in /reports/oee."""
        required = {"sourceIds", "idealCycleTimeS"}
        if "day" not in params:
            required |= {"plannedTimeS"}
        missing = required - params.keys()
        if missing:
            _write_error(self, 400, f"missing required params: {sorted(missing)}")
            return
        try:
            start_ms, end_ms, shift_planned_s = _window(params)
            planned_time_s = _number(params, "plannedTimeS", positive=True) if "plannedTimeS" in params else shift_planned_s
            if planned_time_s is None:
                raise ParamError("plannedTimeS is required")
            ideal_cycle_time_s = _number(params, "idealCycleTimeS", positive=True)
            source_ids = [name.strip() for name in params["sourceIds"].split(",") if name.strip()]
            report = fleet_oee_from_datalake(
                self.server.client,
                source_ids=source_ids,
                start_ms=start_ms,
                end_ms=end_ms,
                planned_time_s=planned_time_s,
                ideal_cycle_time_s=ideal_cycle_time_s,
            )
        except DatalakeError as e:
            _write_error(self, 502, f"could not read from DATALAKE: {e}")
            return
        except (ParamError, ReportError, OEEError, ValueError) as e:
            _write_error(self, 400, str(e))
            return
        payload = asdict(report)
        if params.get("groupBy") == "cell":
            try:
                if "cells" in params:
                    cell_of = parse_cell_map(params["cells"])
                elif self.server.job_dispatcher_url:
                    cell_of = robot_cells(self.server.job_dispatcher_url, self.server.job_dispatcher_token)
                else:
                    raise CellMapError("groupBy=cell needs the cells parameter (robot:cell,...) or a service started with --job-dispatcher-url")
                by_cell = group_by_cell(report, cell_of, planned_time_s=planned_time_s, ideal_cycle_time_s=ideal_cycle_time_s)
            except (CellMapError, ReportError) as e:
                _write_error(self, 400, str(e))
                return
            payload["byCell"] = by_cell
            # the waiting time in the queue per cell, from the job timestamps of the dispatcher (only with --job-dispatcher-url)
            if self.server.job_dispatcher_url:
                try:
                    jobs = dispatcher_jobs(self.server.job_dispatcher_url, self.server.job_dispatcher_token)
                    payload["queueWait"] = queue_wait_by_cell(jobs, cell_of, start_ms=start_ms, end_ms=end_ms)
                except CellMapError as e:
                    payload["queueWait"] = None
                    payload["queueWaitError"] = str(e)
            else:
                payload["queueWait"] = None
            # the cell with the lowest OEE and the factor that pulls it down (none with fewer than two cells that have data)
            ranked = {name: cell["combined"] for name, cell in by_cell.items() if cell["combined"] is not None}
            if len(ranked) >= 2:
                name, worst = min(ranked.items(), key=lambda item: (item[1]["oee"], item[0]))
                factors = {k: worst[k] for k in ("availability", "performance", "quality")}
                weakest = min(factors, key=lambda f: (factors[f], f))
                payload["cellBottleneck"] = {"cell": name, "oee": worst["oee"], "weakestFactor": weakest, "weakestValue": factors[weakest]}
            else:
                payload["cellBottleneck"] = None
        _write_json(self, 200, payload)

    def _handle_oee_export(self, params: dict[str, str]) -> None:
        # The format is checked before anything is queried: a wrong one is a
        # real, honest 400, not a silent fallback to CSV.
        fmt = params.get("format", "csv")
        if fmt not in ("csv", "html"):
            _write_error(self, 400, f"unknown format: {fmt!r} (expected 'csv' or 'html')")
            return
        built = self._build_oee_report(params)
        if built is None:
            return
        report, start_ms, end_ms = built
        planned_time_s, ideal_cycle_time_s = self._oee_inputs
        # `format=csv` (the default) or `format=html` - a real,
        # self-contained HTML rendering (embedded SVG bar chart, no
        # external JS/CSS) for viewing straight in a browser.
        if fmt == "html":
            _write_html(self, 200, export_oee_html(report, source_id=params["sourceId"], start_ms=start_ms, end_ms=end_ms,
                                                  planned_time_s=planned_time_s, ideal_cycle_time_s=ideal_cycle_time_s))
            return
        _write_csv(self, 200, export_oee_csv(report, source_id=params["sourceId"], start_ms=start_ms, end_ms=end_ms,
                                            planned_time_s=planned_time_s, ideal_cycle_time_s=ideal_cycle_time_s))

    def _build_availability_report(self, params: dict[str, str]):
        """Shared real query+compute for both the JSON and CSV-export
        availability routes - see _build_oee_report for the same
        reasoning. Writes the real error response itself and returns
        None on any failure. Returns (report, start_ms, end_ms)."""
        mode = params.get("mode", "gaps")
        if mode not in ("gaps", "state"):
            _write_error(self, 400, f"unknown mode: {mode!r} (expected 'gaps' or 'state')")
            return None
        required = {"sourceId", "kind", "field"} | ({"expectedIntervalMs"} if mode == "gaps" else set())
        missing = required - params.keys()
        if missing:
            _write_error(self, 400, f"missing required params: {sorted(missing)}")
            return None
        try:
            start_ms, end_ms, _ = _window(params)
            if mode == "state":
                lookback = int(_number(params, "lookbackMs", minimum=0)) if "lookbackMs" in params else DEFAULT_STATE_LOOKBACK_MS
                report = availability_from_states_datalake(
                    self.server.client, source_id=params["sourceId"], kind=params["kind"], field=params["field"],
                    start_ms=start_ms, end_ms=end_ms, lookback_ms=lookback,
                )
                return report, start_ms, end_ms
            gap_factor = _number(params, "gapFactor", minimum=1) if "gapFactor" in params else 3.0
            report = availability_from_datalake(
                self.server.client,
                source_id=params["sourceId"],
                kind=params["kind"],
                field=params["field"],
                start_ms=start_ms,
                end_ms=end_ms,
                expected_interval_ms=_number(params, "expectedIntervalMs", positive=True),
                gap_factor=gap_factor,
            )
            return report, start_ms, end_ms
        except DatalakeError as e:
            _write_error(self, 502, f"could not read from DATALAKE: {e}")
            return None
        except (ParamError, ReportError, AvailabilityError, ValueError) as e:
            _write_error(self, 400, str(e))
            return None

    def _handle_availability(self, params: dict[str, str]) -> None:
        built = self._build_availability_report(params)
        if built is None:
            return
        _write_json(self, 200, built[0])

    def _handle_availability_export(self, params: dict[str, str]) -> None:
        fmt = params.get("format", "csv")
        if fmt not in ("csv", "html"):
            _write_error(self, 400, f"unknown format: {fmt!r} (expected 'csv' or 'html')")
            return
        built = self._build_availability_report(params)
        if built is None:
            return
        report, start_ms, end_ms = built
        if fmt == "html":
            _write_html(
                self, 200, export_availability_html(report, source_id=params["sourceId"], start_ms=start_ms, end_ms=end_ms)
            )
            return
        _write_csv(self, 200, export_availability_csv(report, source_id=params["sourceId"], start_ms=start_ms, end_ms=end_ms))


class ReportsServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(
        self,
        address: tuple[str, int],
        client: DatalakeClient,
        *,
        token: str | None = None,
        max_concurrent_reports: int = DEFAULT_MAX_CONCURRENT_REPORTS,
        job_dispatcher_url: str | None = None,
        job_dispatcher_token: str = "",
        identity_key: bytes | None = None,
        events: ProductionEventStore | None = None,
        event_max_bytes: int = 4096,
        event_rate_per_minute: float = 600.0,
    ) -> None:
        super().__init__(address, Handler)
        # Where the cell of each robot is read from for groupBy=cell (off unless given).
        self.job_dispatcher_url = job_dispatcher_url or None
        self.job_dispatcher_token = job_dispatcher_token
        self.client = client
        self.token = token or None
        # The signing key of HYDRA-UMC-SERVER when the operator turned its identity on (server_identity.py); None leaves the earlier rules.
        self.identity_key = identity_key
        # The intake of production events (POST /events/production): None (the default) means the route does not exist.
        self.events = events
        self.event_max_bytes = event_max_bytes
        self.event_limiter = RateLimiter(event_rate_per_minute) if events is not None else None
        self.health_open = False  # GET /health answers only when the operator opens it (health_route.py)
        self.slots = threading.BoundedSemaphore(max_concurrent_reports)
