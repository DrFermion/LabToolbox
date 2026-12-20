"""The SciPy binary layout varies between wheels; test both configurations."""
import importlib.util
from pathlib import Path
import runpy

import pytest


ROOT = Path(__file__).resolve().parents[1]
HOOKS = ROOT / 'scripts' / 'pyinstaller_hooks'
UFUNCTIONS = HOOKS / 'hook-scipy.special._ufuncs.py'


@pytest.mark.parametrize('extras', [(), ('_cdflib', '_special_ufuncs'), ('_special_ufuncs',)])
def test_scipy_hidden_imports_match_the_installed_extensions(monkeypatch, extras):
    expected = {'scipy.special.' + name for name in ('_ufuncs_cxx', *extras)}
    assert UFUNCTIONS.is_file()
    monkeypatch.setattr(importlib.util, 'find_spec', lambda name: object() if name in expected else None)
    assert set(runpy.run_path(str(UFUNCTIONS))['hiddenimports']) == expected


def test_real_scipy_cdf_smoke_check_without_a_window():
    from labtoolbox import gui
    assert gui.main(['--check-scipy']) == 0

@pytest.mark.parametrize('name', ['LICENSE', 'LICENSE.txt', 'LICENSE.rst', 'License.md'])
def test_bundle_recognizes_the_installed_license_text(tmp_path, name):
    from scripts import verify_bundle
    data_root = tmp_path / 'third_party' / 'reader'
    data_root.mkdir(parents=True)
    (data_root / 'LICENSE.py').write_text('not a license', encoding='utf8')
    (data_root / name).touch()
    assert verify_bundle.license_text(data_root.iterdir()) is None
    (data_root / name).write_text('license body', encoding='utf8')
    assert verify_bundle.license_text(data_root.iterdir()) == data_root / name
