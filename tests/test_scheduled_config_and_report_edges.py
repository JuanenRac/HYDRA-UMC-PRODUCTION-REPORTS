# =============================================================================
# HYDRA-UMC-PRODUCTION-REPORTS - tests/test_scheduled_config_and_report_edges.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0 - see LICENSE
# =============================================================================
"""Branches of the scheduled job and of the report builders that no other test reaches: configuration refusals, the folder
check, the command line, and the paths that sum a window in the data lake. A stub plays the data lake: no network."""
from __future__ import annotations

import hashlib
import json
from datetime import date
from pathlib import Path
from typing import Any

import pytest

from hydra_umc_production_reports import reports
from hydra_umc_production_reports.datalake_client import Bucket, DatalakeError, Point
from hydra_umc_production_reports.reports import (
    MAX_POINTS_PER_QUERY,
    ReportError,
    availability_from_datalake,
    availability_from_states_datalake,
    oee_from_datalake,
)
from hydra_umc_production_reports.scheduled import (
    ScheduleError,
    load_config,
    main,
    parse_config,
    period_window,
    run_schedule,
    verify_folder,
)


class StubClient:
    """What reports.py asks of the data lake, answered from lists given by the test."""

    def __init__(self, points: dict[str, list[Point]] | None = None, aggregate: Any = None) -> None:
        self.points = points or {}
        self._aggregate = aggregate
        self.queries: list[dict[str, Any]] = []
        self.aggregates: list[dict[str, Any]] = []

    def query(self, **kwargs: Any) -> list[Point]:
        self.queries.append(kwargs)
        return list(self.points.get(kwargs["field"], []))

    def aggregate(self, **kwargs: Any) -> list[Bucket]:
        self.aggregates.append(kwargs)
        if isinstance(self._aggregate, Exception):
            raise self._aggregate
        if callable(self._aggregate):
            return self._aggregate(**kwargs)
        return []


def _good_source(sid: str = "robot-1") -> dict[str, Any]:
    return {"id": sid, "availability": {"mode": "off"}}


# --- parse_config refusals -------------------------------------------------


@pytest.mark.parametrize(
    "data, fragment",
    [
        ([], "JSON object"),
        ("text", "JSON object"),
        ({"enabled": "yes"}, "enabled must be true or false"),
        ({"formats": []}, "non-empty list"),
        ({"formats": ["pdf"]}, "non-empty list"),
        ({"sources": [5]}, "text id"),
        ({"sources": [{"id": 7}]}, "text id"),
        ({"sources": [{"id": "../x"}]}, "not usable as a file name"),
        ({"sources": [{"id": "a" * 65}]}, "not usable as a file name"),
        ({"sources": [{"id": ".hidden"}]}, "not usable as a file name"),
        ({"sources": [_good_source("a"), _good_source("a")]}, "is repeated"),
        ({"sources": [{"id": "a", "availability": []}]}, "availability must be an object"),
        ({"sources": [{"id": "a", "availability": {"mode": "weird"}}]}, "gaps, state or off"),
        ({"sources": [{"id": "a", "availability": {"mode": "gaps", "kind": "t"}}]}, "needs kind and field"),
        ({"sources": [{"id": "a", "availability": {"mode": "state", "field": "up"}}]}, "needs kind and field"),
        ({"sources": [{"id": "a", "availability": {"kind": "t", "field": 3}}]}, "needs kind and field"),
        ({"output_dir": 5}, "output_dir must be text"),
        ({"datalake_url": "ftp://host"}, "http\\(s\\) URL"),
        ({"datalake_url": 5}, "http\\(s\\) URL"),
        ({"timezone": 5}, "timezone must be text"),
        ({"timezone": "Europe/Madrid", "timezone_offset_minutes": 60}, "not both"),
        ({"timezone_offset_minutes": 841}, "at most"),
        ({"timezone_offset_minutes": -841}, "at least"),
        ({"timezone_offset_minutes": True}, "must be a number"),
        ({"timezone_offset_minutes": "60"}, "must be a number"),
        ({"planned_time_s_per_day": 0}, "greater than 0"),
        ({"planned_time_s_per_day": float("nan")}, "finite"),
        ({"ideal_cycle_time_s": float("inf")}, "finite"),
        ({"ideal_cycle_time_s": -1}, "greater than 0"),
        ({"unknown_key": 1}, "unknown configuration keys"),
    ],
)
def test_parse_config_refuses(data: object, fragment: str) -> None:
    with pytest.raises(ScheduleError, match=fragment):
        parse_config(data)


