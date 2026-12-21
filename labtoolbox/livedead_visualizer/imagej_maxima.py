# -*- coding: utf-8 -*-
"""LIVE/DEAD counting-visualizer — ImageJ Find Maxima coordinate helper.

If the caller did not supply peak-coordinate CSVs, the visualizer can run the
ImageJ macro ``livedead_maxima_coords.ijm`` (classic ImageJ 1.54 headless)
over a staged copy of the fields and read the peak list back.
"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile

from .pipeline import read_coords, short_token

MAXIMA_MACRO_NAME = "livedead_maxima_coords.ijm"


def _cc():
    """The LIVE/DEAD cell-counter module knows where ImageJ / the repo live."""
    from ..livedead_cellcounter import cellcounter as cc
    return cc


def maxima_macro_candidates(imagej_dir=None):
    """Candidate paths for livedead_maxima_coords.ijm (repo → bundle → install)."""
    cc = _cc()
    out = []
    env = os.environ.get("LABTOOLBOX_IMAGEJ_DIR", "").strip()
    if env:
        out += [os.path.join(env, "macros", MAXIMA_MACRO_NAME),
                os.path.join(env, "imagej", "macros", MAXIMA_MACRO_NAME),
                os.path.join(env, "scripts", "imagej", MAXIMA_MACRO_NAME)]
    for root in cc._bundle_roots():
        out += [os.path.join(root, "scripts", "imagej", MAXIMA_MACRO_NAME),
                os.path.join(root, "imagej", "macros", MAXIMA_MACRO_NAME)]
    root = cc._REPO_ROOT
    out += [os.path.join(root, "scripts", "imagej", MAXIMA_MACRO_NAME),
            os.path.join(root, "imagej", "macros", MAXIMA_MACRO_NAME),
            os.path.join(root, "vendor", "imagej", "macros", MAXIMA_MACRO_NAME)]
    out.append(os.path.join(sys.prefix, "share", "labtoolbox", "imagej", MAXIMA_MACRO_NAME))
    if imagej_dir:
        out.append(os.path.join(imagej_dir, "macros", MAXIMA_MACRO_NAME))
    out += [os.path.join(c, "macros", MAXIMA_MACRO_NAME) for c in cc.IMAGEJ_CANDIDATES]
    return cc._dedupe(out)


def find_maxima_macro(imagej_dir=None):
    for p in maxima_macro_candidates(imagej_dir):
        if os.path.isfile(p):
            return p
    return None


def maxima_status():
    """{'found','dir','java','jar','macro'} — one-line ImageJ probe."""
    cc = _cc()
    st = cc.find_imagej()
    st["macro"] = find_maxima_macro(st.get("dir"))
    st["found"] = bool(st.get("jar") and st.get("java") and st.get("macro"))
    return st


def _stage_names(fields):
    """Map (field dict) → staged file name `{short}-{ch}{num}.tif`."""
    out = {}
    for f in fields:
        tok = f["tp"]
        num = f["field"]
        short = short_token(tok)
        out[(tok, num)] = (f"{short}-g{num}.tif", f"{short}-r{num}.tif")
    return out


def run_imagej_maxima(repdir, fields, prominence=40, channels=("g", "r"), workdir=None):
    """Run ImageJ Find Maxima for the given fields.

    Returns ``{'g': coords_dict, 'r': coords_dict}`` where each dict maps the
    staged filename (``3-g1.tif``) to ``[(x, y), ...]``.

    The macro's channel filter keys off ``-g`` / ``-r`` in the file name, so the
    files are hard-linked (or copied) into a staging folder with that naming —
    exactly what the clump-split recount scripts do.
    """
    cc = _cc()
    st = cc.find_imagej()
    if not (st.get("jar") and st.get("java")):
        raise FileNotFoundError(
            "ImageJ not found (need ij.jar + java: %s). Provide --coords-g/--coords-r "
            "or set LABTOOLBOX_IMAGEJ_DIR." % (st.get("searched") or [])[:4])
    macro = find_maxima_macro(st.get("dir"))
    if not macro:
        raise FileNotFoundError(
            "ImageJ macro %s not found in %s" % (MAXIMA_MACRO_NAME, maxima_macro_candidates(st.get("dir"))[:5]))

    own_dir = workdir is None
    if workdir is None:
        workdir = tempfile.mkdtemp(prefix="ldviz_")
    os.makedirs(workdir, exist_ok=True)
    stage = os.path.join(workdir, "stage")
    if os.path.isdir(stage):
        shutil.rmtree(stage)
    os.makedirs(stage)

    names = _stage_names(fields)
    for f in fields:
        ng, nr = names[(f["tp"], f["field"])]
        for src_rel, dst in ((f["g_image"], ng), (f["r_image"], nr)):
            src = os.path.join(repdir, src_rel)
            target = os.path.join(stage, dst)
            try:
                os.link(src, target)
            except OSError:
                shutil.copyfile(src, target)

    res = {}
    try:
        for ch in channels:
            out_csv = os.path.join(workdir, f"_maxcoords_{ch}_{int(prominence)}.csv")
            if os.path.exists(out_csv):
                os.unlink(out_csv)
            fd, args_path = tempfile.mkstemp(suffix=".txt", prefix="ldviz_ij_")
            with os.fdopen(fd, "w", encoding="utf-8") as fh:
                fh.write(stage.replace("\\", "/") + "\n")
                fh.write(out_csv.replace("\\", "/") + "\n")
                fh.write(f"{prominence}\n{ch}\n")
            env = dict(os.environ, JAVA_TOOL_OPTIONS="-Dfile.encoding=UTF-8")
            try:
                proc = subprocess.run(
                    [st["java"], "-cp", st["jar"], "ij.ImageJ", "-batch", macro, args_path],
                    env=env, capture_output=True, text=True, encoding="utf-8",
                    errors="replace", timeout=3600)
            finally:
                try:
                    os.unlink(args_path)
                except OSError:
                    pass
            if proc.returncode:
                detail = ((proc.stderr or "") + (proc.stdout or "")).strip()[-400:]
                raise RuntimeError(f"ImageJ Find Maxima failed (exit {proc.returncode}): {detail}")
            res[ch] = read_coords(out_csv)
    finally:
        if own_dir:
            shutil.rmtree(workdir, ignore_errors=True)
    return res
