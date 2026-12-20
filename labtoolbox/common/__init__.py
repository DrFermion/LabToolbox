# -*- coding: utf-8 -*-
"""共享工具: 文件 IO, 拟合, 统计, 绘图"""
from importlib import import_module

# Parsing --help and --version must not load a numerical or plotting runtime.
_EXPORTS = {
    "load_table": "io_utils", "save_figure": "io_utils", "ensure_output_dir": "io_utils",
    "fit_curve": "fitting", "model_dict": "fitting",
    "anova_two_way": "stats", "summarize": "stats",
}
__all__ = list(_EXPORTS)


def __getattr__(name):
    if name not in _EXPORTS:
        raise AttributeError(name)
    value = getattr(import_module(f".{_EXPORTS[name]}", __name__), name)
    globals()[name] = value
    return value