@pytest.mark.parametrize(
    "availability, fragment",
    [
        ({"mode": "off", "expected_interval_ms": 0}, "greater than 0"),
        ({"mode": "off", "expected_interval_ms": "1000"}, "must be a number"),
        ({"mode": "off", "gap_factor": 0.5}, "at least 1"),
        ({"mode": "off", "lookback_ms": -1}, "at least 0"),
        ({"mode": "off", "lookback_ms": float("nan")}, "finite"),
    ],
)
def test_parse_config_refuses_bad_availability_numbers(availability: dict[str, Any], fragment: str) -> None:
    with pytest.raises(ScheduleError, match=fragment):
        parse_config({"sources": [{"id": "a", "availability": availability}]})


@pytest.mark.parametrize("key", ["planned_time_s_per_day", "ideal_cycle_time_s"])
@pytest.mark.parametrize("value", [0, -3, True, "8", float("nan")])
def test_parse_config_refuses_bad_per_source_overrides(key: str, value: object) -> None:
    with pytest.raises(ScheduleError):
        parse_config({"sources": [{"id": "a", "availability": {"mode": "off"}, key: value}]})


def test_parse_config_defaults_and_overrides() -> None:
    cfg = parse_config({})
    assert cfg.enabled is False and cfg.sources == () and cfg.formats == ("csv", "html")
    assert cfg.timezone_offset_minutes == 0 and cfg.timezone == ""
    cfg = parse_config(
        {
            "enabled": True,
            "formats": ["csv"],
            "timezone_offset_minutes": 14 * 60,
            "sources": [
                {"id": "a-1.b_c", "availability": {"mode": "off"}, "planned_time_s_per_day": 100, "ideal_cycle_time_s": 2.5},
                {"id": "b", "availability": {"mode": "state", "kind": "state", "field": "up", "lookback_ms": 0}},
            ],
        }
    )
    assert cfg.timezone_offset_minutes == 840 and cfg.formats == ("csv",)
    assert (cfg.sources[0].planned_time_s_per_day, cfg.sources[0].ideal_cycle_time_s) == (100.0, 2.5)
    assert cfg.sources[1].planned_time_s_per_day is None and cfg.sources[1].lookback_ms == 0
    # the exact limits of the offset are accepted
    assert parse_config({"timezone_offset_minutes": -840}).timezone_offset_minutes == -840


def test_parse_config_accepts_a_named_zone_and_refuses_an_unknown_one() -> None:
    assert parse_config({"timezone": "UTC"}).timezone == "UTC"
    with pytest.raises(ScheduleError):
        parse_config({"timezone": "Not/AZone"})


# --- load_config -----------------------------------------------------------


def test_load_config_reports_a_missing_file_a_broken_file_and_a_good_one(tmp_path: Path) -> None:
    with pytest.raises(ScheduleError, match="cannot read the configuration"):
        load_config(str(tmp_path / "missing.json"))
    broken = tmp_path / "broken.json"
    broken.write_text("{not json", encoding="utf-8")
    with pytest.raises(ScheduleError, match="not valid JSON"):
        load_config(str(broken))
    good = tmp_path / "good.json"
    good.write_text(json.dumps({"enabled": True, "sources": [_good_source()]}), encoding="utf-8")
    assert load_config(str(good)).sources[0].id == "robot-1"


