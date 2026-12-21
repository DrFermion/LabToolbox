# -*- coding: utf-8 -*-
"""LIVE/DEAD 计数可视化大屏 — replay build + live (real-time) mode.

* build  : recompute every field's objects from the raw TIFFs (clump-split rule),
           verify against livedead_raw_counts.csv and emit one self-contained
           HTML page (per-object coordinates + tinted images + summary embedded).
* live   : local HTTP server + Server-Sent Events; each field is really processed
           (read → threshold → 8-connected label → Find-Maxima peaks → encode) and
           pushed to the page as it finishes — no computation in the browser.

CLI: ``labtoolbox livedead-visualizer --repdir ... [--live]``
"""
from .builder import (DEFAULT_NOTES, build_data, build_replay, load_template,
                      render_html, summary_row)
from .live import LiveSession, live_run, render_live_html

__all__ = [
    "DEFAULT_NOTES", "build_data", "build_replay", "load_template", "render_html",
    "summary_row", "LiveSession", "live_run", "render_live_html",
]
