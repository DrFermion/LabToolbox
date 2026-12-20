"""Metadata integrity tests. No image data or remote services required."""
from pathlib import Path

import numpy as np
import pandas as pd
import pytest

from labtoolbox.naming import make_parse_fn, plan_to_livedead, read_plan_csv, schema
from labtoolbox.livedead_cellcounter.cellcounter import ImageJEngine, LiveDeadCellCounter


def _row(path, number=1, channel="g", condition="c", **kw):
    return dict(rel_path=path, channel=channel, field_no=number, condition=condition, **kw)


@pytest.mark.parametrize("name", ["../not-in-project.tif", "..\\outside.tif", "C:\\other\\file.tif", "/abs/a.tif", ""])
def test_plan_is_scoped_to_its_selected_folder(tmp_path, name):
    with pytest.raises(ValueError, match="rel_path"):
        plan_to_livedead(pd.DataFrame([_row(name)]), tmp_path)


def test_field_keys_and_paths_must_be_unique(tmp_path):
    first = _row("A/one.tif")
    for other in [_row("A/one.tif", channel="r"), _row("B/another.tif")]:
        with pytest.raises(ValueError, match="Duplicate"):
            plan_to_livedead(pd.DataFrame([first, other]), tmp_path)


def test_named_conditions_do_not_take_reserved_area_numbers(tmp_path):
    rows = [_row(f"{n}.tif", n, condition=c)
            for n, c in enumerate(["paint", "LIPSS", "Nanopillar", "Area 3"], 1)]
    codes = plan_to_livedead(pd.DataFrame(rows), tmp_path)["condition_codes"]
    assert len(set(codes.values())) == 4
    assert codes["LIPSS"] == "1" and codes["Nanopillar"] == "2" and codes["Area 3"] == "3"


def test_ambiguous_basenames_cannot_select_another_mapping(tmp_path):
    rows = [_row("A/same.tif"), _row("B/same.tif", 2, "r")]
    lookup = make_parse_fn(plan_to_livedead(pd.DataFrame(rows), tmp_path))
    assert lookup(tmp_path / "A" / "same.tif") == ("c", "g", 1)
    assert lookup(tmp_path / "B" / "same.tif") == ("c", "r", 2)
    assert lookup("same.tif") is None
    assert lookup(tmp_path / "C" / "same.tif") is None


def test_invalid_index_is_not_truncated_or_upgraded(tmp_path):
    assert schema.coerce_llm_record({"repeat": 1.5, "field_no": 4.1})["field_no"] is None
    assert schema.coerce_llm_record({"repeat": np.inf})["repeat"] is None
    assert schema.coerce_llm_record({"confidence": np.nan})["confidence"] is None
    path = tmp_path / "manifest.csv"
    pd.DataFrame([_row("a.tif", 2.5)]).to_csv(path, index=False)
    with pytest.raises(ValueError, match="field_no"):
        read_plan_csv(path)


def test_matched_zero_is_distinct_from_absent_or_failed_record(tmp_path):
    engine = ImageJEngine(imagej_dir=str(tmp_path))
    engine._cache[str(tmp_path)] = {"1-g1.tif": 0, "1-r1.tif": 3, "1-g2.tif": 5}
    with pytest.raises(ValueError, match="missing"):
        engine.count_live_dead(str(tmp_path / "absent.tif"))
    images = [str(tmp_path / n) for n in ["1-g1.tif", "1-r1.tif", "1-g2.tif"]]
    analyzer = LiveDeadCellCounter(engine=engine)
    table = analyzer.count_all({"repeat 1": {"1h": images}}, verbose=False)
    assert table.loc[table.num == 1, "total"].item() == 3
    assert pd.isna(table.loc[table.num == 2, "total"].item())
    assert analyzer.summarize(table)["n"].item() == 1