def test_load_config_refuses_a_directory(tmp_path: Path) -> None:
    with pytest.raises(ScheduleError, match="cannot read the configuration"):
        load_config(str(tmp_path))


# --- period_window and run_schedule edges -----------------------------------


def test_period_window_rejects_an_unknown_period_and_spans_the_right_days() -> None:
    with pytest.raises(ScheduleError, match="period must be one of"):
        period_window("monthly", date(2026, 1, 8))
    day = period_window("daily", date(2026, 1, 8))
    week = period_window("weekly", date(2026, 1, 8))
    assert day[1] == week[1] and day[1] - day[0] == 86_400_000 and week[1] - week[0] == 7 * 86_400_000


def test_period_window_follows_a_fixed_offset() -> None:
    utc = period_window("daily", date(2026, 1, 8))
    plus = period_window("daily", date(2026, 1, 8), timezone_offset_minutes=120)
    assert utc[0] - plus[0] == 120 * 60_000


def test_run_schedule_refuses_an_empty_output_dir_or_source_list(tmp_path: Path) -> None:
    client = StubClient()
    with pytest.raises(ScheduleError, match="output_dir is empty"):
        run_schedule(parse_config({"enabled": True, "sources": [_good_source()]}), client, period="daily", until=date(2026, 1, 8))  # type: ignore[arg-type]
    with pytest.raises(ScheduleError, match="sources is empty"):
        run_schedule(parse_config({"enabled": True, "output_dir": str(tmp_path)}), client, period="daily", until=date(2026, 1, 8))  # type: ignore[arg-type]
    assert not any(tmp_path.iterdir())


def test_run_schedule_disabled_writes_nothing(tmp_path: Path) -> None:
    cfg = parse_config({"enabled": False, "output_dir": str(tmp_path / "out"), "sources": [_good_source()]})
    assert run_schedule(cfg, StubClient(), period="daily", until=date(2026, 1, 8)) == (0, None)  # type: ignore[arg-type]
    assert not (tmp_path / "out").exists()


def test_run_schedule_keeps_going_when_a_source_has_no_data(tmp_path: Path) -> None:
    cfg = parse_config({"enabled": True, "output_dir": str(tmp_path), "formats": ["csv"], "sources": [_good_source("empty"), _good_source("other")]})
    code, manifest = run_schedule(cfg, StubClient(), period="daily", until=date(2026, 1, 8))  # type: ignore[arg-type]
    assert code == 1 and manifest is not None
    assert [(e["sourceId"], e["report"]) for e in manifest["errors"]] == [("empty", "oee"), ("other", "oee")]
    assert manifest["files"] == [] and manifest["reports"] == []
    written = json.loads((tmp_path / "daily" / "2026-01-08" / "manifest.json").read_text(encoding="utf-8"))
    assert written["errors"] == manifest["errors"]


def test_run_schedule_records_a_failing_data_lake_as_an_error_not_a_crash(tmp_path: Path) -> None:
    class Down(StubClient):
        def query(self, **kwargs: Any) -> list[Point]:
            raise DatalakeError("data lake unreachable")

        def aggregate(self, **kwargs: Any) -> list[Bucket]:
            raise DatalakeError("data lake unreachable", 503)

    cfg = parse_config({"enabled": True, "output_dir": str(tmp_path), "sources": [{"id": "r", "availability": {"kind": "t", "field": "f"}}]})
    code, manifest = run_schedule(cfg, Down(), period="weekly", until=date(2026, 1, 8))  # type: ignore[arg-type]
    assert code == 1 and manifest is not None
    assert [e["report"] for e in manifest["errors"]] == ["oee", "availability"]
    assert all("unreachable" in e["error"] for e in manifest["errors"])


