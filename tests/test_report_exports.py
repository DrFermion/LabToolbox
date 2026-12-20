"""Exercise the report entry points with generated summary tables only."""
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import pytest
from PIL import Image
from docx import Document

from scripts import build_650_data_report, build_650_repeat3_report, build_650_summary_report
from scripts import plot_650_repeat2


def test_zero_treatment_is_not_a_division_by_zero():
    ctrl = np.array([10., 20.])
    zeros = np.zeros(2)
    with np.errstate(all='raise'):
        assert plot_650_repeat2.aa_with_sd(ctrl, zeros) == (100, 0)
        assert np.isnan(plot_650_repeat2.aa_with_sd(zeros, ctrl)).all()


def _write_tables(root, runs):
    by_area = [dict(species=sp, time=t, area=a, n=5, total_cm2=500., viability=50.)
               for sp in ('E. coli', 'S. aureus') for t in ('3h', '5h', '7h', '24h')
               for a in ('c', '1', '2')]
    df = pd.DataFrame(by_area)
    aa = df.loc[df.area != 'c', ['species', 'time', 'area']].copy()
    for label, value in zip(runs, (7., 8., 0.)):
        df.to_csv(root / ('650nm_livedead_' + label.replace(' ', '') + '_summary.csv'), index=False)
        aa[label + '_AA%'] = value
        aa[label + '_AAlive%'] = value
    # A single surviving value cannot be called consistent, even in the focus report.
    aa.loc[aa.index[1], ['repeat 2_AA%', 'repeat 3_AA%']] = np.nan
    aa['repeat 3_AA%'] = aa['repeat 3_AA%'].mask(aa.time == '7h', 11.)
    aa.to_csv(root / '650nm_livedead_perrepeat_aa.csv', index=False)
    df.to_csv(root / '650nm_livedead_combined_summary.csv', index=False)
    for stem in ['repeat1', 'repeat2', 'repeat3', 'combined_r1r2r3']:
        Image.new('RGB', (32, 16)).save(root / f'650nm_livedead_{stem}_AA.png')


@pytest.mark.parametrize('builder', [build_650_data_report, build_650_repeat3_report,
                                     build_650_summary_report])
def test_document_uses_available_run_counts_and_no_private_paths(tmp_path, monkeypatch, builder):
    from datetime import date
    today = date.today()
    labels = ['repeat 1', 'repeat 2', 'repeat 3']
    _write_tables(tmp_path, labels)
    target = tmp_path / 'report.pdf'
    args = ['report', '--figdir', str(tmp_path), '--minpx', '15', '--out', str(target), '--no-pdf']
    if builder is not build_650_repeat3_report:
        for i, label in enumerate(labels):
            args.extend(['--rep', f'{label}={tmp_path / str(i)}'])
    monkeypatch.setattr(sys, 'argv', args)
    builder.main()
    doc = Document(target.with_suffix('.docx'))
    text = '\n'.join(p.text for p in doc.paragraphs)
    checks = [row.cells[-1].text for table in doc.tables for row in table.rows[1:]
              if table.rows[0].cells[-1].text in ('signs', 'sign check')]
    assert {'consistent', 'neutral present', 'single'} <= set(checks)
    assert len(doc.inline_shapes) == 4 and not target.exists()
    assert '15-500' in text and '3-500' not in text
    assert 'Live_Dead Bacteria Test' not in text and str(Path(tmp_path)) not in text
    assert any(d.strftime('generated %Y%m%d') in text for d in (today, date.today()))
    assert 'nan' not in text.lower().split()
    for table in doc.tables:
        assert table.rows[0]._tr.xpath('./w:trPr/w:tblHeader')
        assert all(row._tr.xpath('./w:trPr/w:cantSplit') for row in table.rows)
    footer = doc.sections[0].footer._element
    assert any(t.text.strip() == 'PAGE' for t in footer.xpath('.//w:instrText'))
    if builder is not build_650_repeat3_report:
        positions = [text.index(f'Table 4.{i} -') for i in range(1, 7)]
        assert positions == sorted(positions)
    if builder is build_650_summary_report:
        assert 'consistent in 4 of 16' in text
        assert 'the assignment is a complete 4x4' not in text


def test_preview_contrasts_are_not_measured_controls():
    from scripts.repeat_reporting import validate_table
    table = pd.DataFrame([{'species': 'sample', 'time': '3h', 'area': '2',
                           'run_AA%': 40, 'run_AAlive%': 65, 'control_basis': 'preview'}])
    with pytest.raises(ValueError, match='control'):
        validate_table(table, ['run'])
    table['control_basis'] = 'measured'
    table['run_AA%'] = np.inf
    with pytest.raises(ValueError):
        validate_table(table, ['run'])


