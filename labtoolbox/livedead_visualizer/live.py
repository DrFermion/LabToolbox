# -*- coding: utf-8 -*-
"""LIVE/DEAD counting visualizer — live mode: real processing streamed to the browser.

``LiveSession`` starts a tiny local HTTP server on 127.0.0.1 and a worker thread
that walks the dataset field by field, doing the real work (read TIFF → threshold →
8-connected labelling → Find-Maxima peaks → encode display image) and pushing JSON
events (hello / stage / field / summary / done) over Server-Sent Events.
The same HTML page as the replay build (``window.__VIZ_LIVE__ = true``) listens on
``/events`` and updates live; no computation happens in the browser.
"""
from __future__ import annotations

import json
import os
import queue
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlsplit

from . import pipeline as P
from .builder import (DEFAULT_NOTES, _exposure_map, _summary_from_csv, load_template,
                      make_meta, resolve_rows, summary_row)


# --------------------------------------------------------------------------- #
def render_live_html(template=None):
    """Template with the LIVE flag on and no embedded DATA."""
    tpl = template if template is not None else load_template()
    if "window.__VIZ_LIVE__ = false;" not in tpl:
        raise RuntimeError("visualizer template is missing the __VIZ_LIVE__ switch")
    tpl = tpl.replace("window.__VIZ_LIVE__ = false;", "window.__VIZ_LIVE__ = true;")
    tpl = tpl.replace("/*__DATA__*/ null", "null")
    return tpl


class EventHub:
    """Append-only event log with fan-out queues (new subscribers get history)."""

    def __init__(self):
        self._lock = threading.Lock()
        self._events = []
        self._subs = []
        self._has_sub = threading.Event()
        self.closed = False

    def publish(self, ev):
        with self._lock:
            if self.closed:
                return
            self._events.append(ev)
            subs = list(self._subs)
        for q in subs:
            q.put(ev)

    def subscribe(self):
        q = queue.Queue()
        with self._lock:
            self._subs.append(q)
            hist = list(self._events)
        for ev in hist:
            q.put(ev)
        self._has_sub.set()
        return q

    def unsubscribe(self, q):
        with self._lock:
            if q in self._subs:
                self._subs.remove(q)

    def wait_for_subscriber(self, timeout):
        return self._has_sub.wait(timeout)

    def close(self):
        with self._lock:
            self.closed = True
            subs = list(self._subs)
        for q in subs:
            q.put(None)

    def count(self):
        with self._lock:
            return len(self._events)


class _Handler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"
    server_version = "LabToolboxViz/1.0"

    def log_message(self, *args):  # silence request logging
        pass

    def _send(self, code, ctype, body):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        try:
            self.wfile.write(body)
        except OSError:
            pass

    def do_GET(self):
        path = urlsplit(self.path).path
        srv = self.server
        if path in ("/", "/index.html"):
            self._send(200, "text/html; charset=utf-8", srv.viz_html)
        elif path == "/events":
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream; charset=utf-8")
            self.send_header("Cache-Control", "no-cache")
            self.send_header("Connection", "keep-alive")
            self.end_headers()
            q = srv.hub.subscribe()
            try:
                while True:
                    try:
                        ev = q.get(timeout=10)
                    except queue.Empty:
                        self.wfile.write(b": keepalive\n\n")
                        self.wfile.flush()
                        continue
                    if ev is None:
                        break
                    blob = json.dumps(ev, ensure_ascii=False, separators=(",", ":"))
                    self.wfile.write(b"data: " + blob.encode("utf-8") + b"\n\n")
                    self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
                pass
            finally:
                srv.hub.unsubscribe(q)
            self.close_connection = True
        elif path == "/status":
            body = json.dumps({"events": srv.hub.count(),
                               "done": bool(srv.session and srv.session.is_done())}).encode()
            self._send(200, "application/json", body)
        else:
            self._send(404, "text/plain; charset=utf-8", b"not found")


