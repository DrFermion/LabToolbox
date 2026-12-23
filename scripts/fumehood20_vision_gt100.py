# -*- coding: utf-8 -*-
"""fumehood20_vision_gt100.py — vision counting for ALL >100 px regions (new 2026-12-22 rule).

Rules:
  * threshold = channel histogram mode + 40, 8-connected (scipy.ndimage.label — same labels as frozen
    2026-12-21 vision package);
  * small auto count (handled in the counting script) = 5–100 px components, one component = 1;
  * every region >100 px is reviewed by the DeepSeek Flash vision API (same A–G rubric / prompt as
    the frozen >500 px package, 3 independent calls, temperature 0, thinking disabled, deterministic
    consensus). Components already present in the frozen >500 px package (same key → label/area) are
    reused verbatim (source=reused_gt500_20261221); new 101–500 px regions are called fresh.
  * primary contribution = Option 1 resolved-only (majority A/F → median resolved_count of
    supporting votes, half up; dense_aggregate / artifact / uncertain → 0).
  * marker_points_json: deterministic visualization positions inside the region at local fluorescence
    maxima; count equals primary contribution (these are localization anchors for the AI count, NOT
    model-reported coordinates). Used by QC images and the manual counter UI.
  * Frozen package: <DS>/fumehood20_vision_gt100_20261222/ with crops, responses, annotations, manifest.

Commands:
  python -B fumehood20_vision_gt100.py --build-crops
  python -B fumehood20_vision_gt100.py --call-api --workers 24
  python -B fumehood20_vision_gt100.py --build-annotations
  python -B fumehood20_vision_gt100.py --status
"""
from __future__ import annotations

import argparse
import base64
import csv
import hashlib
import io
import json
import math
import os
import re
import statistics
import sys
import threading
import time as _time
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import datetime

import numpy as np
import pandas as pd
import tifffile
from PIL import Image
from scipy import ndimage as ndi

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import fumehood20_big_region_vision as oldv  # reuse exact crop/prompt/parsing/consensus

DS = oldv.DS
PACKAGE = os.path.join(DS, 'fumehood20_vision_gt100_20261222')
CROPS = os.path.join(PACKAGE, 'crops')
RESP_CSV = os.path.join(PACKAGE, 'fumehood20_vision_gt100_responses_20261222.csv')
ANN_CSV = os.path.join(PACKAGE, 'fumehood20_vision_gt100_annotations_20261222.csv')
MANIFEST = os.path.join(PACKAGE, 'fumehood20_vision_gt100_manifest_20261222.json')
COMP_CSV = os.path.join(PACKAGE, 'fumehood20_vision_gt100_components_20261222.csv')
OLD_ANN = oldv.ANN_CSV
OLD_CROPS = oldv.CROPS_DIR
MAXPX = 100
MINPX = 5
RUNS = 3
WRITE_LOCK = threading.Lock()


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def field_channels():
    rows = []
    for rep_key, rep_dir, ic in (('repeat1', 'repeat 1', 'imagej_counts_clumpsplit'),
                                 ('repeat2', 'repeat 2', 'imagej_counts_clumpsplit_repeat2')):
        raw = pd.read_csv(os.path.join(DS, ic, 'livedead_raw_counts.csv'))
        for _, r in raw.iterrows():
            for ch in ('g', 'r'):
                rows.append(dict(repeat_key=rep_key, repeat=f'Repeat {rep_key[-1]}',
                                 time=str(r['time']), field=int(r['field']), channel=ch,
                                 image=os.path.join(DS, rep_dir, r['g_image' if ch == 'g' else 'r_image'])))
    return rows


def read_channel(path, ch):
    a = tifffile.imread(path)
    if a.ndim == 2:
        c = a
    else:
        pref = 1 if ch == 'g' else 0
        scores = [int(a[..., i].max()) for i in range(a.shape[-1])]
        c = a[..., pref] if (pref < a.shape[-1] and scores[pref] > 0) else a[..., int(np.argmax(scores))]
    return np.ascontiguousarray(c.astype(np.uint8))


