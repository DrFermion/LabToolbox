# -*- coding: utf-8 -*-
"""Tests for labtoolbox.livedead_visualizer (replay build + live SSE stream)."""
import json
import threading
import time
import urllib.request

import numpy as np
import pytest

tifffile = pytest.importorskip("tifffile")
pytest.importorskip("PIL")

from labtoolbox.livedead_visualizer import builder, live  # noqa: E402
from labtoolbox.livedead_visualizer import pipeline as P  # noqa: E402

H, W = 64, 96


def _channels():
    """Synthetic field: 5 small green dots (4×4 px), 1 big green blob (750 px) with
    2 bright peaks, 3 small red dots → live 5+2 = 7, dead 3."""
    g = np.zeros((H, W, 3), np.uint8)
    r = np.zeros((H, W, 3), np.uint8)
    for k in range(5):
        y, x = 4 + k * 8, 4
        g[y:y + 4, x:x + 4, 1] = 200
    g[30:55, 50:80, 1] = 180          # 25×30 = 750 px > 500
    g[36:38, 58:60, 1] = 255          # peak 1
    g[46:48, 70:72, 1] = 255          # peak 2
    for k in range(3):
        y, x = 4 + k * 8, 40
        r[y:y + 4, x:x + 4, 0] = 190
    return g, r


GP, RP = _channels()
PEAKS = [(59.0, 37.0), (71.0, 47.0)]          # both inside the big blob
EXTRA_PEAKS = [(5.0, 60.0), (5.0, 5.0)]       # outside mask / inside a small dot → ignored


@pytest.fixture
def dataset(tmp_path):
    """Mini dataset: 2 time points × 1 field + counts/summary/coords CSVs."""
    rep = tmp_path / "repeat 1"
    for tok in ("3h", "7h"):
        d = rep / tok
        d.mkdir(parents=True)
        tifffile.imwrite(str(d / "g1.tif"), GP)
        tifffile.imwrite(str(d / "r1.tif"), RP)
    counts = tmp_path / "counts.csv"
    counts.write_text(
        "time,time_h,field,g_image,r_image,live,dead\n"
        "3h,3,1,3h/g1.tif,3h/r1.tif,7,3\n"
        "7h,7,1,7h/g1.tif,7h/r1.tif,7,3\n", encoding="utf-8")
    cg = tmp_path / "coords_g.csv"
    lines = []
    for short in ("3", "7"):
        for x, y in PEAKS + EXTRA_PEAKS:
            lines.append(f"{short}-g1.tif,{x},{y}")
    cg.write_text("\n".join(lines) + "\n", encoding="utf-8")
    cr = tmp_path / "coords_r.csv"
    cr.write_text("", encoding="utf-8")
    return dict(repdir=str(rep), counts_csv=str(counts), coords_g=str(cg), coords_r=str(cr),
                tmp=tmp_path)


def test_channel_objects_counts_regions_and_peaks():
    g, r = _channels()
    gs = P.channel_objects(g[..., 1], PEAKS + EXTRA_PEAKS)
    assert gs["n_small"] == 5 and gs["n_big"] == 1 and gs["n_peak"] == 2
    assert gs["count"] == 7
    rs = P.channel_objects(r[..., 0], [])
    assert rs["count"] == 3 and rs["n_small"] == 3 and rs["n_peak"] == 0


def test_build_data_verifies_counts_and_encodes_images(dataset):
    data = builder.build_data(repdir=dataset["repdir"], counts_csv=dataset["counts_csv"],
                              coords_g=dataset["coords_g"], coords_r=dataset["coords_r"],
                              subtitle="synthetic")
    assert data["meta"]["n_fields"] == 2 and data["meta"]["img_w"] == W
    assert [f["live"] for f in data["fields"]] == [7, 7]
    assert [f["dead"] for f in data["fields"]] == [3, 3]
    f0 = data["fields"][0]
    assert f0["img_g"].startswith("data:image/webp;base64,")
    assert len(f0["mk_live"]) == 7 and len(f0["mk_dead"]) == 3
    # summary computed when no summary CSV: 1 field per time point → SD is None
    tp0 = data["timepoints"][0]
    assert tp0["count"] == 1 and tp0["summary"]["live_mean"] == 7.0
    assert tp0["summary"]["live_sd"] is None
    assert tp0["summary"]["viability_pct_pooled"] == pytest.approx(70.0)


