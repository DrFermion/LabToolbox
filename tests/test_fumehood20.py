# -*- coding: utf-8 -*-
"""Synthetic regression tests for the fumehood20 ASTRA-screened workflow module."""
from __future__ import annotations

import json
import os

import numpy as np
import pandas as pd
import pytest
import tifffile
from scipy import ndimage as ndi

from labtoolbox import fumehood20 as fh


def _disk_image(path, center=(80, 90), radius=3.4, value=220, size=(180, 180)):
    yy, xx = np.ogrid[:size[0], :size[1]]
    img = np.zeros(size, np.uint8)
    img[(xx - center[1]) ** 2 + (yy - center[0]) ** 2 <= radius ** 2] = value
    tifffile.imwrite(path, img)
    return img


def _artifact_small_image(path, size=(180, 180), ring=35, core=42):
    img = np.zeros(size, np.uint8)
    img[70:81, 70:81] = ring
    img[73:79, 73:79] = core
    tifffile.imwrite(path, img)
    return img


def _rectangle_image(path, rect=(20, 20, 32, 32), value=220, size=(180, 180)):
    img = np.zeros(size, np.uint8)
    y0, x0, y1, x1 = rect
    img[y0:y1, x0:x1] = value
    tifffile.imwrite(path, img)
    return img


def test_consensus_from_votes_and_artifact_rule():
    r = fh.consensus_from_votes([
        dict(status="ok", **{"class": "A"}, resolved_count=4),
        dict(status="ok", **{"class": "F"}, resolved_count=5),
        dict(status="ok", **{"class": "C"}, resolved_count=0),
    ])
    assert r["consensus_superclass"] == "resolved"
    assert r["resolved_count_final"] == 5  # median of A/F support: median(4,5)=4.5 -> half-up 5
    assert r["option2_contribution"] == 5
    assert r["option3_contribution"] == 0

    r2 = fh.consensus_from_votes([
        dict(status="ok", **{"class": "C"}, resolved_count=0),
        dict(status="ok", **{"class": "C"}, resolved_count=0),
        dict(status="ok", **{"class": "E"}, resolved_count=7),
    ])
    assert r2["consensus_superclass"] == "artifact"
    assert r2["resolved_count_final"] == 0

    ann = pd.DataFrame([
        dict(repeat="repeat1", time="3h", field=1, channel="g", label=1, area_px=300,
             consensus_superclass="artifact", primary_contribution=0),
        dict(repeat="repeat1", time="3h", field=1, channel="g", label=2, area_px=600,
             consensus_superclass="artifact", primary_contribution=0),
        dict(repeat="repeat1", time="3h", field=1, channel="g", label=3, area_px=80,
             consensus_superclass="artifact", primary_contribution=0),
        dict(repeat="repeat1", time="3h", field=1, channel="g", label=4, area_px=400,
             consensus_superclass="resolved", primary_contribution=4),
    ])
    out = fh.apply_artifact_rule(ann)
    assert out.primary_contribution.tolist() == [1, 0, 0, 4]
    assert out.artifact100_500_as_one.tolist() == [1, 0, 0, 0]
    assert out.primary_contribution_before_art_rule.tolist() == [0, 0, 0, 4]
    # already-applied table keeps the recorded "before" values
    out2 = fh.apply_artifact_rule(out)
    assert out2.primary_contribution_before_art_rule.tolist() == [0, 0, 0, 4]
    assert out2.primary_contribution.tolist() == [1, 0, 0, 4]


def test_load_annotations_rejects_duplicates_and_bad_values(tmp_path):
    fn = tmp_path / "ann.csv"
    row = dict(repeat="repeat1", time="3h", field=1, channel="g", label=1, area_px=150,
               consensus_superclass="resolved", primary_contribution=2)
    pd.DataFrame([row]).to_csv(fn, index=False)
    loaded = fh.load_annotations(fn)
    assert len(loaded) == 1 and loaded.area_px.iloc[0] == 150
    pd.DataFrame([row, row]).to_csv(fn, index=False)
    with pytest.raises(ValueError):
        fh.load_annotations(fn)
    bad = dict(row, time="9h")
    pd.DataFrame([bad]).to_csv(fn, index=False)
    with pytest.raises(ValueError):
        fh.load_annotations(fn)


