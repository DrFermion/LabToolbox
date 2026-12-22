# -*- coding: utf-8 -*-
"""Fixed parameters for the fumehood20 LIVE/DEAD counting workflow (2026-12-22 standard).

The workflow combines:
  * 5–100 px threshold components screened by the ASTRA-consulted feature rule;
  * >100 px components counted from a frozen Flash-vision consensus table
    (Option 1 resolved-only; 100–500 px consensus-artifact regions count 1);
  * optional manual-review overrides on >100 px regions;
  * post-hoc outlier trimming (0.4–2.5 × group median or |modified z| > 3.5, >=3 fields kept).
"""
from __future__ import annotations

ORDER = ("3h", "5h", "7h")
TIME_HOURS = {"3h": 3.0, "5h": 5.0, "7h": 7.0}
LAB = {"3h": "3 h", "5h": "5 h", "7h": "7 h"}

# 40× field calibration: Microscope_area_calculation.docx record value (2026-12-20 decision).
AREA_UM2 = 46946.10
DETECTION_DENSITY_FACTOR = 1e8 / AREA_UM2  # detections per cm² per detection

# Thresholding / component sizes
BACKGROUND_OFFSET = 40
SMALL_MIN_PX = 5
SMALL_MAX_PX = 100
BIG_MAX_PX = 500
BIG_ARTIFACT_MAX_PX = 500

# ASTRA second-stage screen (2026-12-22)
ASTRA_CONTRAST_MEAN_MIN = 30.0       # component mean − local 2–3 px ring median
ASTRA_SNR_MEAN_MIN = 5.0             # contrast / max(ring MAD × 1.4826, 3)
ASTRA_CONTRAST_MAX_MIN = 40.0        # component max − local ring median
ASTRA_SOLIDITY_MIN = 0.75            # pixel area / filled convex-hull pixels
ASTRA_ASPECT_MAX = 3.5               # min-area-rectangle long/short side
ASTRA_SNR_MAD_FLOOR = 3.0
ASTRA_ARTIFACT_CONTRAST_MAX = 20.0   # probable background artifact if contrast < 20 ...
ASTRA_ARTIFACT_SNR_MAX = 3.0         # ... AND SNR < 3

HIGH_CONFIDENCE = "high_confidence_candidate"
PROBABLE_ARTIFACT = "probable_background_artifact"
AMBIGUOUS = "ambiguous_review"
SCREEN_CATEGORIES = (HIGH_CONFIDENCE, AMBIGUOUS, PROBABLE_ARTIFACT)

# Vision >100 px consensus (freeze 2026-12-22)
VISION_RUNS = 3
VISION_SUPER = {
    "A": "resolved", "F": "resolved", "E": "dense_aggregate",
    "B": "artifact", "C": "artifact", "D": "artifact", "G": "uncertain",
}
ARTIFACT_BIG_MIN_PX = 100
ARTIFACT_BIG_MAX_PX = 500

# Outlier screen
OUTLIER_RATIO_LOW = 0.4
OUTLIER_RATIO_HIGH = 2.5
OUTLIER_Z_ABS = 3.5
MIN_FIELDS_PER_GROUP = 3

RULE_TEXT = (
    "ASTRA-screened 5–100 px: high-confidence candidate only "
    "(contrast_mean>=30, snr_mean>=5, contrast_max>=40, solidity_px>=0.75, aspect_ratio<=3.5) "
    "+ >100 px Flash-vision consensus primary (Option 1 resolved-only; "
    "100–500 px artifact consensus = 1)"
)