def pick_markers(c, mask, k, smooth=None, maxfilt=None):
    """Deterministic k marker positions inside mask at local intensity maxima (native x,y)."""
    if k <= 0 or not mask.any():
        return []
    if smooth is None:
        smooth = ndi.gaussian_filter(c.astype(np.float32), 0.8)
    if maxfilt is None:
        maxfilt = ndi.maximum_filter(smooth, size=5, mode='constant', cval=-1.0)
    peaks = np.argwhere((smooth == maxfilt) & mask)
    order = sorted([(float(smooth[y, x]), int(y), int(x)) for y, x in peaks], reverse=True)
    chosen = []
    for mind in (6, 4, 2, 1, 0):
        for _, y, x in order:
            if len(chosen) >= k:
                break
            if all((x - x2) ** 2 + (y - y2) ** 2 >= mind * mind for y2, x2 in chosen):
                chosen.append((y, x))
        if len(chosen) >= k:
            break
    if len(chosen) < k:
        ys, xs = np.where(mask)
        vals = c[ys, xs].astype(np.float32)
        idx = np.argsort(-vals)
        for j in idx:
            y, x = int(ys[j]), int(xs[j])
            if all((x - x2) ** 2 + (y - y2) ** 2 >= 1 for y2, x2 in chosen):
                chosen.append((y, x))
                if len(chosen) >= k:
                    break
    return [[int(x), int(y)] for y, x in chosen[:k]]


def crop_transform(shape, mask):
    """Same geometry as oldv.make_iso_crop (pad 12, square canvas 512)."""
    ys, xs = np.where(mask)
    y0, y1, x0, x1 = int(ys.min()), int(ys.max()) + 1, int(xs.min()), int(xs.max()) + 1
    pad = 12
    y0, x0 = max(0, y0 - pad), max(0, x0 - pad)
    y1, x1 = min(shape[0], y1 + pad), min(shape[1], x1 + pad)
    h, w = y1 - y0, x1 - x0
    side = max(h, w)
    oy, ox = (side - h) // 2, (side - w) // 2
    return dict(x0=x0, y0=y0, x1=x1, y1=y1, side=side, ox=ox, oy=oy, scale=512.0 / side, canvas=512)


def build_crops():
    os.makedirs(CROPS, exist_ok=True)
    old = pd.read_csv(OLD_ANN)
    old_map = {}
    for _, r in old.iterrows():
        k = (str(r['repeat']), str(r['time']), int(r['field']), str(r['channel']), int(r['label']))
        old_map[k] = r
    comp_rows = []
    reused = 0
    new = 0
    fcs = field_channels()
    print('building crops for', len(fcs), 'images', flush=True)
    for fi, fc in enumerate(fcs, 1):
        c = read_channel(fc['image'], fc['channel'])
        mode = int(np.bincount(c.ravel(), minlength=256).argmax())
        mask = c >= mode + 40
        labels, n = ndi.label(mask, structure=np.ones((3, 3), dtype=int))
        areas = np.bincount(labels.ravel(), minlength=n + 1)
        slices = ndi.find_objects(labels)
        big_ids = [i for i in range(1, n + 1) if areas[i] > MAXPX]
        for i in big_ids:
            k = (fc['repeat_key'], fc['time'], fc['field'], fc['channel'], int(i))
            comp = labels == i
            sl = slices[i - 1]
            y0, y1, x0, x1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
            tr = crop_transform(c.shape, comp)
            fn = f"{k[0]}_{k[1]}_f{k[2]}_{k[3]}_L{k[4]}.png"
            dst = os.path.join(CROPS, fn)
            if k in old_map:
                ro = old_map[k]
                if int(ro['area_px']) != int(areas[i]):
                    raise ValueError(f'old annotation area mismatch for {k}: {ro["area_px"]} vs {areas[i]}')
                src_old = os.path.join(OLD_CROPS, str(ro['crop_file']))
                if not os.path.exists(src_old):
                    raise FileNotFoundError(src_old)
                if not os.path.exists(dst) or sha256_file(dst) != sha256_file(src_old):
                    import shutil
                    shutil.copy2(src_old, dst)
                source = 'reused_gt500_20261221'
                reused += 1
            else:
                img = oldv.make_iso_crop(c, comp, canvas=512)
                img.save(dst)
                source = 'new_vision_20261222'
                new += 1
            comp_rows.append({
                'repeat_key': k[0], 'time': k[1], 'field': k[2], 'channel': k[3], 'label': k[4],
                'area_px': int(areas[i]), 'bbox_x': int(x0), 'bbox_y': int(y0),
                'bbox_w': int(x1 - x0), 'bbox_h': int(y1 - y0),
                'crop_file': fn, 'crop_sha256': sha256_file(dst), 'source': source,
                'crop_transform': json.dumps(tr),
            })
        if fi % 8 == 0 or fi == len(fcs):
            print(f'  {fi}/{len(fcs)} images; components={len(comp_rows)} reused={reused} new={new}', flush=True)
    # verify old >500 keys all covered and no old labels missing
    missing_old = [k for k in old_map if k not in {(r['repeat_key'], r['time'], r['field'], r['channel'], r['label']) for r in comp_rows}]
    if missing_old:
        raise ValueError(f'old >500 px keys missing from new >100 list: {len(missing_old)} e.g. {missing_old[:5]}')
    df = pd.DataFrame(comp_rows).sort_values(['repeat_key', 'time', 'field', 'channel', 'label'])
    df.to_csv(COMP_CSV, index=False, encoding='utf-8-sig')
    manifest = dict(version='GT100_V1_20261222', created=datetime.now().isoformat(timespec='seconds'),
                    rule=dict(minpx=MINPX, maxpx=MAXPX, offset=40, auto_small='5-100 px counts 1',
                              big='>100 px vision A-G 3-call consensus'),
                    prompt_version=oldv.PROMPT_VERSION, prompt_sha=oldv._PROMPT_SHA,
                    n_components=int(len(df)), n_reused_old=int(reused), n_new=int(new),
                    old_annotation=OLD_ANN, package=PACKAGE)
    with open(MANIFEST, 'w', encoding='utf-8') as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=1)
    print('manifest:', json.dumps(manifest, ensure_ascii=False), flush=True)