class _Server(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = True


# --------------------------------------------------------------------------- #
class LiveSession:
    """One live counting run exposed over HTTP (start() → serve; wait() → done)."""

    def __init__(self, repdir, *, counts_csv=None, summary_csv=None, coords_g=None, coords_r=None,
                 acq_csv=None, minpx=3, maxpx=500, bg_offset=40, prominence=40,
                 g_channel=1, r_channel=0, img_scale=0.75, gamma=0.60,
                 area_um2=46946.10, px_per_um=5.4, title="", subtitle="", notes="",
                 port=0, pace=0.0, wait_for_client=True, client_timeout=60.0):
        self.repdir = os.path.abspath(repdir)
        self.counts_csv = counts_csv
        self.summary_csv = summary_csv
        self.coords_g = coords_g
        self.coords_r = coords_r
        self.acq_csv = acq_csv
        self.minpx = int(minpx)
        self.maxpx = int(maxpx)
        self.bg_offset = int(bg_offset)
        self.prominence = prominence
        self.g_channel = int(g_channel)
        self.r_channel = int(r_channel)
        self.img_scale = float(img_scale)
        self.gamma = float(gamma)
        self.area_um2 = float(area_um2)
        self.px_per_um = float(px_per_um)
        self.title = title
        self.subtitle = subtitle
        self.notes = notes
        self.port = int(port)
        self.pace = float(pace)
        self.wait_for_client = bool(wait_for_client)
        self.client_timeout = float(client_timeout)

        self.hub = EventHub()
        self.rows = []
        self.hello = None
        self._done = threading.Event()
        self._stop = threading.Event()
        self._httpd = None
        self._http_thread = None
        self._work_thread = None
        self.error = None
        self.total_ms = 0

    # -- lifecycle -----------------------------------------------------------
    def start(self):
        self.rows = resolve_rows(self.repdir, self.counts_csv)
        self.row_paths = [(os.path.join(self.repdir, r["g_image"]),
                           os.path.join(self.repdir, r["r_image"])) for r in self.rows]
        g0 = P.read_channel(self.row_paths[0][0], self.g_channel)
        h, w = g0.shape

        tps = []
        for tok in dict.fromkeys(r["tp"] for r in self.rows):
            idxs = [i for i, r in enumerate(self.rows) if r["tp"] == tok]
            tps.append(dict(id=tok, label=P.time_label(tok), start=idxs[0],
                            count=len(idxs), summary={}))
        skel = []
        for i, r in enumerate(self.rows):
            tp = next(t for t in tps if t["id"] == r["tp"])
            skel.append(dict(
                index=i, tp=r["tp"], time_label=P.time_label(r["tp"]), field=r["field"],
                n_in_tp=tp["count"], pos_in_tp=i - tp["start"] + 1,
                live=0, dead=0, total=0, viability=0.0,
                n_small_g=0, n_big_g=0, n_peak_g=0, n_small_r=0, n_big_r=0, n_peak_r=0,
                bg_g=0, th_g=self.bg_offset, bg_r=0, th_r=self.bg_offset,
                exp_g=None, exp_r=None, mk_live=[], mk_dead=[], cl_live=[], cl_dead=[],
            ))
        meta = make_meta(repdir=self.repdir, title=self.title, subtitle=self.subtitle,
                         notes=self.notes, w=w, h=h, img_scale=self.img_scale,
                         px_per_um=self.px_per_um, area_um2=self.area_um2, minpx=self.minpx,
                         maxpx=self.maxpx, bg_offset=self.bg_offset, prominence=self.prominence,
                         n_fields=len(self.rows), counts_csv=self.counts_csv or "")
        self.hello = dict(type="hello", meta=meta, timepoints=tps, fields=skel)

        self._httpd = _Server(("127.0.0.1", self.port), _Handler)
        self._httpd.hub = self.hub
        self._httpd.session = self
        self._httpd.viz_html = render_live_html().encode("utf-8")
        self.port = self._httpd.server_address[1]
        self._http_thread = threading.Thread(
            target=self._httpd.serve_forever, kwargs={"poll_interval": 0.2}, daemon=True)
        self._http_thread.start()
        self._work_thread = threading.Thread(target=self._work, daemon=True)
        self._work_thread.start()
        return self

    @property
    def url(self):
        return f"http://127.0.0.1:{self.port}/"

    def is_done(self):
        return self._done.is_set()

    def wait(self, timeout=None):
        return self._done.wait(timeout)

    def stop(self):
        self._stop.set()
        self.hub.close()
        if self._httpd is not None:
            try:
                self._httpd.shutdown()
                self._httpd.server_close()
            except Exception:  # noqa: BLE001
                pass

    # -- the actual work -----------------------------------------------------
    def _emit(self, ev):
        self.hub.publish(ev)

    def _work(self):
        hub = self.hub
        t_run = time.perf_counter()
        try:
            if self.wait_for_client:
                hub.wait_for_subscriber(self.client_timeout)
            self._emit(self.hello)
            self._run_fields()
            self.total_ms = int((time.perf_counter() - t_run) * 1000)
            self._emit(dict(type="done", n_fields=len(self.rows), total_ms=self.total_ms))
        except Exception as e:  # noqa: BLE001
            self.error = f"{e.__class__.__name__}: {e}"
            self._emit(dict(type="error", message=self.error))
        finally:
            self._done.set()

    def _run_fields(self):
        repdir = self.repdir
        rows = self.rows
        cg = P.read_coords(self.coords_g) if self.coords_g else None
        cr = P.read_coords(self.coords_r) if self.coords_r else None
        if cg is None or cr is None:
            missing = [c for c, v in (("g", cg), ("r", cr)) if v is None]
            self._emit(dict(type="stage", idx=-1, stage="imagej", ms=0))
            from .imagej_maxima import run_imagej_maxima
            got = run_imagej_maxima(repdir, rows, prominence=self.prominence, channels=missing)
            cg = cg if cg is not None else got["g"]
            cr = cr if cr is not None else got["r"]

        acq = _exposure_map(self.acq_csv)
        k = 1e8 / self.area_um2
        for i, r in enumerate(rows):
            if self._stop.is_set():
                return
            tok, num = r["tp"], r["field"]
            t0 = time.perf_counter()
            self._emit(dict(type="stage", idx=i, stage="read", ms=0))
            g_img = P.read_channel(self.row_paths[i][0], self.g_channel)
            r_img = P.read_channel(self.row_paths[i][1], self.r_channel)
            h, w = g_img.shape
            t_read = time.perf_counter()

            self._emit(dict(type="stage", idx=i, stage="threshold", ms=int((t_read - t0) * 1000)))
            g_bg, g_th, g_mask = P.threshold_mask(g_img, self.bg_offset)
            r_bg, r_th, r_mask = P.threshold_mask(r_img, self.bg_offset)
            t_thr = time.perf_counter()

            self._emit(dict(type="stage", idx=i, stage="label", ms=int((t_thr - t0) * 1000)))
            g_lab, g_sz, g_small, g_big = P.label_regions(g_mask, self.minpx, self.maxpx)
            r_lab, r_sz, r_small, r_big = P.label_regions(r_mask, self.minpx, self.maxpx)
            g_mk, g_cl = P.region_markers(g_lab, g_sz, g_small, g_big, g_img.shape)
            r_mk, r_cl = P.region_markers(r_lab, r_sz, r_small, r_big, r_img.shape)
            t_lab = time.perf_counter()

            self._emit(dict(type="stage", idx=i, stage="peaks", ms=int((t_lab - t0) * 1000)))
            g_peaks = P.peak_markers(g_img, g_lab, g_big, P.peaks_lookup(cg, tok, num, "g"))
            r_peaks = P.peak_markers(r_img, r_lab, r_big, P.peaks_lookup(cr, tok, num, "r"))
            live = len(g_mk) + len(g_peaks)
            dead = len(r_mk) + len(r_peaks)
            t_pk = time.perf_counter()

            self._emit(dict(type="stage", idx=i, stage="encode", ms=int((t_pk - t0) * 1000)))
            ow, oh = int(round(w * self.img_scale)), int(round(h * self.img_scale))
            img_g = P.tint_webp_datauri(g_img, "g", ow, oh, self.gamma)
            img_r = P.tint_webp_datauri(r_img, "r", ow, oh, self.gamma)
            t_enc = time.perf_counter()

            total = live + dead
            ms = dict(read=int((t_read - t0) * 1000), threshold=int((t_thr - t_read) * 1000),
                      label=int((t_lab - t_thr) * 1000), peaks=int((t_pk - t_lab) * 1000),
                      encode=int((t_enc - t_pk) * 1000), total=int((t_enc - t0) * 1000))
            field = dict(
                index=i, tp=tok, time_label=P.time_label(tok), field=num,
                n_in_tp=sum(1 for x in rows if x["tp"] == tok),
                pos_in_tp=sum(1 for x in rows[:i + 1] if x["tp"] == tok),
                live=live, dead=dead, total=total,
                viability=(live / total * 100.0) if total else 0.0,
                n_small_g=int(len(g_small)), n_big_g=int(len(g_big)), n_peak_g=len(g_peaks),
                n_small_r=int(len(r_small)), n_big_r=int(len(r_big)), n_peak_r=len(r_peaks),
                bg_g=g_bg, th_g=g_th, bg_r=r_bg, th_r=r_th,
                exp_g=acq.get((tok, str(num), "g")), exp_r=acq.get((tok, str(num), "r")),
                mk_live=g_mk + g_peaks, mk_dead=r_mk + r_peaks,
                cl_live=g_cl, cl_dead=r_cl, img_g=img_g, img_r=img_r, ms=ms,
            )
            self._emit(dict(type="field", idx=i, field=field))

            if self.pace > 0:
                left = self.pace - (time.perf_counter() - t0)
                if left > 0:
                    if self._stop.wait(left):
                        return

        # summary rows (CSV if given, otherwise computed from the counted fields)
        self._emit(dict(type="summary", rows=self._build_summary(k)))

    def _build_summary(self, k_cm2):
        sm_csv = _summary_from_csv(self.summary_csv)
        base = self.hello["timepoints"]
        # fields were pushed through hub; rebuild totals from the field events
        got = {}
        for ev in self.hub._events:  # noqa: SLF001 - same module
            if ev.get("type") == "field":
                got[ev["idx"]] = ev["field"]
        rows_out = []
        for tp in base:
            members = [got[i] for i in range(tp["start"], tp["start"] + tp["count"]) if i in got]
            rows_out.append(sm_csv.get(tp["id"]) or summary_row(members, k_cm2))
        return rows_out


# --------------------------------------------------------------------------- #
def live_run(repdir, *, open_browser=True, **kwargs):
    """Blocking helper: start the live server, open the browser, serve until Ctrl+C."""
    sess = LiveSession(repdir, **kwargs).start()
    print(f"LIVE visualizer: {sess.url}  (Ctrl+C to stop)")
    print(f"  fields: {len(sess.rows)} · waiting for the page to connect ...")
    if open_browser:
        try:
            webbrowser.open(sess.url)
        except Exception:  # noqa: BLE001
            pass
    try:
        sess.wait()
        if sess.error:
            print("❌ live run failed:", sess.error)
        else:
            print(f"✅ live run done in {sess.total_ms} ms — page shows RUN COMPLETE")
        while not sess._stop.is_set():  # noqa: SLF001
            time.sleep(0.3)
    except KeyboardInterrupt:
        print("\nstopped.")
    finally:
        sess.stop()
    return 0
