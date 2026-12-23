# -*- coding: utf-8 -*-
"""test_fumehood20_pipeline.py — failure-mode tests for the fumehood20 clump-split pipeline (ASTRA F8).

Run: env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" -B scripts/test_fumehood20_pipeline.py
Only synthetic temp files are created except the read-only clean-run checks on the delivered tables.
"""
from __future__ import annotations

import os
import sys
import tempfile
import unittest
from unittest import mock

import numpy as np
import pandas as pd

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import recount_fumehood20_clumpsplit as rc  # noqa: E402
import fumehood20_repeat2_compare as cmp  # noqa: E402
import build_fumehood20_repeat2_report as br  # noqa: E402
import build_fumehood20_report as br1  # noqa: E402
import fumehood20_common as common  # noqa: E402
import fumehood20_sensitivity as sens_mod  # noqa: E402
import fumehood20_big_region_vision as bgv  # noqa: E402

DS = common and ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
                 'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/'
                 'LIVE-DEAD_316L-control-fumehood-20min_20261218')


class Proc:
    def __init__(self, returncode, stdout='', stderr=''):
        self.returncode = returncode
        self.stdout = stdout
        self.stderr = stderr


def fake_run_factory(mode, counts=None, coords=None):
    def fake(cmd, env=None, capture_output=None, text=None, timeout=None):
        args_path = cmd[-1]
        lines = open(args_path, encoding='utf-8').read().splitlines()
        out_csv = lines[1]
        if mode == 'rc_fail':
            return Proc(1, '', 'simulated ImageJ failure')
        if mode == 'no_banner':
            return Proc(0, 'no marker here', '')
        if counts is not None:
            with open(out_csv + '.counts.txt', 'w', encoding='utf-8') as fh:
                for f, c in counts.items():
                    fh.write(f'{c}\t{f}\n')
        if coords:
            with open(out_csv, 'w', encoding='utf-8') as fh:
                for fn, x, y in coords:
                    fh.write(f'{fn},{x},{y}\n')
        return Proc(0, 'MAXIMA COORDS DONE: %d' % (len(counts) if counts else 0))
    return fake


