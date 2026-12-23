# -*- coding: utf-8 -*-
"""fumehood20_big_region_vision.py — vision-assisted reclassification of >500 px regions.

For the LIVE/DEAD fumehood-20min dataset (repeat 1 + repeat 2), every >500 px 8-connected
threshold component (bg mode + 40) is rendered as an isolated-mask crop and classified by the
DeepSeek Flash vision API with a fixed 7-class rubric. Three independent calls are made per crop.
The consensus rule is deterministic (see consensus_from_votes).

Primary counting rule (Option 1, "resolved bacterial-like detections"):
  consensus super-class 'resolved' (majority votes in {A, F}) -> median resolved_count of the
  supporting A/F votes (rounded half up); all other super-classes (dense_aggregate / artifact /
  uncertain) -> 0.
Sensitivity columns:
  option2_contribution = resolved count for 'resolved', legacy Find Maxima p40 peak count for
  'dense_aggregate' (E), 0 otherwise.
  option3_contribution = legacy p40 peak count for 'resolved' or 'dense_aggregate', 0 otherwise.

The raw API replies, crops and hashes are frozen so the counting script can rebuild offline.
"""
from __future__ import annotations

import argparse
import base64
import hashlib
import io
import json
import math
import os
import re
import statistics
import time as _time
import urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

import numpy as np
import pandas as pd
import tifffile
from PIL import Image, ImageDraw
from scipy import ndimage as ndi

DS = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
      'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/'
      'LIVE-DEAD_316L-control-fumehood-20min_20261218')
MIRROR = 'E:/LabToolbox/output/fumehood20_big_region_vision_20261221'
PACKAGE = os.path.join(DS, 'fumehood20_big_region_vision_20261221')
ANN_CSV = os.path.join(PACKAGE, 'fumehood20_big_region_vision_annotations_20261221.csv')
RESP_CSV = os.path.join(PACKAGE, 'fumehood20_big_region_vision_responses_20261221.csv')
MANIFEST = os.path.join(PACKAGE, 'fumehood20_big_region_vision_manifest_20261221.json')
CROPS_DIR = os.path.join(PACKAGE, 'crops')
ENV_FILE = r'C:/Users/PC/AppData/Local/hermes/.env'
API_URL = 'https://api.deepseek.com/chat/completions'
MODEL = 'deepseek-flash'
RUNS = 3
PROMPT_VERSION = 'BIGREGION_VISION_V1'
PX_UM = (46946.10 / (1392 * 1040)) ** 0.5  # 0.1801 um/px, same as the dataset calibration

PROMPT = """You are analysing ONE connected fluorescent region isolated from a 40x fluorescence microscopy image (bacterial LIVE/DEAD staining; one fluorescence channel; scale bar = 10 µm; bacteria are small rods ~0.5–2 µm).
The region boundary is isolated; everything outside the region is black. Pixels inside the region are shown with auto contrast.
Classify the region into exactly one of:
A = resolved bacteria cluster (multiple sharp, small, discrete puncta/rods visible; cells distinguishable)
B = out-of-focus light-spot / ring artifact (smooth concentric halo or donut around a tiny core, often round/symmetric; no distinct sharp bacterial puncta)
C = diffuse haze / glow / flare (broad smooth cloud, no discrete puncta)
D = streak / linear fiber artifact (thin smooth elongated line/band)
E = dense saturated aggregate (large bright merged mass; individual bacteria not resolvable)
F = mixed artifacts and bacteria
G = other/uncertain
Then estimate resolved_count: number of individual bacterium-like puncta/rods that are clearly visible as distinct objects inside the outlined region. For B, C, D, E set resolved_count = 0 unless you can explicitly see separate sharp puncta inside.
Also give confidence 0-1.
Return ONLY JSON: {"class":"A|B|C|D|E|F|G","resolved_count":integer,"confidence":0.0,"reason":"<=15 words"}"""

_PROMPT_SHA = hashlib.sha256(PROMPT.encode('utf-8')).hexdigest()

SUPER = {'A': 'resolved', 'F': 'resolved', 'E': 'dense_aggregate',
         'B': 'artifact', 'C': 'artifact', 'D': 'artifact', 'G': 'uncertain'}


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, 'rb') as fh:
        for chunk in iter(lambda: fh.read(1 << 20), b''):
            h.update(chunk)
    return h.hexdigest()


