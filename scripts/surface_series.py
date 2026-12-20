"""Validate observation-level surface proxies before historical model replays.

An observation is one dated block, not a row per downstream simulation.
This input contract does not turn worksheet proxies into measured components.
"""
import csv
import math
import re
from collections import defaultdict
from decimal import Decimal, InvalidOperation

import pandas as pd


COMPONENTS = ('gamma_LW', 'gamma_plus', 'gamma_minus')
REQUIRED = ('surface', 'day', 'source_sheet', 'rows', 'water_n', 'pooled_angle_deg', *COMPONENTS)


def _number(value, label):
    try:
        x = float(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f'Invalid {label}') from exc
    if not math.isfinite(x) or x < 0:
        raise ValueError(f'Invalid {label}')
    return x


def _integer(value, label):
    try:
        x = Decimal(value)
    except InvalidOperation as exc:
        raise ValueError(f'Invalid {label}') from exc
    if not x.is_finite() or not 0 <= x <= 2**53 - 1 or x != x.to_integral_value():
        raise ValueError(f'Invalid {label}')
    return int(x)


def _negative_root(row):
    """Flag, but do not refit or silently remove, supplied pre-square diagnostics."""
    values = []
    for key in ('unsquared_base_expression', 'unsquared_acid_expression'):
        if not row.get(key, '').strip():
            continue
        try:
            value = float(row[key])
        except ValueError as exc:
            raise ValueError(f'Invalid {key}') from exc
        if not math.isfinite(value):
            raise ValueError(f'Invalid {key}')
        values.append(value)
    return any(x < 0 for x in values) if values else None


def read_surface_series(path, required_days=(), required_surfaces=()):
    """Read one workbook's date-linked CSV, rejecting ambiguity before aggregation.

    Only explicitly empty blocks (water_n=0 and a blank or zero angle) are
    placeholders in this format. In particular, day zero is not missing.
    """
    with open(path, newline='', encoding='utf-8-sig') as stream:
        reader = csv.reader(stream, strict=True)
        names = next(reader, [])
        if len(names) != len(set(names)) or any(not n.strip() for n in names):
            raise ValueError('Expected unique, nonempty column names')
        raw = []
        for values in reader:
            if not values:
                continue
            if len(values) != len(names):
                raise ValueError(f'Incorrect column count on line {reader.line_num}')
            raw.append(dict(zip(names, values)))
    missing = sorted(set(REQUIRED) - set(names))
    if missing:
        raise ValueError('Missing observation columns: ' + ', '.join(missing))
    seen = set()
    blocks = defaultdict(list)
    records = []
    for line, row in enumerate(raw, 2):
        count = _integer(row['water_n'], f'water_n on line {line}')
        if count == 0 and not row['pooled_angle_deg'].strip():
            continue
        angle = _number(row['pooled_angle_deg'], f'water angle on line {line}')
        if count == 0 and angle == 0:
            continue
        if count == 0 or not 0 < angle <= 180:
            raise ValueError(f'Inconsistent water observation on line {line}')
        surface = row['surface'].strip()
        sheet = row['source_sheet'].strip()
        span = re.fullmatch(r'([1-9]\d*):([1-9]\d*)', row['rows'].strip())
        if (not surface or not sheet or span is None
                or sheet.startswith(('=', '+', '-', '@')) or surface.startswith(('=', '+', '-', '@'))):
            raise ValueError(f'Invalid source identity on line {line}')
        start, stop = map(int, span.groups())
        if stop < start or count > stop - start + 1:
            raise ValueError(f'Invalid source span on line {line}')
        blocks[sheet.casefold()].append((start, stop))
        day = _integer(row['day'], f'day on line {line}')
        key = (surface.casefold(), day)
        if key in seen:
            raise ValueError(f'Duplicate observed surface and day on line {line}')
        seen.add(key)
        row.update(surface=surface, day=day, water_n=count, pooled_angle_deg=angle,
                   source_sheet=sheet, rows=span.group(0), negative_root=_negative_root(row))
        for col in COMPONENTS:
            row[col] = _number(row[col], f'{col} on line {line}')
        records.append(row)
    if not records:
        raise ValueError('No dated observations')
    for spans in blocks.values():
        last = 0
        for start, stop in sorted(spans):
            if start <= last:
                raise ValueError('Overlapping source rows on the same sheet')
            last = stop
    data = pd.DataFrame.from_records(records)
    surfaces = set(data.surface)
    if len({s.casefold() for s in surfaces}) != len(surfaces):
        raise ValueError('Inconsistent surface labels')
    if required_surfaces and surfaces != set(required_surfaces):
        raise ValueError('Expected the required set of surfaces')
    days = set(required_days)
    for _, frame in data.groupby('surface'):
        if days - set(frame.day):
            raise ValueError('A surface lacks a required day')
    return data.sort_values(['surface', 'day']).reset_index(drop=True)
