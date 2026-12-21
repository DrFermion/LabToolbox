# livedead_visualizer — LIVE/DEAD counting visualizer (count "big screen") / LIVE/DEAD 计数可视化大屏

> [← Module index](README.md) · [English](#english) · [中文](#中文)

## English

### Purpose

Turns a LIVE/DEAD fluorescence count into an animated, full-screen instrument panel:

* **Replay build** — one self-contained HTML file (`index.html`) that walks the dataset field by
  field: scan line sweeps the image, detected objects light up (○ = 3–500 px 8-connected region,
  ◆ = Find Maxima peak inside a >500 px clump, dashed = clump outline), LIVE/DEAD counters,
  viability ring, time-point progress and a per-field stacked-bar chart update, and a
  `RUN COMPLETE` summary table (mean ± SD, pooled viability, cells cm⁻²) closes the run.
* **Live mode** — a local HTTP server (`127.0.0.1`) plus a worker thread really *processes* each
  field (read TIFF → threshold → 8-connected labelling → Find Maxima peaks → encode display
  image) and pushes JSON events over Server-Sent Events (`/events`) as they finish. The browser
  page only renders; no computation happens in the browser. The status pill reads
  `LIVE · FIELD k / N`, and the bottom chip shows the active stage with its real elapsed
  milliseconds (`READ TIFF → HISTOGRAM THRESHOLD → LABEL 8-CONNECTED → FIND MAXIMA PEAKS →
  ENCODE DISPLAY`).

The counting rule is identical to the delivered clump-split recount (see `livedead_cellcounter`):
threshold = histogram mode + `bg_offset` (40); 8-connected regions of `minpx`–`maxpx`
(3–500) px = one object each; regions > `maxpx` are replaced by the number of ImageJ
`Find Maxima` peaks (prominence `prominence`, 40) that fall inside them. During a build the
recomputed per-field object count must equal `livedead_raw_counts.csv` `live`/`dead` for every
field, otherwise the build aborts without writing anything.

### Inputs

* `--repdir` — a repeat folder with time sub-folders `3h/`, `5h/`, … containing `g<N>.tif`
  (green channel, SYTO 9 → live) and `r<N>.tif` (red channel, PI → dead), matched by field number.
* `--counts-csv` (optional) — `livedead_raw_counts.csv` (`time, field, g_image, r_image, live, dead`);
  when given every field is verified and the CSV values become the displayed counts.
* `--summary-csv` (optional) — `livedead_summary.csv`; when omitted the per-time-point summary is
  recomputed from the fields (`n_fields`, mean ± SD, pooled viability, density cm⁻²).
* `--coords-g` / `--coords-r` (optional) — ImageJ `Find Maxima` peak-coordinate CSVs
  (`livedead_maxima_coords.ijm` output, `name,x,y`). When missing, the module runs that macro
  itself with the discovered ImageJ (`LABTOOLBOX_IMAGEJ_DIR` or the bundled `imagej/`), staging
  hard-links named `{short}-{ch}{num}.tif` exactly like the recount scripts.
* `--acq-csv` (optional) — `acquisition_qc.csv` for the exposure read-out (EXP … s).

### Outputs

* `build`: `<out>/index.html` (single file, WebP images + data embedded, ~1.5 MB for 16 fields),
  `<out>/data.json` (same data, images truncated), `<out>/README_CN.md`.
* `live`: a localhost URL; the page updates in real time and ends with the same summary modal.

### CLI

```
labtoolbox livedead-visualizer --repdir "…/repeat 1" --counts-csv livedead_raw_counts.csv \
    --summary-csv livedead_summary.csv --coords-g _maxcoords_g_40.csv --coords-r _maxcoords_r_40.csv \
    --acq-csv acquisition_qc.csv --out output/livedead_visualizer
labtoolbox livedead-visualizer --repdir "…/repeat 1" --live --pace 0.8   # real-time mode
```

Other options: `--title --subtitle --notes --img-scale 0.75 --gamma 0.60 --minpx 3 --maxpx 500
--bg-offset 40 --prominence 40 --area-um2 46946.10 --px-per-um 5.4`, and for live
`--port 0 --pace 0.8 --no-browser`. `python -m labtoolbox.livedead_visualizer …` is equivalent.

### Python API

```python
from labtoolbox.livedead_visualizer import build_data, build_replay, LiveSession, live_run

data = build_data(repdir="repeat 1", counts_csv="livedead_raw_counts.csv",
                  coords_g="_maxcoords_g_40.csv", coords_r="_maxcoords_r_40.csv")
res = build_replay(out="viz_out", repdir="repeat 1", counts_csv="…")   # writes index.html
sess = LiveSession("repeat 1", counts_csv="…", coords_g="…", coords_r="…", pace=0.5).start()
print(sess.url); sess.wait(); sess.stop()        # or blocking: live_run(repdir, …)
```

`pipeline.py` holds the shared stages (`threshold_mask`, `label_regions`, `region_markers`,
`peak_markers`, `channel_objects`); `builder.py` the replay build + template rendering;
`live.py` the SSE server (`EventHub`, `LiveSession`); `imagej_maxima.py` the Find-Maxima helper;
`livedead_visualizer_ui.html` is the page (used unchanged for replay and live — the live variant
sets `window.__VIZ_LIVE__ = true` and receives `hello / stage / field / summary / done` events).

### Page controls (replay)

* Space play/pause · ←/→ previous/next field · R replay · F fullscreen · 1–4 speed · M markers ·
  C clump outlines · click a bar in the per-field chart to jump to that field.
* `#fi=3&phase=merge&pt=1&pause=1` (or `#done=1`) pins a state for screenshots/QA.
* Counters: the big numbers are the *settled* totals (fields whose both channels are done); the
  `+N` pill and "this field" line are the field currently being scanned. The viability ring,
  time-point rows and completed bars use settled fields only.

### Live mode protocol

`GET /` → the page; `GET /events` → SSE stream; `GET /status` → `{events, done}`.
Events: `hello {meta, timepoints, fields(skeleton)}` → per field `stage {idx, stage, ms}` (5×)
and `field {idx, field{…markers, clumps, img_g, img_r, ms}}` → `summary {rows}` → `done
{n_fields, total_ms}`. Subscribers receive the full event history, so a page reload rejoins
mid-run. `--pace` only adds a minimum display time per field; the measured `ms` are real.

### Limitations

* A field's image is sent as WebP data URIs inside the event JSON (~100–250 kB per field).
* Live mode is a local, single-user tool (`127.0.0.1`, no auth) — do not expose it.
* Replay embeds reduced-scale images (`--img-scale 0.75`); marker coordinates stay in original
  pixels and are scaled in the browser.

## 中文

### 用途

把 LIVE/DEAD 荧光计数过程做成一块可全屏的「计数大屏」：

* **回放 build** — 单个自包含 HTML 文件（`index.html`）：逐视野扫描线扫过，检出对象逐个亮起
  （○ = 3–500 px 8-连通区域，◆ = >500 px 连片内的 Find Maxima 峰，虚线 = 连片轮廓），
  LIVE / DEAD 计数器、存活率环、时间点进度、逐视野堆叠柱状图同步更新，跑完弹 `RUN COMPLETE`
  汇总表（mean ± SD、pooled viability、cells cm⁻²）。
* **实时 live** — 本地 HTTP 服务（`127.0.0.1`）+ 工作线程**真的逐视野处理**（读 TIFF → 阈值 →
  8-连通标号 → Find Maxima 峰 → 编码显示图），用 Server-Sent Events（`/events`）把
  `hello / stage / field / summary / done` 事件推给页面；浏览器只负责画，不做任何计算。
  状态胶囊显示 `LIVE · FIELD k / N`，底部胶囊显示当前阶段和**真实耗时 ms**
  （READ TIFF → HISTOGRAM THRESHOLD → LABEL 8-CONNECTED → FIND MAXIMA PEAKS → ENCODE DISPLAY）。

计数口径与交付的 clump-split 重算完全一致（同 `livedead_cellcounter`）：阈值 = 通道直方图
众数 + `bg_offset`(40)；8-连通区域 `minpx`–`maxpx`(3–500) px 各算 1 个对象；> `maxpx` 的
连片区域改用落在其内的 ImageJ `Find Maxima` 峰数（`prominence`=40）。build 时重算的每视野
对象数必须等于 `livedead_raw_counts.csv` 的 `live`/`dead`，不相等就中止、不写任何文件。

### 输入

* `--repdir` — repeat 文件夹，时间子目录 `3h/`、`5h/`…，内含按视野编号配对的 `g<N>.tif`
  （绿通道 SYTO 9 → live）与 `r<N>.tif`（红通道 PI → dead）。
* `--counts-csv`（可选）— `livedead_raw_counts.csv`；给了就逐视野核对，并以 CSV 数值为显示值。
* `--summary-csv`（可选）— `livedead_summary.csv`；缺省按视野重算每时间点汇总。
* `--coords-g` / `--coords-r`（可选）— ImageJ `Find Maxima` 峰坐标 CSV（`livedead_maxima_coords.ijm`
  输出，`name,x,y`）。缺省时模块自己跑该宏（用探测到的 ImageJ：`LABTOOLBOX_IMAGEJ_DIR` 或随包
  `imagej/`），像 recount 脚本一样把图暂存硬链接为 `{short}-{ch}{num}.tif`。
* `--acq-csv`（可选）— `acquisition_qc.csv`，给 HUD 的曝光时间读数（EXP … s）。

### 输出

* build：`<out>/index.html`（单文件，WebP 图 + 数据内嵌；16 视野约 1.5 MB）、`<out>/data.json`、
  `<out>/README_CN.md`。
* live：一个 localhost URL；页面实时更新，结束后弹同一张汇总表。

### 命令行

```
labtoolbox livedead-visualizer --repdir "…/repeat 1" --counts-csv livedead_raw_counts.csv \
    --summary-csv livedead_summary.csv --coords-g _maxcoords_g_40.csv --coords-r _maxcoords_r_40.csv \
    --acq-csv acquisition_qc.csv --out output/livedead_visualizer
labtoolbox livedead-visualizer --repdir "…/repeat 1" --live --pace 0.8   # 实时模式
```

其他参数：`--title --subtitle --notes --img-scale 0.75 --gamma 0.60 --minpx 3 --maxpx 500
--bg-offset 40 --prominence 40 --area-um2 46946.10 --px-per-um 5.4`，live 另有
`--port 0 --pace 0.8 --no-browser`。`python -m labtoolbox.livedead_visualizer …` 等价。

### Python API

```python
from labtoolbox.livedead_visualizer import build_data, build_replay, LiveSession, live_run

data = build_data(repdir="repeat 1", counts_csv="livedead_raw_counts.csv",
                  coords_g="_maxcoords_g_40.csv", coords_r="_maxcoords_r_40.csv")
res = build_replay(out="viz_out", repdir="repeat 1", counts_csv="…")   # 写 index.html
sess = LiveSession("repeat 1", counts_csv="…", coords_g="…", coords_r="…", pace=0.5).start()
print(sess.url); sess.wait(); sess.stop()        # 或阻塞式: live_run(repdir, …)
```

`pipeline.py` = 共用分步函数（`threshold_mask`、`label_regions`、`region_markers`、
`peak_markers`、`channel_objects`）；`builder.py` = 回放构建 + 模板渲染；`live.py` = SSE 服务
（`EventHub`、`LiveSession`）；`imagej_maxima.py` = Find Maxima 辅助；
`livedead_visualizer_ui.html` = 页面（回放和实时共用；实时模式把 `window.__VIZ_LIVE__`
置 true，从 `/events` 收 `hello / stage / field / summary / done`）。

### 页面操作（回放）

* 空格 播放/暂停 · ←/→ 上/下一视野 · R 重播 · F 全屏 · 1–4 速度 · M markers · C clumps；
  点逐视野柱状图的柱子可跳到该视野。
* `#fi=3&phase=merge&pt=1&pause=1`（或 `#done=1`）可钉住某个状态，便于截图/质检。
* 计数语义：大数字 = **已完成视野**（双通道都数完）的累计；`+N` 胶囊和 “this field” 行 =
  当前正在扫的视野。存活率环 / 时间点行 / 已完成柱只用已完成视野。

### 实时协议

`GET /` → 页面；`GET /events` → SSE 流；`GET /status` → `{events, done}`。
事件顺序：`hello {meta, timepoints, fields(骨架)}` → 每个视野 5 个 `stage {idx, stage, ms}` +
`field {idx, field{…markers, clumps, img_g, img_r, ms}}` → `summary {rows}` → `done
{n_fields, total_ms}`。新订阅者会收到完整历史事件（刷新页面可续上）。`--pace` 只是给每视野
加最短展示时间，`ms` 里的耗时是实测值。

### 局限

* 每视野的图像以 WebP data URI 放在事件 JSON 里（约 100–250 kB/视野）。
* live 是本地单人工具（只听 `127.0.0.1`，无鉴权），不要暴露到公网。
* 回放内嵌的是缩放后的图（`--img-scale 0.75`），标记坐标仍是原图像素、由浏览器缩放。