def test_build_replay_writes_self_contained_html(dataset, tmp_path):
    out = tmp_path / "viz"
    res = builder.build_replay(out=str(out), repdir=dataset["repdir"],
                               counts_csv=dataset["counts_csv"],
                               coords_g=dataset["coords_g"], coords_r=dataset["coords_r"])
    html = (out / "index.html").read_text(encoding="utf-8")
    assert "VIABILITY COUNT" in html
    assert "window.__VIZ_LIVE__ = false;" in html
    assert "const DATA = null" not in html
    assert res["total_live"] == 14 and res["total_dead"] == 6
    assert (out / "data.json").is_file() and (out / "README_CN.md").is_file()
    payload = json.loads((out / "data.json").read_text(encoding="utf-8"))
    assert payload["meta"]["n_fields"] == 2


def test_build_refuses_mismatched_counts(dataset, tmp_path):
    bad = tmp_path / "bad_counts.csv"
    bad.write_text("time,time_h,field,g_image,r_image,live,dead\n"
                   "3h,3,1,3h/g1.tif,3h/r1.tif,99,3\n"
                   "7h,7,1,7h/g1.tif,7h/r1.tif,7,3\n", encoding="utf-8")
    with pytest.raises(ValueError, match="verification"):
        builder.build_data(repdir=dataset["repdir"], counts_csv=str(bad),
                           coords_g=dataset["coords_g"], coords_r=dataset["coords_r"])


def test_live_html_flag():
    html = live.render_live_html()
    assert "window.__VIZ_LIVE__ = true;" in html
    assert "const DATA = null" in html


def _read_sse(url, out, ready):
    with urllib.request.urlopen(url, timeout=30) as resp:
        ready.set()
        for raw in resp:
            line = raw.decode("utf-8", "replace").strip()
            if line.startswith("data:"):
                out.append(json.loads(line[5:].strip()))


def test_live_session_streams_real_field_results(dataset):
    sess = live.LiveSession(dataset["repdir"], counts_csv=dataset["counts_csv"],
                            coords_g=dataset["coords_g"], coords_r=dataset["coords_r"],
                            pace=0.0, wait_for_client=True, client_timeout=15).start()
    events, ready = [], threading.Event()
    th = threading.Thread(target=_read_sse, args=(sess.url + "events", events, ready), daemon=True)
    th.start()
    try:
        assert ready.wait(10)
        assert sess.wait(30), "live run did not finish"
        assert sess.error is None
        time.sleep(0.3)
    finally:
        sess.stop()
        th.join(5)
    types = [e["type"] for e in events]
    assert types[0] == "hello" and types[-1] == "done"
    assert "summary" in types

    hello = events[0]
    assert hello["meta"]["n_fields"] == 2
    assert [f["field"] for f in hello["fields"]] == [1, 1]

    stages = [e for e in events if e["type"] == "stage"]
    assert {s["stage"] for s in stages} >= {"read", "threshold", "label", "peaks", "encode"}

    flds = [e for e in events if e["type"] == "field"]
    assert len(flds) == 2
    assert [f["field"]["live"] for f in flds] == [7, 7]
    assert [f["field"]["dead"] for f in flds] == [3, 3]
    f0 = flds[0]["field"]
    assert f0["img_g"].startswith("data:image/webp;base64,")
    assert f0["ms"]["total"] >= 0 and "encode" in f0["ms"]

    summary = [e for e in events if e["type"] == "summary"][0]
    assert len(summary["rows"]) == 2 and summary["rows"][0]["live_mean"] == 7.0
    done = [e for e in events if e["type"] == "done"][0]
    assert done["n_fields"] == 2


def test_cli_visualizer_build_and_help(dataset, tmp_path, capsys):
    from labtoolbox import cli
    with pytest.raises(SystemExit) as exc:
        cli.main(["livedead-visualizer", "--help"])
    assert exc.value.code == 0
    assert "livedead-visualizer" in cli.COMMANDS
    out = tmp_path / "cli_out"
    rc = cli.main(["livedead-visualizer", "--repdir", dataset["repdir"],
                   "--counts-csv", dataset["counts_csv"], "--coords-g", dataset["coords_g"],
                   "--coords-r", dataset["coords_r"], "--out", str(out)])
    assert rc == 0
    assert (out / "index.html").is_file()
