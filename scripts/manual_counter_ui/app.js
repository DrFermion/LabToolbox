/* Manual counter UI — vanilla JS, local server API */
(() => {
  'use strict';
  const $ = (id) => document.getElementById(id);
  const canvas = $('canvas');
  const wrap = $('canvasWrap');
  const ctx = canvas.getContext('2d');
  const PALETTE = ['#ff8a65', '#4fc3f7', '#ba68c8', '#ffd54f', '#81c784', '#f06292', '#7986cb', '#4db6ac', '#ffb74d', '#a1887f', '#90a4ae', '#dce775'];

  const S = {
    project: null,
    fields: [],
    field: null,
    fid: null,
    ch: 'g',
    img: null,
    maskImg: null,
    maskCanvas: document.createElement('canvas'),
    maskCtx: null,
    ann: { g: { points: [], reviewed_regions: [] }, r: { points: [], reviewed_regions: [] } },
    selected: null,
    view: { scale: 1, ox: 0, oy: 0 },
    dpr: window.devicePixelRatio || 1,
    loadingToken: 0,
    chanToken: 0,
    drag: null,
    saveChain: Promise.resolve(),
    saveSeq: 0,
    lastMouse: null,
    loaded: false,
  };
  S.maskCtx = S.maskCanvas.getContext('2d', { willReadFrequently: true });
  window.__manualCounter = S;

  // ---------------- helpers
  function toast(msg, ms = 2200) {
    let el = document.getElementById('toast');
    if (!el) {
      el = document.createElement('div'); el.id = 'toast'; el.className = 'toast';
      document.body.appendChild(el);
    }
    el.textContent = msg;
    el.classList.add('show');
    clearTimeout(el._t);
    el._t = setTimeout(() => el.classList.remove('show'), ms);
  }
  function loadImage(url) {
    return new Promise((resolve, reject) => {
      const im = new Image();
      im.onload = () => resolve(im);
      im.onerror = () => reject(new Error('无法加载图像'));
      im.src = url;
    });
  }
  function pointInPoly(x, y, poly) {
    if (!poly || poly.length < 3) return false;
    let inside = false;
    for (let i = 0, j = poly.length - 1; i < poly.length; j = i++) {
      const xi = poly[i][0], yi = poly[i][1], xj = poly[j][0], yj = poly[j][1];
      const inter = ((yi > y) !== (yj > y)) && (x < (xj - xi) * (y - yi) / (yj - yi) + xi);
      if (inter) inside = !inside;
    }
    return inside;
  }
  function chData(ch = S.ch) { return S.field && S.field.channels ? S.field.channels[ch] : null; }
  function annOf(ch = S.ch) {
    if (!S.ann[ch]) S.ann[ch] = { points: [], reviewed_regions: [] };
    return S.ann[ch];
  }
  function revSet(ch = S.ch) { return new Set((annOf(ch).reviewed_regions || []).map(Number)); }
  function isReviewed(label, ch = S.ch) { return revSet(ch).has(Number(label)); }
  function addReviewed(label, ch = S.ch) {
    const a = annOf(ch); const s = new Set((a.reviewed_regions || []).map(Number));
    s.add(Number(label)); a.reviewed_regions = [...s].sort((x, y) => x - y);
  }
  function removeReviewed(label, ch = S.ch) {
    const a = annOf(ch); a.reviewed_regions = (a.reviewed_regions || []).map(Number).filter(x => x !== Number(label));
  }
  function regionCount(label, ch = S.ch) {
    return annOf(ch).points.filter(p => Number(p.region_label) === Number(label)).length;
  }
  function fieldRegionStats() {
    let total = 0, done = 0;
    for (const ch of ['g', 'r']) {
      const c = S.field && S.field.channels[ch];
      if (!c || !c.available) continue;
      const labs = (c.big_regions || []).map(r => Number(r.label));
      total += labs.length;
      const rs = revSet(ch);
      for (const l of labs) if (rs.has(l)) done++;
    }
    return { total, done };
  }
  function fmt(n) { return Number(n).toLocaleString('en-US'); }
  function classLabel(v) {
    if (!v) return '';
    const m = { resolved: '已分辨', dense_aggregate: '致密团', artifact: '伪影', uncertain: '不确定' };
    return m[v] || v;
  }

  // ---------------- project / field loading
  async function loadProject() {
    showLoading(true);
    const r = await fetch('/api/project');
    if (!r.ok) throw new Error('project API failed');
    const p = await r.json();
    S.project = p; S.fields = p.fields || [];
    const sub = $('datasetTitle');
    if (p.title) document.title = p.title;
    sub.textContent = `${p.repeat_label || 'repeat 1 + 2'} · 自动 ${p.rule.minpx}–${p.rule.maxpx} px / 视觉AI >${p.rule.maxpx} px / 人工训练`;
    $('ruleBadge').innerHTML = `阈值 众数+${p.rule.offset} · 8-连通<br>自动 ${p.rule.minpx}–${p.rule.maxpx} px · >${p.rule.maxpx} px 视觉AI / 人工`;
    $('statsRule').textContent = `${p.rule.minpx}–${p.rule.maxpx} px · mode+${p.rule.offset}`;
    document.querySelectorAll('.rule-offset').forEach(e => e.textContent = p.rule.offset);
    document.querySelectorAll('.rule-minpx').forEach(e => e.textContent = p.rule.minpx);
    document.querySelectorAll('.rule-maxpx').forEach(e => e.textContent = p.rule.maxpx);
    buildFieldSelect();
    const hashFid = decodeURIComponent((location.hash || '').replace(/^#/, ''));
    const start = S.fields.find(f => f.id === hashFid) || S.fields[0];
    if (start) await loadField(start.id);
  }

  function buildFieldSelect() {
    const sel = $('fieldSelect');
    sel.innerHTML = '';
    const byRep = new Map();
    for (const f of S.fields) {
      if (!byRep.has(f.repeat)) byRep.set(f.repeat, []);
      byRep.get(f.repeat).push(f);
    }
    for (const [rep, fs] of byRep) {
      const g = document.createElement('optgroup'); g.label = rep;
      for (const f of fs) {
        const o = document.createElement('option'); o.value = f.id;
        o.textContent = `${f.time} · Field ${f.field}`;
        g.appendChild(o);
      }
      sel.appendChild(g);
    }
  }
  async function loadField(fid) {
    const token = ++S.loadingToken;
    S.loaded = false;
    showLoading(true);
    try {
      const r = await fetch('/api/field/' + encodeURIComponent(fid));
      if (!r.ok) { const j = await r.json().catch(() => ({})); throw new Error(j.error || 'field API failed'); }
      const data = await r.json();
      if (token !== S.loadingToken) return;
      S.field = data; S.fid = fid; S.selected = null;
      S.ann = {
        g: (data.channels.g && data.channels.g.annotation) || { points: [], reviewed_regions: [] },
        r: (data.channels.r && data.channels.r.annotation) || { points: [], reviewed_regions: [] },
      };
      if ((!data.channels.g || !data.channels.g.available) && data.channels.r && data.channels.r.available) S.ch = 'r';
      $('fieldSelect').value = fid;
      if (location.hash !== '#' + encodeURIComponent(fid)) history.replaceState(null, '', '#' + encodeURIComponent(fid));
      updateChannelTabs(); updateStats(); updateRegionList(); updateSelected(); updateProgress();
      await loadChannel(S.ch);
    } catch (e) {
      toast('加载视野失败: ' + e.message);
      showLoading(false);
    }
  }

  async function loadChannel(ch) {
    const token = ++S.chanToken;
    const c = chData(ch);
    if (!c || !c.available) { S.img = null; S.maskImg = null; render(); return; }
    showLoading(true);
    try {
      const base = `/api/image/${encodeURIComponent(S.fid)}/${ch}.png?t=${Date.now()}`;
      const mbase = `/api/bigmask/${encodeURIComponent(S.fid)}/${ch}.png?t=${Date.now()}`;
      const [im, mi] = await Promise.all([loadImage(base), loadImage(mbase)]);
      if (token !== S.chanToken) return;
      S.img = im; S.maskImg = mi;
      S.maskCanvas.width = im.naturalWidth; S.maskCanvas.height = im.naturalHeight;
      S.maskCtx.imageSmoothingEnabled = false;
      S.maskCtx.clearRect(0, 0, S.maskCanvas.width, S.maskCanvas.height);
      S.maskCtx.drawImage(mi, 0, 0, im.naturalWidth, im.naturalHeight);
      S.loaded = true;
      resizeCanvas(false);
      fitView();
      render();
      showLoading(false);
    } catch (e) {
      toast('加载图像失败: ' + e.message);
      showLoading(false);
    }
  }

  function showLoading(on) {
    $('loading').classList.toggle('on', !!on);
  }

  // ---------------- mutations + persistence
  function setSaveState(state, msg) {
    const el = $('statusSave');
    el.className = 'save-state ' + state;
    el.textContent = state === 'saving' ? '保存中…' : state === 'error' ? ('保存失败' + (msg ? ': ' + msg : '')) : '已保存';
  }
  function refreshAfterMutation(ch = S.ch) {
    updateStats(); updateRegionList(); updateSelected(); updateChannelTabs(); updateProgress(); render();
  }
  function persist(ch = S.ch) {
    const fid = S.fid;
    if (!fid) return;
    const snapshot = JSON.parse(JSON.stringify({ points: annOf(ch).points, reviewed_regions: annOf(ch).reviewed_regions }));
    const seq = ++S.saveSeq;
    setSaveState('saving');
    S.saveChain = S.saveChain.then(async () => {
      try {
        const r = await fetch(`/api/field/${encodeURIComponent(fid)}/${ch}/annotations`, {
          method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(snapshot)
        });
        const j = await r.json().catch(() => ({}));
        if (!r.ok) throw new Error(j.error || 'save failed');
        if (seq === S.saveSeq || true) {
          if (S.fid === fid) {
            // keep local state, only sync updated_at; snapshots are ordered
            if (annOf(ch).points.length === snapshot.points.length) {
              annOf(ch).updated_at = (j.annotation && j.annotation.updated_at) || annOf(ch).updated_at;
            }
          }
        }
        setSaveState('saved');
      } catch (e) {
        setSaveState('error', e.message);
        toast('保存失败: ' + e.message, 3200);
      }
    });
  }

  function addClickPoint(px, py) {
    const ch = S.ch;
    const c = chData(ch);
    if (!c || !c.available) return;
    if (!S.loaded || !S.maskCanvas.width) return;
    const ix = Math.floor(px), iy = Math.floor(py);
    if (ix < 0 || iy < 0 || ix >= S.maskCanvas.width || iy >= S.maskCanvas.height) return;
    let v = 0;
    try {
      const md = S.maskCtx.getImageData(ix, iy, 1, 1).data;
      v = md[0] + md[1] * 256;
    } catch (e) { v = 0; }
    let reg = v ? (c.big_regions || []).find(r => Number(r.index) === Number(v)) : null;
    if (!reg) {
      // fallback: click inside the drawn polygon (e.g. a dark hole or faint pixel inside a large region)
      const hits = (c.big_regions || []).filter(r => pointInPoly(px, py, r.polygon)).sort((a, b) => a.area - b.area);
      reg = hits[0] || null;
    }
    if (!reg) {
      toast('请点击 >100 px 彩色轮廓内的区域（当前点在轮廓外）');
      return;
    }
    S.selected = Number(reg.label);
    annOf(ch).points.push({ x: Number(px.toFixed(2)), y: Number(py.toFixed(2)), region_label: Number(reg.label) });
    addReviewed(reg.label, ch);
    refreshAfterMutation(ch);
    persist(ch);
  }

  function undoLast() {
    const ch = S.ch;
    const pts = annOf(ch).points;
    if (!pts.length) { toast('当前通道没有可撤销的点击'); return; }
    const p = pts.pop();
    if (S.selected === Number(p.region_label) && regionCount(p.region_label, ch) === 0) {
      // keep reviewed? leave reviewed as-is (user can clear region if unwanted)
    }
    refreshAfterMutation(ch); persist(ch);
  }

  function clearSelectedRegion() {
    if (S.selected == null) return;
    const ch = S.ch, lab = Number(S.selected);
    const a = annOf(ch);
    a.points = a.points.filter(p => Number(p.region_label) !== lab);
    removeReviewed(lab, ch);
    refreshAfterMutation(ch); persist(ch);
  }

  function markSelectedZero() {
    if (S.selected == null) return;
    const ch = S.ch, lab = Number(S.selected);
    const pts = a => a.filter(p => Number(p.region_label) !== lab);
    if (regionCount(lab, ch) > 0) {
      if (!confirm(`区域 #${lab} 已有 ${regionCount(lab, ch)} 个点击，标记为 0 会清空本区点击。继续吗？`)) return;
    }
    annOf(ch).points = annOf(ch).points.filter(p => Number(p.region_label) !== lab);
    addReviewed(lab, ch);
    refreshAfterMutation(ch); persist(ch);
  }

  function deleteNearestPoint(clientX, clientY) {
    const ch = S.ch;
    const pts = annOf(ch).points;
    if (!pts.length) return;
    let best = -1, bd = 12 * 12;
    for (let i = 0; i < pts.length; i++) {
      const sp = imageToScreen(pts[i].x, pts[i].y);
      const d = (sp.x - clientX) ** 2 + (sp.y - clientY) ** 2;
      if (d < bd) { bd = d; best = i; }
    }
    if (best >= 0) {
      const p = pts.splice(best, 1)[0];
      S.selected = Number(p.region_label);
      refreshAfterMutation(ch); persist(ch);
    }
  }

  // ---------------- view transform
  function resizeCanvas(refit = false) {
    const r = wrap.getBoundingClientRect();
    const cw = Math.max(10, Math.floor(r.width));
    const ch = Math.max(10, Math.floor(r.height));
    S.dpr = window.devicePixelRatio || 1;
    const bw = Math.round(cw * S.dpr), bh = Math.round(ch * S.dpr);
    if (canvas.width !== bw || canvas.height !== bh) { canvas.width = bw; canvas.height = bh; }
    if (refit && S.img) fitView();
    render();
  }
  function fitView() {
    if (!S.img) return;
    const r = wrap.getBoundingClientRect();
    const cw = r.width, ch = r.height;
    const iw = S.img.naturalWidth, ih = S.img.naturalHeight;
    const sc = Math.min((cw - 16) / iw, (ch - 16) / ih);
    S.view = { scale: sc, ox: (cw - iw * sc) / 2, oy: (ch - ih * sc) / 2 };
    updateZoomLabel(); render();
  }
  function updateZoomLabel() {
    $('zoomLabel').textContent = Math.round(S.view.scale * 100) + '%';
  }
  function screenToImage(clientX, clientY) {
    const r = canvas.getBoundingClientRect();
    return { x: (clientX - r.left - S.view.ox) / S.view.scale, y: (clientY - r.top - S.view.oy) / S.view.scale };
  }
  function imageToScreen(x, y) {
    const r = canvas.getBoundingClientRect();
    // returns coordinates relative to canvas CSS coordinate space (no rect offset)
    return { x: x * S.view.scale + S.view.ox, y: y * S.view.scale + S.view.oy };
  }
  function zoomAt(cx, cy, factor) {
    if (!S.img) return;
    const old = S.view.scale;
    let ns = Math.max(0.05, Math.min(20, old * factor));
    const r = canvas.getBoundingClientRect();
    const sx = cx - r.left, sy = cy - r.top;
    const ix = (sx - S.view.ox) / old, iy = (sy - S.view.oy) / old;
    S.view.scale = ns;
    S.view.ox = sx - ix * ns; S.view.oy = sy - iy * ns;
    updateZoomLabel(); render();
  }
  function zoomRegion(label) {
    const c = chData(); if (!c) return;
    const reg = (c.big_regions || []).find(r => Number(r.label) === Number(label));
    if (!reg || !S.img) return;
    const r = wrap.getBoundingClientRect();
    const [x, y, w, h] = reg.bbox;
    const pad = 8;
    const sc = Math.min((r.width - 2 * pad) / Math.max(w, 1), (r.height - 2 * pad) / Math.max(h, 1));
    const s = Math.max(0.05, Math.min(12, sc * 0.9));
    S.view.scale = s;
    S.view.ox = r.width / 2 - (x + w / 2) * s;
    S.view.oy = r.height / 2 - (y + h / 2) * s;
    updateZoomLabel(); render();
  }

  // ---------------- drawing
  function render() {
    if (!canvas.width) return;
    const r = wrap.getBoundingClientRect();
    const cw = r.width, ch = r.height;
    ctx.save();
    ctx.setTransform(1, 0, 0, 1, 0, 0);
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    ctx.restore();
    ctx.setTransform(S.dpr, 0, 0, S.dpr, 0, 0);
    ctx.fillStyle = '#060a0f';
    ctx.fillRect(0, 0, cw, ch);
    if (!S.img || !S.field) return;
    const c = chData();
    if (!c || !c.available) return;
    const iw = S.img.naturalWidth, ih = S.img.naturalHeight;
    const { scale, ox, oy } = S.view;
    ctx.imageSmoothingEnabled = scale < 1.6;
    ctx.imageSmoothingQuality = 'high';
    ctx.drawImage(S.img, ox, oy, iw * scale, ih * scale);
    // small auto-count markers (approximate blue rings at component centroids)
    if ($('togSmall').checked && c.small_markers && c.small_markers.length) {
      ctx.lineWidth = 1;
      ctx.strokeStyle = 'rgba(70, 170, 255, 0.72)';
      for (const m of c.small_markers) {
        const sx = ox + m[0] * scale, sy = oy + m[1] * scale;
        if (sx < -10 || sy < -10 || sx > cw + 10 || sy > ch + 10) continue;
        const rr = Math.max(1.3, m[2] * scale);
        ctx.beginPath(); ctx.arc(sx, sy, rr, 0, Math.PI * 2); ctx.stroke();
      }
    }
    // big region outlines
    const regions = c.big_regions || [];
    if ($('togBig').checked) {
      // draw outlines first, then non-overlapping labels (selected + largest regions first)
      for (const reg of regions) {
        const isSel = S.selected != null && Number(S.selected) === Number(reg.label);
        const vcol = reg.vision ? ({resolved:'#00e676', dense_aggregate:'#ffab00', artifact:'#ff5252', uncertain:'#9e9e9e'}[reg.vision.superclass] || null) : null;
        const baseCol = vcol || PALETTE[(reg.index - 1) % PALETTE.length];
        const poly = reg.polygon || [];
        if (poly.length >= 3) {
          ctx.beginPath();
          for (let i = 0; i < poly.length; i++) {
            const sx = ox + poly[i][0] * scale, sy = oy + poly[i][1] * scale;
            if (i === 0) ctx.moveTo(sx, sy); else ctx.lineTo(sx, sy);
          }
          ctx.closePath();
          if (isSel) { ctx.fillStyle = 'rgba(255, 212, 0, 0.16)'; ctx.fill(); }
          ctx.strokeStyle = isSel ? '#ffe45c' : baseCol;
          ctx.lineWidth = isSel ? 3.2 : 2.0;
          ctx.stroke();
        }
      }
      const order = [...regions].sort((a, b) => {
        const sa = (S.selected != null && Number(S.selected) === Number(a.label)) ? 1 : 0;
        const sb = (S.selected != null && Number(S.selected) === Number(b.label)) ? 1 : 0;
        return sb - sa || b.area - a.area;
      });
      const labelBoxes = [];
      for (const reg of order) {
        const isSel = S.selected != null && Number(S.selected) === Number(reg.label);
        const lx = ox + reg.centroid[0] * scale;
        const ly = oy + reg.centroid[1] * scale;
        const cnt = regionCount(reg.label);
        const rev = isReviewed(reg.label);
        const txt = `R${reg.label}${rev ? (cnt ? ' · ' + cnt : ' · 0✓') : ''}`;
        ctx.font = '600 11px "Segoe UI", "Microsoft YaHei", sans-serif';
        const tw = ctx.measureText(txt).width;
        const bx = lx - tw / 2 - 4, by = ly - 16;
        const rect = [bx - 2, by - 2, bx + tw + 10, by + 18];
        if (!isSel && labelBoxes.some(r => !(rect[2] < r[0] || rect[0] > r[2] || rect[3] < r[1] || rect[1] > r[3]))) continue;
        labelBoxes.push(rect);
        ctx.fillStyle = isSel ? 'rgba(255,212,0,.92)' : 'rgba(7,12,18,.78)';
        ctx.beginPath(); ctx.roundRect(bx, by, tw + 8, 16, 4); ctx.fill();
        ctx.fillStyle = isSel ? '#16120a' : '#f4f8fc';
        ctx.fillText(txt, bx + 4, by + 12);
      }
    }
    // vision-AI counted marker positions (cyan dots; deterministic local maxima inside regions)
    if ($('togVision').checked) {
      for (const reg of regions) {
        if (!reg.vision || !reg.vision.markers || !reg.vision.markers.length) continue;
        for (const mp of reg.vision.markers) {
          const sx = ox + mp[0] * scale, sy = oy + mp[1] * scale;
          if (sx < -6 || sy < -6 || sx > cw + 6 || sy > ch + 6) continue;
          ctx.beginPath(); ctx.arc(sx, sy, 2.8, 0, Math.PI * 2);
          ctx.fillStyle = '#00e5ff'; ctx.fill();
          ctx.lineWidth = 1.0; ctx.strokeStyle = 'rgba(0,0,0,.85)'; ctx.stroke();
        }
      }
    }
    // manual points for active channel
    const pts = annOf().points || [];
    for (let i = 0; i < pts.length; i++) {
      const p = pts[i];
      const sx = ox + p.x * scale, sy = oy + p.y * scale;
      if (sx < -8 || sy < -8 || sx > cw + 8 || sy > ch + 8) continue;
      ctx.beginPath(); ctx.arc(sx, sy, 5.2, 0, Math.PI * 2);
      ctx.fillStyle = '#ffd400'; ctx.fill();
      ctx.lineWidth = 1.8; ctx.strokeStyle = '#111'; ctx.stroke();
      ctx.beginPath(); ctx.arc(sx, sy, 1.4, 0, Math.PI * 2);
      ctx.fillStyle = '#111'; ctx.fill();
    }
    // image border frame
    ctx.strokeStyle = 'rgba(90, 120, 150, .35)';
    ctx.lineWidth = 1;
    ctx.strokeRect(ox + 0.5, oy + 0.5, iw * scale - 1, ih * scale - 1);
  }

  // ---------------- UI updates
  function updateChannelTabs() {
    document.querySelectorAll('#channelTabs button').forEach(b => b.classList.toggle('active', b.dataset.ch === S.ch));
    for (const ch of ['g', 'r']) {
      const c = S.field && S.field.channels ? S.field.channels[ch] : null;
      const el = $(ch === 'g' ? 'tabCountG' : 'tabCountR');
      if (!el) continue;
      if (c && c.available) el.textContent = `${c.small_count} 小 / AI ${c.counts && c.counts.vision_big_total != null ? c.counts.vision_big_total : '—'} / 手 ${annOf(ch).points.length}`;
      else el.textContent = '—';
    }
    const note = $('channelNote');
    const p = S.project ? S.project.rule : {minpx: 5, maxpx: 100};
    if (S.ch === 'g') note.textContent = `绿色通道 SYTO 9（live proxy） · 自动 ${p.minpx}–${p.maxpx} px · >${p.maxpx} px 视觉AI计数（青点）+ 人工训练`;
    else note.textContent = `红色通道 PI（dead proxy） · 自动 ${p.minpx}–${p.maxpx} px · >${p.maxpx} px 视觉AI计数（青点）+ 人工训练`;
  }

  function updateProgress() {
    if (!S.field) { $('fieldProgress').textContent = '—'; return; }
    const { total, done } = fieldRegionStats();
    $('fieldProgress').textContent = total ? `当前视野已审 ${done}/${total} 个大区` : '当前视野无 >100 px 大区';
  }

  function updateStats() {
    if (!S.field) return;
    const p = S.project.rule;
    const rows = [];
    for (const ch of ['g', 'r']) {
      const c = S.field.channels[ch];
      if (!c || !c.available) continue;
      const pts = annOf(ch).points.length;
      const small = c.small_count;
      const vt = (c.counts && c.counts.vision_big_total != null) ? c.counts.vision_big_total : null;
      const autoTotal = small + (vt || 0);
      const rev = revSet(ch);
      const bigLabels = (c.big_regions || []).map(r => Number(r.label));
      const revBig = bigLabels.filter(l => rev.has(l)).length;
      rows.push({ ch, small, vt, autoTotal, pts, revBig, nb: bigLabels.length });
    }
    const title = ch => `<span class="ch-dot ${ch}" style="display:inline-block;margin-right:4px"></span>${ch === 'g' ? 'Green' : 'Red'}`;
    let html = `<table><thead><tr><th>通道</th><th>自动小菌<br><span style="font-weight:400;color:#6c7e92">${p.minpx}–${p.maxpx} px</span></th><th>视觉AI<br><span style="font-weight:400;color:#6c7e92">&gt;${p.maxpx} px</span></th><th>自动合计</th><th>人工点</th><th>已审</th></tr></thead><tbody>`;
    for (const r of rows) {
      html += `<tr><td>${title(r.ch)}</td><td>${r.small}</td><td class="num-strong">${r.vt == null ? '—' : r.vt}</td><td class="num-strong">${r.autoTotal}</td><td class="num-strong">${r.pts}</td><td>${r.revBig}/${r.nb}</td></tr>`;
    }
    html += '</tbody></table>';
    if (rows.some(r => r.vt != null)) {
      html += `<div class="warn-note">自动合计 = ${p.minpx}–${p.maxpx} px 小菌 + 视觉AI &gt;${p.maxpx} px 共识计数；黄色点 = 人工训练/复核，青色点 = 视觉AI 计数定位点（图内可切换显示）。</div>`;
    }
    if (rows.reduce((s, r) => s + r.nb, 0) === 0) html += `<div class="warn-note">当前视野两个通道均无 &gt;${p.maxpx} px 区域，自动小菌已覆盖全部计数。</div>`;
    $('statsContent').innerHTML = html;
  }

  function updateRegionList() {
    const list = $('regionList');
    const c = chData();
    if (!c || !c.available) { list.innerHTML = '<div class="dim">当前通道不可用</div>'; $('regionCount').textContent = ''; return; }
    const regions = c.big_regions || [];
    $('regionCount').textContent = `${regions.length} 个 >${S.project.rule.maxpx} px 区域`;
    if (!regions.length) {
      list.innerHTML = `<div class="dim">当前通道没有 &gt;${S.project.rule.maxpx} px 的区域。自动 ${S.project.rule.minpx}–${S.project.rule.maxpx} px 小菌已经统计完毕。</div>`;
      return;
    }
    list.innerHTML = '';
    for (const reg of regions) {
      const label = Number(reg.label);
      const cnt = regionCount(label);
      const rev = isReviewed(label);
      const sel = S.selected === label;
      const row = document.createElement('div');
      row.className = 'region-row' + (sel ? ' selected' : '');
      row.dataset.label = label;
      const col = (reg.vision && ({resolved:'#00e676', dense_aggregate:'#ffab00', artifact:'#ff5252', uncertain:'#9e9e9e'}[reg.vision.superclass])) || PALETTE[(reg.index - 1) % PALETTE.length];
      let vtag = '';
      if (reg.vision) {
        const v = reg.vision;
        const cls = v.superclass === 'resolved' ? '' : (v.superclass === 'dense_aggregate' ? 'other' : (v.superclass === 'uncertain' ? 'mixed' : 'other'));
        const short = v.superclass === 'resolved' ? `${v.primary}` : (v.superclass === 'dense_aggregate' ? 'E' : (v.superclass === 'artifact' ? '伪' : '?'));
        vtag = `<span class="vision-tag ${cls}" title="视觉AI共识: ${v.superclass}; votes ${v.votes_class} / ${v.votes_count}; resolved ${v.resolved_count}; 计入 ${v.primary}; 青点 ${(v.markers||[]).length}">视 ${short}</span>`;
      }
      row.innerHTML = `
        <span class="swatch" style="background:${col}"></span>
        <span class="rlabel">#${label} ${vtag}</span>
        <span class="rarea">${fmt(reg.area)} px</span>
        <span class="rcount">${rev ? cnt : '·'}</span>
        <span class="rstatus ${rev ? (cnt ? 'done' : 'zero') : ''}">${rev ? '✓' : '待'}</span>`;
      row.title = `区域 #${label} · ${fmt(reg.area)} px · 点击选中（双击定位）`;
      row.addEventListener('click', () => {
        S.selected = label; updateRegionList(); updateSelected(); render();
      });
      row.addEventListener('dblclick', () => {
        S.selected = label; updateRegionList(); updateSelected(); zoomRegion(label);
      });
      list.appendChild(row);
    }
  }

  function updateSelected() {
    const box = $('selectedContent');
    const badge = $('selectedBadge');
    const btnZero = $('btnZero'), btnClear = $('btnClearRegion');
    const c = chData();
    const oldVb = document.getElementById('visionBox');
    if (oldVb) oldVb.remove();
    if (S.selected == null || !c) {
      badge.textContent = '未选择'; badge.className = 'badge muted';
      box.className = 'dim';
      box.textContent = '左键点击图像中的 >100 px 区域，或在下方列表点击一行。';
      btnZero.disabled = true; btnClear.disabled = true;
      return;
    }
    const reg = (c.big_regions || []).find(r => Number(r.label) === Number(S.selected));
    if (!reg) { S.selected = null; updateSelected(); return; }
    const cnt = regionCount(reg.label);
    const rev = isReviewed(reg.label);
    badge.textContent = rev ? (cnt ? `已审核 · ${cnt}` : '已审核 · 0') : '待审核';
    badge.className = 'badge ' + (rev ? (cnt ? 'manual' : 'done') : 'pending');
    box.className = '';
    box.innerHTML = `<div class="sel-grid">
      <div><div class="k">区域编号</div><div class="v">#${reg.label} <span class="muted">(${S.ch.toUpperCase()})</span></div></div>
      <div><div class="k">面积 / 左上角</div><div class="v">${fmt(reg.area)} px · (${reg.bbox[0]},${reg.bbox[1]})</div></div>
      <div><div class="k">人工点击</div><div class="v num-strong">${cnt}</div></div>
      <div><div class="k">审核状态</div><div class="v">${rev ? '已审核' : '待审核'}</div></div>
    </div>`;
    let vh = '';
    if (reg.vision) {
      const v = reg.vision;
      vh = `<div class="vision-box" id="visionBox">冻结视觉AI：<b>${classLabel(v.superclass)}</b> (${v.superclass}) · resolved <b>${v.resolved_count}</b> · 计入 <b>${v.primary}</b> · 青点 ${(v.markers||[]).length} · votes ${v.votes_class} / ${v.votes_count}</div>`;
    } else {
      vh = `<div class="vision-box" id="visionBox">该区域没有视觉AI自动标注（以人工点击为准）。</div>`;
    }
    box.insertAdjacentHTML('afterend', vh);
    btnZero.disabled = false; btnClear.disabled = false;
  }

  // ---------------- events
  function bindEvents() {
    $('fieldSelect').addEventListener('change', e => loadField(e.target.value));
    $('btnPrevField').addEventListener('click', () => stepField(-1));
    $('btnNextField').addEventListener('click', () => stepField(1));
    document.querySelectorAll('#channelTabs button').forEach(b => b.addEventListener('click', () => switchChannel(b.dataset.ch)));
    $('togBig').addEventListener('change', render);
    $('togSmall').addEventListener('change', render);
    $('togVision').addEventListener('change', render);
    $('btnFit').addEventListener('click', () => { if (S.img) fitView(); });
    $('btnZoomIn').addEventListener('click', () => zoomAt(wrap.getBoundingClientRect().left + wrap.clientWidth / 2, wrap.getBoundingClientRect().top + wrap.clientHeight / 2, 1.25));
    $('btnZoomOut').addEventListener('click', () => zoomAt(wrap.getBoundingClientRect().left + wrap.clientWidth / 2, wrap.getBoundingClientRect().top + wrap.clientHeight / 2, 0.8));
    $('btnUndo').addEventListener('click', undoLast);
    $('btnZero').addEventListener('click', markSelectedZero);
    $('btnClearRegion').addEventListener('click', clearSelectedRegion);
    $('btnHelp').addEventListener('click', () => $('helpDlg').showModal());
    $('btnExport').addEventListener('click', doExport);
    document.querySelectorAll('[data-close]').forEach(b => b.addEventListener('click', () => $(b.dataset.close).close()));

    canvas.addEventListener('wheel', e => {
      e.preventDefault();
      zoomAt(e.clientX, e.clientY, e.deltaY < 0 ? 1.15 : 1 / 1.15);
    }, { passive: false });

    canvas.addEventListener('pointerdown', e => {
      if (e.button === 2) return;
      const r = canvas.getBoundingClientRect();
      S.drag = { sx: e.clientX, sy: e.clientY, ox: S.view.ox, oy: S.view.oy, button: e.button, moved: false, cx: e.clientX - r.left, cy: e.clientY - r.top };
      try { canvas.setPointerCapture(e.pointerId); } catch (err) {}
    });
    canvas.addEventListener('pointermove', e => {
      const r = canvas.getBoundingClientRect();
      const cssX = e.clientX - r.left, cssY = e.clientY - r.top;
      const ip = screenToImage(e.clientX, e.clientY);
      const inb = ip.x >= 0 && ip.y >= 0 && S.img && ip.x < S.img.naturalWidth && ip.y < S.img.naturalHeight;
      $('coords').textContent = inb ? `x ${Math.floor(ip.x)} , y ${Math.floor(ip.y)}` : 'x — , y —';
      if (!S.drag) return;
      const dx = e.clientX - S.drag.sx, dy = e.clientY - S.drag.sy;
      if (!S.drag.moved && Math.hypot(dx, dy) > 4) S.drag.moved = true;
      if (S.drag.moved) {
        S.view.ox = S.drag.ox + dx; S.view.oy = S.drag.oy + dy;
        render();
      }
    });
    const endDrag = e => {
      if (!S.drag) return;
      const d = S.drag; S.drag = null;
      if (!d.moved && e && e.type === 'pointerup' && d.button === 0 && e.button === 0) {
        const ip = screenToImage(e.clientX, e.clientY);
        if (S.img && ip.x >= 0 && ip.y >= 0 && ip.x < S.img.naturalWidth && ip.y < S.img.naturalHeight) addClickPoint(ip.x, ip.y);
      }
    };
    canvas.addEventListener('pointerup', endDrag);
    canvas.addEventListener('pointercancel', () => { S.drag = null; });
    canvas.addEventListener('contextmenu', e => {
      e.preventDefault();
      const r = canvas.getBoundingClientRect();
      deleteNearestPoint(e.clientX - r.left, e.clientY - r.top);
    });
    window.addEventListener('keydown', e => {
      if (document.querySelector('dialog[open]')) return;
      if (e.target && ['INPUT', 'SELECT', 'TEXTAREA'].includes(e.target.tagName)) return;
      if (e.key === 'g' || e.key === 'G') { switchChannel('g'); }
      else if (e.key === 'r' || e.key === 'R') { switchChannel('r'); }
      else if (e.key === 'ArrowLeft') { e.preventDefault(); stepField(-1); }
      else if (e.key === 'ArrowRight') { e.preventDefault(); stepField(1); }
      else if ((e.ctrlKey || e.metaKey) && (e.key === 'z' || e.key === 'Z')) { e.preventDefault(); undoLast(); }
    });
    const ro = new ResizeObserver(() => { if (S.img) { resizeCanvas(false); } else resizeCanvas(false); });
    ro.observe(wrap);
    // keep image centered on first resize if not loaded view
  }

  async function switchChannel(ch) {
    if (!S.field || !S.field.channels[ch] || !S.field.channels[ch].available) return;
    if (S.ch === ch && S.loaded) { updateChannelTabs(); return; }
    S.ch = ch; S.selected = null;
    updateChannelTabs(); updateStats(); updateRegionList(); updateSelected(); updateProgress();
    await loadChannel(ch);
  }

  function stepField(delta) {
    if (!S.fields.length) return;
    let i = S.fields.findIndex(f => f.id === S.fid);
    if (i < 0) i = 0;
    i = (i + delta + S.fields.length) % S.fields.length;
    loadField(S.fields[i].id);
  }

  async function doExport() {
    const btn = $('btnExport');
    btn.disabled = true; const old = btn.textContent; btn.textContent = '导出中…';
    try {
      const r = await fetch('/api/export', { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: '{}' });
      const j = await r.json().catch(() => ({}));
      if (!r.ok) throw new Error(j.error || 'export failed');
      $('exportBody').innerHTML = `
        <div class="export-stats">
          <div class="export-stat"><b>${j.n_points ?? 0}</b><span>人工点击点 (points)</span></div>
          <div class="export-stat"><b>${j.n_reviewed_regions ?? 0}</b><span>已审核的 &gt;100 px 区域</span></div>
          <div class="export-stat"><b>${j.n_crops ?? 0}</b><span>保存的 512×512 裁剪图</span></div>
          <div class="export-stat"><b>${j.n_fields_with_points ?? 0}</b><span>含人工点击的视野</span></div>
        </div>
        <p>输出目录：</p>
        <p><code>${j.export_dir || ''}</code></p>
        <p>包含 <code>annotations_points.csv</code>、<code>region_annotations.csv</code>、<code>field_summary.csv</code> 以及 <code>training_pack/</code>（manifest + crops + masks，按已审核区域导出）。<br>
        区域的 <code>reviewed=0</code> 表示还没人工确认（不能当作 0 菌标签）；<code>auto_vision_markers_native</code> 是视觉AI计数点的原始坐标（用于画青点）；<code>reviewed=1</code> 且 <code>manual_count=0</code> 才是需要明确标 0 的区域。</p>`;
      $('exportDlg').showModal();
    } catch (e) {
      toast('导出失败: ' + e.message, 3200);
    } finally {
      btn.disabled = false; btn.textContent = old;
    }
  }

  window.addEventListener('hashchange', () => {
    const fid = decodeURIComponent((location.hash || '').replace(/^#/, ''));
    if (fid && fid !== S.fid && S.fields.some(f => f.id === fid)) loadField(fid);
  });
  bindEvents();
  loadProject().catch(e => {
    $('loading').innerHTML = `<span>启动失败: ${e.message}</span>`;
    showLoading(true);
  });
})();