def _api_key():
    key = None
    for line in io.open(ENV_FILE, encoding='utf-8', errors='ignore'):
        m = re.match(r'\s*DEEPSEEK_API_KEY\s*=\s*(.+)\s*$', line)
        if m:
            key = m.group(1).strip().strip('"').strip("'")
    if not key:
        raise RuntimeError('DEEPSEEK_API_KEY not found in Hermes .env')
    return key


def make_iso_crop(c, mask, canvas=512):
    """Deterministic isolated-mask crop (PIL RGB PNG, auto contrast inside mask, 10 um bar)."""
    ys, xs = np.where(mask)
    y0, y1, x0, x1 = int(ys.min()), int(ys.max()) + 1, int(xs.min()), int(xs.max()) + 1
    pad = 12
    y0, x0 = max(0, y0 - pad), max(0, x0 - pad)
    y1, x1 = min(c.shape[0], y1 + pad), min(c.shape[1], x1 + pad)
    sub = c[y0:y1, x0:x1].copy()
    sm = mask[y0:y1, x0:x1]
    sub[~sm] = 0
    vmax = max(60.0, float(np.percentile(sub[sm], 99.8))) if sm.any() else 60.0
    disp = np.clip(sub / vmax * 255.0, 0, 255).astype(np.uint8)
    h, w = disp.shape
    side = max(h, w)
    sq = np.zeros((side, side), np.uint8)
    oy, ox = (side - h) // 2, (side - w) // 2
    sq[oy:oy + h, ox:ox + w] = disp
    scale = canvas / float(side)
    img = Image.fromarray(sq, mode='L').resize((canvas, canvas), Image.BILINEAR).convert('RGB')
    px10 = 10.0 / PX_UM * scale
    d = ImageDraw.Draw(img)
    x0b, y0b = 14, canvas - 18
    d.line([(x0b, y0b), (min(canvas - 4, x0b + px10), y0b)], fill=(255, 220, 0), width=3)
    d.text((x0b, y0b - 15), '10 µm', fill=(255, 220, 0))
    return img


def _image_to_bytes(img, quality=90):
    b = io.BytesIO()
    img.convert('RGB').save(b, format='JPEG', quality=quality)
    return b.getvalue()


def parse_vision_reply(content):
    """Parse one JSON object from model content; return dict or None."""
    if not isinstance(content, str):
        return None
    m = re.search(r'\{.*\}', content, re.S)
    if not m:
        return None
    try:
        obj = json.loads(m.group(0))
    except Exception:
        return None
    cls = str(obj.get('class', '')).strip().upper()
    if cls not in SUPER:
        return None
    rc = obj.get('resolved_count')
    try:
        if rc is None:
            rc = 0
        rcf = float(rc)
        if not math.isfinite(rcf) or rcf < 0:
            return None
        rci = int(round(rcf))
    except Exception:
        return None
    conf = obj.get('confidence')
    try:
        conf = float(conf)
    except Exception:
        conf = None
    return {'class': cls, 'resolved_count': rci,
            'confidence': conf, 'reason': str(obj.get('reason', ''))[:200]}