def test_screen_repeat_distinguishes_high_confidence_and_artifact(tmp_path):
    rep = tmp_path / "repeat 1"
    (rep / "3h").mkdir(parents=True)
    _disk_image(rep / "3h" / "g1.tif")
    _artifact_small_image(rep / "3h" / "r1.tif")
    df = fh.screen_repeat(rep)
    assert len(df) == 2
    g = df[df.channel == "g"].iloc[0]
    r = df[df.channel == "r"].iloc[0]
    assert g.screen_category == fh.HIGH_CONFIDENCE
    assert r.screen_category == fh.PROBABLE_ARTIFACT
    assert g.contrast_mean > 30 and g.solidity_px == pytest.approx(1.0, abs=0.05)
    summary = fh.screening_summary(df)
    assert int(summary.total_original_small.sum()) == 2
    res = fh.write_screening_outputs(df, tmp_path / "out")
    assert os.path.isfile(res["features_csv"]) and os.path.isfile(res["summary_csv"])


def test_count_repeat_uses_screen_and_vision_artifact_rule(tmp_path):
    rep = tmp_path / "repeat 1"
    (rep / "3h").mkdir(parents=True)
    # field 1: green small bright disk + 12x12 (>100 px) resolved big square
    yy, xx = np.ogrid[:180, :180]
    g1 = np.zeros((180, 180), np.uint8)
    g1[(xx - 30) ** 2 + (yy - 30) ** 2 <= 3.4 ** 2] = 220
    g1[100:112, 100:112] = 220
    tifffile.imwrite(rep / "3h" / "g1.tif", g1)
    tifffile.imwrite(rep / "3h" / "r1.tif", np.zeros((180, 180), np.uint8))
    # field 2: green 11x11 (121 px) artifact-conensus big square only
    g2 = np.zeros((180, 180), np.uint8)
    g2[40:51, 40:51] = 220
    tifffile.imwrite(rep / "3h" / "g2.tif", g2)
    tifffile.imwrite(rep / "3h" / "r2.tif", np.zeros((180, 180), np.uint8))
    # determine labels/areas from scipy labelling
    def big_info(img, minarea=100):
        th = 40
        lab, n = ndi.label(img >= th, structure=np.ones((3, 3), int))
        areas = np.bincount(lab.ravel(), minlength=n + 1)[1:]
        return [(i + 1, int(areas[i])) for i in range(len(areas)) if areas[i] > minarea]
    (lab1, area1), = big_info(g1)
    (lab2, area2), = big_info(g2)
    ann = pd.DataFrame([
        dict(repeat="repeat1", time="3h", field=1, channel="g", label=lab1, area_px=area1,
             consensus_superclass="resolved", primary_contribution=3),
        dict(repeat="repeat1", time="3h", field=2, channel="g", label=lab2, area_px=area2,
             consensus_superclass="artifact", primary_contribution=0),
    ])
    df = fh.count_repeat(rep, annotations=ann, artifact_rule=True)
    f1 = df[df.field == 1].iloc[0]
    f2 = df[df.field == 2].iloc[0]
    assert f1.g_small_5_100 == 1 and f1.g_big_primary == 3 and f1.live == 4
    assert f2.g_small_5_100 == 0 and f2.g_big_primary == 1 and f2.live == 1
    df_no = fh.count_repeat(rep, annotations=ann, artifact_rule=False)
    assert df_no[df_no.field == 2].iloc[0].g_big_primary == 0
    summ = fh.summarize_counts(df)
    assert summ.iloc[0].n_fields == 2 and summ.iloc[0].total_mean == pytest.approx(2.5)
    out = fh.write_count_outputs(df, tmp_path / "counts")
    assert os.path.isfile(out["raw_csv"]) and os.path.isfile(out["summary_csv"])


def test_manual_overrides_replace_reviewed_regions_only(tmp_path):
    raw = pd.DataFrame([dict(time="7h", field=1, g_small_5_100=10, r_small_5_100=5,
                             g_big_primary=2, r_big_primary=1, live=12, dead=6, total=18)])
    ann = pd.DataFrame([
        dict(repeat="repeat2", time="7h", field=1, channel="g", label=1, area_px=120,
             consensus_superclass="resolved", primary_contribution=2),
        dict(repeat="repeat2", time="7h", field=1, channel="g", label=2, area_px=300,
             consensus_superclass="artifact", primary_contribution=0),
        dict(repeat="repeat2", time="7h", field=1, channel="g", label=3, area_px=250,
             consensus_superclass="resolved", primary_contribution=1),
        dict(repeat="repeat2", time="7h", field=1, channel="r", label=1, area_px=400,
             consensus_superclass="resolved", primary_contribution=1),
    ])
    mdir = tmp_path / "manual"
    mdir.mkdir()
    payload_g = dict(
        field=1, channel="g", reviewed_regions=[1, 2],
        points=[dict(region_label=1, x=1, y=2), dict(region_label=1, x=2, y=2),
                dict(region_label=1, x=3, y=2)])
    (mdir / "repeat2__7h__1__g.json").write_text(json.dumps(payload_g), encoding="utf-8")
    payload_r = dict(field=1, channel="r", reviewed_regions=[1], points=[])
    (mdir / "repeat2__7h__1__r.json").write_text(json.dumps(payload_r), encoding="utf-8")
    adjusted, ov = fh.apply_manual_overrides(raw, ann, mdir, repeat="repeat2", time="7h")
    row = adjusted.iloc[0]
    # g: label1 manual 3 + label2 artifact-as-one 0? label2 is reviewed zero-click => 0 + label3 AI 1 => big=4
    assert row.g_big_primary == 4
    assert row.r_big_primary == 0
    assert row.live == 14 and row.dead == 5 and row.total == 19
    assert row.manual_points == 3
    assert len(ov) == 3 and int(ov.manual_points.sum()) == 3
    # bad manual label raises
    (mdir / "repeat2__7h__1__r.json").write_text(json.dumps(dict(
        field=1, channel="r", reviewed_regions=[99], points=[])), encoding="utf-8")
    with pytest.raises(ValueError):
        fh.apply_manual_overrides(raw, ann, mdir, repeat="repeat2", time="7h")


