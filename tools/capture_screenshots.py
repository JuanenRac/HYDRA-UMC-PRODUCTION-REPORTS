# =============================================================================
# HYDRA-UMC-PRODUCTION-REPORTS - tools/capture_screenshots.py
# Copyright (C) 2026 JuanenRac (Electro Hobby 3D) <electrohobby3d@gmail.com>
# GPL-3.0-or-later - see LICENSE
#
# Takes the screenshots of the README: the real HTML export of an availability report and of an OEE report, computed by the program from made-up
# events and samples, photographed by a headless Microsoft Edge with a throw-away profile. Nothing is read from a data lake or sent anywhere.
#
#   python tools/capture_screenshots.py [--out DIR]
# =============================================================================
from __future__ import annotations

import argparse
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(HERE / "src"))

from hydra_umc_production_reports import availability, export, oee  # noqa: E402

START = 1_893_484_800_000   # 2030-01-01 08:00 UTC: an invented shift
HOUR = 3_600_000
EDGES = (r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe", r"C:\Program Files\Microsoft\Edge\Application\msedge.exe", "/usr/bin/microsoft-edge", "/usr/bin/chromium")


def pages() -> dict[str, tuple[str, int]]:
    end = START + 8 * HOUR
    stops = [(START + HOUR, START + HOUR + 20 * 60_000), (START + 3 * HOUR + 40 * 60_000, START + 4 * HOUR + 15 * 60_000), (START + 6 * HOUR, START + 6 * HOUR + 8 * 60_000)]
    samples = [t for t in range(START, end + 1, 10_000) if not any(a < t < b for a, b in stops)]
    avail = availability.compute_availability(samples, window_start_ms=START, window_end_ms=end, expected_interval_ms=10_000)
    events = [oee.ProductionEvent(timestamp_ms=START + index * 44_000, good=index % 37 != 0, cycle_time_s=39.0) for index in range(640)]
    result = oee.compute_oee(events, planned_time_s=8 * 3600.0, ideal_cycle_time_s=36.0)
    return {
        "availability": (export.export_availability_html(avail, source_id="example-cell", start_ms=START, end_ms=end), 820),
        "oee": (export.export_oee_html(result, source_id="example-cell", start_ms=START, end_ms=end, planned_time_s=8 * 3600.0, ideal_cycle_time_s=36.0), 900),
    }



def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(HERE / "images" / "screenshots"))
    out = Path(parser.parse_args().out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    edge = next((path for path in EDGES if Path(path).is_file()), shutil.which("msedge") or shutil.which("chromium"))
    if not edge:
        print("SCREENSHOTS=FAIL no Edge or Chromium found")
        return 1
    with tempfile.TemporaryDirectory(prefix="reports-shots-", ignore_cleanup_errors=True) as work:
        for name, (html, height) in pages().items():
            source = Path(work) / f"{name}.html"
            source.write_text(html, encoding="utf-8")
            target = out / f"{name}.png"
            subprocess.run([edge, "--headless", "--disable-gpu", "--hide-scrollbars", f"--user-data-dir={work}/profile", f"--window-size=900,{height}",
                            "--force-device-scale-factor=1", f"--screenshot={target}", source.as_uri()], check=True, timeout=120, capture_output=True)
            for _ in range(100):
                if target.is_file() and target.stat().st_size:
                    break
                __import__("time").sleep(0.2)
            print("wrote", target)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
