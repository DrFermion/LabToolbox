# -*- coding: utf-8 -*-
"""manual_counter_server.py — local manual counter for LIVE/DEAD >500 px regions.

Default dataset: LIVE-DEAD_316L-control-fumehood-20min_20261218 (repeat 1 / repeat 2).
Rules (default; change with CLI flags):
  * auto-count: threshold = channel histogram mode + 40, 8-connected components,
    5–100 px regions each count once (controlled by --minpx/--maxpx, default 5/100);
  * regions >100 px are outlined, assigned to the frozen >100 px vision annotations (if provided),
    and the operator may still click bacteria inside them for the manual training project;
    clicks are saved immediately to JSON in --out/annotations;
  * "Export" writes CSVs and a training pack (isolated crops + masks + manifest, same
    crop transform as the frozen Flash-vision crops) for algorithm iteration/evaluation.

Run:
  env -u PYTHONPATH "C:/Users/PC/miniconda3/python.exe" -B E:/LabToolbox/scripts/manual_counter_server.py
Optional: --dataset <root> --out <project dir> --port 8765 --no-browser --minpx 5 --maxpx 100
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import mimetypes
import os
import re
import sys
import threading
import time
import webbrowser
from collections import OrderedDict
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import urlparse, unquote

import cv2
import numpy as np
from scipy import ndimage as ndi
import tifffile
from PIL import Image, ImageDraw

HERE = os.path.dirname(os.path.abspath(__file__))
UI_DIR = os.path.join(HERE, 'manual_counter_ui')
DEFAULT_DATASET = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
                   'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/'
                   'LIVE-DEAD_316L-control-fumehood-20min_20261218')
DEFAULT_OUT = ('F:/OneDrive - University of Dundee/Ruinong_Pan_Personal/'
               'Manual_counter_fumehood20_20261222')
DEFAULT_ANN = ('F:/OneDrive - University of Dundee/Svetlana Zolotovskaya (Staff) 的文件 - '
               'Ruinong Pan_Antibacterial Surfaces/Live_Dead Bacteria Test/'
               'LIVE-DEAD_316L-control-fumehood-20min_20261218/'
               'fumehood20_vision_gt100_20261222/fumehood20_vision_gt100_annotations_20261222_art100_500.csv')
PX_UM = (46946.10 / (1392 * 1040)) ** 0.5
ORDER_T = {'3h': 0, '5h': 1, '7h': 2, '24h': 3}


def _jsonable(o):
    if isinstance(o, (np.integer,)):
        return int(o)
    if isinstance(o, (np.floating,)):
        return float(o)
    if isinstance(o, np.ndarray):
        return o.tolist()
    if isinstance(o, dict):
        return {str(k): _jsonable(v) for k, v in o.items()}
    if isinstance(o, (list, tuple)):
        return [_jsonable(v) for v in o]
    return o


def point_in_poly(x, y, poly):
    inside = False
    if not poly or len(poly) < 3:
        return False
    j = len(poly) - 1
    for i in range(len(poly)):
        xi, yi = poly[i][0], poly[i][1]
        xj, yj = poly[j][0], poly[j][1]
        if ((yi > y) != (yj > y)) and (x < (xj - xi) * (y - yi) / (yj - yi + 1e-12) + xi):
            inside = not inside
        j = i
    return inside


def iso_crop_pair(img: np.ndarray, mask: np.ndarray, canvas: int = 512):
    """Deterministic isolated-mask 512x512 RGB crop + aligned binary mask (same transform as frozen crops)."""
    ys, xs = np.where(mask)
    if len(ys) == 0:
        return None, None, None
    y0, y1, x0, x1 = int(ys.min()), int(ys.max()) + 1, int(xs.min()), int(xs.max()) + 1
    pad = 12
    y0, x0 = max(0, y0 - pad), max(0, x0 - pad)
    y1, x1 = min(img.shape[0], y1 + pad), min(img.shape[1], x1 + pad)
    sub = img[y0:y1, x0:x1].copy()
    sm = mask[y0:y1, x0:x1]
    sub[~sm] = 0
    vmax = max(60.0, float(np.percentile(sub[sm], 99.8))) if sm.any() else 60.0
    disp = np.clip(sub / vmax * 255.0, 0, 255).astype(np.uint8)
    h, w = disp.shape
    side = max(h, w)
    sq = np.zeros((side, side), np.uint8)
    msq = np.zeros((side, side), np.uint8)
    oy, ox = (side - h) // 2, (side - w) // 2
    sq[oy:oy + h, ox:ox + w] = disp
    msq[oy:oy + h, ox:ox + w] = (sm.astype(np.uint8) * 255)
    scale = canvas / float(side)
    crop = Image.fromarray(sq, mode='L').resize((canvas, canvas), Image.BILINEAR).convert('RGB')
    mcrop = Image.fromarray(msq, mode='L').resize((canvas, canvas), Image.NEAREST)
    px10 = 10.0 / PX_UM * scale
    d = ImageDraw.Draw(crop)
    x0b, y0b = 14, canvas - 18
    d.line([(x0b, y0b), (min(canvas - 4, x0b + px10), y0b)], fill=(255, 220, 0), width=3)
    d.text((x0b, y0b - 15), '10 µm', fill=(255, 220, 0))
    transform = dict(x0=x0, y0=y0, x1=x1, y1=y1, side=side, ox=ox, oy=oy, scale=scale, canvas=canvas)
    return crop, mcrop, transform


class Project:
    def __init__(self, args):
        self.args = args
        self.dataset = os.path.abspath(args.dataset)
        self.out = os.path.abspath(args.out)
        self.minpx = int(args.minpx)
        self.maxpx = int(args.maxpx)
        self.offset = int(args.thresh_offset)
        self.title = args.title or 'Manual counter · LIVE/DEAD'
        self.lock = threading.RLock()
        self.fields = []          # ordered list of field dicts
        self.field_by_id = {}
        self.meta = {}            # (fid,ch)->{small_count,n_big}
        self.chan_cache = OrderedDict()  # (fid,ch)->analysis; LRU max 4
        self.vision = {}          # (rep_key,time,field,ch,label)->dict
        self.vision_available = False
        self.ann = {}             # (fid,ch)->{'points':[], 'reviewed_regions':[]}
        self.created = datetime.now().isoformat(timespec='seconds')
        os.makedirs(os.path.join(self.out, 'annotations'), exist_ok=True)
        os.makedirs(os.path.join(self.out, 'exports'), exist_ok=True)
        self._discover()
        self._load_vision()
        self._load_annotations()

    # ---------- discovery
    def _discover(self):
        if not os.path.isdir(self.dataset):
            raise SystemExit(f'dataset not found: {self.dataset}')
        reps = []
        for name in sorted(os.listdir(self.dataset)):
            p = os.path.join(self.dataset, name)
            if not os.path.isdir(p):
                continue
            m = re.match(r'repeat\s*([12])', name.strip(), re.I)
            if not m:
                continue
            reps.append((f'repeat{m.group(1)}', f'Repeat {m.group(1)}', p))
        if not reps:
            raise SystemExit(f'no repeat 1 / repeat 2 directories found under {self.dataset}')
        for rep_key, rep_label, rep_dir in sorted(reps):
            time_dirs = []
            for tname in os.listdir(rep_dir):
                tp = os.path.join(rep_dir, tname)
                if os.path.isdir(tp):
                    tm = re.match(r'^(\d+(?:\.\d+)?)\s*h$', tname.strip(), re.I)
                    if tm:
                        time_dirs.append((tname.strip(), tp, float(tm.group(1))))
            if not time_dirs:
                # time folders may themselves be the repeat directory? not for this dataset
                continue
            time_dirs.sort(key=lambda x: x[2])
            for tlabel, tdir, th in time_dirs:
                channels = {}
                fmap = {}
                for fn in os.listdir(tdir):
                    m = re.match(r'^([gr])(\d+)\.tif{1,2}$', fn, re.I)
                    if m:
                        ch, num = m.group(1).lower(), int(m.group(2))
                        fmap.setdefault(num, {})[ch] = os.path.join(tdir, fn)
                for num in sorted(fmap):
                    chs = fmap[num]
                    fid = f'{rep_key}|{tlabel}|{num}'
                    f = dict(id=fid, repeat_key=rep_key, repeat=rep_label, time=tlabel,
                             field=num, label=f'{rep_label} · {tlabel} · Field {num}',
                             images=chs)
                    self.fields.append(f)
                    self.field_by_id[fid] = f

    def _load_vision(self):
        p = self.args.annotations or DEFAULT_ANN
        self.vision_available = os.path.exists(p)
        if not self.vision_available:
            print('WARNING: vision annotation table not found:', p)
            return
        try:
            import pandas as pd
            d = pd.read_csv(p, keep_default_na=False)
            for _, r in d.iterrows():
                key = (str(r['repeat']).strip(), str(r['time']).strip(), int(r['field']),
                       str(r['channel']).strip(), int(r['label']))
                markers = []
                if 'marker_points_json' in d.columns:
                    try:
                        markers = json.loads(str(r['marker_points_json']))
                    except Exception:
                        markers = []
                self.vision[key] = dict(
                    superclass=str(r['consensus_superclass']),
                    resolved_count=int(r['resolved_count_final']),
                    primary=int(r['primary_contribution']),
                    votes_class=str(r['vision_votes_class']),
                    votes_count=str(r['vision_votes_count']),
                    crop_file=str(r['crop_file']),
                    markers=markers,
                )
        except Exception as e:
            print('WARNING: could not load frozen vision annotations:', e)
            self.vision = {}
            self.vision_available = False

    # ---------- annotations persistence
    def ann_path(self, fid, ch):
        return os.path.join(self.out, 'annotations', f'{fid.replace("|", "__")}__{ch}.json')

    def _load_annotations(self):
        adir = os.path.join(self.out, 'annotations')
        for fn in os.listdir(adir):
            if not fn.endswith('.json'):
                continue
            try:
                with open(os.path.join(adir, fn), encoding='utf-8') as fh:
                    obj = json.load(fh)
                fid, ch = obj.get('field_id'), obj.get('channel')
                if fid in self.field_by_id and ch in ('g', 'r'):
                    self.ann[(fid, ch)] = self._norm_ann(obj)
            except Exception as e:
                print('WARNING: bad annotation file', fn, e)

    @staticmethod
    def _norm_ann(obj):
        pts = []
        for p in obj.get('points', []) or []:
            pts.append({'x': float(p['x']), 'y': float(p['y']),
                        'region_label': int(p['region_label'])})
        rev = sorted({int(x) for x in (obj.get('reviewed_regions') or [])})
        return {'points': pts, 'reviewed_regions': rev, 'updated_at': obj.get('updated_at')}

    def get_ann(self, fid, ch):
        a = self.ann.get((fid, ch))
        if a is None:
            a = {'points': [], 'reviewed_regions': [], 'updated_at': None}
        # points imply reviewed
        rev = set(a.get('reviewed_regions') or [])
        rev.update(int(p['region_label']) for p in a.get('points', []))
        return {'points': [dict(p) for p in a.get('points', [])],
                'reviewed_regions': sorted(rev), 'updated_at': a.get('updated_at')}

    def save_ann(self, fid, ch, payload):
        f = self.field_by_id.get(fid)
        if f is None or ch not in ('g', 'r'):
            raise ValueError('unknown field/channel')
        if ch not in f['images']:
            raise ValueError('channel image missing')
        an = self.analyze(fid, ch)
        big = {r['label']: r for r in an['big_regions']}
        img = an['img']
        h, w = img.shape[:2]
        labels = an['labels']
        pts = []
        for i, p in enumerate(payload.get('points', []) or []):
            try:
                x = float(p['x']); y = float(p['y']); lab = int(p['region_label'])
            except Exception:
                raise ValueError(f'bad point #{i}')
            if not (0 <= x < w and 0 <= y < h):
                raise ValueError(f'point #{i} outside image: ({x:.1f},{y:.1f})')
            if lab not in big:
                raise ValueError(f'point #{i} region_label {lab} is not a >{self.maxpx} px region')
            ix, iy = int(np.floor(x)), int(np.floor(y))
            # accept the exact pixel (and a 1-px boundary tolerance) if it belongs to the label
            y0, y1 = max(0, iy - 1), min(h, iy + 2)
            x0, x1 = max(0, ix - 1), min(w, ix + 2)
            if not (labels[y0:y1, x0:x1] == lab).any() and not point_in_poly(x, y, big[lab].get('polygon', [])):
                raise ValueError(f'point #{i} ({x:.1f},{y:.1f}) is not inside region {lab}')
            pts.append({'x': round(x, 2), 'y': round(y, 2), 'region_label': lab})
        reviewed = set()
        for l in payload.get('reviewed_regions', []) or []:
            try:
                l = int(l)
            except Exception:
                raise ValueError('bad reviewed region id')
            if l not in big:
                raise ValueError(f'reviewed region {l} is not a big region')
            reviewed.add(l)
        reviewed.update(p['region_label'] for p in pts)
        with self.lock:
            obj = {'field_id': fid, 'channel': ch, 'repeat': f['repeat'],
                   'time': f['time'], 'field': f['field'],
                   'points': pts, 'reviewed_regions': sorted(reviewed),
                   'updated_at': datetime.now().isoformat(timespec='seconds')}
            fin = self.ann_path(fid, ch)
            tmp = fin + '.tmp'
            with open(tmp, 'w', encoding='utf-8') as fh:
                json.dump(obj, fh, ensure_ascii=False, indent=1)
            os.replace(tmp, fin)
            self.ann[(fid, ch)] = self._norm_ann(obj)
            return self.get_ann(fid, ch)

    # ---------- image / segmentation
    def _channel_array(self, path, ch):
        a = tifffile.imread(path)
        if a.ndim == 2:
            c = a
        elif a.ndim == 3:
            if a.shape[-1] == 1:
                c = a[..., 0]
            else:
                pref = 1 if ch == 'g' else 0
                scores = [int(a[..., i].max()) for i in range(a.shape[-1])]
                if pref < a.shape[-1] and scores[pref] > 0:
                    c = a[..., pref]
                else:
                    c = a[..., int(np.argmax(scores))]
        else:
            raise ValueError(f'unsupported TIFF shape {a.shape}')
        if c.dtype != np.uint8:
            mx = float(c.max()) if c.size else 0.0
            c = np.clip(c.astype(np.float32) * (255.0 / mx), 0, 255).astype(np.uint8) if mx > 0 else np.zeros_like(c, np.uint8)
        return np.ascontiguousarray(c)

    def analyze(self, fid, ch):
        key = (fid, ch)
        with self.lock:
            if key in self.chan_cache:
                self.chan_cache.move_to_end(key)
                return self.chan_cache[key]
        f = self.field_by_id.get(fid)
        if f is None or ch not in f['images']:
            raise ValueError('channel not available')
        img = self._channel_array(f['images'][ch], ch)
        mode = int(np.bincount(img.ravel(), minlength=256).argmax())
        th = mode + self.offset
        mask = img >= th
        # scipy.ndimage.label (8-connected, structure ones(3,3)) — same labelling as the frozen
        # Flash-vision package (fumehood20_big_region_vision.py::component_mask), so region labels match.
        labels, n = ndi.label(mask, structure=np.ones((3, 3), dtype=int))
        flat = labels.ravel()
        areas = np.bincount(flat, minlength=n + 1)
        H, W = img.shape[:2]
        yy = np.repeat(np.arange(H, dtype=np.float64), W)
        xx = np.tile(np.arange(W, dtype=np.float64), H)
        sumx = np.bincount(flat, weights=xx, minlength=n + 1)
        sumy = np.bincount(flat, weights=yy, minlength=n + 1)
        slices = ndi.find_objects(labels)
        small_ids, big_ids = [], []
        for i in range(1, n + 1):
            a = int(areas[i])
            if self.minpx <= a <= self.maxpx:
                small_ids.append(i)
            elif a > self.maxpx:
                big_ids.append(i)
        small_markers = []
        for i in small_ids:
            a = float(areas[i])
            cx, cy = (sumx[i] / a if a else 0.0), (sumy[i] / a if a else 0.0)
            r = float(np.clip(np.sqrt(a / np.pi), 1.2, 5.0))
            small_markers.append([round(float(cx), 1), round(float(cy), 1), round(r, 1)])
        big_regions = []
        H, W = img.shape[:2]
        big_lo = np.zeros((H, W), np.uint8)
        big_hi = np.zeros((H, W), np.uint8)
        if len(big_ids) > 65534:
            raise ValueError(f'too many >{self.maxpx} px regions in one channel ({len(big_ids)})')
        rep_key = f['repeat_key']
        for idx, i in enumerate(sorted(big_ids)):
            comp = (labels == i).astype(np.uint8)
            contours, _ = cv2.findContours(comp, cv2.RETR_EXTERNAL, cv2.CHAIN_APPROX_SIMPLE)
            cnt = max(contours, key=cv2.contourArea) if contours else np.array([])
            if len(cnt):
                ap = cv2.approxPolyDP(cnt, 1.0, True).reshape(-1, 2)
                poly = [[int(x), int(y)] for x, y in ap]
            else:
                poly = []
            sl = slices[i - 1]
            y0, y1, x0, x1 = sl[0].start, sl[0].stop, sl[1].start, sl[1].stop
            area = int(areas[i])
            cx, cy = (sumx[i] / area if area else 0.0), (sumy[i] / area if area else 0.0)
            vinfo = self.vision.get((rep_key, f['time'], int(f['field']), ch, int(i)))
            v = idx + 1
            cm = comp.astype(bool)
            big_lo[cm] = v & 255
            big_hi[cm] = (v >> 8) & 255
            big_regions.append(dict(index=idx + 1, label=int(i), area=area,
                                    bbox=[int(x0), int(y0), int(x1 - x0), int(y1 - y0)],
                                    centroid=[round(float(cx), 1), round(float(cy), 1)],
                                    polygon=poly, vision=vinfo))
        res = dict(fid=fid, channel=ch, img=img, labels=labels, mode=mode, thresh=th,
                   small_count=len(small_ids), small_markers=small_markers,
                   big_regions=big_regions, big_lo=big_lo, big_hi=big_hi)
        with self.lock:
            self.chan_cache[key] = res
            self.chan_cache.move_to_end(key)
            while len(self.chan_cache) > 4:
                self.chan_cache.popitem(last=False)
        return res

    def meta_counts(self, fid, ch):
        key = (fid, ch)
        if key in self.meta:
            return self.meta[key]
        an = self.analyze(fid, ch)
        m = {'small_count': an['small_count'], 'n_big': len(an['big_regions']),
             'big_labels': [int(r['label']) for r in an['big_regions']]}
        self.meta[key] = m
        return m

    def project_info(self):
        """Fast project summary (no image analysis); field data are loaded on demand."""
        fields = []
        with self.lock:
            for f in self.fields:
                chs = {}
                for ch in ('g', 'r'):
                    if ch not in f['images']:
                        chs[ch] = {'available': False}
                        continue
                    ann = self.get_ann(f['id'], ch)
                    chs[ch] = {'available': True, 'manual_points': len(ann['points']),
                               'reviewed_count': len(ann['reviewed_regions']),
                               'updated_at': ann.get('updated_at')}
                fields.append({'id': f['id'], 'repeat_key': f['repeat_key'], 'repeat': f['repeat'],
                               'time': f['time'], 'field': f['field'], 'label': f['label'],
                               'channels': chs})
        return {'title': self.title, 'dataset': self.dataset, 'out': self.out,
                'rule': {'minpx': self.minpx, 'maxpx': self.maxpx, 'offset': self.offset},
                'vision_available': self.vision_available, 'fields': fields}

    def field_info(self, fid):
        f = self.field_by_id.get(fid)
        if f is None:
            raise ValueError('unknown field')
        out = {'id': f['id'], 'repeat_key': f['repeat_key'], 'repeat': f['repeat'],
               'time': f['time'], 'field': f['field'], 'label': f['label'], 'channels': {}}
        with self.lock:
            for ch in ('g', 'r'):
                if ch not in f['images']:
                    out['channels'][ch] = {'available': False}
                    continue
                an = self.analyze(fid, ch)
                ann = self.get_ann(fid, ch)
                counts = {'small': an['small_count'],
                          'manual_big': len(ann['points']),
                          'manual_total': an['small_count'] + len(ann['points'])}
                regions = an['big_regions']
                vt = sum(int(r['vision']['primary']) for r in regions if r.get('vision'))
                vresn = sum(1 for r in regions if r.get('vision') and int(r['vision']['primary']) > 0)
                counts['vision_big_total'] = int(vt) if self.vision_available else None
                counts['vision_resolved_regions'] = int(vresn) if self.vision_available else None
                counts['vision_total_pooled'] = (int(an['small_count']) + int(vt)) if self.vision_available else None
                out['channels'][ch] = {
                    'available': True,
                    'image_url': f'/api/image/{fid}/{ch}.png',
                    'bigmask_url': f'/api/bigmask/{fid}/{ch}.png',
                    'small_count': an['small_count'],
                    'small_markers': an['small_markers'],
                    'big_regions': regions,
                    'annotation': ann,
                    'counts': counts,
                }
        return out

    # ---------- exports
    def export(self):
        stamp = datetime.now().strftime('%Y%m%d_%H%M%S')
        edir = os.path.join(self.out, 'exports', f'export_{stamp}')
        tdir = os.path.join(edir, 'training_pack')
        os.makedirs(os.path.join(tdir, 'crops'), exist_ok=True)
        os.makedirs(os.path.join(tdir, 'masks'), exist_ok=True)
        points_rows, region_rows, field_rows, manifest_rows = [], [], [], []
        n_crops = 0
        for f in self.fields:
            fid = f['id']
            for ch in ('g', 'r'):
                if ch not in f['images']:
                    continue
                an = self.analyze(fid, ch)
                ann = self.get_ann(fid, ch)
                pts = ann['points']
                reviewed = set(ann['reviewed_regions'])
                counts_by_label = {}
                for p in pts:
                    counts_by_label[p['region_label']] = counts_by_label.get(p['region_label'], 0) + 1
                big_labels = set()
                vt = 0
                for r in an['big_regions']:
                    lab = r['label']
                    big_labels.add(lab)
                    is_rev = lab in reviewed
                    mc = int(counts_by_label.get(lab, 0)) if is_rev else 0
                    vis = r.get('vision') or {}
                    vt += int(vis.get('primary', 0)) if vis else 0
                    region_rows.append({
                        'repeat': f['repeat'], 'repeat_key': f['repeat_key'], 'time': f['time'],
                        'field': f['field'], 'channel': ch, 'region_label': lab,
                        'area_px': r['area'], 'bbox_x': r['bbox'][0], 'bbox_y': r['bbox'][1],
                        'bbox_w': r['bbox'][2], 'bbox_h': r['bbox'][3],
                        'reviewed': int(is_rev), 'manual_count': mc,
                        'auto_vision_class': vis.get('superclass', ''),
                        'auto_vision_resolved_count': vis.get('resolved_count', ''),
                        'auto_vision_primary': vis.get('primary', ''),
                        'auto_vision_markers_native': json.dumps(vis.get('markers', []), ensure_ascii=False) if vis else '',
                        'vision_minus_manual': (int(vis.get('primary')) - mc) if (is_rev and vis) else '',
                    })
                    if is_rev:
                        lab_pts = [p for p in pts if p['region_label'] == lab]
                        comp = (an['labels'] == lab)
                        key = f"{f['repeat_key']}_{f['time']}_f{f['field']}_{ch}_L{lab}"
                        crop, mcrop, tr = iso_crop_pair(an['img'], comp)
                        crop_rel = mask_rel = ''
                        if crop is not None:
                            crop_rel = f'training_pack/crops/{key}.png'
                            mask_rel = f'training_pack/masks/{key}.png'
                            crop.save(os.path.join(edir, crop_rel))
                            mcrop.save(os.path.join(edir, mask_rel))
                            n_crops += 1
                        # crop coordinates of manual points
                        crop_pts = []
                        if tr:
                            for p in lab_pts:
                                cx = (p['x'] - tr['x0'] + tr['ox']) / tr['side'] * tr['canvas']
                                cy = (p['y'] - tr['y0'] + tr['oy']) / tr['side'] * tr['canvas']
                                crop_pts.append([round(cx, 1), round(cy, 1)])
                        manifest_rows.append({
                            'key': key, 'repeat': f['repeat'], 'repeat_key': f['repeat_key'],
                            'time': f['time'], 'field': f['field'], 'channel': ch,
                            'region_label': lab, 'area_px': r['area'],
                            'bbox_x': r['bbox'][0], 'bbox_y': r['bbox'][1],
                            'bbox_w': r['bbox'][2], 'bbox_h': r['bbox'][3],
                            'manual_count': mc,
                            'auto_vision_class': vis.get('superclass', ''),
                            'auto_vision_resolved_count': vis.get('resolved_count', ''),
                            'auto_vision_primary': vis.get('primary', ''),
                            'auto_vision_markers_native': json.dumps(vis.get('markers', []), ensure_ascii=False) if vis else '',
                            'crop_file': crop_rel, 'mask_file': mask_rel,
                            'manual_points_native': json.dumps([[p['x'], p['y']] for p in lab_pts], ensure_ascii=False),
                            'manual_points_crop': json.dumps(crop_pts, ensure_ascii=False),
                            'crop_transform': json.dumps(tr, ensure_ascii=False) if tr else '',
                        })
                for p in pts:
                    points_rows.append({'repeat': f['repeat'], 'repeat_key': f['repeat_key'],
                                        'time': f['time'], 'field': f['field'], 'channel': ch,
                                        'region_label': p['region_label'],
                                        'x': p['x'], 'y': p['y'],
                                        'updated_at': ann.get('updated_at', '')})
                field_rows.append({
                    'repeat': f['repeat'], 'repeat_key': f['repeat_key'], 'time': f['time'],
                    'field': f['field'], 'channel': ch,
                    'auto_small_px_rule': f'{self.minpx}-{self.maxpx}',
                    'auto_small_count': an['small_count'],
                    'manual_big_points': len(pts),
                    'manual_total': an['small_count'] + len(pts),
                    'big_regions_total': len(an['big_regions']),
                    'big_regions_reviewed': len(reviewed & big_labels),
                    'auto_vision_big_total': int(vt) if self.vision_available else '',
                    'auto_vision_total_pooled': (int(an['small_count']) + int(vt)) if self.vision_available else '',
                    'updated_at': ann.get('updated_at', ''),
                })
        def write_csv(name, rows):
            if not rows:
                return
            path = os.path.join(edir, name)
            with open(path, 'w', newline='', encoding='utf-8-sig') as fh:
                w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
                w.writeheader(); w.writerows(rows)
        write_csv('annotations_points.csv', points_rows)
        write_csv('region_annotations.csv', region_rows)
        write_csv('field_summary.csv', field_rows)
        write_csv('training_pack/manifest.csv', manifest_rows)
        with open(os.path.join(tdir, 'manifest.jsonl'), 'w', encoding='utf-8') as fh:
            for r in manifest_rows:
                fh.write(json.dumps(r, ensure_ascii=False) + '\n')
        readme = f'''Manual counter export — {stamp}
Dataset: {self.dataset}
Rule: threshold = channel histogram mode + {self.offset}, 8-connected; {self.minpx}-{self.maxpx} px auto count = 1 component; >{self.maxpx} px manual clicks.
Semantics: manual_count is the number of operator clicks in a reviewed >{self.maxpx} px region; reviewed=1 includes explicit zero-count markings.
Files:
  annotations_points.csv      one row per manual click (native image pixel x,y; region_label)
  region_annotations.csv      one row per >{self.maxpx} px region (all fields/channels; reviewed, manual_count, auto_vision comparison)
  field_summary.csv           per field/channel auto small count, manual big count, auto vision totals
  training_pack/manifest.csv  reviewed-region crops + masks + manual points (native and 512-crop coordinates)
  training_pack/crops/*.png   isolated 512x512 crops (same transform as frozen Flash-vision crops)
  training_pack/masks/*.png   binary region masks in the same 512x512 canvas
  training_pack/manifest.jsonl same manifest as JSON lines
'''
        with open(os.path.join(edir, 'README.txt'), 'w', encoding='utf-8') as fh:
            fh.write(readme)
        latest = os.path.join(self.out, 'latest_export.txt')
        with open(latest, 'w', encoding='utf-8') as fh:
            fh.write(edir + '\n')
        return {'export_dir': edir, 'n_points': len(points_rows),
                'n_reviewed_regions': sum(1 for r in region_rows if r['reviewed']),
                'n_crops': n_crops, 'n_fields_with_points': len({(r['repeat'], r['time'], r['field']) for r in points_rows}),
                'vision_available': self.vision_available}


def make_handler(project: Project):
    class Handler(BaseHTTPRequestHandler):
        server_version = 'ManualCounter/1.0'

        def log_message(self, fmt, *args):
            # keep console quiet; uncomment for debugging
            pass

        def _send(self, code, body=b'', ctype='application/json', extra=None):
            if isinstance(body, str):
                body = body.encode('utf-8')
            self.send_response(code)
            self.send_header('Content-Type', ctype)
            self.send_header('Content-Length', str(len(body)))
            self.send_header('Cache-Control', 'no-store')
            if extra:
                for k, v in extra.items():
                    self.send_header(k, v)
            self.end_headers()
            self.wfile.write(body)

        def _json(self, code, obj):
            self._send(code, json.dumps(_jsonable(obj), ensure_ascii=False), 'application/json; charset=utf-8')

        def _err(self, code, msg):
            self._json(code, {'error': str(msg)})

        def do_GET(self):
            try:
                u = urlparse(self.path)
                path = unquote(u.path)
                if path in ('/', '/index.html'):
                    p = os.path.join(UI_DIR, 'index.html'); ctype = 'text/html; charset=utf-8'
                elif path == '/app.js':
                    p = os.path.join(UI_DIR, 'app.js'); ctype = 'application/javascript; charset=utf-8'
                elif path == '/style.css':
                    p = os.path.join(UI_DIR, 'style.css'); ctype = 'text/css; charset=utf-8'
                elif path == '/api/project':
                    return self._json(200, project.project_info())
                elif path.startswith('/api/field/'):
                    fid = path[len('/api/field/'):].strip('/')
                    return self._json(200, project.field_info(fid))
                elif path.startswith('/api/image/'):
                    rest = path[len('/api/image/'):]
                    fid, _, tail = rest.rpartition('/')
                    ch = tail[:-4] if tail.endswith('.png') else tail
                    an = project.analyze(fid, ch)
                    vmax = max(60.0, float(np.percentile(an['img'], 99.7)))
                    disp = np.clip(an['img'].astype(np.float32) / vmax * 255.0, 0, 255).astype(np.uint8)
                    ok, buf = cv2.imencode('.png', disp)
                    return self._send(200, buf.tobytes(), 'image/png')
                elif path.startswith('/api/bigmask/'):
                    rest = path[len('/api/bigmask/'):]
                    fid, _, tail = rest.rpartition('/')
                    ch = tail[:-4] if tail.endswith('.png') else tail
                    an = project.analyze(fid, ch)
                    rgb = np.dstack([an['big_lo'], an['big_hi'], np.zeros_like(an['big_lo'])])
                    bio = io.BytesIO()
                    Image.fromarray(rgb, 'RGB').save(bio, format='PNG')
                    return self._send(200, bio.getvalue(), 'image/png')
                else:
                    return self._err(404, 'not found')
                with open(p, 'rb') as fh:
                    data = fh.read()
                return self._send(200, data, ctype)
            except Exception as e:
                return self._err(500, str(e))

        def do_POST(self):
            try:
                u = urlparse(self.path)
                path = unquote(u.path)
                n = int(self.headers.get('Content-Length', '0') or '0')
                raw = self.rfile.read(n) if n else b''
                try:
                    payload = json.loads(raw.decode('utf-8')) if raw else {}
                except Exception:
                    return self._err(400, 'invalid JSON body')
                if path == '/api/export':
                    return self._json(200, project.export())
                if path.startswith('/api/field/') and path.endswith('/annotations'):
                    rest = path[len('/api/field/'):-len('/annotations')]
                    fid, _, ch = rest.rpartition('/')
                    ann = project.save_ann(fid, ch, payload)
                    return self._json(200, {'ok': True, 'annotation': ann})
                return self._err(404, 'not found')
            except ValueError as e:
                return self._err(400, str(e))
            except Exception as e:
                return self._err(500, str(e))

    return Handler


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--dataset', default=DEFAULT_DATASET)
    ap.add_argument('--out', default=DEFAULT_OUT)
    ap.add_argument('--port', type=int, default=8765)
    ap.add_argument('--host', default='127.0.0.1')
    ap.add_argument('--minpx', type=int, default=5)
    ap.add_argument('--maxpx', type=int, default=100)
    ap.add_argument('--annotations', default=DEFAULT_ANN,
                    help='frozen >maxpx vision annotations (default: gt100 2026-12-22 package)')
    ap.add_argument('--thresh-offset', type=int, default=40)
    ap.add_argument('--title', default='Manual counter · LIVE/DEAD >500 px')
    ap.add_argument('--no-browser', action='store_true')
    a = ap.parse_args()
    project = Project(a)
    print(f'fields: {len(project.fields)}; out: {project.out}; rule: {a.minpx}–{a.maxpx} px, mode+{a.thresh_offset}', flush=True)
    handler = make_handler(project)
    port = a.port
    srv = None
    for p in range(port, port + 20):
        try:
            srv = ThreadingHTTPServer((a.host, p), handler)
            port = p
            break
        except OSError:
            continue
    if srv is None:
        raise SystemExit('no free port')
    url = f'http://{a.host}:{port}/'
    print('MANUAL_COUNTER_URL', url, flush=True)
    if not a.no_browser:
        try:
            webbrowser.open(url)
        except Exception:
            pass
    try:
        srv.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        srv.server_close()


if __name__ == '__main__':
    main()