def call_vision_api(image_bytes, key, timeout=120, retries=4):
    """One DeepSeek Flash vision call. Returns dict with parsed class/count, raw content, status."""
    b64 = base64.b64encode(image_bytes).decode('ascii')
    body = {
        'model': MODEL,
        'messages': [{'role': 'user', 'content': [
            {'type': 'text', 'text': PROMPT},
            {'type': 'image_url', 'image_url': {'url': 'data:image/jpeg;base64,' + b64}}]}],
        'max_tokens': 500, 'temperature': 0, 'stream': False,
        'thinking': {'type': 'disabled'},
    }
    last_err = ''
    for attempt in range(1, retries + 1):
        t0 = _time.time()
        try:
            req = urllib.request.Request(API_URL, data=json.dumps(body).encode('utf-8'),
                                         headers={'Authorization': 'Bearer ' + key,
                                                  'Content-Type': 'application/json'})
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                payload = json.load(resp)
            content = payload['choices'][0]['message'].get('content', '')
            parsed = parse_vision_reply(content)
            elapsed = round(_time.time() - t0, 2)
            if parsed is not None:
                return dict(status='ok', **parsed, raw_content=content,
                            api_model=payload.get('model', MODEL),
                            response_id=payload.get('id', ''), usage=payload.get('usage', {}),
                            elapsed_s=elapsed, attempts=attempt)
            last_err = 'malformed JSON/fields: ' + str(content)[:200]
        except Exception as exc:
            last_err = f'{type(exc).__name__}: {str(exc)[:200]}'
            elapsed = round(_time.time() - t0, 2)
        if attempt < retries:
            _time.sleep(min(8, 1.5 * attempt))
    return dict(status='error', **{'class': 'MALFORMED', 'resolved_count': None, 'confidence': None,
                                   'reason': last_err}, raw_content='', api_model=MODEL,
                response_id='', usage={}, elapsed_s=elapsed, attempts=retries)


def superclass(cls):
    return SUPER.get(str(cls).upper(), 'uncertain')


def round_half_up(x):
    return int(math.floor(float(x) + 0.5))


def consensus_from_votes(votes):
    """Deterministic consensus from a list of parsed vote dicts (len 3 expected).

    Super-class majority needs >=2 of 3 votes. If no super-class has >=2 votes, consensus is
    'uncertain'. For 'resolved' the count is the median of resolved_count from supporting
    A/F votes, rounded half up. Other super-classes yield 0 primary contribution.
    Returns dict with consensus_superclass, resolved_count_final, supporting_votes, etc.
    """
    n = len(votes)
    if n == 0:
        return dict(consensus_superclass='uncertain', consensus_class='G', resolved_count_final=0,
                    supporting_count=0, votes_class='', votes_resolved_count='',
                    option2_contribution=0, option3_contribution=0)
    votes = [v for v in votes if v.get('status', 'ok') == 'ok' and v.get('class') in SUPER]
    classes = [v['class'] for v in votes]
    supers = [superclass(c) for c in classes]
    counts = {s: supers.count(s) for s in set(supers)}
    best = max(counts.items(), key=lambda kv: (kv[1], -['resolved', 'dense_aggregate', 'artifact', 'uncertain'].index(kv[0]))) if counts else None
    if best and best[1] >= 2:
        cons = best[0]
    else:
        cons = 'uncertain'
    support = [v for v in votes if superclass(v['class']) == cons] if cons == 'resolved' else []
    if cons == 'resolved' and support:
        vals = [int(v['resolved_count']) for v in support]
        med = statistics.median(vals)
        rc = round_half_up(med)
    else:
        rc = 0
    # modal raw class among votes (tie -> G/uncertain representative)
    if classes:
        cc = max(set(classes), key=lambda c: (classes.count(c), -ord(c)))
    else:
        cc = 'G'
    return dict(consensus_superclass=cons, consensus_class=cc, resolved_count_final=rc,
                supporting_count=len(support), votes_class='|'.join(classes) if classes else '',
                votes_resolved_count='|'.join('' if v.get('resolved_count') is None else str(v.get('resolved_count')) for v in votes),
                option2_contribution=rc if cons == 'resolved' else 0,
                option3_contribution=0)


def load_big_components():
    """Return audit rows with area>500 px for both repeats (unique 719 rows)."""
    frames = []
    for rep, fn in (('repeat1', 'fumehood20_component_audit_repeat1.csv'),
                    ('repeat2', 'fumehood20_component_audit_repeat2.csv')):
        d = pd.read_csv(os.path.join(DS, fn))
        d = d[d['area_px'] > 500].copy()
        d['repeat'] = rep
        frames.append(d)
    out = pd.concat(frames, ignore_index=True)
    out['key'] = (out['repeat'] + '|' + out['time'].astype(str) + '|' + out['field'].astype(int).astype(str) + '|'
                  + out['channel'] + '|' + out['label'].astype(int).astype(str))
    if out['key'].duplicated().any():
        raise RuntimeError('duplicate >500 px component keys')
    return out


