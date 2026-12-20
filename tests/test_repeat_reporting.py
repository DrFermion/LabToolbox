"""Checks on synthetic, previously aggregated response values only."""
from math import inf, isnan, nan

import pandas as pd
import pytest

from scripts import analyze_650_batch2 as batch
from scripts import build_650_data_report as data
from scripts import build_650_repeat3_report as focus
from scripts import build_650_summary_report as summary


@pytest.mark.parametrize('values, expected', [
    ([], 'no data'), ([nan], 'no data'), ([0.0, nan], 'single'),
    ([7, nan], 'single'), ([0, 0], 'neutral present'),
    ([5, 12], 'neutral present'), ([-5, -5.1], 'neutral present'),
    ([1, 12, 13], 'neutral present'), ([-8, 2, 12], 'opposite'),
    ([5.001, 9, nan], 'consistent'), ([-6, -8], 'consistent'),
])
@pytest.mark.parametrize('report', [data, focus, summary])
def test_one_rule_for_prose_and_tables(report, values, expected):
    assert report.repeat_summary(values).direction == expected


def test_only_valid_repeats_contribute_to_mean_and_sample_sd():
    result = data.repeat_summary([nan, 6, 8])
    assert result.n == 2 and result.mean == 7
    assert result.sd == pytest.approx(2 ** .5)
    assert isnan(data.repeat_summary([1]).sd)
    assert isnan(data.repeat_summary([]).mean)
    with pytest.raises(ValueError):
        data.repeat_summary([inf, 7])


def test_repeated_label_or_source_is_not_replication(tmp_path):
    for module in (summary, data, focus):
        with pytest.raises(ValueError):
            module.repeat_dirs(['first=a', 'first=b'])
        with pytest.raises(ValueError):
            module.repeat_dirs(['first=a', 'second=./a'])
        with pytest.raises(ValueError):
            module.repeat_dirs(['repeat 1=a', 'repeat1=b'])
        assert list(module.repeat_dirs(['first=a', 'second=b'])) == ['first', 'second']


def test_missing_channel_is_not_a_measured_zero(tmp_path):
    folder = tmp_path / 'E.coli'
    folder.mkdir()
    (folder / 'livedead_raw_counts.csv').write_text(
        'repeat,time,area,num,live,dead\nR,3h,c,1,,7\nR,3h,1,1,0,7\n', encoding='utf-8')
    for module, organism in ((summary, 'E. coli'), (data, 'E. coli'), (focus, 'E.coli')):
        fields = module.load_counts(tmp_path, organism)
        assert fields.total.tolist() == [7] and fields.area.tolist() == ['1']


def test_a_duplicate_condition_or_missing_run_column_cannot_be_silently_read():
    table = pd.DataFrame([{'species': 'sample', 'time': '3h', 'area': '1',
                           'r1_AA%': 9, 'r1_AAlive%': 10}])
    data.validate_table(table, ['r1'])
    with pytest.raises(ValueError):
        data.validate_table(pd.concat([table, table]), ['r1'])
    with pytest.raises(ValueError):
        data.validate_table(table, ['r1', 'r2'])


def test_cross_batch_table_does_not_count_the_shared_session_even_when_masks_differ(tmp_path, monkeypatch):
    monkeypatch.setattr(batch, 'DS_A', str(tmp_path))
    key = dict(species='E. coli', time='3h', area='1')
    pd.DataFrame([dict(key, aa=15, aa_sd=3, n_aa=3)]).to_csv(
        tmp_path / '650nm_livedead_perrepeat_aa.csv', index=False)
    pd.DataFrame([dict(key, n=3, total_cm2=1., total_cm2_sd=.1)]).to_csv(
        tmp_path / '650nm_livedead_combined_summary.csv', index=False)
    b = pd.DataFrame([dict(key, r1_AA=80, r2_AA=-10, AA_mean=35,
                           AA_sd_across_repeats=42, n_repeats=2)])
    comparison = batch.batch_compare(b)
    row = comparison[comparison.batchA_AA.notna()].iloc[0]
    assert row.same_sign == 'opposite' and row.batchB_AA == -10
    assert row.batchB_AA_n == 1 and isnan(row.batchB_AA_sd)
    b.loc[0, 'r2_AA'] = nan
    row = batch.batch_compare(b).query('area == "1"').iloc[0]
    assert row.same_sign == '' and isnan(row.batchB_AA) and row.batchB_AA_n == 0
    b.loc[0, 'r2_AA'] = 0
    assert batch.batch_compare(b).query('area == "1"').iloc[0].same_sign == 'neutral'