def test_nonfinite_or_incomplete_counts_are_not_used_across_reports(tmp_path):
    from scripts import analyze_650_batch2 as batch
    from scripts.repeat_reporting import paired_fields
    path = tmp_path / 'input.csv'
    rows = pd.DataFrame([dict(repeat='repeat 2', time='3h', area='1', num=1,
                              g_image='', r_image='red', live=0., dead=6., total=6.)])
    rows.to_csv(path, index=False)
    assert paired_fields(path).empty and batch.load(path).empty
    rows['g_image'] = 'green'
    rows['live'] = np.inf
    rows.to_csv(path, index=False)
    for loader in (paired_fields, batch.load, plot_650_repeat2.load_raw):
        with pytest.raises(ValueError):
            loader(path)


def test_optional_coupon_has_no_estimate_without_data():
    from scripts import analyze_650_batch2 as batch
    df = pd.DataFrame([dict(species='S. aureus', repeat='repeat 2', time='24h',
                            area='c', live=0., dead=0., total=0.)])
    with np.errstate(all='raise'):
        summary, result = batch.coupon3(df)
    assert summary.AA_vs_control_pct.isna().all() and summary.viability.isna().all()
    assert result.p.isna().all() and result.difference_pct.isna().all()


@pytest.mark.parametrize('builder', [build_650_summary_report, build_650_data_report,
                                     build_650_repeat3_report])
def test_duplicate_density_is_not_silently_selected(tmp_path, monkeypatch, builder):
    labels = ['repeat 1', 'repeat 2', 'repeat 3']
    _write_tables(tmp_path, labels)
    for no in (1, 2, 3):
        path = tmp_path / f'650nm_livedead_repeat{no}_summary.csv'
        d = pd.read_csv(path)
        pd.concat([d, d.iloc[[1]]]).to_csv(path, index=False)
    args = ['report', '--figdir', str(tmp_path), '--no-pdf']
    if builder is not build_650_repeat3_report:
        for label in labels:
            args.extend(['--rep', f'{label}={tmp_path / label}'])
    monkeypatch.setattr(sys, 'argv', args)
    with pytest.raises(ValueError, match='uplicate'):
        builder.main()


def test_report_refuses_a_missing_explicit_registry_or_mislabeled_size(tmp_path):
    from scripts.repeat_reporting import validate_sources
    with pytest.raises(FileNotFoundError):
        validate_sources(['sample_min15'], 15, tmp_path / 'not_there.csv')
    with pytest.raises(ValueError):
        validate_sources(['sample_min15'], 3)
    validate_sources(['data_min15', 'counts'], 15)


def test_response_and_acquisition_exclusions_are_not_interchangeable(tmp_path):
    from scripts.repeat_reporting import sensitivity_summary
    df = pd.DataFrame([dict(time='3h', area=str(i), total=count)
                       for i, count in [('c', 50), ('1', 75)]])
    archive = {'r3': {'A': df}}
    ex = pd.DataFrame([dict(repeat='r3', species='A', time='3h', area=1.,
                            issue='anti-adhesion outlier')])
    obs = pd.DataFrame([{'species': 'A', 'time': '3h', 'area': '1',
                         'r1_AA%': 10, 'r2_AA%': 15, 'r3_AA%': np.nan}])
    assert sensitivity_summary(obs, ['r1', 'r2', 'r3'], ex, archive) == (1, 0, 0)
    ex.loc[0, 'issue'] = 'missing control'
    assert sensitivity_summary(obs, ['r1', 'r2', 'r3'], ex, archive) == (0, 1, 1)


def test_cannot_reintroduce_an_excluded_value_from_a_stale_table():
    from scripts.repeat_reporting import check_exclusions
    aa = pd.DataFrame([{'species': 'A', 'time': '3h', 'area': '1',
                        'one_AA%': np.nan, 'one_AAlive%': 6}])
    registry = pd.DataFrame([{'repeat': 'one', 'species': 'A', 'time': '3h', 'area': np.nan}])
    with pytest.raises(ValueError, match='excluded'):
        check_exclusions(aa, registry, ['one'])
    aa['one_AAlive%'] = np.nan
    check_exclusions(aa, registry, ['one'])


