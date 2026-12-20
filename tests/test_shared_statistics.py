"""Regression tests for the shared table layer; all values are synthetic."""
import numpy as np
import pandas as pd
import pytest

from labtoolbox.common import anova_two_way, load_table, summarize
from labtoolbox.livedead.livedead import LiveDeadAnalyzer


def test_summary_counts_only_finite_observations_and_keeps_group_names():
    df = pd.DataFrame({"site": ["A", "A", "A", "B"], "value": [1, np.nan, 3, 7]})
    out = summarize(df, "value", "site").set_index("site")
    assert out.loc["A", "n"] == 2
    assert out.loc["A", "sem"] == pytest.approx(1)
    assert pd.isna(out.loc["B", "sd"])
    assert df["value"].isna().sum() == 1


@pytest.mark.parametrize("bad,log", [(0, True), (-1, True), (np.inf, False)])
def test_invalid_transforms_fail_loudly(bad, log):
    with pytest.raises(ValueError):
        summarize(pd.DataFrame({"v": [1, bad]}), "v", log10=log)


def test_excel_default_reads_one_sheet_and_explicit_name_is_honoured(tmp_path, monkeypatch):
    path = tmp_path / "记录.xlsx"
    with pd.ExcelWriter(path, engine="openpyxl") as book:
        for name, v in [("A", 10), ("量表", 20)]:
            pd.DataFrame({"x": [v]}).to_excel(book, sheet_name=name, index=False)
    read_excel = pd.read_excel
    seen = []

    def reader(*args, **kwargs):
        seen.append(kwargs.get("sheet_name", 0))
        return read_excel(*args, **kwargs)

    monkeypatch.setattr(pd, "read_excel", reader)
    assert load_table(path).at[0, "x"] == 10
    assert load_table(path, "量表").at[0, "x"] == 20
    assert seen == [0, "量表"]


def _table():
    return pd.DataFrame({"signal (%)": [2, 3, 6, 7, 5, 7, 9, 13],
                         "C": ["A"] * 4 + ["B"] * 4,
                         "scan id": [1, 1, 2, 2] * 2})


def test_factor_names_are_data_not_formula_code():
    df = _table()
    res = anova_two_way(df, "signal (%)", "C", "scan id")
    assert res["model"].df_resid == 4
    assert {"C(C)", "C(scan id)", "C(C):C(scan id)"} <= set(res["table"].index)
    assert np.isfinite([res[k] for k in ("factor1_p", "factor2_p", "interaction_p")]).all()


def test_type_three_main_effects_are_invariant_to_reference_level():
    df = _table().set_axis(["score", "group", "slot"], axis=1)
    flipped = df.assign(slot=3 - df.slot)

    def p(frame):
        return anova_two_way(frame, "score", "group", "slot")["factor1_p"]

    assert p(df) == pytest.approx(p(flipped))


@pytest.mark.parametrize("rows", [[0, 2, 4, 6], [0, 1, 2, 3, 4, 5]])
def test_inestimable_factorials_do_not_return_fabricated_p_values(rows):
    df = _table().iloc[rows].set_axis(["value", "group", "time"], axis=1)
    with pytest.raises(ValueError, match="design"):
        anova_two_way(df, "value", "group", "time")


def test_underscores_do_not_merge_distinct_rows_and_missing_effect_is_visible(tmp_path):
    path = tmp_path / "records.csv"
    df = pd.DataFrame({"group": ["a_b", "a", "a"], "time": ["c", "b_c", "b_c"],
                       "live": [1, 2, 3], "dead": [2, 2, 3]})
    df.to_csv(path, index=False)
    analyzer = LiveDeadAnalyzer().load(path)
    out = analyzer.summary()
    assert set(zip(out["group"], out["time"])) == {("a_b", "c"), ("a", "b_c")}
    assert out.loc[out["time"] == "b_c", "viability_pct"].item() == 50
    report = analyzer.report(tmp_path)
    assert report["anova"] is None and report["anova_csv"] is None
    assert "design" in report["anova_error"]
