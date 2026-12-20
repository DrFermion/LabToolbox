"""Regression contracts for numerical input and independent observation counts."""
import numpy as np
import pandas as pd
import pytest

from labtoolbox.common.fitting import fit_curve
from labtoolbox.common.stats import anova_two_way
from labtoolbox.growth_curve.growth import GrowthCurveAnalyzer
from labtoolbox.livedead.livedead import LiveDeadAnalyzer


@pytest.mark.parametrize("x,y", [([1, np.nan, 3], [1, 2, 3]), ([1, 2], [0, 1, 2]),
                                 ([], []), ([1, 1, 1], [2, 3, 4]), ([1, 2], [1, np.inf])])
def test_fitting_rejects_malformed_observations(x, y):
    with pytest.raises(ValueError):
        fit_curve(x, y, model_name="Linear")


def test_no_fit_is_a_domain_error_not_a_missing_column():
    sample = GrowthCurveAnalyzer().load_from_lists([0, 1], [0, 1], [1, 1])
    with pytest.raises(ValueError, match="fit"):
        sample.fit_all()


def test_no_finite_log_of_zero_in_either_input_path(tmp_path):
    with pytest.raises(ValueError, match="cfu_ml"):
        GrowthCurveAnalyzer().load_from_lists([0, 1, 2], [0, 1, 2], [1, 0, 2])
    path = tmp_path / "example.csv"
    pd.DataFrame({"time_min": [0, 1, 2], "od600": [0, 1, 2], "cfu_ml": [1, -1, 2]}).to_csv(path)
    with pytest.raises(ValueError, match="cfu_ml"):
        GrowthCurveAnalyzer().load(path)


def test_zero_residual_variance_is_not_tiny_evidence():
    df = pd.DataFrame({"v": [1, 1, 2, 2, 4, 4, 6, 6], "a": list("aaaabbbb"), "b": list("xxyyxxyy")})
    with pytest.raises(ValueError, match="design"):
        anova_two_way(df, "v", "a", "b")


def test_repeated_rows_do_not_inflate_independent_records(tmp_path):
    path = tmp_path / "table.csv"
    df = pd.DataFrame([dict(group=a, time=b, repeat=c, live=7+j+c, dead=5)
                       for a in "ab" for b in (1, 2) for c in (1, 2) for j in (1, 2, 3)])
    df.to_csv(path, index=False)
    an = LiveDeadAnalyzer().load(path)
    assert an.anova()["model"].df_resid == 4
    summary = an.summary()
    assert summary["n_repeats"].tolist() == [2] * 4
    assert summary["n"].tolist() == [6] * 4
    assert summary.viability_pct.iloc[0] == pytest.approx(100 * 63 / 93)


def test_unusable_tabular_inputs_cannot_be_plotted(tmp_path):
    frame = tmp_path / "invalid.csv"
    pd.DataFrame({"live": [1, np.inf], "dead": [3, 4]}).to_csv(frame, index=False)
    with pytest.raises(ValueError):
        LiveDeadAnalyzer().load(frame)

@pytest.mark.parametrize("guess", [[np.nan, 0], [1, 2, 3], [[1, 2]]])
def test_invalid_start_is_not_a_failed_fit(guess):
    with pytest.raises(ValueError, match="p0"):
        fit_curve([1, 2, 3, 4], [1, 2, 3, 4], "Linear", p0=guess)


def test_nonfinite_initial_prediction_skips_that_model_only():
    x = [1, 2, 3, 4000]
    y = [1, 1.5, 2, 4]
    assert fit_curve(x, y, "Exponential") == (None, None, None)
    result = GrowthCurveAnalyzer().load_from_lists(x, y, [1] * 4).fit_all(("Exponential", "Linear"))
    assert list(result.model) == ["Linear"]
