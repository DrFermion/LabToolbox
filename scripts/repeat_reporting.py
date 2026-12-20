"""Shared checks for the archived 650 nm report builders (one value per run)."""
import math
import os
import re
from pathlib import Path
from statistics import mean, stdev
from typing import NamedTuple


class RepeatSummary(NamedTuple):
    n: int
    mean: float
    sd: float
    direction: str


def repeat_summary(values):
    """Describe all available values, without dropping neutral observations."""
    valid = [float(x) for x in values if x is not None and not math.isnan(x)]
    if not all(map(math.isfinite, valid)):
        raise ValueError('Non-finite repeat measurement')
    n = len(valid)
    if n < 2:
        direction = 'single' if n else 'no data'
    elif min(valid) > 5 or max(valid) < -5:
        direction = 'consistent'
    elif min(valid) < -5 and max(valid) > 5:
        direction = 'opposite'
    else:
        direction = 'neutral present'
    return RepeatSummary(n, mean(valid) if n else math.nan,
                         stdev(valid) if n > 1 else math.nan, direction)


def repeat_dirs(specs):
    """Do not count a directory twice or let two labels share a summary file."""
    result = {}
    sources, tags = set(), set()
    for spec in specs:
        label, _, folder = (v.strip() for v in spec.partition('='))
        tag = label.replace(' ', '').casefold()
        if not tag or tag in ('.', '..', 'combined') or any(c in label for c in '/\\:') or not folder:
            raise ValueError('Expected a repeat label and directory: LABEL=DIR')
        path = os.path.normcase(str(Path(folder).resolve()))
        if tag in tags or path in sources:
            raise ValueError(f'Duplicate repeat label or directory: {label}')
        tags.add(tag)
        sources.add(path)
        result[label] = folder
    if not result:
        raise ValueError('At least one repeat is required')
    return result


def validate_keys(table):
    """Each summary contains one row per condition, including density summaries."""
    keys = ['species', 'time', 'area']
    if table[keys].isna().any().any() or table.duplicated(keys).any():
        raise ValueError('Missing or duplicate condition key')
    if 'control_basis' in table and not table.control_basis.astype('string').fillna('').eq('measured').all():
        raise ValueError('Report requires measured, within-repeat controls')


def validate_table(table, labels):
    """Reject ambiguous condition keys and mixed versions of the repeat table."""
    validate_keys(table)
    for suffix in ('_AA%', '_AAlive%'):
        actual = {c[:-len(suffix)] for c in table if c.endswith(suffix) and c != 'combined' + suffix}
        if actual != set(labels):
            raise ValueError(f'Repeat labels do not match grouped columns: {suffix}')
        for label in labels:
            if not all(math.isfinite(v) for v in table[label + suffix].dropna()):
                raise ValueError('Non-finite repeat measurement')


def read_fields(path, *, keep_red_only=False, multiple_runs=False):
    """Preserve a measured zero; an absent image is not a zero measurement."""
    import pandas as pd
    table = pd.read_csv(path, encoding='utf-8-sig', dtype={'area': str, 'time': str})
    keys = ['repeat', 'time', 'area', 'num']
    if table[keys].isna().any().any() or table.duplicated(keys).any():
        raise ValueError('Missing or duplicate field key')
    if not multiple_runs and table['repeat'].nunique() > 1:
        raise ValueError('Expected one repeat per input table')
    for col, img in [('live', 'g_image'), ('dead', 'r_image')]:
        values = pd.to_numeric(table[col], errors='raise')
        if any(not math.isfinite(v) or v < 0 or v % 1 for v in values.dropna()):
            raise ValueError('Expected non-negative integer counts')
        if img in table:
            values = values.mask(table[img].astype('string').fillna('').str.strip() == '')
        table[col] = values
    table['red_only'] = table.live.isna() & table.dead.notna()
    table = table[table.dead.notna() & (table.live.notna() | keep_red_only)].copy()
    table['total'] = table.live + table.dead
    if keep_red_only:
        table.loc[table.red_only, 'total'] = table.loc[table.red_only, 'dead']
    return table


def paired_fields(path):
    """Verification areas do not contribute to a repeat summary."""
    table = read_fields(path)
    return table[table.area != '3'].copy()


def restore_response(values, reasons, measurements):
    """Sensitivity only: restore response-flagged values, never failed controls."""
    restored = dict(values)
    for label, reason in reasons.items():
        if reason != 'anti-adhesion outlier':
            continue
        if label not in values or not math.isfinite(measurements.get(label, math.nan)):
            raise ValueError(f'Missing response for sensitivity analysis: {label}')
        restored[label] = measurements[label]
    return repeat_summary(restored.values())


