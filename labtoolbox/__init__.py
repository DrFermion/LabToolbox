# -*- coding: utf-8 -*-
"""实验室工具箱 - 统一入口"""
from importlib import metadata
from pathlib import Path
import re
import sys


def _version():
    if getattr(sys, "frozen", False):
        return (Path(sys._MEIPASS) / "app-version.txt").read_text(encoding="utf-8").strip()
    # A checkout can coexist with a different wheel in the same interpreter.
    project = Path(__file__).resolve().parents[1] / "pyproject.toml"
    if project.is_file():
        match = re.search(r'^version\s*=\s*"([^"]+)"', project.read_text(encoding="utf-8"), re.M)
        if match:
            return match[1]
    try:
        return metadata.version("labtoolbox")
    except metadata.PackageNotFoundError:
        return "unknown"


__version__ = _version()

__all__ = ["__version__"]
