# Manual Counter — LIVE/DEAD >100 px 人工复核 + 训练包导出

一个本地网页版手动计数器，用于 `LIVE-DEAD_316L-control-fumehood-20min_20261218`（repeat 1 / repeat 2）图像：

- **自动统计 5–100 px 的小菌**：每个通道按阈值 = 直方图众数 + 40、8-连通区域，5–100 px 的每个连通区自动计 1。
- **>100 px 的区域不自动计数**，而是转交冻结视觉 AI（>100 px 包 `fumehood20_vision_gt100_20261222`）分类/计数并在图像上标记青色计数点；其中 **100–500 px 若共识为 artifact 则整体按 1 个菌计数**（2026-12-22 追加规则，标注表 `..._art100_500.csv`）；同时保留人工训练项目：人工仍可在轮廓内逐点点击细菌，按 **Green / Red** 两个通道记录（黄色点）。
- 每次点击立即保存（JSON）；右键删点、Ctrl+Z 撤销、右侧列表可选中区域、标记为 0（明确无细菌）或清除本区。
- 右上角 **导出数据 / 训练包**：输出人工点击点表、区域级标注表（含冻结视觉自动计数对照）、视野汇总表，以及已审核区域的 512×512 隔离裁剪图 + 掩膜 + manifest，可直接用于评估/迭代 Flash 视觉提示词或训练分类器。

## 启动

双击 `scripts\manual_counter.cmd`，或：

```bash
"C:\Users\PC\miniconda3\python.exe" -B "E:\LabToolbox\scripts\manual_counter_server.py"
```

默认数据集 = 共享夹的 `LIVE-DEAD_316L-control-fumehood-20min_20261218`；
默认数据保存目录 = `F:\OneDrive - University of Dundee\Ruinong_Pan_Personal\Manual_counter_fumehood20_20261222\`
（`annotations/` 存每次点击的 JSON；`exports/` 存导出包）。

可选参数：

```bash
python -B scripts\manual_counter_server.py --out <保存目录> --port 8765 --no-browser
python -B scripts\manual_counter_server.py --minpx 20   # 改成和已交付报告一致的 20 px 下限（默认 3）
python -B scripts\manual_counter_server.py --dataset <另一套 repeat 1/repeat 2 目录>
```

> 注意：本工具默认按你这次的要求自动统计 **5–100 px**，>100 px 的计数来自冻结视觉 AI 共识（`fumehood20_vision_gt100_20261222`）；界面统计表同时显示 自动小菌 / 视觉AI / 自动合计 / 人工点。`--minpx`、`--maxpx` 可改小菌范围；改了 maxpx 需要同步换对应的冻结视觉标注表（`--annotations`）。

## 操作

| 操作 | 作用 |
|---|---|
| 左键点击图像 | 在 >100 px 彩色轮廓内加一个人工菌点（只能在轮廓内；轮廓内的暗孔也接受） |
| 右键点击已有圆点附近 | 删除该点 |
| 滚轮 / 拖动 | 以鼠标为中心缩放 / 平移；也可用工具栏按钮 |
| `G` / `R` | 切换 Green（SYTO 9，live proxy）/ Red（PI，dead proxy）通道 |
| `←` / `→` | 上一个 / 下一个视野 |
| `Ctrl+Z` 或工具栏"撤销" | 当前通道撤销最后一点 |
| 右侧区域列表单击 / 双击 | 选中区域 / 放大定位到该区域 |
| "标记为 0（无细菌）" | 明确把这个大区域标为已审核 0 个（训练时才是真 0 标签） |
| "清除本区点击" | 清空本区点击并回到未审核 |
| 自动小菌标记 / 视觉AI计数点 | 可切换显示 5–100 px 的近似蓝圈 / 视觉AI 在 >100 px 区域内的青色计数点（数字才是自动统计） |

## 导出的数据（迭代算法用）

每次点右上角导出，在 `exports/export_YYYYMMDD_HHMMSS/` 生成：

- `annotations_points.csv` — 每个人工点：repeat / time / field / channel / region_label / 原始像素 x, y / 时间戳。
- `region_annotations.csv` — 所有 >100 px 区域一行：`area_px`, bbox, `reviewed`（0/1）, `manual_count`，以及冻结 Flash 视觉的 `auto_vision_class / resolved_count / primary / markers_native` 和 `vision_minus_manual`。可直接筛 `reviewed=1` 做算法评估；`reviewed=0` 是尚未确认，**不能**当作 0 标签。
- `field_summary.csv` — 每视野 × 通道：`auto_small_count`（5–100 px）、`manual_big_points`、`manual_total`、已审区域数、冻结视觉 >100 px 合计。
- `training_pack/`
  - `manifest.csv` / `manifest.jsonl` — 已审核区域的裁剪与标注信息；
  - `crops/*.png` — 512×512 隔离掩膜裁剪（与冻结 Flash 视觉包相同的变换和 10 µm 标尺）；
  - `masks/*.png` — 同画布的二值掩膜；
  - 每条记录含人工点的**原始坐标**和**512 裁剪坐标**、crop transform、手工计数、冻结视觉分类/计数，可直接做误差分析、提示词回归或分类器训练。

## 文件

- `scripts/manual_counter_server.py` — 本地 HTTP 服务 + 计数 + 存储 + 导出
- `scripts/manual_counter_ui/{index.html,style.css,app.js}` — 网页界面
- `scripts/manual_counter.cmd` — Windows 双击启动
- 人工数据默认在 `F:\OneDrive - University of Dundee\Ruinong_Pan_Personal\Manual_counter_fumehood20_20261222\`
