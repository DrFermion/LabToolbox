# -*- coding: utf-8 -*-
"""r2_7h_fullfield_vision_compare.py — send every whole original repeat 2 / 7 h image
(7 fields x green/red = 14 images, no cropping) to DeepSeek Flash vision, 3 independent calls each,
and compare the median whole-image visual count with the current 5–100 px + >100 px vision pipeline.
"""
from __future__ import annotations

import base64
import concurrent.futures as cf
import io
import json
import os
import re
import sys
import time
import urllib.request

import numpy as np
import pandas as pd
import tifffile
from PIL import Image

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fumehood20_big_region_vision as bv

DS = bv.DS
API_URL = bv.API_URL
MODEL = bv.MODEL
KEY = bv._api_key()
OUT = os.path.join(DS, 'r2_7h_fullfield_vision_20261222')
RUNS = 3

PROMPT = '''You are examining ONE whole-field epifluorescence microscopy image (40x, 316L stainless steel control coupon, 7 h LIVE/DEAD staining; this is a single fluorescence channel displayed in grayscale with contrast stretched for visibility only).
Count ALL distinct fluorescent bacterial objects visible in the entire image: small sharp puncta (individual bacteria), bright coccoid/rod shapes, and individually distinguishable cells inside clusters. Do NOT count diffuse background haze, broad uniform glow, faint out-of-focus halos/rings, scratch/streak lines, or single-pixel sensor noise.
Return ONLY a valid JSON object, no markdown:
{"count": <integer>, "artifacts_note": "<short note>", "confidence": <0-1>, "reason": "<one sentence>"}'''


def read_channel(path, ch):
    a = tifffile.imread(path)
    if a.ndim == 2:
        c = a
    else:
        pref = 1 if ch == 'g' else 0
        c = a[..., pref] if a[..., pref].max() > 0 else a[..., int(np.argmax([a[..., i].max() for i in range(a.shape[-1])]))]
    return np.ascontiguousarray(c)


def prep_png(c):
    c = c.astype(np.float32)
    vmax = max(60.0, float(np.percentile(c, 99.7)))
    g = np.clip(c / vmax * 255.0, 0, 255).astype(np.uint8)
    bio = io.BytesIO()
    Image.fromarray(g, 'L').convert('RGB').save(bio, format='PNG')
    return bio.getvalue(), vmax


def parse_count(content):
    s = str(content or '').strip()
    s = re.sub(r'^```(?:json)?', '', s).strip()
    s = re.sub(r'```$', '', s).strip()
    try:
        obj = json.loads(s)
    except Exception:
        m = re.search(r'\{.*\}', s, re.S)
        if not m:
            return None
        try:
            obj = json.loads(m.group(0))
        except Exception:
            return None
    try:
        cnt = int(round(float(obj.get('count'))))
    except Exception:
        return None
    return dict(count=cnt, confidence=obj.get('confidence'), artifacts_note=str(obj.get('artifacts_note', '')),
                reason=str(obj.get('reason', '')))