def component_mask(rep, time, field, ch, label):
    dirn = 'repeat 1' if rep == 'repeat1' else 'repeat 2'
    ic = 'imagej_counts_clumpsplit' + ('_repeat2' if rep == 'repeat2' else '')
    raw = pd.read_csv(os.path.join(DS, ic, 'livedead_raw_counts.csv'))
    r = raw[(raw['time'] == time) & (raw['field'] == int(field))].iloc[0]
    img = tifffile.imread(os.path.join(DS, dirn, r['g_image' if ch == 'g' else 'r_image']))
    c = img[..., 1 if ch == 'g' else 0].astype(np.float32)
    bg = int(np.bincount(c.astype(np.uint8).ravel()).argmax())
    mask = c >= bg + 40
    lab, _ = ndi.label(mask, structure=np.ones((3, 3)))
    return c, lab == int(label)


def build_crops():
    """Write all crops and return mapping key -> crop filename."""
    os.makedirs(CROPS_DIR, exist_ok=True)
    big = load_big_components()
    for chunk in big.to_dict('records'):
        rep = chunk['repeat']; t = chunk['time']; f = int(chunk['field']); ch = chunk['channel']; lab = int(chunk['label'])
        c, m = component_mask(rep, t, f, ch, lab)
        img = make_iso_crop(c, m)
        fn = f'{rep}_{t}_f{f}_{ch}_L{lab}.png'
        img.save(os.path.join(CROPS_DIR, fn))
    return big


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--runs', type=int, default=RUNS)
    ap.add_argument('--offline', action='store_true', help='do not call API; require cached responses')
    ap.add_argument('--refresh', action='store_true', help='ignore cached responses and call API')
    ap.add_argument('--workers', type=int, default=10)
    a = ap.parse_args()
    os.makedirs(PACKAGE, exist_ok=True)
    os.makedirs(CROPS_DIR, exist_ok=True)
    key = None if a.offline else _api_key()

    big = load_big_components()
    # build crops if absent (deterministic)
    crop_map = {}
    for q in big.to_dict('records'):
        fn = f"{q['repeat']}_{q['time']}_f{int(q['field'])}_{q['channel']}_L{int(q['label'])}.png"
        p = os.path.join(CROPS_DIR, fn)
        if not os.path.exists(p):
            c, m = component_mask(q['repeat'], q['time'], int(q['field']), q['channel'], int(q['label']))
            make_iso_crop(c, m).save(p)
        crop_map[q['key']] = fn

    # load existing cached responses (key, run -> record)
    cached = {}
    if os.path.exists(RESP_CSV):
        old = pd.read_csv(RESP_CSV)
        for _, r in old.iterrows():
            k = f"{r['repeat']}|{r['time']}|{int(r['field'])}|{r['channel']}|{int(r['label'])}"
            cached[(k, int(r['run']))] = r.to_dict()
    records = []
    pending = []
    for q in big.to_dict('records'):
        k = q['key']; fn = crop_map[k]
        p = os.path.join(CROPS_DIR, fn)
        crop_sha = sha256_file(p)
        for run in range(1, a.runs + 1):
            ck = (k, run)
            rec = cached.get(ck)
            reuse = (rec is not None and not a.refresh and rec.get('crop_sha256') == crop_sha
                     and rec.get('prompt_sha256') == _PROMPT_SHA and rec.get('status') == 'ok')
            if reuse:
                records.append(rec)
                continue
            if a.offline:
                raise RuntimeError(f'offline mode: missing/invalid cache for {k} run {run}')
            base = dict(repeat=q['repeat'], time=q['time'], field=int(q['field']), channel=q['channel'],
                        label=int(q['label']), run=run, crop_file=fn, crop_sha256=crop_sha,
                        prompt_sha256=_PROMPT_SHA, prompt_version=PROMPT_VERSION, model=MODEL,
                        status='pending', **{'class': '', 'resolved_count': None, 'confidence': None,
                                              'reason': '', 'raw_content': '', 'api_model': '',
                                              'response_id': '', 'usage': '', 'elapsed_s': None, 'attempts': 0})
            pending.append((base, p))

    def _do_one(item):
        base, p = item
        with open(p, 'rb') as fh:
            img_bytes = fh.read()
        res = call_vision_api(img_bytes, key)
        rec = dict(base)
        rec.update(status=res['status'], **{'class': res['class'], 'resolved_count': res['resolved_count'],
                                            'confidence': res['confidence'], 'reason': res['reason'],
                                            'raw_content': res['raw_content'], 'api_model': res['api_model'],
                                            'response_id': res['response_id'], 'usage': json.dumps(res['usage']),
                                            'elapsed_s': res['elapsed_s'], 'attempts': res['attempts']})
        return rec

    if pending:
        print('calling API for', len(pending), 'responses with', a.workers, 'workers', flush=True)
        done = 0
        with ThreadPoolExecutor(max_workers=a.workers) as ex:
            futs = [ex.submit(_do_one, it) for it in pending]
            for f in as_completed(futs):
                records.append(f.result())
                done += 1
                if done % 200 == 0:
                    print('api', done, '/', len(pending), flush=True)
    print('total records', len(records), flush=True)
    resp_df = pd.DataFrame(records)
    resp_df.to_csv(RESP_CSV, index=False, encoding='utf-8-sig')
    # build annotations
    ann = []
    for q in big.to_dict('records'):
        k = q['key']; fn = crop_map[k]
        sub = resp_df[(resp_df['repeat'] == q['repeat']) & (resp_df['time'] == q['time']) &
                      (resp_df['field'] == int(q['field'])) & (resp_df['channel'] == q['channel']) &
                      (resp_df['label'] == int(q['label']))].sort_values('run')
        votes = []
        for _, r in sub.iterrows():
            votes.append(dict(status=r['status'], **{'class': r['class'], 'resolved_count': r['resolved_count']}))
        cons = consensus_from_votes(votes)
        legacy = int(q['n_peaks_p40'])
        # full Option 2/3 contributions using consensus
        if cons['consensus_superclass'] == 'resolved':
            o2 = cons['resolved_count_final']; o3 = legacy
        elif cons['consensus_superclass'] == 'dense_aggregate':
            o2 = legacy; o3 = legacy
        else:
            o2 = 0; o3 = 0
        ann.append(dict(repeat=q['repeat'], time=q['time'], field=int(q['field']), channel=q['channel'],
                        label=int(q['label']), image=q.get('image', ''), area_px=int(q['area_px']),
                        n_peaks_p40=legacy, legacy_contribution=legacy,
                        vision_votes_class=cons['votes_class'], vision_votes_count=cons['votes_resolved_count'],
                        vision_supporting_votes=cons['supporting_count'],
                        consensus_superclass=cons['consensus_superclass'],
                        consensus_class=cons['consensus_class'],
                        resolved_count_final=cons['resolved_count_final'],
                        primary_contribution=cons['resolved_count_final'],
                        option2_contribution=o2, option3_contribution=o3,
                        crop_file=fn, crop_sha256=sha256_file(os.path.join(CROPS_DIR, fn))))
    ann_df = pd.DataFrame(ann)
    ann_df.to_csv(ANN_CSV, index=False, encoding='utf-8-sig')
    # manifest
    manifest = dict(prompt_version=PROMPT_VERSION, prompt_sha256=_PROMPT_SHA, model=MODEL,
                    api_url=API_URL, temperature=0, thinking='disabled', runs=a.runs,
                    n_components=len(ann_df), n_responses=len(resp_df),
                    n_classes=int((resp_df['status'] == 'ok').sum()),
                    created_at=_time.strftime('%Y-%m-%d %H:%M:%S'),
                    annotation_csv=os.path.basename(ANN_CSV), response_csv=os.path.basename(RESP_CSV),
                    crops_dir='crops', crop_canvas=512, crop_scale_bar_um=10, px_um=PX_UM,
                    consensus='majority super-class >=2/3; resolved count = median of supporting A/F counts rounded half up; others 0')
    with open(MANIFEST, 'w', encoding='utf-8') as fh:
        json.dump(manifest, fh, ensure_ascii=False, indent=2)
    print('saved', ANN_CSV, 'rows', len(ann_df), 'responses', len(resp_df))
    print(ann_df['consensus_superclass'].value_counts().to_string())


if __name__ == '__main__':
    main()
