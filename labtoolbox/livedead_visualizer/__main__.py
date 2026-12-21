# -*- coding: utf-8 -*-
"""python -m labtoolbox.livedead_visualizer [args]  →  labtoolbox livedead-visualizer [args]"""
import sys

from labtoolbox.cli import main

if __name__ == "__main__":
    raise SystemExit(main(["livedead-visualizer"] + sys.argv[1:]))