def test_run_schedule_writes_state_and_gap_availability_and_verifies(tmp_path: Path) -> None:
    start, end = period_window("daily", date(2026, 1, 8))
    points = {
        "good": [Point("s", "production_event", "good", start + 10, 1.0)],
        "cycleTimeS": [Point("s", "production_event", "cycleTimeS", start + 10, 9.0)],
        "up": [Point("s", "state", "up", start + 1000, 1.0), Point("s", "state", "up", start + 5000, 0.0)],
        "beat": [Point("s", "t", "beat", start + 1000 * i, 1.0) for i in range(5)],
    }
    cfg = parse_config(
        {
            "enabled": True,
            "output_dir": str(tmp_path),
            "formats": ["csv", "html"],
            "sources": [
                {"id": "by-state", "availability": {"mode": "state", "kind": "state", "field": "up"}},
                {"id": "by-gaps", "availability": {"kind": "t", "field": "beat", "expected_interval_ms": 1000}},
            ],
        }
    )
    code, manifest = run_schedule(cfg, StubClient(points), period="daily", until=date(2026, 1, 8))  # type: ignore[arg-type]
    assert code == 0 and manifest is not None and manifest["errors"] == []
    assert [r["method"] for r in manifest["reports"] if r["report"] == "availability"] == ["state", "points"]
    assert len(manifest["files"]) == 8
    folder = tmp_path / "daily" / "2026-01-08"
    assert verify_folder(str(folder)) == []
    assert [f["name"] for f in manifest["files"]] == sorted(f["name"] for f in manifest["files"])
    assert not list(folder.glob("*.tmp"))
    for entry in manifest["files"]:
        assert hashlib.sha256((folder / entry["name"]).read_bytes()).hexdigest() == entry["sha256"]
    assert end > start


# --- verify_folder -----------------------------------------------------------


def _manifest(folder: Path, files: list[dict[str, Any]]) -> None:
    (folder / "manifest.json").write_text(json.dumps({"files": files}), encoding="utf-8")


def test_verify_folder_flags_every_kind_of_damage(tmp_path: Path) -> None:
    ok = tmp_path / "ok.csv"
    ok.write_bytes(b"a,b\n")
    changed = tmp_path / "changed.csv"
    changed.write_bytes(b"new")
    _manifest(
        tmp_path,
        [
            {"name": "ok.csv", "sha256": hashlib.sha256(b"a,b\n").hexdigest()},
            {"name": "changed.csv", "sha256": hashlib.sha256(b"old").hexdigest()},
            {"name": "gone.html", "sha256": "0" * 64},
            {"name": "../escape.csv", "sha256": "0" * 64},
            {"name": "script.sh", "sha256": "0" * 64},
            {"sha256": "0" * 64},
            {"name": "nohash.csv"},
        ],
    )
    (tmp_path / "nohash.csv").write_bytes(b"x")
    problems = verify_folder(str(tmp_path))
    assert "changed.csv: sha256 differs from the manifest" in problems
    assert "gone.html: missing" in problems
    assert any("'../escape.csv'" in p and "not a file name this job writes" in p for p in problems)
    assert any("'script.sh'" in p for p in problems)
    assert any(p.startswith("''") for p in problems)
    assert "nohash.csv: sha256 differs from the manifest" in problems
    assert not any(p.startswith("ok.csv") for p in problems)
    assert len(problems) == 6


def test_verify_folder_with_a_missing_or_broken_manifest(tmp_path: Path) -> None:
    assert verify_folder(str(tmp_path))[0].startswith("manifest.json:")
    (tmp_path / "manifest.json").write_text("{", encoding="utf-8")
    assert verify_folder(str(tmp_path))[0].startswith("manifest.json:")


def test_verify_folder_with_no_files_key_is_clean(tmp_path: Path) -> None:
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    assert verify_folder(str(tmp_path)) == []


# --- command line -----------------------------------------------------------


def _write_cfg(tmp_path: Path, **extra: Any) -> str:
    data = {"enabled": True, "output_dir": str(tmp_path / "out"), "sources": [_good_source()], **extra}
    path = tmp_path / "cfg.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    return str(path)