@pytest.mark.parametrize('script', [
    'analyze_650_batch2', 'plot_515_singlegreen', 'report_515_singlegreen',
    'coupon_rotation_650_latin', 'plot_650_repeat2',
    'sem_quality_multimethod_20261123', 'sem_quality_multimethod_figs_20261123',
])
def test_archived_reports_require_explicit_local_paths(script, tmp_path):
    # Check for machine-bound paths before launching even --help: old report
    # scripts executed on import and could write into the data source.
    import subprocess
    path = Path(__file__).resolve().parents[1] / 'scripts' / (script + '.py')
    assert 'OneDrive -' not in path.read_text(encoding='utf-8')
    help_result = subprocess.run([sys.executable, str(path), '--help'], cwd=tmp_path,
                                 capture_output=True, timeout=60)
    assert help_result.returncode == 0 and b'usage:' in help_result.stdout
    assert not list(tmp_path.iterdir())

def test_prior_exclusions_cannot_be_lost_to_a_change_in_report_date(tmp_path):
    from scripts.repeat_reporting import exclusion_path
    old = tmp_path / '650nm_exclusions_20000101.csv'
    old.touch()
    with pytest.raises(ValueError, match='--exclusions'):
        exclusion_path(tmp_path, '', '20000202')
    assert Path(exclusion_path(tmp_path, '', '20000101')) == old
    assert Path(exclusion_path(tmp_path, str(old), '20000202')) == old


def test_report_evidence_preserves_reasons_not_local_locations():
    from scripts.repeat_reporting import evidence_label
    assert evidence_label('dataset note: A/repeat 4/1h/note.txt') == 'acquisition note'
    assert evidence_label('dataset: A/repeat 4/1h/ contains only two fields') == 'image inventory: only two fields'
    assert evidence_label('operator note: sample 3') == 'operator note: sample 3'
    assert evidence_label('operator log: /home/user/notes.txt') == 'exclusion register'
    assert evidence_label('re-shot, sample 9; see folder/record') == 'repeat acquisition, sample 9'
    assert evidence_label('laboratory notes 1/2') == 'laboratory notes 1/2'


def test_tall_sem_figure_reserves_space_for_caption(tmp_path):
    from scripts import build_sem_multimethod_report as report
    from docx.shared import Cm
    path = tmp_path / 'portrait.png'
    Image.new('RGB', (300, 600)).save(path)
    doc = Document()
    report.add_fig(doc, str(path), 'Figure 1. Long overview of windows.', width=6.5)
    section = doc.sections[0]
    shape, = doc.inline_shapes
    usable = section.page_height - section.top_margin - section.bottom_margin
    assert shape.height <= usable - Cm(3)
    assert shape.height / shape.width == pytest.approx(2, rel=1e-5)
    assert doc.paragraphs[-2].paragraph_format.keep_with_next
    assert doc.paragraphs[-1].paragraph_format.keep_together


def test_explicit_missing_sem_figure_is_not_silently_dropped(tmp_path):
    from scripts import build_sem_multimethod_report as report
    with pytest.raises(FileNotFoundError):
        report.add_fig(Document(), str(tmp_path / 'absent.png'), 'Figure 1.')

def test_single_green_missing_statistics_are_not_printed_as_numbers(tmp_path, monkeypatch):
    from scripts import report_515_singlegreen as report
    raw = [dict(species=sp, time='3h', exposure_s=1., excluded=False, mad_flag=False)
           for sp in ['E.coli', 'S.aureus']]
    summary = [dict(species='A', time='3h', region_label='c', n=0, n_excluded=1,
                    count_mean=np.nan, count_sd=np.nan, cm2_mean=np.nan, cm2_sd=np.nan)]
    stats = [dict(species='A', time='3h', mean_control=0., mean_LIPSS=4., mean_Nanopillar=3.,
                  p_control_vs_LIPSS_BH=np.nan, p_control_vs_Nanopillar_BH=np.nan)]
    for label, rows in [('raw', raw), ('summary_by_region', summary), ('stats', stats)]:
        pd.DataFrame(rows).to_csv(tmp_path / f'singlegreen_{label}.csv', index=False)
    monkeypatch.setattr(sys, 'argv', ['report', '--folder', str(tmp_path)])
    report.main()
    doc = Document(tmp_path / 'singlegreen_report.docx')
    for table, indexes in zip(doc.tables, [(5, 6, 7), (2, 3, 5, 6)]):
        assert all(table.rows[1].cells[i].text == '—' for i in indexes)
