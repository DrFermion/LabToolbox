# -*- coding: utf-8 -*-
"""fumehood20 — ASTRA-screened 5–100 px + >100 px vision AI LIVE/DEAD workflow.

Pipeline
--------
1. :func:`screen_repeat` / :func:`screen_dataset` — threshold (mode + 40) components,
   per-component local-ring features and the ASTRA three-way screen (5–100 px).
2. :func:`count_repeat` — count high-confidence 5–100 px components; look up >100 px
   components in the frozen vision annotation table (100–500 px artifact = 1).
3. :func:`apply_manual_overrides` — integrate manual click counts for reviewed >100 px
   regions while keeping untouched regions/fields as automated.
4. :func:`detect_outliers` + :func:`build_combined_report` — post-hoc outlier trimming
   and the combined repeat 1 + repeat 2 report (CSV + figures + markdown/docx/pdf).

CLI: ``labtoolbox fumehood20 {screen,count,manual,report} ...``
"""
from .constants import (
    AMBIGUOUS, AREA_UM2, ASTRA_ASPECT_MAX, ASTRA_ARTIFACT_CONTRAST_MAX,
    ASTRA_ARTIFACT_SNR_MAX, ASTRA_CONTRAST_MAX_MIN, ASTRA_CONTRAST_MEAN_MIN,
    ASTRA_SNR_MEAN_MIN, ASTRA_SOLIDITY_MIN, BACKGROUND_OFFSET, BIG_MAX_PX,
    DETECTION_DENSITY_FACTOR, HIGH_CONFIDENCE, LAB, ORDER, PROBABLE_ARTIFACT,
    RULE_TEXT, SCREEN_CATEGORIES, SMALL_MAX_PX, SMALL_MIN_PX,
)
from .imageio import discover_fields, field_pairs, read_channel, repeat_key_from_dir
from .screening import (
    classify_screening, component_features, screen_dataset, screen_repeat,
    screening_summary, write_screening_outputs,
)
from .vision import (
    annotation_map, apply_artifact_rule, consensus_from_votes, load_annotations,
)
from .counts import (
    count_repeat, load_features, summarize_counts, write_count_outputs,
)
from .manual import (
    apply_manual_overrides, load_manual_annotations, write_manual_outputs,
)
from .outliers import (
    detect_outliers, equal_weight_average, load_exclusions, summarize_conditions,
    untrimmed_summary, welch_tests,
)
from .report import build_combined_report

__all__ = [
    "AREA_UM2", "DETECTION_DENSITY_FACTOR", "ORDER", "LAB",
    "BACKGROUND_OFFSET", "SMALL_MIN_PX", "SMALL_MAX_PX", "BIG_MAX_PX", "RULE_TEXT",
    "HIGH_CONFIDENCE", "PROBABLE_ARTIFACT", "AMBIGUOUS", "SCREEN_CATEGORIES",
    "ASTRA_CONTRAST_MEAN_MIN", "ASTRA_SNR_MEAN_MIN", "ASTRA_CONTRAST_MAX_MIN",
    "ASTRA_SOLIDITY_MIN", "ASTRA_ASPECT_MAX", "ASTRA_ARTIFACT_CONTRAST_MAX",
    "ASTRA_ARTIFACT_SNR_MAX",
    "read_channel", "discover_fields", "field_pairs", "repeat_key_from_dir",
    "component_features", "classify_screening", "screen_repeat", "screen_dataset",
    "screening_summary", "write_screening_outputs",
    "consensus_from_votes", "apply_artifact_rule", "load_annotations", "annotation_map",
    "load_features", "count_repeat", "summarize_counts", "write_count_outputs",
    "load_manual_annotations", "apply_manual_overrides", "write_manual_outputs",
    "load_exclusions", "detect_outliers", "summarize_conditions",
    "untrimmed_summary", "equal_weight_average", "welch_tests",
    "build_combined_report",
]