def test_cli_verify_reports_problems_on_stderr(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--config", "x", "--verify", str(tmp_path)]) == 1
    assert "[scheduled-reports] manifest.json:" in capsys.readouterr().err
    (tmp_path / "manifest.json").write_text("{}", encoding="utf-8")
    assert main(["--config", "x", "--verify", str(tmp_path)]) == 0


def test_cli_requires_a_period(tmp_path: Path) -> None:
    with pytest.raises(SystemExit) as stop:
        main(["--config", _write_cfg(tmp_path)])
    assert stop.value.code == 2


def test_cli_bad_until_and_bad_config_are_fatal_exit_2(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--config", _write_cfg(tmp_path), "--period", "daily", "--until", "2026-13-40"]) == 2
    assert "--until must be YYYY-MM-DD" in capsys.readouterr().err
    assert main(["--config", str(tmp_path / "none.json"), "--period", "daily", "--until", "2026-01-08"]) == 2
    assert "fatal: cannot read the configuration" in capsys.readouterr().err


def test_cli_disabled_config_writes_nothing(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    assert main(["--config", _write_cfg(tmp_path, enabled=False), "--period", "weekly", "--until", "2026-01-08"]) == 0
    assert "disabled in the configuration" in capsys.readouterr().out
    assert not (tmp_path / "out").exists()


def test_cli_without_until_uses_today_in_a_named_zone_and_in_an_offset(tmp_path: Path, capsys: pytest.CaptureFixture[str], monkeypatch: pytest.MonkeyPatch) -> None:
    # An unreachable data lake address: every source fails, so the exit code is 1 and the failures are listed on stderr.
    monkeypatch.setattr("hydra_umc_production_reports.scheduled.DatalakeClient", lambda url: StubClient())
    assert main(["--config", _write_cfg(tmp_path, timezone="UTC"), "--period", "daily"]) == 1
    captured = capsys.readouterr()
    assert "0 files written, 1 failures" in captured.out
    assert "robot-1 oee:" in captured.err
    assert main(["--config", _write_cfg(tmp_path, timezone_offset_minutes=-300), "--period", "weekly"]) == 1
    assert "0 files written, 1 failures" in capsys.readouterr().out
    assert (tmp_path / "out" / "daily").is_dir() and (tmp_path / "out" / "weekly").is_dir()


# --- reports.py: a window the data lake sums ---------------------------------


def _sum_buckets(good_count: int, good_sum: float, cycles: int, cycle_sum: float) -> Any:
    def answer(**kwargs: Any) -> list[Bucket]:
        if kwargs["field"] == "good":
            return [Bucket(kwargs["start"], good_sum, good_count)]
        return [Bucket(kwargs["start"], cycle_sum, cycles)]

    return answer


def test_oee_from_a_window_summed_by_the_data_lake() -> None:
    n = MAX_POINTS_PER_QUERY
    client = StubClient(aggregate=_sum_buckets(n, float(n - 100), n, 5.0 * n))
    report = oee_from_datalake(client, source_id="s", start_ms=0, end_ms=10**9, planned_time_s=10**7, ideal_cycle_time_s=4.0)  # type: ignore[arg-type]
    assert report.quality == pytest.approx((n - 100) / n)
    assert report.performance == pytest.approx(0.8)
    assert report.provenance.points_used == 2 * n
    assert client.queries == []  # nothing was read point by point


def test_oee_from_totals_counts_unmatched_cycles_and_flags_a_planned_time_longer_than_the_window() -> None:
    n = MAX_POINTS_PER_QUERY
    client = StubClient(aggregate=_sum_buckets(n, float(n), n - 7, 3.0 * n))
    report = oee_from_datalake(client, source_id="s", start_ms=0, end_ms=1000, planned_time_s=60.0, ideal_cycle_time_s=1.0)  # type: ignore[arg-type]
    assert report.unmatched_count == 7
    assert report.inconsistent_input is True


@pytest.mark.parametrize("good_sum", [-1.0, 1_000_000.0, 100_000.5])
def test_oee_from_totals_refuses_a_good_sum_that_is_not_a_count_of_parts(good_sum: float) -> None:
    n = MAX_POINTS_PER_QUERY
    client = StubClient(aggregate=_sum_buckets(n, good_sum, n, 10.0))
    with pytest.raises(ReportError, match="not all 0 or 1"):
        oee_from_datalake(client, source_id="s", start_ms=0, end_ms=10**6, planned_time_s=100.0, ideal_cycle_time_s=1.0)  # type: ignore[arg-type]


def test_oee_from_totals_wraps_an_invalid_total_in_a_report_error() -> None:
    n = MAX_POINTS_PER_QUERY
    client = StubClient(aggregate=_sum_buckets(n, float(n), n, -5.0))
    with pytest.raises(ReportError, match="operating_time_s"):
        oee_from_datalake(client, source_id="s", start_ms=0, end_ms=10**6, planned_time_s=100.0, ideal_cycle_time_s=1.0)  # type: ignore[arg-type]


def test_oee_falls_back_to_points_when_the_data_lake_has_no_aggregate() -> None:
    good = [Point("s", "production_event", "good", 10, 1.0), Point("s", "production_event", "good", 20, float("nan")), Point("s", "production_event", "good", 30, 0.0)]
    cyc = [Point("s", "production_event", "cycleTimeS", t, 5.0) for t in (10, 20)]
    client = StubClient({"good": good, "cycleTimeS": cyc}, aggregate=DatalakeError("no route", 404))
    report = oee_from_datalake(client, source_id="s", start_ms=0, end_ms=100_000, planned_time_s=100.0, ideal_cycle_time_s=5.0)  # type: ignore[arg-type]
    assert report.quality == 1.0
    assert report.unmatched_count == 2  # the NaN good and the good with no cycle time


def test_oee_reports_the_unmatched_when_no_pair_lines_up() -> None:
    client = StubClient({"good": [Point("s", "e", "good", 10, 1.0)], "cycleTimeS": [Point("s", "e", "cycleTimeS", 11, 5.0)]}, aggregate=DatalakeError("x", 405))
    with pytest.raises(ReportError, match=r"2|1 'good' readings had no matching"):
        oee_from_datalake(client, source_id="s", start_ms=0, end_ms=1000, planned_time_s=100.0, ideal_cycle_time_s=1.0)  # type: ignore[arg-type]


@pytest.mark.parametrize("status", [400, 404, 405, 501])
def test_window_total_treats_missing_aggregate_statuses_as_unsupported(status: int) -> None:
    client = StubClient(aggregate=DatalakeError("nope", status))
    assert reports._window_total(client, source_id="s", kind="k", field="f", start_ms=0, end_ms=10) is None  # type: ignore[arg-type]


@pytest.mark.parametrize("status", [500, 503, None])
def test_window_total_propagates_other_data_lake_failures(status: int | None) -> None:
    client = StubClient(aggregate=DatalakeError("boom", status))
    with pytest.raises(DatalakeError):
        reports._window_total(client, source_id="s", kind="k", field="f", start_ms=0, end_ms=10)  # type: ignore[arg-type]


def test_a_truncated_query_is_refused_not_under_reported() -> None:
    full = [Point("s", "t", "f", i, 1.0) for i in range(MAX_POINTS_PER_QUERY)]
    client = StubClient({"f": full}, aggregate=DatalakeError("none", 404))
    with pytest.raises(ReportError, match="query cap"):
        availability_from_datalake(client, source_id="s", kind="t", field="f", start_ms=0, end_ms=10**9, expected_interval_ms=1000.0, gap_factor=3.0)  # type: ignore[arg-type]


# --- availability: buckets path and state edges ------------------------------


def test_availability_of_a_big_window_reads_the_buckets() -> None:
    n = MAX_POINTS_PER_QUERY
    window = 3_600_000

    def answer(**kwargs: Any) -> list[Bucket]:
        if kwargs["bucket_ms"] == window:
            return [Bucket(0, 1.0, n)]
        return [Bucket(i * kwargs["bucket_ms"], 1.0, 1) for i in range(0, window // kwargs["bucket_ms"], 1)]

    client = StubClient(aggregate=answer)
    report = availability_from_datalake(client, source_id="s", kind="t", field="f", start_ms=0, end_ms=window, expected_interval_ms=1000.0, gap_factor=3.0)  # type: ignore[arg-type]
    assert report.provenance.points_used == window // 1000
    assert report.downtime_ms == 0
    assert client.queries == []


@pytest.mark.parametrize("interval", [0.0, -5.0, float("nan"), float("inf")])
def test_availability_buckets_refuse_a_bad_expected_interval(interval: float) -> None:
    with pytest.raises(ReportError, match="finite, positive"):
        reports._availability_from_buckets(  # type: ignore[arg-type]
            StubClient(), source_id="s", kind="t", field="f", start_ms=0, end_ms=1000, expected_interval_ms=interval, gap_factor=3.0, points=1
        )


def test_availability_buckets_refuse_a_window_the_data_lake_cannot_resolve() -> None:
    # 100 days at 1 s: more buckets than the data lake answers, so the bucket is wider than the gap threshold
    with pytest.raises(ReportError, match="narrow the window"):
        reports._availability_from_buckets(  # type: ignore[arg-type]
            StubClient(), source_id="s", kind="t", field="f", start_ms=0, end_ms=100 * 86_400_000, expected_interval_ms=1.0, gap_factor=3.0, points=10**6
        )


def test_state_availability_refuses_a_value_that_is_neither_up_nor_down() -> None:
    client = StubClient({"up": [Point("s", "state", "up", 100, 0.5)]})
    with pytest.raises(ReportError, match="must be 1 \\(up\\) or 0 \\(down\\)"):
        availability_from_states_datalake(client, source_id="s", kind="state", field="up", start_ms=0, end_ms=1000)  # type: ignore[arg-type]


def test_state_availability_refuses_a_negative_lookback_and_an_empty_window() -> None:
    client = StubClient()
    with pytest.raises(ReportError, match="lookback_ms must not be negative"):
        availability_from_states_datalake(client, source_id="s", kind="state", field="up", start_ms=0, end_ms=1000, lookback_ms=-1)  # type: ignore[arg-type]
    with pytest.raises(ReportError, match="end must be after start"):
        availability_from_states_datalake(client, source_id="s", kind="state", field="up", start_ms=5, end_ms=5)  # type: ignore[arg-type]
    assert client.queries == []


def test_state_availability_looks_back_and_never_asks_before_epoch_zero() -> None:
    client = StubClient({"up": [Point("s", "state", "up", 400, 0.0)]})
    report = availability_from_states_datalake(client, source_id="s", kind="state", field="up", start_ms=500, end_ms=1500, lookback_ms=10_000)  # type: ignore[arg-type]
    assert client.queries[0]["start"] == 0
    assert report.downtime_ms == 1000  # the last event before the window said down


def test_oee_and_availability_refuse_an_empty_window() -> None:
    client = StubClient()
    with pytest.raises(ReportError, match="end must be after start"):
        oee_from_datalake(client, source_id="s", start_ms=9, end_ms=9, planned_time_s=1.0, ideal_cycle_time_s=1.0)  # type: ignore[arg-type]
    with pytest.raises(ReportError, match="end must be after start"):
        availability_from_datalake(client, source_id="s", kind="t", field="f", start_ms=9, end_ms=3, expected_interval_ms=1.0, gap_factor=3.0)  # type: ignore[arg-type]
