"""Collect Cython dependencies from the installed SciPy wheel, not its version.

Some recent wheels no longer ship a standalone _cdflib extension. Do not
silence missing imports globally: the frozen CDF smoke test also has to pass.
"""
from importlib.util import find_spec

hiddenimports = ['scipy.special._ufuncs_cxx']
for name in ('scipy.special._cdflib', 'scipy.special._special_ufuncs'):
    if find_spec(name) is not None:
        hiddenimports.append(name)
