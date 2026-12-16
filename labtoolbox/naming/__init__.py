# -*- coding: utf-8 -*-
"""Naming assistant: rules first, optional lightweight AI fallback.

Public API
----------
``plan_folder(folder, use_ai=False)`` -> pandas DataFrame (one row per image)
``plan_to_livedead(plan, folder)``    -> structure + parse_map for the counter
``make_parse_fn(packed)``             -> parse_fn for LiveDeadCellCounter
``write_plan_csv / read_plan_csv``    -> editable plan table round-trip
``load_ai_config / save_ai_config / test_connection`` -> AI settings
"""
from .schema import (canonical_channel, canonical_condition, canonical_species,
                     condition_to_area_code, field_display)
from .rules import parse_path
from .llm import (AIError, config_path, is_configured, load_ai_config, save_ai_config,
                  test_connection)
from .planner import (PLAN_COLUMNS, collect_images, make_parse_fn, plan_folder,
                      plan_summary, plan_to_livedead, read_plan_csv, write_plan_csv)

__all__ = [
    "plan_folder", "plan_summary", "plan_to_livedead", "make_parse_fn",
    "write_plan_csv", "read_plan_csv", "collect_images",
    "parse_path", "canonical_channel", "canonical_condition", "canonical_species",
    "condition_to_area_code", "field_display",
    "AIError", "config_path", "is_configured", "load_ai_config", "save_ai_config",
    "test_connection", "PLAN_COLUMNS",
]
