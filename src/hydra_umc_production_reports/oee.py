# =============================================================================
# HYDRA-UMC-PRODUCTION-REPORTS - src/hydra_umc_production_reports/oee.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0 - see LICENSE
# =============================================================================
"""Real OEE (Overall Equipment Effectiveness) calculation - the standard
industrial formula (Availability x Performance x Quality), not a
placeholder metric. See ``from_production_events`` in this module for
how this project's own v0 "production event" telemetry convention feeds
it from real HYDRA-UMC-DATALAKE history.
"""
from __future__ import annotations

import hashlib
from dataclasses import dataclass

from .provenance import Provenance
from hydra_umc_production_reports.finite import is_finite

# Bumped only if the OEE formula itself changes - a report's own
# `formula_version` field lets a caller tell "this CSV/PDF came from the
# same math as that one" apart from "the plant changed how OEE is
# computed between these two exports" (see the diagnosis notes).
FORMULA_VERSION = "oee-v1"


class OEEError(ValueError):
    """Raised for a real, honest reason a report can't be computed - a
    caller with zero completed cycles, or a caller time-budget of zero -
    rather than silently returning a misleading 0% or 100%."""


@dataclass(frozen=True)
class ProductionEvent:
    """One real production cycle: did it produce a good part, and how
    long did it take. This project's own v0 convention for what a
    "production event" telemetry sample looks like in
    HYDRA-UMC-DATALAKE - see datalake_client.py / from_datalake() for how
    it's read back from real stored history."""

    timestamp_ms: int
    good: bool
    cycle_time_s: float


@dataclass(frozen=True)
class OEEReport:
    availability: float  # 0.0-1.0: Operating Time / Planned Production Time
    performance: float  # 0.0-1.0 (clamped): (Ideal Cycle Time x Total Count) / Operating Time
    quality: float  # 0.0-1.0: Good Count / Total Count
    oee: float  # availability * performance * quality
    total_count: int
    good_count: int
    operating_time_s: float
    formula_version: str
    input_fingerprint: str
    # defaults to 0 for compute_oee's own direct callers, which
    # have no concept of an "unmatched" reading at all - real meaning
    # only once a caller (oee_from_datalake(), see reports.py) actually
    # tracks incomplete cycles it had to drop and attaches the real
    # count via dataclasses.replace(). See that function's own docstring
    # for exactly what "unmatched" means there.
    unmatched_count: int = 0
    # Where the numbers came from (see provenance.py); None for a direct
    # compute_oee() call, which has no source or window of its own.
    provenance: Provenance | None = None
    # True when the events add up to more operating time than the planned
    # time (overlapping cycles, several stations under one source id, cycles
    # that began before the window): availability is then clamped to 100%
    # and the product understates the real figure, so the numbers cannot be
    # taken at face value.
    inconsistent_input: bool = False
    # "events": built from every production event (paired one by one). "aggregate": built from the totals the data lake adds up
    # (count, good parts and cycle time of the window) because the window holds too many events to bring in; the numbers are the
    # same sums, but the cycles cannot be paired, so `unmatched_count` is the difference between the two counts.
    method: str = "events"


def _fingerprint_events(events: list[ProductionEvent]) -> str:
    """A real, deterministic fingerprint of the exact production events
    that produced this report - same events (any order, also when several
    share a timestamp) -> same fingerprint; any real difference in the
    input -> a different one. Not a security hash, just traceability."""
    ordered = sorted(events, key=lambda e: (e.timestamp_ms, int(e.good), e.cycle_time_s))
    canonical = "\n".join(f"{e.timestamp_ms}|{int(e.good)}|{e.cycle_time_s!r}" for e in ordered)
    return hashlib.sha256(canonical.encode("utf-8")).hexdigest()