def test_outlier_screen_keeps_at_least_three_fields_and_prior_exclusions():
    raw = {"repeat 1": pd.DataFrame([
        dict(time="3h", field=1, live=50, dead=50, total=100),
        dict(time="3h", field=2, live=51, dead=50, total=101),
        dict(time="3h", field=3, live=50, dead=51, total=101),
        dict(time="3h", field=4, live=200, dead=200, total=400),
        dict(time="3h", field=5, live=190, dead=190, total=380),
    ]), "repeat 2": pd.DataFrame([
        dict(time="3h", field=1, live=10, dead=10, total=20),
        dict(time="3h", field=2, live=11, dead=10, total=21),
        dict(time="3h", field=3, live=900, dead=900, total=1800),
        dict(time="3h", field=4, live=12, dead=12, total=24),
    ])}
    f = fh.detect_outliers(raw, prior_exclusions={("repeat 2", "3h", 3)})
    inc1 = f[(f.repeat == "repeat 1") & (f.status == "included")]
    assert len(inc1) == 3
    assert f[(f.repeat == "repeat 1") & (f.field == 4)].iloc[0].status.startswith("outlier")
    assert f[(f.repeat == "repeat 1") & (f.field == 5)].iloc[0].status.startswith("outlier")
    st2 = f[(f.repeat == "repeat 2") & (f.field == 3)].iloc[0].status
    assert st2.startswith("prior exclusion")
    assert len(f[(f.repeat == "repeat 2") & (f.status == "included")]) == 3
    # exactly 3 fields -> no removal even if one is extreme
    raw3 = {"repeat 1": raw["repeat 1"].head(3)}
    f3 = fh.detect_outliers(raw3)
    assert (f3.status == "included").all()


def test_report_builder_synthetic(tmp_path):
    raw = {}
    for rep, vals in (("repeat 1", [100, 104, 98, 102]), ("repeat 2", [80, 84, 78, 82])):
        rows = []
        for fld, v in enumerate(vals, 1):
            live = int(v * 0.6)
            dead = v - live
            rows.append(dict(time="3h", field=fld, live=live, dead=dead, total=v,
                             g_small_5_100=live, r_small_5_100=dead,
                             g_big_primary=0, r_big_primary=0))
        raw[rep] = pd.DataFrame(rows)
    for rep in raw:
        extra = [raw[rep].assign(time="5h", field=lambda d: d.field + 10),
                 raw[rep].assign(time="7h", field=lambda d: d.field + 20)]
        raw[rep] = pd.concat([raw[rep]] + extra, ignore_index=True)
    scr = pd.DataFrame([
        dict(repeat="repeat 1", time="3h", field=1, channel="g", total_original_small=10,
             high_confidence_candidate=8, probable_background_artifact=1, ambiguous_review=1),
        dict(repeat="repeat 2", time="3h", field=1, channel="g", total_original_small=10,
             high_confidence_candidate=5, probable_background_artifact=2, ambiguous_review=3),
    ])
    out = fh.build_combined_report(
        {"repeat 1": raw["repeat 1"], "repeat 2": raw["repeat 2"]},
        tmp_path / "report", prefix="synthetic_report", screening_summary=scr,
        write_docx=False)
    assert os.path.isfile(out["markdown"])
    assert len(out["figures"]) == 4
    assert all(os.path.isfile(p) for p in out["figures"].values())
    txt = open(out["markdown"], encoding="utf-8").read()
    assert "ASTRA" in txt and "Repeat 1 + repeat 2 equal-weight average" in txt
    cond = out["condition_summary"]
    assert set(cond.repeat) == {"repeat 1", "repeat 2"}
    assert fh.equal_weight_average(out["fields"]).iloc[0].total_density > 0