def call_once(img_bytes, key, run):
    b64 = base64.b64encode(img_bytes).decode('ascii')
    body = {'model': MODEL, 'messages': [{'role': 'user', 'content': [
        {'type': 'text', 'text': PROMPT},
        {'type': 'image_url', 'image_url': {'url': 'data:image/png;base64,' + b64}}]}],
        'max_tokens': 400, 'temperature': 0, 'stream': False, 'thinking': {'type': 'disabled'}}
    last = ''
    for attempt in range(1, 4):
        t0 = time.time()
        try:
            req = urllib.request.Request(API_URL, data=json.dumps(body).encode('utf-8'),
                                         headers={'Authorization': 'Bearer ' + key, 'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=180) as r:
                p = json.load(r)
            content = p['choices'][0]['message'].get('content', '')
            parsed = parse_count(content)
            el = round(time.time() - t0, 2)
            if parsed is not None:
                return dict(status='ok', run=run, elapsed_s=el, raw_content=content,
                            api_model=p.get('model', MODEL), usage=json.dumps(p.get('usage', {})), **parsed)
            last = 'malformed: ' + content[:200]; el = round(time.time() - t0, 2)
        except Exception as exc:
            last = f'{type(exc).__name__}: {str(exc)[:200]}'; el = round(time.time() - t0, 2)
        time.sleep(1.0 * attempt)
    return dict(status='error', run=run, elapsed_s=el, raw_content='', api_model=MODEL, usage='{}',
                count=None, confidence=None, artifacts_note='', reason=last)


def main():
    raw = pd.read_csv(os.path.join(DS, 'imagej_counts_5_100_vision_repeat2', 'livedead_raw_counts.csv'))
    raw7 = raw[raw.time == '7h'].sort_values('field')
    jobs = []
    meta = {}
    for _, r in raw7.iterrows():
        fld = int(r.field)
        for ch in ('g', 'r'):
            p = os.path.join(DS, 'repeat 2', '7h', f'{ch}{fld}.tif')
            c = read_channel(p, ch)
            img, vmax = prep_png(c)
            meta[(fld, ch)] = dict(path=p, vmax=vmax, nbytes=len(img), shape=tuple(c.shape))
            for run in range(1, RUNS + 1):
                jobs.append((fld, ch, run, img))
    print('jobs', len(jobs), flush=True)
    res = []
    with cf.ThreadPoolExecutor(max_workers=14) as ex:
        futs = {ex.submit(call_once, img, KEY, run): (fld, ch, run) for fld, ch, run, img in jobs}
        for fut in cf.as_completed(futs):
            fld, ch, run = futs[fut]
            d = fut.result()
            d.update(repeat='repeat 2', time='7h', field=fld, channel=ch)
            res.append(d)
    os.makedirs(OUT, exist_ok=True)
    resp = pd.DataFrame(res).sort_values(['field', 'channel', 'run'])
    resp.to_csv(os.path.join(OUT, 'r2_7h_wholeimage_vision_responses_20261222.csv'), index=False, encoding='utf-8-sig')
    print('status', resp.status.value_counts().to_dict(), flush=True)
    rows = []
    for _, r in raw7.iterrows():
        fld = int(r.field)
        for ch in ('g', 'r'):
            sub = resp[(resp.field == fld) & (resp.channel == ch) & (resp.status == 'ok')]
            counts = [int(x) for x in sub.sort_values('run')['count'].tolist()]
            cur = int(r.live if ch == 'g' else r.dead)
            small = int(r['g_small_5_100'] if ch == 'g' else r['r_small_5_100'])
            bigp = int(r['g_big_primary'] if ch == 'g' else r['r_big_primary'])
            med = float(np.median(counts)) if counts else np.nan
            rows.append(dict(repeat='repeat 2', time='7h', field=fld, channel=ch,
                             channel_name='green (SYTO 9, live proxy)' if ch == 'g' else 'red (PI, dead proxy)',
                             current_total=cur, current_small_5_100=small, current_big_primary=bigp,
                             vision_n=len(counts), vision_counts='|'.join(map(str, counts)),
                             vision_median=med, vision_mean=round(float(np.mean(counts)), 2) if counts else np.nan,
                             vision_min=min(counts) if counts else np.nan, vision_max=max(counts) if counts else np.nan,
                             diff_vision_minus_current=(med - cur) if counts else np.nan,
                             ratio_vision_over_current=round(med / cur, 3) if (counts and cur) else np.nan,
                             pct_diff_vs_current=round((med - cur) / cur * 100, 1) if (counts and cur) else np.nan,
                             vision_minus_small_only=(med - small) if counts else np.nan))
    comp = pd.DataFrame(rows)
    comp.to_csv(os.path.join(OUT, 'r2_7h_wholeimage_vs_current_20261222.csv'), index=False, encoding='utf-8-sig')
    print(comp[['field', 'channel', 'current_total', 'vision_counts', 'vision_median', 'diff_vision_minus_current', 'ratio_vision_over_current']].to_string(index=False))
    # summary
    for ch in ('g', 'r'):
        s = comp[comp.channel == ch]
        r_corr = np.corrcoef(s.current_total, s.vision_median)[0, 1]
        print(ch, 'sum current', int(s.current_total.sum()), 'sum vision median', float(s.vision_median.sum()),
              'mean ratio', round(float((s.vision_median / s.current_total).mean()), 3),
              'pearson', round(float(r_corr), 3), 'mean diff', round(float((s.vision_median - s.current_total).mean()), 1))
    s = comp
    print('ALL n', len(s), 'sum current', int(s.current_total.sum()), 'sum vision median', float(s.vision_median.sum()),
          'pooled ratio', round(float(s.vision_median.sum() / s.current_total.sum()), 3),
          'pearson', round(float(np.corrcoef(s.current_total, s.vision_median)[0, 1]), 3))


if __name__ == '__main__':
    main()