def call_api(image_bytes, key, timeout=120, retries=4):
    """Same request shape/parsing as old vision package (one call)."""
    b64 = base64.b64encode(image_bytes).decode('ascii')
    body = {
        'model': oldv.MODEL,
        'messages': [{'role': 'user', 'content': [
            {'type': 'text', 'text': oldv.PROMPT},
            {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + b64}}]}],
        'max_tokens': 500, 'temperature': 0, 'stream': False,
        'thinking': {'type': 'disabled'},
    }
    last_err = ''
    for attempt in range(1, retries + 1):
        t0 = _time.time()
        try:
            req = urllib.request.Request(oldv.API_URL, data=json.dumps(body).encode('utf-8'),
                                         headers={'Authorization': 'Bearer ' + key,
                                                  'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.load(resp)
            content = payload['choices'][0]['message'].get('content', '')
            parsed = oldv.parse_vision_reply(content)
            elapsed = round(_time.time() - t0, 2)
            if parsed is not None:
                return dict(status='ok', **parsed, raw_content=content,
                            api_model=payload.get('model', oldv.MODEL),
                            response_id=payload.get('id', ''), elapsed_s=elapsed, attempts=attempt)
            last_err = 'malformed JSON/fields: ' + str(content)[:200]
        except Exception as exc:
            last_err = f'{type(exc).__name__}: {str(exc)[:200]}'
            elapsed = round(_time.time() - t0, 2)
        if attempt < retries:
            _time.sleep(min(8, 1.5 * attempt))
    return dict(status='error', **{'class': '', 'resolved_count': None, 'confidence': None,
                                   'reason': last_err}, raw_content='', api_model=oldv.MODEL,
                response_id='', elapsed_s=elapsed, attempts=retries)


import urllib.request  # used by call_api


def _row_to_resp(row):
    return dict(key=row['key'], repeat_key=row['repeat_key'], time=row['time'], field=int(row['field']),
                channel=row['channel'], label=int(row['label']), run=int(row['run']),
                status=row.get('status', ''), **{'class': row.get('class', '')},
                resolved_count=row.get('resolved_count', ''), confidence=row.get('confidence', ''),
                reason=row.get('reason', ''), raw_content=row.get('raw_content', ''),
                api_model=row.get('api_model', ''), elapsed_s=row.get('elapsed_s', ''),
                attempts=row.get('attempts', ''))


def load_responses():
    if not os.path.exists(RESP_CSV):
        return {}
    d = pd.read_csv(RESP_CSV, keep_default_na=False)
    out = {}
    for _, r in d.iterrows():
        k = (str(r['key']), int(r['run']))
        out[k] = r.to_dict()
    return out


def save_responses(rows):
    if not rows:
        return
    keys = ['key', 'repeat_key', 'time', 'field', 'channel', 'label', 'run', 'status', 'class',
            'resolved_count', 'confidence', 'reason', 'raw_content', 'api_model', 'elapsed_s', 'attempts']
    tmp = RESP_CSV + '.tmp'
    with open(tmp, 'w', newline='', encoding='utf-8-sig') as fh:
        w = csv.DictWriter(fh, fieldnames=keys)
        w.writeheader()
        for r in rows:
            w.writerow({k: r.get(k, '') for k in keys})
    os.replace(tmp, RESP_CSV)


def call_api_all(workers=24):
    comp = pd.read_csv(COMP_CSV, keep_default_na=False)
    need = comp[comp['source'] == 'new_vision_20261222']
    tasks = []
    for _, r in need.iterrows():
        key = f"{r['repeat_key']}|{r['time']}|{int(r['field'])}|{r['channel']}|{int(r['label'])}"
        for run in range(1, RUNS + 1):
            tasks.append((key, run, r))
    cached = load_responses()
    done_keys = set(k for k in cached)
    todo = [t for t in tasks if (t[0], t[1]) not in cached or cached[(t[0], t[1])].get('status') != 'ok']
    print(f'total calls needed={len(tasks)} cached_ok={sum(1 for t in tasks if (t[0],t[1]) in cached and cached[(t[0],t[1])].get("status")=="ok")} todo={len(todo)} workers={workers}', flush=True)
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
        b = io.BytesIO(); img.save(b, format='JPEG', quality=90)
        res = call_api(b.getvalue(), api_key)
        row = dict(key=key, repeat_key=r['repeat_key'], time=r['time'], field=int(r['field']),
                   channel=r['channel'], label=int(r['label']), run=run,
                   status=res['status'], **{'class': res.get('class', '')},
                   resolved_count=res.get('resolved_count', ''), confidence=res.get('confidence', ''),
                   reason=res.get('reason', ''), raw_content=res.get('raw_content', ''),
                   api_model=res.get('api_model', ''), elapsed_s=res.get('elapsed_s', ''),
                   attempts=res.get('attempts', ''))
        return row

    with ThreadPoolExecutor(max_workers=workers) as ex:
        futs = [ex.submit(work, t) for t in todo]
        for fut in as_completed(futs):
            try:
                row = fut.result()
            except Exception as e:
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
                    # save every 30 results; use current rows
                    save_responses([_row_to_resp(r) for r in all_rows])
                    dt = _time.time() - t0
                    rate = completed / dt * 60 if dt > 0 else 0
                    print(f'progress {completed}/{len(todo)} ok={ok} err={err} rate={rate:.0f}/min elapsed={dt:.0f}s', flush=True)
    save_responses([_row_to_resp(r) for r in all_rows])
    print(f'done calls: ok={ok} err={err} total_rows={len(all_rows)}', flush=True)


def build_annotations():
    comp = pd.read_csv(COMP_CSV, keep_default_na=False)
    old = pd.read_csv(OLD_ANN)
    old_map = {}
    for _, r in old.iterrows():
        k = (str(r['repeat']), str(r['time']), int(r['field']), str(r['channel']), int(r['label']))
        old_map[k] = r
    resp = load_responses()
    # load images/masks once per field/channel to build markers
    fcs = {(f['repeat_key'], f['time'], f['field'], f['channel']): f for f in field_channels()}
    cache = {}
    out_rows = []
    missing = []
    for _, r in comp.iterrows():
        k = (r['repeat_key'], r['time'], int(r['field']), r['channel'], int(r['label']))
        key = f"{k[0]}|{k[1]}|{k[2]}|{k[3]}|{k[4]}"
        area = int(r['area_px'])
        if r['source'] == 'reused_gt500_20261221':
            ro = old_map[k]
            votes_class = str(ro['vision_votes_class'])
            votes_count = str(ro['vision_votes_count'])
            sup = str(ro['consensus_superclass'])
            cons_cls = str(ro['consensus_class'])
            rc = int(ro['resolved_count_final'])
            primary = int(ro['primary_contribution'])
            source = 'reused_gt500_20261221'
        else:
            vs = [resp.get((key, run)) for run in range(1, RUNS + 1)]
            if any(v is None or v.get('status') != 'ok' for v in vs):
                missing.append(key); continue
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
            primary = int(rc if sup == 'resolved' else 0)
            source = 'new_vision_20261222'
        # markers from mask (cache one image at a time)
        fk = (k[0], k[1], k[2], k[3])
        if fk not in cache:
            fc = fcs[fk]
            cimg = read_channel(fc['image'], fc['channel'])
            mode = int(np.bincount(cimg.ravel(), minlength=256).argmax())
            lab, n = ndi.label(cimg >= mode + 40, structure=np.ones((3, 3), dtype=int))
            smooth = ndi.gaussian_filter(cimg.astype(np.float32), 0.8)
            maxfilt = ndi.maximum_filter(smooth, size=5, mode='constant', cval=-1.0)
            # keep only one image/cache entry to bound memory
            cache.clear()
            cache[fk] = (cimg, lab, smooth, maxfilt)
        cimg, lab, smooth, maxfilt = cache[fk]
        m = pick_markers(cimg, lab == int(k[4]), primary, smooth=smooth, maxfilt=maxfilt)
        if len(m) != primary:
            # theoretically not reached; ensure count consistency
            missing.append(key + ':markers'); continue
        out_rows.append(dict(
            repeat=k[0], time=k[1], field=k[2], channel=k[3], label=k[4],
            image=(f"{k[1]}/{k[3]}{k[2]}.tif"),
            area_px=area, bbox_x=int(r['bbox_x']), bbox_y=int(r['bbox_y']),
            bbox_w=int(r['bbox_w']), bbox_h=int(r['bbox_h']),
            vision_votes_class=votes_class, vision_votes_count=votes_count,
            consensus_superclass=sup, consensus_class=cons_cls,
            resolved_count_final=rc, primary_contribution=primary,
            marker_points_json=json.dumps(m), n_markers=len(m),
            crop_file=r['crop_file'], crop_sha256=r['crop_sha256'],
            crop_transform=r['crop_transform'], source=source,
        ))
    if missing:
        raise SystemExit(f'annotations incomplete: {len(missing)} missing/call-incomplete keys: {missing[:5]}')
    df = pd.DataFrame(out_rows).sort_values(['repeat', 'time', 'field', 'channel', 'label'])
    df.to_csv(ANN_CSV, index=False, encoding='utf-8-sig')
    m = json.load(open(MANIFEST, encoding='utf-8'))
    m['annotations_csv'] = ANN_CSV
    m['annotations_rows'] = int(len(df))
    m['annotations_built_at'] = datetime.now().isoformat(timespec='seconds')
    with open(MANIFEST, 'w', encoding='utf-8') as fh:
        json.dump(m, fh, ensure_ascii=False, indent=1)
    print('wrote', ANN_CSV, 'rows', len(df), 'resolved', int((df.primary_contribution > 0).sum()),
          'primary_total', int(df.primary_contribution.sum()), flush=True)
    print(df['consensus_superclass'].value_counts().to_dict())


def status():
    comp = pd.read_csv(COMP_CSV, keep_default_na=False) if os.path.exists(COMP_CSV) else None
    resp = load_responses()
    if comp is None:
        print('no components CSV'); return
    need = comp[comp['source'] == 'new_vision_20261222']
    tot = len(need) * RUNS
    ok = sum(1 for k, v in resp.items() if v.get('status') == 'ok' and k[0].split('|')[0] == need['repeat_key'].iloc[0] or True)
    # count only new keys
    newkeys = {f"{r.repeat_key}|{r.time}|{int(r.field)}|{r.channel}|{int(r.label)}" for _, r in need.iterrows()}
    ok = sum(1 for k, v in resp.items() if k[0] in newkeys and v.get('status') == 'ok')
    err = sum(1 for k, v in resp.items() if k[0] in newkeys and v.get('status') != 'ok')
    print(f'components={len(comp)} old_reused={int((comp.source=="reused_gt500_20261221").sum())} new={len(need)} new_calls_total={tot} ok={ok} err={err} remaining={tot-ok}', flush=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--build-crops', action='store_true')
    ap.add_argument('--call-api', action='store_true')
    ap.add_argument('--build-annotations', action='store_true')
    ap.add_argument('--status', action='store_true')
    ap.add_argument('--workers', type=int, default=24)
    a = ap.parse_args()
    os.makedirs(PACKAGE, exist_ok=True)
    if a.build_crops: build_crops()
    if a.call_api: call_api_all(a.workers)
    if a.build_annotations: build_annotations()
    if a.status: status()
    if not any([a.build_crops, a.call_api, a.build_annotations, a.status]):
        ap.print_help()


if __name__ == '__main__':
    main()