def validate_sources(dirs, minpx, registry=None):
    if not 0 < minpx <= 500:
        raise ValueError('Expected a minimum size between 1 and 500')
    if registry and not Path(registry).is_file():
        raise FileNotFoundError(registry)
    for name in dirs:
        match = re.search(r'(?:^|_)min(?:px)?(\d+)(?:$|_)', Path(name).name, re.I)
        if match and int(match[1]) != minpx:
            raise ValueError('Particle-size label does not match the count directory')


def exclusion_path(folder, registry, report_date):
    """A change in the generation date must not hide an existing registry."""
    if registry:
        path = Path(registry)
        if not path.is_file():
            raise FileNotFoundError(path)
        return path
    path = Path(folder) / f'650nm_exclusions_{report_date}.csv'
    if not path.is_file() and any(Path(folder).glob('650nm_exclusions_*.csv')):
        raise ValueError('No registry for the report date; specify --exclusions explicitly')
    return path


def evidence_label(value):
    """Describe the observation in print; keep local paths in the source register."""
    text = str(value).strip()
    if text.lower().startswith('dataset note:'):
        return 'acquisition note'
    if text.lower().startswith('dataset:'):
        _, _, detail = text.partition(' contains ')
        text = 'image inventory' + (': ' + detail if detail else '')
    sample = re.search(r'\bre-shot, (sample \d+); see ', text)
    if sample:
        return 'repeat acquisition, ' + sample[1]
    if not text or text.lower() in ('nan', 'none') or re.search(r'\\|(?<!\d)/|/(?!\d)', text):
        return 'exclusion register'
    return text


def check_exclusions(table, registry, labels):
    """The count registry and the already masked report inputs must agree."""
    import pandas as pd
    for _, entry in registry.iterrows():
        label = entry['repeat']
        if label not in labels or pd.notna(entry.get('field')):
            continue
        rows = (table.species == entry.species) & (table.time == entry.time)
        area = entry.area
        if pd.notna(area) and str(area).strip() not in ('', 'c'):
            rows &= table.area == str(area).removesuffix('.0')
        if table.loc[rows, [label + '_AA%', label + '_AAlive%']].notna().any().any():
            raise ValueError(f'Found excluded values in the supplied table: {label}')


def sensitivity_summary(table, labels, registry, raw):
    """Reinsert only response-screened points. Report raw sign and threshold separately."""
    outliers = {}
    for _, r in registry.iterrows():
        label = r['repeat']
        if label not in labels or r.issue != 'anti-adhesion outlier':
            continue
        key = r.species, r.time, str(r.area).removesuffix('.0')
        outliers.setdefault(key, {})[label] = r.issue
    count = strict = threshold = 0
    for _, row in table.iterrows():
        values = {lb: row[lb + '_AA%'] for lb in labels}
        reasons = outliers.pop((row.species, row.time, row.area), {})
        restored = {}
        for lb in reasons:
            fields = raw[lb][row.species]
            if fields is None:
                raise ValueError(f'Missing field table for sensitivity analysis: {lb}')
            totals = fields[fields.time == row.time].groupby('area').total.mean()
            if totals.get('c', 0) > 0 and row.area in totals:
                restored[lb] = 100 * (1 - totals[row.area] / totals['c'])
        result = restore_response(values, reasons, restored)
        count += len(restored)
        valid = [v for v in {**values, **restored}.values() if math.isfinite(v)]
        strict += int(len(valid) >= 2 and (min(valid) > 0 or max(valid) < 0))
        threshold += int(result.direction == 'consistent')
    if outliers:
        raise ValueError('Response-screened condition missing from the report table')
    return count, strict, threshold


def save_report(doc, figdir, filename, args):
    """Write beside the requested PDF, never back into a private input directory."""
    if Path(filename).name != filename:
        raise ValueError('Expected a report filename without directories')
    target = Path(args.out).absolute() if args.out else Path(figdir).absolute() / filename
    if target.suffix.lower() not in {'.pdf', '.docx'}:
        raise ValueError('Expected a .pdf or .docx output path')
    target.parent.mkdir(parents=True, exist_ok=True)
    docx = target.with_suffix('.docx')
    if __package__:
        from .report_layout import paginate
    else:
        from report_layout import paginate
    paginate(doc)
    doc.save(docx)
    print('docx saved:', docx)
    if args.no_pdf:
        return
    try:
        import win32com.client
    except ImportError:
        if args.out and target.suffix.lower() == '.pdf':
            raise
        print('Word unavailable; only the Word document was written.')
        return
    word = win32com.client.DispatchEx('Word.Application')
    try:
        word.Visible = False
        word.DisplayAlerts = 0
        current = word.Documents.Open(str(docx), ReadOnly=True, AddToRecentFiles=False)
        try:
            current.ExportAsFixedFormat(str(docx.with_suffix('.pdf')), 17)
        finally:
            current.Close(False)
    finally:
        word.Quit()
    print('pdf saved:', docx.with_suffix('.pdf'))
