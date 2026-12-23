# -*- coding: utf-8 -*-
"""fumehood20_vision_gt100_repeat3.py — >100 px vision counting for repeat 3 (2026-12-23).

Same rule as the repeat 1 + repeat 2 package (fumehood20_vision_gt100_20261222):
  * threshold = channel histogram mode + 40; 8-connected scipy.ndimage.label;
  * every region >100 px is sent to the DeepSeek Flash vision API
    (A–G rubric prompt, 3 independent calls, temperature 0, thinking disabled);
  * primary contribution (Option 1 resolved-only): resolved -> median resolved_count of the
    supporting votes; dense_aggregate / artifact / uncertain -> 0;
  * extra 2026-12-22 rule: 100 < area_px <= 500 and consensus superclass == artifact
    -> primary contribution = 1 (artifact100_500_as_one = 1);
  * marker_points_json: deterministic local fluorescence maxima inside the region
    (count == primary contribution; localization anchors, not model coordinates).

No component of repeat 3 exists in the earlier >500 px packages, so nothing is reused.

Commands:
  python -B fumehood20_vision_gt100_repeat3.py --build-crops
  python -B fumehood20_vision_gt100_repeat3.py --call-api --workers 24
  python -B fumehood20_vision_gt100_repeat3.py --build-annotations
  python -B fumehood20_vision_gt100_repeat3.py --status
  python -B fumehood20_vision_gt100_repeat3.py --all [--workers 24]   # crops -> api -> annotations
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import os
import re
import sys
import threading
import time as _time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

import numpy as np
import pandas as pd
from PIL import Image
from scipy import ndimage as ndi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fumehood20_vision_gt100 as gt      # noqa: E402  (call_api / read_channel / pick_markers)
import fumehood20_big_region_vision as oldv  # noqa: E402  (API_URL / MODEL / PROMPT / consensus)

DS = oldv.DS
REPEAT_KEY = 'repeat3'
REPEAT_LABEL = 'repeat 3'
REPEAT_DIR = os.path.join(DS, 'repeat 3')
PACKAGE = os.path.join(DS, 'fumehood20_vision_gt100_repeat3_20261223')
CROPS = os.path.join(PACKAGE, 'crops')
RESP_CSV = os.path.join(PACKAGE, 'fumehood20_vision_gt100_repeat3_responses_20261223.csv')
ANN_CSV = os.path.join(PACKAGE, 'fumehood20_vision_gt100_repeat3_annotations_20261223.csv')
ANN_ART_CSV = os.path.join(PACKAGE, 'fumehood20_vision_gt100_repeat3_annotations_20261223_art100_500.csv')
COMP_CSV = os.path.join(PACKAGE, 'fumehood20_vision_gt100_repeat3_components_20261223.csv')
MANIFEST = os.path.join(PACKAGE, 'fumehood20_vision_gt100_repeat3_manifest_20261223.json')
MAXPX = 100
MINPX = 5
RUNS = 3
SOURCE = 'new_vision_20261223'
TIMES = ('3h', '5h', '7h')


def field_channels():
    """All (time, field, channel) images of repeat 3 that have a matching g/r pair."""
    rows = []
    for tok in TIMES:
        d = os.path.join(REPEAT_DIR, tok)
        nums = set()
        for fn in os.listdir(d):
            m = re.match(r'^([gr])(\d+)\.tif{1,2}$', fn, re.I)
            if m:
                nums.add(int(m.group(2)))
        for num in sorted(nums):
            for ch in ('g', 'r'):
                p = os.path.join(d, f'{ch}{num}.tif')
                if os.path.exists(p):
                    rows.append(dict(repeat_key=REPEAT_KEY, repeat=REPEAT_LABEL, time=tok,
                                     field=num, channel=ch, image=p))
    return rows


def build_crops():
    os.makedirs(CROPS, exist_ok=True)
    comp_rows = []
    fcs = field_channels()
    print('building crops for', len(fcs), 'images (repeat 3)', flush=True)
    for fi, fc in enumerate(fcs, 1):
        c = gt.read_channel(fc['image'], fc['channel'])
        mode = int(np.bincount(c.ravel(), minlength=256).argmax())
        mask = c >= mode + 40
        labels, n = ndi.label(mask, structure=np.ones((3, 3), dtype=int))
        areas = np.bincount(labels.ravel(), minlength=n + 1)
        slices = ndi.find_objects(labels)
        big_ids = [i for i in range(1, n + 1) if areas[i] > MAXPX]
        for i in big_ids:
            comp = labels == i
            sl = slices[i - 1]
            y0, y1, x0, x1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
            tr = gt.crop_transform(c.shape, comp)
            fn = f"{REPEAT_KEY}_{fc['time']}_f{fc['field']}_{fc['channel']}_L{i}.png"
            dst = os.path.join(CROPS, fn)
            img = oldv.make_iso_crop(c, comp, canvas=512)
            img.save(dst)
            comp_rows.append({
                'repeat_key': REPEAT_KEY, 'time': fc['time'], 'field': fc['field'],
                'channel': fc['channel'], 'label': int(i),
                'area_px': int(areas[i]), 'bbox_x': int(x0), 'bbox_y': int(y0),
                'bbox_w': int(x1 - x0), 'bbox_h': int(y1 - y0),
                'crop_file': fn, 'crop_sha256': gt.sha256_file(dst), 'source': SOURCE,
                'crop_transform': json.dumps(tr),
            })
        if fi % 4 == 0 or fi == len(fcs):
            print(f'  {fi}/{len(fcs)} images; components={len(comp_rows)}', flush=True)
    df = pd.DataFrame(comp_rows).sort_values(['repeat_key', 'time', 'field', 'channel', 'label'])
    df.to_csv(COMP_CSV, index=False, encoding='utf-8-sig')
    manifest = dict(version='GT100_R3_20261223', created=datetime.now().isoformat(timespec='seconds'),
                    rule=dict(minpx=MINPX, maxpx=MAXPX, offset=40,
                              big='>100 px vision A-G 3-call consensus'),
                    prompt_version=oldv.PROMPT_VERSION, prompt_sha=oldv._PROMPT_SHA,
                    n_components=int(len(df)), repeat=REPEAT_LABEL, package=PACKAGE)
    with open(MANIFEST, 'w', encoding='utf-8') as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=1)
    print('manifest:', json.dumps(manifest, ensure_ascii=False), flush=True)
    return df


def load_responses():
    if not os.path.exists(RESP_CSV):
        return {}
    d = pd.read_csv(RESP_CSV, keep_default_na=False)
    out = {}
    for _, r in d.iterrows():
        out[(str(r['key']), int(r['run']))] = r.to_dict()
    return out


RESP_KEYS = ['key', 'repeat_key', 'time', 'field', 'channel', 'label', 'run', 'status', 'class',
             'resolved_count', 'confidence', 'reason', 'raw_content', 'api_model', 'elapsed_s', 'attempts']


def save_responses(rows):
    if not rows:
        return
    tmp = RESP_CSV + '.tmp'
    with open(tmp, 'w', newline='', encoding='utf-8-sig') as fh:
        w = csv.DictWriter(fh, fieldnames=RESP_KEYS)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, '') for k in RESP_KEYS})
    os.replace(tmp, RESP_CSV)


def call_api_all(workers=24):
    comp = pd.read_csv(COMP_CSV, keep_default_na=False)
    tasks = []
    for _, r in comp.iterrows():
        key = f"{r['repeat_key']}|{r['time']}|{int(r['field'])}|{r['channel']}|{int(r['label'])}"
        for run in range(1, RUNS + 1):
            tasks.append((key, run, r))
    cached = load_responses()
    ok_cached = sum(1 for t in tasks if (t[0], t[1]) in cached and cached[(t[0], t[1])].get('status') == 'ok')
    todo = [t for t in tasks if (t[0], t[1]) not in cached or cached[(t[0], t[1])].get('status') != 'ok']
    print(f'total calls needed={len(tasks)} cached_ok={ok_cached} todo={len(todo)} workers={workers}', flush=True)
    if not todo:
        return
    api_key = oldv._api_key()
    all_rows = [cached[k] for k in cached]
    lock = threading.Lock()
    t0 = _time.time()
    completed = 0
    ok = 0
    err = 0

    def work(t):
        key, run, r = t
        crop_path = os.path.join(CROPS, r['crop_file'])
        img = Image.open(crop_path).convert('RGB')
        b = io.BytesIO()
        img.save(b, format='JPEG', quality=90)
        res = gt.call_api(b.getvalue(), api_key)
        return dict(key=key, repeat_key=r['repeat_key'], time=r['time'], field=int(r['field']),
                    channel=r['channel'], label=int(r['label']), run=run,
                    status=res['status'], **{'class': res.get('class', '')},
                    resolved_count=res.get('resolved_count', ''), confidence=res.get('confidence', ''),
                    reason=res.get('reason', ''), raw_content=res.get('raw_content', ''),
                    api_model=res.get('api_model', ''), elapsed_s=res.get('elapsed_s', ''),
                    attempts=res.get('attempts', ''))

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(work, t) for t in todo]
        for fut in as_completed(futs):
            try:
                row = fut.result()
            except Exception as e:  # noqa: BLE001
                completed += 1
                err += 1
                print('worker error', e, flush=True)
                continue
            with lock:
                all_rows.append(row)
                completed += 1
                if row['status'] == 'ok':
                    ok += 1
                else:
                    err += 1
                if completed % 30 == 0 or completed == len(todo):
                    save_responses([r for r in all_rows])
                    dt = _time.time() - t0
                    rate = completed / dt * 60 if dt > 0 else 0
                    print(f'progress {completed}/{len(todo)} ok={ok} err={err} '
                          f'rate={rate:.0f}/min elapsed={dt:.0f}s', flush=True)
    save_responses(all_rows)
    print(f'done calls: ok={ok} err={err} total_rows={len(all_rows)}', flush=True)


def build_annotations():
    comp = pd.read_csv(COMP_CSV, keep_default_na=False)
    resp = load_responses()
    fcs = {(f['repeat_key'], f['time'], f['field'], f['channel']): f for f in field_channels()}
    cache = {}
    out_rows = []
    missing = []
    for _, r in comp.iterrows():
        k = (r['repeat_key'], r['time'], int(r['field']), r['channel'], int(r['label']))
        key = f"{k[0]}|{k[1]}|{k[2]}|{k[3]}|{k[4]}"
        area = int(r['area_px'])
        vs = [resp.get((key, run)) for run in range(1, RUNS + 1)]
        if any(v is None or v.get('status') != 'ok' for v in vs):
            missing.append(key)
            continue
        parsed = []
        for v in vs:
            parsed.append(dict(status='ok', **{'class': str(v['class']).upper()},
                               resolved_count=int(float(v['resolved_count'])),
                               confidence=None, reason=str(v.get('reason', ''))))
        c = oldv.consensus_from_votes(parsed)
        votes_class = '|'.join(str(v['class']) for v in vs)
        votes_count = '|'.join(str(int(float(v['resolved_count']))) for v in vs)
        sup = c['consensus_superclass']
        cons_cls = c.get('consensus_class', '')
        rc = int(c['resolved_count_final'])
        primary_before = int(rc if sup == 'resolved' else 0)
        art_one = int(100 < area <= 500 and sup == 'artifact')
        primary = 1 if art_one else primary_before

        fk = (k[0], k[1], k[2], k[3])
        if fk not in cache:
            fc = fcs[fk]
            cimg = gt.read_channel(fc['image'], fc['channel'])
            mode = int(np.bincount(cimg.ravel(), minlength=256).argmax())
            lab, n = ndi.label(cimg >= mode + 40, structure=np.ones((3, 3), dtype=int))
            smooth = ndi.gaussian_filter(cimg.astype(np.float32), 0.8)
            maxfilt = ndi.maximum_filter(smooth, size=5, mode='constant', cval=-1.0)
            cache.clear()
            cache[fk] = (cimg, lab, smooth, maxfilt)
        cimg, lab, smooth, maxfilt = cache[fk]
        m = gt.pick_markers(cimg, lab == int(k[4]), primary, smooth=smooth, maxfilt=maxfilt)
        if len(m) != primary:
            missing.append(key + ':markers')
            continue
        out_rows.append(dict(
            repeat=k[0], time=k[1], field=k[2], channel=k[3], label=k[4],
            image=f'{k[1]}/{k[3]}{k[2]}.tif',
            area_px=area, bbox_x=int(r['bbox_x']), bbox_y=int(r['bbox_y']),
            bbox_w=int(r['bbox_w']), bbox_h=int(r['bbox_h']),
            vision_votes_class=votes_class, vision_votes_count=votes_count,
            consensus_superclass=sup, consensus_class=cons_cls,
            resolved_count_final=rc, primary_contribution=primary,
            marker_points_json=json.dumps(m), n_markers=len(m),
            crop_file=r['crop_file'], crop_sha256=r['crop_sha256'],
            crop_transform=r['crop_transform'], source=SOURCE,
            artifact100_500_as_one=art_one,
            primary_contribution_before_art_rule=primary_before,
        ))
    if missing:
        raise SystemExit(f'annotations incomplete: {len(missing)} missing/call-incomplete keys: {missing[:5]}')
    df = pd.DataFrame(out_rows).sort_values(['repeat', 'time', 'field', 'channel', 'label'])
    df.to_csv(ANN_CSV, index=False, encoding='utf-8-sig')
    df.to_csv(ANN_ART_CSV, index=False, encoding='utf-8-sig')
    m = json.load(open(MANIFEST, encoding='utf-8'))
    m['annotations_csv'] = ANN_CSV
    m['annotations_rows'] = int(len(df))
    m['annotations_built_at'] = datetime.now().isoformat(timespec='seconds')
    m['rule_art100_500_20261222'] = dict(
        description='100 < area_px <= 500 and consensus_superclass == artifact -> primary_contribution = 1',
        n_flagged_components=int(df.artifact100_500_as_one.sum()),
        primary_total_before=int(df.primary_contribution_before_art_rule.sum()),
        primary_total_after=int(df.primary_contribution.sum()),
        annotations_csv=os.path.basename(ANN_ART_CSV))
    with open(MANIFEST, 'w', encoding='utf-8') as fh:
        json.dump(m, fh, ensure_ascii=False, indent=1)
    print('wrote', ANN_CSV, 'rows', len(df), 'resolved', int((df.consensus_superclass == 'resolved').sum()),
          'primary_total', int(df.primary_contribution.sum()),
          'art100_500', int(df.artifact100_500_as_one.sum()), flush=True)
    print(df['consensus_superclass'].value_counts().to_dict(), flush=True)


def status():
    comp = pd.read_csv(COMP_CSV, keep_default_na=False) if os.path.exists(COMP_CSV) else None
    if comp is None:
        print('no components CSV — run --build-crops first')
        return
    resp = load_responses()
    tot = len(comp) * RUNS
    ok = sum(1 for k, v in resp.items() if v.get('status') == 'ok')
    err = sum(1 for k, v in resp.items() if v.get('status') != 'ok')
    print(f'components={len(comp)} calls_total={tot} ok={ok} err={err} remaining={tot - ok}', flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--build-crops', action='store_true')
    ap.add_argument('--call-api', action='store_true')
    ap.add_argument('--build-annotations', action='store_true')
    ap.add_argument('--status', action='store_true')
    ap.add_argument('--all', action='store_true')
    ap.add_argument('--workers', type=int, default=24)
    a = ap.parse_args()
    os.makedirs(PACKAGE, exist_ok=True)
    if a.all or a.build_crops:
        build_crops()
    if a.all or a.call_api:
        call_api_all(a.workers)
    if a.all or a.build_annotations:
        build_annotations()
    if a.status:
        status()
    if not any([a.build_crops, a.call_api, a.build_annotations, a.status, a.all]):
        ap.print_help()


if __name__ == '__main__':
    main()