def compute_oee(
    events: list[ProductionEvent],
    *,
    planned_time_s: float,
    ideal_cycle_time_s: float,
) -> OEEReport:
    """Computes a real OEE report from a real list of production events.

    - Availability = sum(actual cycle times) / planned_time_s - the
      fraction of the planned window actually spent producing (the rest
      being real downtime, whatever its cause).
    - Performance = (ideal_cycle_time_s * total_count) / operating_time_s,
      clamped to [0, 1] - a real cycle can run faster than "ideal" due to
      measurement noise or a conservative ideal figure; clamping avoids
      reporting performance above 100%, which would be misleading even
      if arithmetically "correct".
    - Quality = good_count / total_count.
    - OEE = Availability x Performance x Quality (the real, standard
      industrial formula - not re-derived or approximated).

    Raises OEEError for real, unrepresentable inputs (no events,
    non-positive planned time) rather than returning a misleading number.
    """
    if not events:
        raise OEEError("cannot compute OEE from zero production events")
    # `<= 0` lets NaN through (every comparison with NaN is false) and
    # accepts infinity, which would turn the report into NaN or 0%.
    if not is_finite(planned_time_s) or planned_time_s <= 0:
        raise OEEError("planned_time_s must be a finite, positive number")
    if not is_finite(ideal_cycle_time_s) or ideal_cycle_time_s <= 0:
        raise OEEError("ideal_cycle_time_s must be a finite, positive number")
    # `sum(e.cycle_time_s for e in events)` below accepted any
    # float, including negative or non-finite (NaN/inf) values, with no
    # per-event check. A single bad event (a real clock-skew/sensor
    # error, or NaN/Infinity smuggled through a loosely-typed loader)
    # could make operating_time_s itself negative or non-finite -
    # availability (operating_time_s / planned_time_s) is never clamped
    # on its LOWER bound, so this produced a "valid-looking" OEEReport
    # with a nonsensical negative or non-finite availability instead of
    # the honest OEEError this function already raises for every other
    # unrepresentable input.
    for event in events:
        cycle_time = event.cycle_time_s
        if isinstance(cycle_time, bool) or not isinstance(cycle_time, (int, float)) or not is_finite(cycle_time) or cycle_time < 0:
            raise OEEError(f"cycle_time_s must be a finite, non-negative number, got {cycle_time!r}")

    total_count = len(events)
    good_count = sum(1 for e in events if e.good)
    operating_time_s = sum(e.cycle_time_s for e in events)

    availability = min(operating_time_s / planned_time_s, 1.0)
    performance = 0.0
    if operating_time_s > 0:
        performance = min((ideal_cycle_time_s * total_count) / operating_time_s, 1.0)
    quality = good_count / total_count

    return OEEReport(
        availability=availability,
        performance=performance,
        quality=quality,
        oee=availability * performance * quality,
        total_count=total_count,
        good_count=good_count,
        operating_time_s=operating_time_s,
        formula_version=FORMULA_VERSION,
        input_fingerprint=_fingerprint_events(events),
        inconsistent_input=operating_time_s > planned_time_s,
    )


def compute_oee_from_totals(
    *,
    total_count: int,
    good_count: int,
    operating_time_s: float,
    planned_time_s: float,
    ideal_cycle_time_s: float,
) -> OEEReport:
    """The same OEE as `compute_oee`, from the totals of a window (what GET /aggregate of the data lake adds up) instead of its events.

    The fingerprint covers the totals and the inputs, so two reports of the same totals have the same one."""
    if isinstance(total_count, bool) or not isinstance(total_count, int) or total_count <= 0:
        raise OEEError("cannot compute OEE from zero production events")
    if isinstance(good_count, bool) or not isinstance(good_count, int) or not 0 <= good_count <= total_count:
        raise OEEError("good_count must be between 0 and the total count")
    if not is_finite(planned_time_s) or planned_time_s <= 0:
        raise OEEError("planned_time_s must be a finite, positive number")
    if not is_finite(ideal_cycle_time_s) or ideal_cycle_time_s <= 0:
        raise OEEError("ideal_cycle_time_s must be a finite, positive number")
    if not is_finite(operating_time_s) or operating_time_s < 0:
        raise OEEError(f"operating_time_s must be a finite, non-negative number, got {operating_time_s!r}")
    availability = min(operating_time_s / planned_time_s, 1.0)
    performance = min((ideal_cycle_time_s * total_count) / operating_time_s, 1.0) if operating_time_s > 0 else 0.0
    quality = good_count / total_count
    canonical = f"totals|{total_count}|{good_count}|{operating_time_s!r}"
    return OEEReport(
        availability=availability,
        performance=performance,
        quality=quality,
        oee=availability * performance * quality,
        total_count=total_count,
        good_count=good_count,
        operating_time_s=operating_time_s,
        formula_version=FORMULA_VERSION,
        input_fingerprint=hashlib.sha256(canonical.encode("utf-8")).hexdigest(),
        inconsistent_input=operating_time_s > planned_time_s,
        method="aggregate",
    )