def test_unreviewed_duplicate_channel_cannot_overwrite_prior_observation(tmp_path):
    paths = [str(tmp_path / p) for p in ("1-g1.tif", "1_g1.tif")]
    with pytest.raises(ValueError, match="Duplicate"):
        LiveDeadCellCounter(engine=object()).count_all({"repeat 1": {"t": paths}}, verbose=False)


def test_labeled_strata_and_technical_fields_are_not_independent_samples():
    analyzer = LiveDeadCellCounter(engine=object())
    df = pd.DataFrame([dict(repeat=f"{name} | repeat 1", area="c", time="x", num=j,
                            live=v, dead=2, total=v + 2, dead_rate=2 / (v + 2))
                       for name, v in [("Set A", 1), ("Set B", 5)] for j in [1, 2]])
    summary = analyzer.summarize(df)
    assert len(summary) == 2 and sorted(summary["live_mean"]) == [1, 5]
    assert summary["n_repeats"].tolist() == [1, 1]
    one = pd.DataFrame([dict(repeat="repeat 1", area=a, time=t, live=i + j + 1)
                        for a in ["c", "1"] for i, t in enumerate(["x", "y"]) for j in range(4)])
    with pytest.raises(ValueError, match="design"):
        analyzer.anova(one)

@pytest.mark.parametrize("lines", ["", "file,count", "a.tif,bad", "a.tif,-1", "a.tif,2.5",
                                   "a.tif,2\na.tif,3"])
def test_malformed_engine_output_is_never_a_count(tmp_path, lines):
    path = tmp_path / "engine.csv"
    path.write_text("filename,count\n" + lines + "\n", encoding="utf8")
    with pytest.raises(ValueError):
        ImageJEngine._read_counts(path)


def test_pair_lookup_uses_each_files_actual_directory(tmp_path):
    engine = ImageJEngine(imagej_dir=str(tmp_path))
    engine._cache[str(tmp_path / "A")] = {"g.tif": 4, "r.tif": 2}
    engine._cache[str(tmp_path / "B")] = {"r.tif": 7}
    pair = engine.count_live_dead_pair(tmp_path / "A/g.tif", tmp_path / "B/r.tif")
    assert pair == {"green": 4, "red": 7}


def test_repeat_level_design_uses_one_value_per_cell_and_repeat():
    df = pd.DataFrame([dict(repeat=str(k), area=str(a), time=str(t), live=k + a * t + j)
                       for k in (1, 2, 3) for a in (1, 2) for t in (1, 2) for j in (1, 2)])
    result = LiveDeadCellCounter(engine=object()).anova(df, log10=False)
    assert result.loc[result.factor == "Residual", "df"].item() == 8


def test_nonestimable_results_keep_raw_records_and_do_not_mutate_mapping(tmp_path):
    names = [str(tmp_path / n) for n in ("c-g1.tif", "c-r1.tif")]
    mapping = {"keep": {"t": names}, "skip": {}}
    engine = ImageJEngine(imagej_dir=str(tmp_path))
    engine._cache[str(tmp_path)] = {"c-g1.tif": 4, "c-r1.tif": 2}
    out = LiveDeadCellCounter(engine=engine).report(tmp_path, tmp_path, structure=mapping,
                                                   skip_repeats=("skip",))
    assert "skip" in mapping
    assert out["anova"] is None and "design" in out["anova_error"]
    assert pd.isna(out["summary"].live_sd.item())
    assert Path(out["raw_csv"]).is_file() and Path(out["figure"]).is_file()


def test_engine_failure_is_not_plotted_as_a_zero(tmp_path):
    engine = ImageJEngine(imagej_dir=str(tmp_path))
    engine._cache[str(tmp_path)] = {}
    paths = [str(tmp_path / n) for n in ("c-g1.tif", "c-r1.tif")]
    with pytest.raises(ValueError, match="missing"):
        LiveDeadCellCounter(engine=engine).report(tmp_path, tmp_path, structure={"a": {"x": paths}})
    assert not list(tmp_path.glob("*.png"))