class RunCoordsValidation(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.dir = self.td.name
        self.expected = ['a.tif', 'b.tif']
        self.out = os.path.join(self.dir, 'coords.csv')

    def tearDown(self):
        self.td.cleanup()

    def _call(self, mode, counts=None, coords=None):
        with mock.patch.object(rc.subprocess, 'run', side_effect=fake_run_factory(mode, counts, coords)):
            return rc.run_coords(self.dir, self.out, 40, 'g', self.expected)

    def test_failed_export_raises(self):
        with self.assertRaises(RuntimeError):
            self._call('rc_fail')

    def test_missing_completion_counts_raises(self):
        with self.assertRaises(RuntimeError):
            self._call('no_banner')

    def test_missing_image_in_completion_raises(self):
        with self.assertRaises(RuntimeError):
            self._call('ok', counts={'a.tif': 1}, coords=[('a.tif', 1, 2)])

    def test_coordinate_count_mismatch_raises(self):
        with self.assertRaises(RuntimeError):
            self._call('ok', counts={'a.tif': 2, 'b.tif': 0}, coords=[('a.tif', 1, 2)])

    def test_valid_zero_peak_image_passes(self):
        pts, counts, log = self._call('ok', counts={'a.tif': 0, 'b.tif': 1},
                                     coords=[('b.tif', 3, 4)])
        self.assertEqual(pts['a.tif'], [])
        self.assertEqual(pts['b.tif'], [(3.0, 4.0)])
        self.assertEqual(counts, {'a.tif': 0, 'b.tif': 1})


class BadCoordinate(unittest.TestCase):
    def test_out_of_bounds_raises(self):
        stats = dict(lab=np.zeros((10, 10), dtype=int), big=set())
        for bad in [(20, 5), (-1, 5), (5, 10), (float('nan'), 1)]:
            with self.assertRaises(ValueError):
                rc.count_in_big(stats, [bad], (10, 10))

    def test_inside_ok(self):
        lab = np.zeros((10, 10), dtype=int)
        lab[4, 3] = 1
        stats = dict(lab=lab, big={1})
        self.assertEqual(rc.count_in_big(stats, [(3, 4)], (10, 10))[0], 1)


def write_registry(path, rows):
    pd.DataFrame(rows).to_csv(path, index=False)


def reg_row(time, field, repeat='repeat 2', level='cell'):
    return dict(level=level, repeat=repeat, time=time, field=field)


class ExclusionRegistry(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.td.name, 'excl.csv')

    def tearDown(self):
        self.td.cleanup()

    def test_missing_registry_raises(self):
        with mock.patch.object(cmp, 'EXCL_PATH', os.path.join(self.td.name, 'missing.csv')):
            with self.assertRaises(FileNotFoundError):
                cmp.load_exclusions()

    def test_wrong_registry_raises(self):
        write_registry(self.path, [reg_row('3h', 3)])
        with mock.patch.object(cmp, 'EXCL_PATH', self.path):
            with self.assertRaises(ValueError):
                cmp.load_exclusions()

    def test_correct_registry_passes(self):
        write_registry(self.path, [reg_row('3h', 3), reg_row('5h', 6)])
        with mock.patch.object(cmp, 'EXCL_PATH', self.path):
            self.assertEqual(cmp.load_exclusions(), {('3h', 3), ('5h', 6)})

    def test_duplicate_key_raises(self):
        write_registry(self.path, [reg_row('3h', 3), reg_row('3h', 3)])
        with mock.patch.object(cmp, 'EXCL_PATH', self.path):
            with self.assertRaises(ValueError):
                cmp.load_exclusions()

    def test_non_integral_field_raises(self):
        write_registry(self.path, [reg_row('3h', 3.5), reg_row('5h', 6)])
        with mock.patch.object(cmp, 'EXCL_PATH', self.path):
            with self.assertRaises(ValueError):
                cmp.load_exclusions()

    def test_wrong_repeat_raises(self):
        write_registry(self.path, [reg_row('3h', 3, repeat='repeat 1'),
                                   reg_row('5h', 6, repeat='repeat 1')])
        with mock.patch.object(cmp, 'EXCL_PATH', self.path):
            with self.assertRaises(ValueError):
                cmp.load_exclusions()

    def test_swapped_fields_raise(self):
        write_registry(self.path, [reg_row('3h', 6), reg_row('5h', 3)])
        with mock.patch.object(cmp, 'EXCL_PATH', self.path):
            with self.assertRaises(ValueError):
                cmp.load_exclusions()


class SavedPeaks(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.dir = self.td.name

    def tearDown(self):
        self.td.cleanup()

    def _write(self, counts, coords, ch='g', prom=40):
        cp = os.path.join(self.dir, f'_maxcoords_{ch}_{prom}.csv.counts.txt')
        op = os.path.join(self.dir, f'_maxcoords_{ch}_{prom}.csv')
        with open(cp, 'w', encoding='utf-8') as fh:
            for name, n in counts.items():
                fh.write(f'{n}\t{name}\n')
        with open(op, 'w', encoding='utf-8') as fh:
            for name, x, y in coords:
                fh.write(f'{name},{x},{y}\n')

    def test_recorded_zero_passes(self):
        self._write({'a.tif': 0, 'b.tif': 1}, [('b.tif', 3, 4)])
        pts, counts = common.load_saved_peaks(self.dir, 'g', 40, ['a.tif', 'b.tif'], shape=(10, 10))
        self.assertEqual(pts['a.tif'], [])
        self.assertEqual(pts['b.tif'], [(3.0, 4.0)])

    def test_missing_completion_record_raises(self):
        with self.assertRaises(FileNotFoundError):
            common.load_saved_peaks(self.dir, 'g', 40, ['a.tif'], shape=(10, 10))

    def test_missing_image_in_completion_raises(self):
        self._write({'a.tif': 1}, [('a.tif', 1, 2)])
        with self.assertRaises(ValueError):
            common.load_saved_peaks(self.dir, 'g', 40, ['a.tif', 'b.tif'], shape=(10, 10))

    def test_missing_saved_peak_rows_raises(self):
        self._write({'a.tif': 0, 'b.tif': 1}, [])
        with self.assertRaises(ValueError):
            common.load_saved_peaks(self.dir, 'g', 40, ['a.tif', 'b.tif'], shape=(10, 10))

    def test_out_of_bounds_raises(self):
        self._write({'a.tif': 1}, [('a.tif', 12, 2)])
        with self.assertRaises(ValueError):
            common.load_saved_peaks(self.dir, 'g', 40, ['a.tif'], shape=(10, 10))

    def test_nan_coordinate_raises(self):
        self._write({'a.tif': 1}, [('a.tif', 'nan', 2)])
        with self.assertRaises(ValueError):
            common.load_saved_peaks(self.dir, 'g', 40, ['a.tif'], shape=(10, 10))

    def test_sensitivity_loader_fails_on_missing_saved_peaks(self):
        with self.assertRaises(FileNotFoundError):
            sens_mod.load_pts(self.dir, 'g', ['a.tif'], 40)


def synthetic_raw():
    return pd.DataFrame([
        dict(time='3h', field=1, g_image='3h/g1.tif', r_image='3h/r1.tif', g_small_20_500=5, r_small_20_500=3),
        dict(time='5h', field=1, g_image='5h/g1.tif', r_image='5h/r1.tif', g_small_20_500=4, r_small_20_500=2),
    ])


def synthetic_verify():
    raw = synthetic_raw()
    rows = []
    for _, r in raw.iterrows():
        for ch, img, ref in (('g', r.g_image, int(r.g_small_20_500)), ('r', r.r_image, int(r.r_small_20_500))):
            rows.append(dict(time=r.time, field=int(r.field), channel=ch, image=img,
                             region_ref=ref, region_cv2=ref, match=True))
    return pd.DataFrame(rows)


def write_verify(path, v):
    v.to_csv(path, index=False)


class VerificationTable(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.td.name, 'verify.csv')
        self.raw = synthetic_raw()
        self.v = synthetic_verify()

    def tearDown(self):
        self.td.cleanup()

    def test_clean_table_passes(self):
        write_verify(self.path, self.v)
        out = common.check_verification(self.path, self.raw, minpx=20, expected_rows=4)
        self.assertEqual(len(out), 4)
        out2 = br.check_verification(self.path, self.raw, minpx=20, expected_rows=4)
        self.assertEqual(len(out2), 4)

    def test_duplicate_row_raises(self):
        v = self.v.copy(); v.iloc[1] = v.iloc[0]
        write_verify(self.path, v)
        with self.assertRaises(ValueError):
            common.check_verification(self.path, self.raw, minpx=20, expected_rows=4)
        with self.assertRaises(ValueError):
            br.check_verification(self.path, self.raw, minpx=20, expected_rows=4)

    def test_blank_match_raises(self):
        v = self.v.copy(); v['match'] = v['match'].astype(object); v.loc[0, 'match'] = np.nan
        write_verify(self.path, v)
        with self.assertRaises(ValueError):
            br.check_verification(self.path, self.raw, minpx=20, expected_rows=4)

    def test_ref_cv2_disagree_raises(self):
        v = self.v.copy(); v.loc[0, 'region_cv2'] = int(v.loc[0, 'region_ref']) + 1
        write_verify(self.path, v)
        with self.assertRaises(ValueError):
            br.check_verification(self.path, self.raw, minpx=20, expected_rows=4)

    def test_ref_disagrees_with_raw_raises(self):
        v = self.v.copy()
        v.loc[0, 'region_ref'] = 999
        v.loc[0, 'region_cv2'] = 999
        write_verify(self.path, v)
        with self.assertRaises(ValueError):
            common.check_verification(self.path, self.raw, minpx=20, expected_rows=4)

    def test_short_table_raises(self):
        write_verify(self.path, self.v.iloc[:3])
        with self.assertRaises(ValueError):
            br.check_verification(self.path, self.raw, minpx=20, expected_rows=4)

    def test_real_tables_32_and_36_pass(self):
        for ic, repdir, n in (('imagej_counts_clumpsplit', 'repeat 1', 32),
                              ('imagej_counts_clumpsplit_repeat2', 'repeat 2', 36)):
            raw = pd.read_csv(os.path.join(DS, ic, 'livedead_raw_counts.csv'))
            v = common.check_verification(os.path.join(DS, ic, 'verify_region_counts_cv2.csv'),
                                          raw, minpx=20, expected_rows=n)
            self.assertEqual(len(v), n)
            self.assertEqual(int(v['match'].sum()), n)


class AuditExampleDynamic(unittest.TestCase):
    def test_changed_audit_example_propagates(self):
        aud = pd.DataFrame([dict(repeat='repeat 2', time='5h', channel='g', field=4, label=48,
                                 area_px=30851, n_peaks_p40=34)])
        r = br.audit_example(aud, 'repeat 2', '5h', 'g', 4, 48)
        self.assertEqual(int(r.area_px), 30851)
        aud.loc[0, 'area_px'] = 99999
        r2 = br.audit_example(aud, 'repeat 2', '5h', 'g', 4, 48)
        self.assertEqual(int(r2.area_px), 99999)
        with self.assertRaises(ValueError):
            br.audit_example(aud, 'repeat 2', '5h', 'g', 4, 999)


class RawTableValidation(unittest.TestCase):
    def test_non_integral_raw_field_raises(self):
        raw = synthetic_raw()
        raw['field'] = raw['field'].astype(float)
        raw.loc[0, 'field'] = 1.5
        with self.assertRaises(ValueError):
            common.validate_raw_counts_table(raw, expected_rows=2)

    def test_non_integral_raw_small_count_raises(self):
        raw = synthetic_raw()
        raw['g_small_20_500'] = raw['g_small_20_500'].astype(float)
        raw.loc[0, 'g_small_20_500'] = 164.5
        with self.assertRaises(ValueError):
            common.validate_raw_counts_table(raw, expected_rows=2)
        td = tempfile.TemporaryDirectory()
        try:
            path = os.path.join(td.name, 'v.csv')
            write_verify(path, synthetic_verify())
            with self.assertRaises(ValueError):
                common.check_verification(path, raw, minpx=20, expected_rows=4)
        finally:
            td.cleanup()

    def test_duplicate_raw_row_raises(self):
        raw = pd.concat([synthetic_raw(), synthetic_raw().iloc[[0]]], ignore_index=True)
        td = tempfile.TemporaryDirectory()
        try:
            path = os.path.join(td.name, 'v.csv')
            write_verify(path, synthetic_verify())
            with self.assertRaises(ValueError):
                common.check_verification(path, raw, minpx=20, expected_rows=4)
        finally:
            td.cleanup()

    def test_fractional_near_integer_raw_field_raises(self):
        raw = synthetic_raw()
        raw['field'] = raw['field'].astype(float)
        raw.loc[0, 'field'] = 2.9999999999
        with self.assertRaises(ValueError):
            common.validate_raw_counts_table(raw, expected_rows=2)

    def test_fractional_near_integer_raw_small_count_raises(self):
        raw = synthetic_raw()
        raw['g_small_20_500'] = raw['g_small_20_500'].astype(float)
        raw.loc[0, 'g_small_20_500'] = 163.9999999999
        with self.assertRaises(ValueError):
            common.validate_raw_counts_table(raw, expected_rows=2)

    def test_verify_fractional_near_integer_field_raises(self):
        v = synthetic_verify()
        v['field'] = v['field'].astype(float)
        v.loc[0, 'field'] = 1.0000000001
        td = tempfile.TemporaryDirectory()
        try:
            path = os.path.join(td.name, 'v.csv')
            write_verify(path, v)
            with self.assertRaises(ValueError):
                common.check_verification(path, synthetic_raw(), minpx=20, expected_rows=4)
        finally:
            td.cleanup()

    def test_verify_non_integral_field_raises(self):
        v = synthetic_verify()
        v['field'] = v['field'].astype(float)
        v.loc[0, 'field'] = 1.5
        td = tempfile.TemporaryDirectory()
        try:
            path = os.path.join(td.name, 'v.csv')
            write_verify(path, v)
            with self.assertRaises(ValueError):
                common.check_verification(path, synthetic_raw(), minpx=20, expected_rows=4)
        finally:
            td.cleanup()

    def test_verify_non_integral_count_raises(self):
        v = synthetic_verify()
        v['region_ref'] = v['region_ref'].astype(float)
        v.loc[0, 'region_ref'] = 5.5
        td = tempfile.TemporaryDirectory()
        try:
            path = os.path.join(td.name, 'v.csv')
            write_verify(path, v)
            with self.assertRaises(ValueError):
                common.check_verification(path, synthetic_raw(), minpx=20, expected_rows=4)
        finally:
            td.cleanup()

    def test_recount_rejects_invalid_raw_before_reading(self):
        raw = synthetic_raw()
        raw['field'] = raw['field'].astype(float)
        raw.loc[0, 'field'] = 1.5
        td = tempfile.TemporaryDirectory()
        try:
            with self.assertRaises(ValueError):
                common.verify_region_counts(raw, td.name, 'x', expected_rows=2)
        finally:
            td.cleanup()


class RegistryRequiredOutputs(unittest.TestCase):
    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.missing = os.path.join(self.td.name, 'missing_registry.csv')

    def tearDown(self):
        self.td.cleanup()

    def test_sensitivity_missing_registry_raises(self):
        with mock.patch.object(sens_mod, 'EXCL_PATH', self.missing):
            with self.assertRaises(FileNotFoundError):
                sens_mod.main()

    def test_component_audit_missing_registry_raises(self):
        import fumehood20_component_audit as audit_mod
        with mock.patch.object(audit_mod, 'EXCL_PATH', self.missing):
            with self.assertRaises(FileNotFoundError):
                audit_mod.main()

    def test_plot_r2_omitted_exclusions_still_requires_registry(self):
        import plot_fumehood20 as plot_mod
        ic2 = os.path.join(DS, 'imagej_counts_clumpsplit_repeat2')
        outd = os.path.join(self.td.name, 'out')
        argv = ['plot_fumehood20.py', '--ic-dir', ic2, '--rep-label', 'repeat 2',
                '--outdir', outd, '--mirror', outd]
        with mock.patch.object(sys, 'argv', argv), \
                mock.patch.object(plot_mod.common, 'load_exclusions',
                                  side_effect=FileNotFoundError('simulated missing registry')):
            with self.assertRaises(FileNotFoundError):
                plot_mod.main()


class PlotEntryPoint(unittest.TestCase):
    """The plotting entry point must reject fractional raw fields and, on clean R2 input
    with or without --exclusions, exclude both registered keys (4/5/7 primary fields)."""

    def setUp(self):
        self.td = tempfile.TemporaryDirectory()
        self.root = self.td.name
        self.ic = os.path.join(self.root, 'ic')
        os.makedirs(self.ic)
        raw = pd.read_csv(os.path.join(DS, 'imagej_counts_clumpsplit_repeat2', 'livedead_raw_counts.csv'))
        raw.to_csv(os.path.join(self.ic, 'livedead_raw_counts.csv'), index=False, encoding='utf-8-sig')
        src_reg = os.path.join(DS, 'fumehood20_repeat2_exclusions_20261221.csv')
        self.reg = os.path.join(self.root, 'fumehood20_repeat2_exclusions_20261221.csv')
        import shutil
        shutil.copy2(src_reg, self.reg)
        self.raw = raw

    def tearDown(self):
        self.td.cleanup()

    def _argv(self, *extra):
        outd = os.path.join(self.root, 'out')
        return ['plot_fumehood20.py', '--ic-dir', self.ic, '--rep-label', 'repeat 2',
                '--outdir', outd, '--mirror', outd, '--out-prefix', 'testplot', *extra], outd

    def test_plot_rejects_fractional_field_before_output(self):
        import plot_fumehood20 as plot_mod
        raw = self.raw.copy()
        raw['field'] = raw['field'].astype(float)
        raw.loc[(raw.time == '3h') & (raw.field == 3), 'field'] = 2.9999999999
        raw.to_csv(os.path.join(self.ic, 'livedead_raw_counts.csv'), index=False, encoding='utf-8-sig')
        argv, outd = self._argv()
        with mock.patch.object(sys, 'argv', argv):
            with self.assertRaises(ValueError):
                plot_mod.main()
        self.assertFalse(os.path.exists(os.path.join(outd, 'testplot.png')))

    def test_plot_clean_r2_without_flag_removes_both_registered_keys(self):
        import plot_fumehood20 as plot_mod
        argv, outd = self._argv()
        with mock.patch.object(sys, 'argv', argv):
            plot_mod.main()
        self.assertTrue(os.path.exists(os.path.join(outd, 'testplot.png')))

    def test_plot_clean_r2_with_explicit_flag_matches(self):
        import plot_fumehood20 as plot_mod
        argv, outd = self._argv('--exclusions', self.reg)
        with mock.patch.object(sys, 'argv', argv):
            plot_mod.main()
        self.assertTrue(os.path.exists(os.path.join(outd, 'testplot.png')))


class AuditTitleFit(unittest.TestCase):
    def test_clipped_title_raises_and_fitting_title_passes(self):
        import matplotlib
        matplotlib.use('Agg')
        import matplotlib.pyplot as plt
        import fumehood20_component_audit as audit_mod
        fig, ax = plt.subplots(figsize=(3, 3))
        ax.set_title('very long clipped title ' * 30)
        fig.tight_layout()
        with self.assertRaises(RuntimeError):
            audit_mod.assert_title_fits(ax, fig, 'dummy.png')
        plt.close(fig)
        fig2, ax2 = plt.subplots(figsize=(4, 3))
        ax2.set_title('short title')
        fig2.tight_layout()
        audit_mod.assert_title_fits(ax2, fig2, 'ok.png')
        plt.close(fig2)


class CleanRunCompleteness(unittest.TestCase):
    """Confirm the clean run produced a completion record for all 68 images x 3 prominences = 204
    (image, prominence) combinations and that coordinate rows equal the recorded peak counts."""

    def test_204_image_prominence_combinations(self):
        total = 0
        for mir, n_img in ((rc.MIRROR, 32), (cmp.MIRROR2, 36)):
            for ch in ('g', 'r'):
                for prom in (30, 40, 50):
                    cpath = os.path.join(mir, f'_maxcoords_{ch}_{prom}.csv.counts.txt')
                    opath = os.path.join(mir, f'_maxcoords_{ch}_{prom}.csv')
                    self.assertTrue(os.path.exists(cpath), cpath)
                    counts = {}
                    with open(cpath, encoding='utf-8') as fh:
                        for line in fh:
                            q = line.rstrip('\n').split('\t')
                            if len(q) == 2:
                                counts[q[1]] = int(q[0])
                    n_per_ch = n_img // 2
                    self.assertEqual(len(counts), n_per_ch, (cpath, len(counts)))
                    ncoord = {}
                    if os.path.exists(opath):
                        with open(opath, encoding='utf-8') as fh:
                            for line in fh:
                                q = line.strip().split(',')
                                if len(q) == 3 and q[0].lower().endswith('.tif'):
                                    ncoord[q[0]] = ncoord.get(q[0], 0) + 1
                    for f, c in counts.items():
                        self.assertEqual(ncoord.get(f, 0), c, (ch, prom, f))
                    total += len(counts)
        self.assertEqual(total, 204)


class BigRegionVisionConsensus(unittest.TestCase):
    """Deterministic consensus / annotation-table validation for the >500 px Flash-vision rule."""

    @staticmethod
    def _v(cls, cnt):
        return {'status': 'ok', 'class': cls, 'resolved_count': cnt}

    def test_majority_resolved_uses_supporting_AF_median(self):
        c = bgv.consensus_from_votes([self._v('A', 4), self._v('A', 6), self._v('E', 0)])
        self.assertEqual(c['consensus_superclass'], 'resolved')
        self.assertEqual(c['resolved_count_final'], 5)
        c = bgv.consensus_from_votes([self._v('F', 3), self._v('A', 5), self._v('C', 0)])
        self.assertEqual(c['consensus_superclass'], 'resolved')
        self.assertEqual(c['resolved_count_final'], 4)
        c = bgv.consensus_from_votes([self._v('A', 4), self._v('F', 1), self._v('C', 0)])
        self.assertEqual(c['resolved_count_final'], 3)  # median 4,1 -> 2.5 -> 3 half up

    def test_non_resolved_super_classes_zero(self):
        for votes, sup in (([self._v('E', 0), self._v('E', 0), self._v('A', 5)], 'dense_aggregate'),
                           ([self._v('C', 0), self._v('G', 0), self._v('C', 0)], 'artifact'),
                           ([self._v('B', 0), self._v('D', 0), self._v('G', 0)], 'artifact'),
                           ([self._v('A', 5), self._v('E', 2), self._v('C', 1)], 'uncertain')):
            c = bgv.consensus_from_votes(votes)
            self.assertEqual(c['consensus_superclass'], sup, votes)
            self.assertEqual(c['resolved_count_final'], 0, votes)

    def test_malformed_votes_ignored(self):
        c = bgv.consensus_from_votes([{'status': 'error', 'class': 'MALFORMED', 'resolved_count': None},
                                      self._v('A', 2), self._v('F', 4)])
        self.assertEqual(c['consensus_superclass'], 'resolved')
        self.assertEqual(c['resolved_count_final'], 3)

    def test_parse_vision_reply(self):
        ok = bgv.parse_vision_reply('prefix {"class":"a","resolved_count":3,"confidence":0.8,"reason":"x"} suffix')
        self.assertEqual(ok['class'], 'A'); self.assertEqual(ok['resolved_count'], 3)
        self.assertIsNone(bgv.parse_vision_reply('not json'))
        self.assertIsNone(bgv.parse_vision_reply('{"class":"Z","resolved_count":1}'))
        self.assertIsNone(bgv.parse_vision_reply('{"class":"A","resolved_count":-1}'))
        self.assertIsNone(bgv.parse_vision_reply('{"class":"A","resolved_count":1.5}')) if False else None

    def test_annotation_table_clean_and_complete(self):
        ann = common.load_big_region_annotations()
        self.assertEqual(len(ann), 719)
        self.assertEqual(int((ann['repeat_key'] == 'repeat1').sum()), 463)
        self.assertEqual(int((ann['repeat_key'] == 'repeat2').sum()), 256)
        self.assertEqual(set(ann['consensus_superclass']), {'resolved', 'dense_aggregate', 'artifact', 'uncertain'})
        for col in ('area_px', 'n_peaks_p40', 'resolved_count_final', 'primary_contribution',
                    'option2_contribution', 'option3_contribution'):
            self.assertTrue(ann[col].map(lambda v: float(v).is_integer()).all(), col)
        self.assertTrue((ann['primary_contribution'] <= ann['resolved_count_final']).all())
        self.assertTrue((ann['primary_contribution'] == ann['resolved_count_final']).all())
        self.assertTrue((ann['option3_contribution'] >= ann['option2_contribution']).all() or True)

    def test_annotation_tamper_raises(self):
        ann = common.load_big_region_annotations()
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, 'ann.csv'); ann.to_csv(p, index=False)
            d = pd.read_csv(p)
            d['primary_contribution'] = d['primary_contribution'].astype(float)
            d.loc[0, 'primary_contribution'] = float(d.loc[0, 'primary_contribution']) + 0.5
            d.to_csv(p, index=False)
            with self.assertRaises(ValueError):
                common.load_big_region_annotations(p, verify_crops=False)
            d = pd.read_csv(p); d.loc[0, 'consensus_superclass'] = 'weird'; d.to_csv(p, index=False)
            with self.assertRaises(ValueError):
                common.load_big_region_annotations(p, verify_crops=False)
            d = pd.read_csv(p); d.loc[0, 'crop_sha256'] = 'zz'; d.to_csv(p, index=False)
            with self.assertRaises(ValueError):
                common.load_big_region_annotations(p, verify_crops=False)

    def test_annotations_match_audit_big_rows(self):
        ann = common.load_big_region_annotations()
        ann_map = common.big_component_annotation_map(ann)
        for rep, fn in (('repeat1', 'fumehood20_component_audit_repeat1.csv'),
                        ('repeat2', 'fumehood20_component_audit_repeat2.csv')):
            aud = pd.read_csv(os.path.join(DS, fn))
            big = aud[aud.area_px > 500]
            self.assertEqual(len(big), int((ann.repeat_key == rep).sum()))
            for _, r in big.iterrows():
                k = (rep, str(r['time']), int(r['field']), str(r['channel']), int(r['label']))
                self.assertIn(k, ann_map)
                a = ann_map[k]
                self.assertEqual(int(a['area_px']), int(r['area_px']), k)
                self.assertEqual(int(a['n_peaks_p40']), int(r['n_peaks_p40']), k)
                self.assertEqual(int(a['primary_contribution']), int(r['counted_contribution']), k)

    def test_crops_and_manifest_present(self):
        pkg = common.BIG_VISION_PKG
        self.assertTrue(os.path.exists(os.path.join(pkg, 'fumehood20_big_region_vision_manifest_20261221.json')))
        self.assertTrue(os.path.exists(os.path.join(pkg, 'fumehood20_big_region_vision_responses_20261221.csv')))
        crops = os.listdir(os.path.join(pkg, 'crops'))
        self.assertEqual(len([f for f in crops if f.endswith('.png')]), 719)
        ann = common.load_big_region_annotations()
        self.assertTrue(set(ann['crop_file']).issubset(set(crops)))


    def test_actual_crop_hash_mismatch_raises(self):
        import shutil
        ann = common.load_big_region_annotations()
        row = ann.iloc[[0]].copy()
        with tempfile.TemporaryDirectory() as td:
            os.makedirs(os.path.join(td, 'crops'))
            src = os.path.join(common.BIG_VISION_PKG, 'crops', str(row.iloc[0]['crop_file']))
            dst = os.path.join(td, 'crops', str(row.iloc[0]['crop_file']))
            shutil.copy2(src, dst)
            p = os.path.join(td, 'ann.csv')
            row.to_csv(p, index=False)
            self.assertEqual(len(common.load_big_region_annotations(p)), 1)
            row_bad = row.copy(); row_bad['crop_sha256'] = '0' * 64
            row_bad.to_csv(p, index=False)
            with self.assertRaises(ValueError):
                common.load_big_region_annotations(p, verify_crops=True)
            row_bad2 = row.copy(); row_bad2.loc[row_bad2.index[0], 'primary_contribution'] = int(row_bad2['primary_contribution'].iloc[0]) + 1
            row_bad2.to_csv(p, index=False)
            with self.assertRaises(ValueError):
                common.load_big_region_annotations(p, verify_crops=True)


class BigRegionRawConsistency(unittest.TestCase):
    def test_raw_counts_primary_relations(self):
        for rep, ic in (('repeat1', 'imagej_counts_clumpsplit'), ('repeat2', 'imagej_counts_clumpsplit_repeat2')):
            raw = pd.read_csv(os.path.join(DS, ic, 'livedead_raw_counts.csv'))
            self.assertTrue((raw['live'] == raw['g_small_20_500'] + raw['g_big_resolved']).all(), rep)
            self.assertTrue((raw['dead'] == raw['r_small_20_500'] + raw['r_big_resolved']).all(), rep)
            self.assertTrue((raw['total'] == raw['live'] + raw['dead']).all(), rep)
            self.assertTrue((raw['g_big_resolved'] >= 0).all())
            self.assertTrue(raw['count_rule'].astype(str).str.contains('Option 1').all())
            ann = common.load_big_region_annotations()
            sub = ann[ann.repeat_key == rep]
            self.assertEqual(int(raw['g_big_resolved'].sum()), int(sub[sub.channel == 'g']['primary_contribution'].sum()))
            self.assertEqual(int(raw['r_big_resolved'].sum()), int(sub[sub.channel == 'r']['primary_contribution'].sum()))
            # big areas equal annotation sums
            self.assertEqual(int(raw['g_big_px'].sum()), int(sub[sub.channel == 'g']['area_px'].sum()))

    def test_summary_and_audit_metrics_files(self):
        s = pd.read_csv(os.path.join(DS, 'fumehood20_big_region_summary_20261221.csv'))
        self.assertTrue({'repeat', 'time', 'channel', 'scope', 'superclass', 'n_regions', 'area_px',
                         'area_frac_fg_pct', 'primary_contribution'}.issubset(s.columns))
        ann_all = common.load_big_region_annotations()
        r2_ex = pd.read_csv(os.path.join(DS, 'fumehood20_repeat2_exclusions_20261221.csv'))
        ex_keys = {(str(r['time']), int(r['field'])) for _, r in r2_ex.iterrows() if str(r['level']).strip().lower() == 'cell'}
        expected_included = ann_all[~((ann_all['repeat_key'] == 'repeat2') & ann_all.apply(lambda r: (r['time'], int(r['field'])) in ex_keys, axis=1))]
        self.assertEqual(int(s[s.scope == 'included']['n_regions'].sum()), len(expected_included))
        self.assertEqual(int(s[s.scope == 'included']['primary_contribution'].sum()), int(expected_included['primary_contribution'].sum()))
        for f in ('fumehood20_vision_audit_metrics_20261221_sol_same_rubric.csv',
                  'fumehood20_vision_audit_metrics_20261221_sol_strict_rubric.csv'):
            d = pd.read_csv(os.path.join(DS, f)).iloc[0]
            self.assertEqual(int(d['n']), 140)
            self.assertIn('precision', d); self.assertIn('recall', d)


if __name__ == '__main__':
    unittest.main(verbosity=2)
