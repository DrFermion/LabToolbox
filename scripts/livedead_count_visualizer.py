#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Backward-compatible wrapper for the old command line:

    python scripts/livedead_count_visualizer.py --repdir <repeat 1> ...

The implementation now lives in the ``labtoolbox.livedead_visualizer`` package and is
reachable as ``labtoolbox livedead-visualizer ...`` (build = replay HTML; add ``--live``
for the real-time mode).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from labtoolbox.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["livedead-visualizer"] + sys.argv[1:]))
