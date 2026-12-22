# fumehood20 — ASTRA-screened 5–100 px + vision-AI >100 px LIVE/DEAD workflow

> [← Module index](README.md) · [English](#english) · [中文](#中文)

## English

### Purpose

Formalises the final 22 Dec 2026 counting workflow for the 316L polished-control
fume-hood 20 min LIVE/DEAD experiments:

1. threshold fluorescence images at channel histogram mode + 40 and label 8-connected
   components (SciPy `ndimage.label`);
2. for **5–100 px** components, compute a second-stage feature screen (local-ring
   contrast/SNR, pixel solidity, aspect ratio, threshold persistence, sharpness) and
   count only the **high-confidence candidates** (ASTRA-consulted rule);
3. for **>100 px** components, look up the frozen DeepSeek Flash vision consensus table
   (3 calls; Option 1 resolved-only; `dense_aggregate` / `uncertain` → 0; **100 < area ≤ 500 px
   with consensus superclass `artifact` → 1**);
4. optionally integrate manual click annotations for reviewed >100 px regions;
5. run the post-hoc outlier screen (0.4–2.5× group median or |modified z| > 3.5, always
   keeping ≥3 fields) and build the combined repeat 1 + repeat 2 report (CSVs, four
   figures, Markdown + optional DOCX/PDF).

The module reproduces the delivered numbers from the 2026-12-22 analysis (10,448
5–100 px components → 6,864 high-confidence candidates, 831 probable background artifacts,
2,753 ambiguous) exactly.

### Inputs

* `--repdir` — repeat folder `<repeat>/<time>/g<N>.tif`, `r<N>.tif` where `<time>` is
  `3h`, `5h`, `7h`; `g` = SYTO 9 (live proxy), `r` = PI (dead proxy).
* `--features` — feature CSV from `fumehood20 screen` (optional; recomputed on the fly
  when omitted).
* `--annotations` — frozen >100 px vision annotation CSV with required columns:
  `repeat, time, field, channel, label, area_px, consensus_superclass, primary_contribution`
  (`repeat` = `repeat1`/`repeat2`, `time` ∈ `{3h,5h,7h}`, `channel` ∈ `{g,r}`).
  Required if any image contains a component larger than `--maxpx`.
* `--manual-dir` — directory of manual-counter JSON files named
  `{repeat}__{time}__{field}__{channel}.json` with `points[].region_label` and
  `reviewed_regions`; `--raw` + `--annotations` for the `manual` subcommand.
* `--exclusions` — optional cell-level exclusion registry CSV with columns
  `level, repeat, time, field` (all rows must be `level=cell`, valid time/repeat, unique
  integer field).
* `--screening-summary`, `--manual-overrides`, `--manual-before` — optional report
  inputs to add the retention table and automated → manual table.

### Outputs

* `screen`: `fumehood20_small_object_features.csv` (one row per 5–100 px component) and
  `fumehood20_small_object_screening_summary.csv` (per field × channel category counts).
* `count`: `livedead_raw_counts.csv` + `livedead_summary.csv` (all fields, no exclusions
  applied), with columns for small counts (high-confidence / original / probable artifact
  / ambiguous), >100 px vision primary, totals, dead fraction and viability proxy.
* `manual`: adjusted `livedead_raw_counts.csv`, `livedead_summary.csv`,
  `manual_overrides.csv` (one row per reviewed region with AI primary before, manual points,
  changed flag) and `*_vision_before_manual` columns in the raw table.
* `report`: `*_fields.csv`, `*_condition_summary.csv`, `*_welch.csv`,
  `*_untrimmed_reference.csv`, `*_repeat_average.csv`; `figures/*.png` (combined summary +
  three stacked green/red charts); `*.md`; optional `*.docx` / `*.pdf`.

### Pipeline / algorithms

**Threshold and labelling.** For each channel image `I` (uint8):

```
bg   = argmax_k count(I == k)        # histogram mode
T    = bg + offset                   # default offset = 40
mask = I >= T
lab  = scipy.ndimage.label(mask, structure=ones((3,3)))   # 8-connectivity
```

**5–100 px ASTRA screen.** For each component `Ω`:

* local ring `R` = pixels at 2–3 px distance from `Ω`; `c_med = median(R)` (uint8),
  `MAD = 1.4826 × median(|R − c_med|)`;
* `contrast_mean = mean(I over Ω) − c_med`, `contrast_max = max(I over Ω) − c_med`,
  `snr_mean = contrast_mean / max(MAD, 3)`;
* `solidity_px = |Ω| / |convex_hull(Ω)|` computed on pixels (not polygon area);
* `aspect_ratio` = long/short side of the minimum-area rectangle;
* extra diagnostics: threshold persistence at T+10/T+20, local peaks, annulus foreground
  fractions, Laplacian and gradient sharpness.

Classification (fixed thresholds):

```
high_confidence_candidate   if contrast_mean ≥ 30 and snr_mean ≥ 5 and contrast_max ≥ 40
                               and solidity_px ≥ 0.75 and aspect_ratio ≤ 3.5
probable_background_artifact if contrast_mean < 20 and snr_mean < 3
ambiguous_review            otherwise
```

Only `high_confidence_candidate` contributes 1 to the 5–100 px count. The other two
categories contribute 0 and are retained in the feature CSV for audit.

**>100 px vision rule.** Every component with area > `maxpx` must have an annotation row.
Primary contribution is taken from the frozen table, with an explicit add-on rule applied
at count time:

```
p = 1  if artifact_rule and 100 < area_px ≤ 500 and consensus_superclass == "artifact"
p = primary_contribution  otherwise
```

The frozen tables were produced offline by three independent DeepSeek Flash vision calls
(temperature 0, thinking disabled) using a 7-class rubric (A/F resolved, B/C/D artifact,
E dense aggregate, G uncertain) and deterministic Option-1 consensus: majority super-class
needs ≥2 votes; `resolved` takes the median `resolved_count` of supporting A/F votes
(half-up); all other super-classes contribute 0.

**Manual overrides.** For each manual JSON file, `reviewed = reviewed_regions ∪
{point.region_label}`. Reviewed >100 px regions contribute their manual point count
(zero clicks = 0); unreviewed regions and fields/channels without a file keep automated
counts. 5–100 px counts are untouched.

**Outliers and statistics.** Within each repeat × time group (after prior exclusions):
median `m`, `MAD×1.4826`, modified z = `0.6745 × (x − m)/(MAD×1.4826)`, ratio = `x/m`.
Flag if ratio < 0.4 or > 2.5 or |z| > 3.5; remove at most `n − 3` most extreme fields
(never fewer than 3 included fields). Only total detection count is used. Report statistics:
mean ± SD across fields, density = count × `1e8 / 46946.10` detections cm⁻² (40× field area),
pooled red fraction = Σred / Σtotal, equal-weight repeat average, unadjusted Welch t-tests.

### CLI

```bash
# 1. ASTRA screening (one repeat or both)
labtoolbox fumehood20 screen --dataset "/path/to/LIVE-DEAD_..._20261218" --out out/screen
labtoolbox fumehood20 screen --repdir "/path/to/repeat 2" --repeat-key repeat2 --out out/screen_r2

# 2. Count one repeat (features optional; annotations required when >100 px regions exist)
labtoolbox fumehood20 count --repdir "/path/to/repeat 1" \
    --features out/screen/fumehood20_small_object_features.csv \
    --annotations ".../fumehood20_vision_gt100_annotations_20261222_art100_500.csv" \
    --out out/count_r1

# 2b. Count repeat 2 and apply manual review in one step
labtoolbox fumehood20 count --repdir "/path/to/repeat 2" \
    --features out/screen/fumehood20_small_object_features.csv \
    --annotations ".../fumehood20_vision_gt100_annotations_20261222_art100_500.csv" \
    --manual-dir "/path/to/Manual_counter_fumehood20_20261222/annotations" \
    --manual-repeat repeat2 --manual-time 7h --out out/count_r2_manual

# 2c. Or apply manual overrides to an existing raw count table
labtoolbox fumehood20 manual --raw out/count_r2/livedead_raw_counts.csv \
    --annotations ".../annotations_..._art100_500.csv" \
    --manual-dir ".../annotations" --repeat repeat2 --time 7h --out out/count_r2_manual

# 3. Combined outlier-trimmed report (MD + CSVs + 4 figures; --docx/--pdf optional)
labtoolbox fumehood20 report --repeat1 out/count_r1 --repeat2 out/count_r2_manual \
    --exclusions ".../fumehood20_repeat2_exclusions_20261221.csv" \
    --screening-summary out/screen/fumehood20_small_object_screening_summary.csv \
    --manual-overrides out/count_r2_manual/manual_overrides.csv \
    --manual-before out/count_r2 \
    --out out/combined_report --prefix fumehood20_combined_astra --docx --pdf
```

### Python API

```python
from labtoolbox import fumehood20 as fh

feat = fh.screen_dataset(dataset_dir)                 # or fh.screen_repeat(repdir)
fh.write_screening_outputs(feat, "screen_out")

ann = fh.load_annotations("annotations_art100_500.csv")
raw1 = fh.count_repeat("repeat 1", features=feat, annotations=ann)
raw2 = fh.count_repeat("repeat 2", features=feat, annotations=ann)
raw2m, overrides = fh.apply_manual_overrides(raw2, ann, "manual_annotations",
                                             repeat="repeat2", time="7h")
fh.write_manual_outputs(raw2m, overrides, "count_r2_manual")

rep = fh.build_combined_report(
    {"repeat 1": "count_r1", "repeat 2": "count_r2_manual"},
    "combined_report", screening_summary=fh.screening_summary(feat),
    exclusions="exclusions.csv", manual_overrides=overrides, manual_before=raw2,
    write_docx=True, write_pdf=False)
```

### Parameters (defaults)

| Constant | Default | Meaning |
|---|---|---|
| `BACKGROUND_OFFSET` | 40 | threshold = mode + 40 |
| `SMALL_MIN_PX` / `SMALL_MAX_PX` | 5 / 100 | range screened per component |
| `AREA_UM2` | 46946.10 | 40× field area; density factor `1e8 / AREA_UM2` |
| `ASTRA_CONTRAST_MEAN_MIN` | 30 | local mean contrast minimum |
| `ASTRA_SNR_MEAN_MIN` | 5 | local SNR minimum (MAD floor 3) |
| `ASTRA_CONTRAST_MAX_MIN` | 40 | peak contrast minimum |
| `ASTRA_SOLIDITY_MIN` | 0.75 | pixel-hull solidity minimum |
| `ASTRA_ASPECT_MAX` | 3.5 | aspect-ratio maximum |
| `ASTRA_ARTIFACT_CONTRAST_MAX` / `ASTRA_ARTIFACT_SNR_MAX` | 20 / 3 | probable background artifact rule |
| `ARTIFACT_BIG_MIN_PX` / `ARTIFACT_BIG_MAX_PX` | 100 / 500 | vision artifact-as-one range |
| `OUTLIER_RATIO_LOW/HIGH` | 0.4 / 2.5 | outlier ratio thresholds |
| `OUTLIER_Z_ABS` | 3.5 | modified-z threshold |
| `MIN_FIELDS_PER_GROUP` | 3 | minimum included fields per group |

### Implementation

`labtoolbox/fumehood20/`:

* `constants.py` — fixed parameters and rule text;
* `imageio.py` — channel TIFF read, repeat-field discovery;
* `screening.py` — per-component features and ASTRA categories;
* `vision.py` — strict annotation loader, consensus rule, 100–500 px artifact rule;
* `counts.py` — count generation and summary;
* `manual.py` — manual-counter JSON ingestion and override integration;
* `outliers.py` — outlier screen, condition summary, repeat average, Welch tests;
* `figures.py`, `report.py` — four figures, CSVs, Markdown, optional DOCX/PDF.

Dependencies: `numpy`, `scipy`, `pandas`, `tifffile` (core); `opencv-python` for the
feature screen (`pip install -e ".[image]"`); `python-docx` only when `--docx/--pdf` is
requested (Word required for PDF on Windows).

### Assumptions and limitations

* The ASTRA screen is a strict feature-based classification applied **without human
  ground-truth labels**; thresholds came from ASTRA’s visual consultation and feature
  distributions. It can remove genuine dim bacteria and retains a different fraction of
  green vs red objects in some groups; counts, red fraction and viability proxy are
  screen-sensitive. Values are operational fluorescence detections, not verified cells or CFU.
* 5–10 px components contain very few pixels; a crop vision model cannot restore missing
  optical information and is not used for individual 5–100 px classification.
* The frozen >100 px vision table was produced by DeepSeek Flash with 3 calls per region;
  it has no qualified human audit (earlier blinded audit covered only >500 px).
* Exposure differs between time points/repeats; the absolute grey threshold is not
  exposure-normalised. Green and red channels are counted without registration.
* One coupon per time point per repeat; fields are sub-samples; Welch p-values are
  unadjusted exploratory comparisons.
* Outlier trimming is post hoc and recomputed on current counts; groups left with exactly
  3 fields are descriptive and unstable.

### QC / validation

* Synthetic tests: `tests/test_fumehood20.py` (7 tests) cover consensus/artifact rules,
  strict annotation validation, synthetic high-confidence vs artifact screening, count
  generation with >100 px resolved/artifact components, manual override replacement and
  error rejection, outlier screening guardrails, and report/CSV/figure generation.
* Verified on the 2026-12-22 fumehood20 data: feature table matches the frozen
  `all_small_object_features_v3.csv` to floating-point tolerance across all 10,448 rows and
  37 columns; counting reproduces the delivered repeat 1 / repeat 2 raw count tables exactly;
  manual overrides reproduce 31 reviewed regions / 188 points; combined report condition
  summary matches the delivered report exactly.

### References

* SciPy `ndimage.label` (8-connectivity labelling); OpenCV `Laplacian`, `Sobel`,
  `convexHull`, `minAreaRect`; numpy/pandas/matplotlib.
* Welch, B. L. (1947). The generalization of "Student's" problem when several different
  population variances are involved. *Biometrika*, 34(1–2), 28–35.
* ASTRA consultation report, 22 Dec 2026 (fumehood20 5–100 px small-object identification).

## 中文

### 用途

把 2026-12-22 定稿的 316L 抛光不锈钢对照 / 通风橱 20 min LIVE/DEAD 计数流程固定成
LabToolbox 模块：

1. 阈值 = 通道直方图众数 + 40，8-连通标注（SciPy `ndimage.label`）；
2. **5–100 px** 成分：计算局部环对比度/信噪比、像素实心度、长宽比、阈值持续性等特征，
   按 ASTRA 咨询得到的规则只把**高置信候选**计为 1；
3. **>100 px** 成分：查冻结的 DeepSeek Flash 3 次视觉共识表（Option 1 resolved-only；
   `dense_aggregate` / `uncertain` 不计；**100 < 面积 ≤ 500 px 且共识为 artifact 时整体计 1**）；
4. 可并入人工计数器对已审核 >100 px 区域的手工点数；
5. 按 post-hoc 规则剔除离群视野（<0.4× 或 >2.5× 组中位数，或 |modified z| > 3.5，
   每组至少留 3 个视野），生成 repeat 1 + repeat 2 合并报告（CSV、4 张图、Markdown，
   可选 DOCX/PDF）。

模块在 2026-12-22 真实数据上精确复现交付数字：34 视野 10,448 个 5–100 px 成分 →
6,864 高置信、831 可能背景伪影、2,753 待复核。

### 输入

* `--repdir`：repeat 文件夹，结构 `<repeat>/<time>/g<N>.tif`、`r<N>.tif`，时间点为
  `3h/5h/7h`；g = SYTO 9（活菌代理），r = PI（死菌代理）。
* `--features`：`fumehood20 screen` 输出的特征 CSV（可省略，省略时现场计算）。
* `--annotations`：冻结的 >100 px 视觉标注表，必需列 `repeat, time, field, channel,
  label, area_px, consensus_superclass, primary_contribution`（repeat 为 `repeat1`/`repeat2`，
  time ∈ `{3h,5h,7h}`，channel ∈ `{g,r}`）。图像里出现 >`--maxpx` 的连通区时必须提供。
* `--manual-dir`：人工计数器 JSON 目录，文件名 `{repeat}__{time}__{field}__{channel}.json`，
  含 `points[].region_label` 与 `reviewed_regions`。
* `--exclusions`：可选 cell 级剔除登记表 CSV（列 `level, repeat, time, field`；必须全部
  `level=cell`、time/repeat 合法、整数 field 唯一）。
* `--screening-summary` / `--manual-overrides` / `--manual-before`：报告可选输入，用于附加
  保留率表与自动化→人工对照表。

### 输出

* `screen`：`fumehood20_small_object_features.csv`（每个 5–100 px 成分一行）+
  `fumehood20_small_object_screening_summary.csv`（逐视野×通道三分类计数）。
* `count`：`livedead_raw_counts.csv` + `livedead_summary.csv`（全视野，未做剔除）；
  含小区域各分类计数、>100 px 视觉 primary、live/dead/total、红比例与存活率代理。
* `manual`：人工并入后的 `livedead_raw_counts.csv`、`livedead_summary.csv`、
  `manual_overrides.csv`（每个已审核区域：AI 原值、人工点数、是否改动）。
* `report`：`*_fields.csv`、`*_condition_summary.csv`、`*_welch.csv`、
  `*_untrimmed_reference.csv`、`*_repeat_average.csv`；`figures/*.png`（1 张合并总图 +
  3 张红绿堆叠柱状图）；`*.md`；可选 `*.docx` / `*.pdf`。

### 流程与算法

**阈值与标注**：

```
bg   = argmax_k count(I == k)        # 直方图众数
T    = bg + offset                   # 默认 offset = 40
mask = I >= T
lab  = scipy.ndimage.label(mask, structure=ones((3,3)))   # 8 连通
```

**5–100 px ASTRA 筛查**（每个连通区 Ω）：

* 局部环 `R` = 距 Ω 2–3 px 的像素；`c_med = median(R)`，`MAD = 1.4826 × median(|R − c_med|)`；
* `contrast_mean = mean(I on Ω) − c_med`，`contrast_max = max(I on Ω) − c_med`，
  `snr_mean = contrast_mean / max(MAD, 3)`；
* `solidity_px = |Ω| / |Ω 的凸包像素数|`（像素级，不用多边形面积）；
* `aspect_ratio` = 最小外接矩形长边/短边；
* 诊断列：T+10/T+20 阈值持续性、局部峰数、外环前景比例、Laplacian/梯度锐度。

分类（固定阈值）：

```
high_confidence_candidate   contrast_mean ≥ 30 且 snr_mean ≥ 5 且 contrast_max ≥ 40
                            且 solidity_px ≥ 0.75 且 aspect_ratio ≤ 3.5
probable_background_artifact contrast_mean < 20 且 snr_mean < 3
ambiguous_review            其余
```

只有 `high_confidence_candidate` 计入 5–100 px 计数（每区 1）；其余两类计 0，但保留在
特征表供审计。

**>100 px 视觉规则**：每个面积 > `maxpx` 的连通区都必须有标注行。计数时显式执行追加规则：

```
若 artifact_rule 且 100 < area_px ≤ 500 且 consensus_superclass == "artifact"：p = 1
否则：p = primary_contribution
```

冻结表由 DeepSeek Flash 对每个区域独立调用 3 次（temperature 0、关闭思考），使用
7 类评分（A/F resolved、B/C/D artifact、E dense aggregate、G uncertain），确定性共识：
某超类需 ≥2 票；`resolved` 取支持 A/F 票的 `resolved_count` 中位数（half-up）；其余超类为 0。

**人工复核并入**：每个 JSON 文件 `reviewed = reviewed_regions ∪ {point.region_label}`。
已审核 >100 px 区域用人工点数替代自动值（零点击 = 0）；未列出区域和无文件的行保持
自动计数；5–100 px 计数不受手工复核影响。

**离群剔除与统计**：每个 repeat×time 组（先去掉登记表里的 prior exclusion）计算中位数 `m`、
`MAD×1.4826`、modified z = `0.6745 × (x − m)/(MAD×1.4826)`、ratio = `x/m`。
ratio < 0.4 或 > 2.5 或 |z| > 3.5 标为离群；最多剔除 `n − 3` 个最极端视野（每组至少留 3 个）。
只按总计数筛选。报告给出视野均值 ± SD、密度 = count × `1e8 / 46946.10`（40× 视野面积）、
池化红比例 = Σred/Σtotal、两 repeat 等权平均、未校正 Welch t 检验。

### 命令行

见英文节 CLI 示例：`screen` → `count` → `manual` → `report` 四步（`--docx/--pdf` 可选）。
`python -m labtoolbox fumehood20 ...` 与 `labtoolbox fumehood20 ...` 等价。

### 参数默认值

| 常量 | 默认 | 含义 |
|---|---|---|
| `BACKGROUND_OFFSET` | 40 | 阈值 = 众数 + 40 |
| `SMALL_MIN_PX` / `SMALL_MAX_PX` | 5 / 100 | 5–100 px 小区域筛选范围 |
| `AREA_UM2` | 46946.10 | 40× 视野面积；密度系数 `1e8 / AREA_UM2` |
| `ASTRA_CONTRAST_MEAN_MIN` | 30 | 局部平均对比度下限 |
| `ASTRA_SNR_MEAN_MIN` | 5 | 局部 SNR 下限（MAD 下限 3） |
| `ASTRA_CONTRAST_MAX_MIN` | 40 | 峰值对比度下限 |
| `ASTRA_SOLIDITY_MIN` | 0.75 | 像素凸包实心度下限 |
| `ASTRA_ASPECT_MAX` | 3.5 | 最小外接矩形长宽比上限 |
| `ASTRA_ARTIFACT_CONTRAST_MAX` / `ASTRA_ARTIFACT_SNR_MAX` | 20 / 3 | 可能背景伪影判据 |
| `ARTIFACT_BIG_MIN_PX` / `ARTIFACT_BIG_MAX_PX` | 100 / 500 | 视觉 artifact 计 1 的面积范围 |
| `OUTLIER_RATIO_LOW/HIGH` | 0.4 / 2.5 | 离群 ratio 阈值 |
| `OUTLIER_Z_ABS` | 3.5 | 修正 z 阈值 |
| `MIN_FIELDS_PER_GROUP` | 3 | 每组至少保留视野数 |

### 实现

`labtoolbox/fumehood20/`：`constants.py`（固定参数）、`imageio.py`（通道读取与视野发现）、
`screening.py`（特征与 ASTRA 分类）、`vision.py`（严格标注加载、共识与 artifact 规则）、
`counts.py`（计数与汇总）、`manual.py`（人工 JSON 并入）、`outliers.py`（离群筛查、条件汇总、
等权平均、Welch）、`figures.py` + `report.py`（图、CSV、Markdown、可选 DOCX/PDF）。

依赖：核心 `numpy/scipy/pandas/tifffile`；5–100 px 特征需要 `opencv-python`
（`pip install -e ".[image]"`）；`--docx/--pdf` 需要 `python-docx`（PDF 另需 Windows Word）。

### 假设与局限

* ASTRA 筛查是**未经人工真值标注**的严格特征分类，阈值来自 ASTRA 视觉咨询与特征分布；
  可能去掉真实的暗菌，且若干组中绿色通道保留率低于红色 → 计数、红比例与存活率代理对筛查
  敏感。数值是操作性荧光检出，不是验证细胞或 CFU。
* 5–10 px 成分像素极少，裁剪视觉模型无法补回光学信息，因此不用于逐个 5–100 px 分类。
* >100 px 视觉表由 DeepSeek Flash 每区 3 次调用生成，无合格人工盲审（此前盲审只覆盖 >500 px）。
* 时间点/重复间曝光不同；绝对灰度阈值未做曝光归一。绿/红通道独立计数、未配准。
* 每个时间点每 repeat 只有一块 coupon，视野是子样本；Welch p 值为未校正探索性比较。
* 离群剔除为 post hoc 且按当前计数重算；恰好剩 3 个视野的组仅作描述、不稳定。

### 质控 / 验证

* 合成测试：`tests/test_fumehood20.py`（7 个）：共识/artifact 规则、标注表严格校验、
  高置信 vs 伪影合成筛查、含 >100 px resolved/artifact 的计数、人工覆盖替换与错误拒绝、
  离群至少留 3 视野、报告/CSV/图生成。
* 2026-12-22 真实数据对账：特征表与冻结 `all_small_object_features_v3.csv` 全部 10,448 行 ×
  37 列在浮点容差内一致；计数逐项复现交付的 repeat 1 / repeat 2 原始计数表；人工复核复现
  31 区 / 188 点；合并报告条件汇总与交付报告完全一致。

### 参考

* SciPy `ndimage.label`（8 连通标注）、OpenCV `Laplacian`/`Sobel`/`convexHull`/`minAreaRect`、
  numpy/pandas/matplotlib。
* Welch, B. L. (1947). The generalization of “Student's” problem when several different
  population variances are involved. *Biometrika*, 34(1–2), 28–35.
* ASTRA 咨询报告，2026-12-22（fumehood20 5–100 px 小对象识别）。