def test_undefined_control_is_not_a_finite_contrast():
    condition = pd.DataFrame([
        dict(species='E. coli', time='3h', area=ar, repeat='repeat 2',
             live_mean=n, total_mean=n, total_sd=1.) for ar, n in [('c', 0.), ('1', 10.)]])
    row = batch.aa_table(condition).iloc[0]
    assert row.n_repeats == 0 and row.signs == 'no data'
    assert isnan(row.AA_mean) and isnan(row.AAlive_mean)


def test_known_batch_b_overlap_is_held_out_of_aggregate_but_still_visible():
    condition = pd.DataFrame([
        dict(species='E. coli', time='3h', area=ar, repeat='repeat ' + k,
             live_mean=n, total_mean=n, total_sd=1.)
        for k, target in [('1', 10.), ('2', 125.)] for ar, n in [('c', 100.), ('1', target)]])
    row = batch.aa_table(condition).iloc[0]
    assert row.r1_AA == 90 and row.r2_AA == -25 and row.AA_mean == -25
    assert row.n_repeats == 1 and row.signs == 'single' and isnan(row.AA_sd_across_repeats)


def test_archive_loaders_do_not_turn_a_missing_channel_into_a_total(tmp_path):
    from scripts import build_650_exclusion_registry as registry
    from scripts import coupon_rotation_650_latin as latin
    from scripts import plot_650_repeat2 as plots
    target = tmp_path / 'E.coli' / 'livedead_raw_counts.csv'
    target.parent.mkdir()
    target.write_text('repeat,time,area,num,g_image,r_image,live,dead\n'
                      'R,3h,c,1,,r,,7\nR,3h,1,1,g,r,0,7\nR,3h,2,1,g,,7,\n', encoding='utf-8')
    for frame in (registry.load_counts(tmp_path, 'E. coli'), latin.load(tmp_path, 'E. coli'),
                  plots.load_raw(target)):
        assert frame.area.tolist() == ['1'] and frame.total.tolist() == [7]
    # Legacy display of the red-only control is explicit, not a default paired analysis.
    assert plots.load_raw(target, keep_red_only=True).area.tolist() == ['c', '1']


def test_coupon_effect_denominators_and_invalid_residuals():
    from scripts import coupon_rotation_650_latin as latin
    pct, partial = latin.coupon_shares(100., 40., 10.)
    assert pct == pytest.approx(30.) and partial == pytest.approx(75.)
    assert all(isnan(x) for x in latin.coupon_shares(0., 0., 0.))


def test_sensitivity_restores_only_response_screened_values():
    from scripts.repeat_reporting import restore_response
    values = {'one': 30., 'two': 20., 'three': nan, 'four': nan}
    reasons = {'three': 'anti-adhesion outlier', 'four': 'control unavailable'}
    restored = restore_response(values, reasons, {'three': -130., 'four': 400.})
    assert restored.n == 3 and restored.direction == 'opposite'
    assert restored.mean == pytest.approx(-80 / 3)
    assert isnan(values['three'])
    with pytest.raises(ValueError):
        restore_response(values, reasons, {})


def test_positive_change_and_positive_reduction_have_opposite_meanings():
    from scripts.plot_515_singlegreen import contrasts
    result = contrasts({'mean_control': 100, 'mean_LIPSS': 160, 'mean_Nanopillar': 50})
    assert result['change_LIPSS_pct'] == pytest.approx(60)
    assert result['change_Nanopillar_pct'] == pytest.approx(-50)
    assert result['antiadhesion_Nanopillar_pct'] == pytest.approx(50)
    assert 'reduction_Nanopillar_pct' not in result
    assert all(isnan(x) for x in contrasts({'mean_control': 0, 'mean_LIPSS': 2,
                                             'mean_Nanopillar': 4}).values())
