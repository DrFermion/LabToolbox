# 实验室工具箱 (LabToolbox)

> **English README**: [README_EN.md](README_EN.md) | **中文**: [README.md](README.md)

Ruinong Pan 的生物医学实验室分析工具集 — 将 OneDrive 共享文件夹中的零散程序整合为统一、模块化、可扩展的工具箱。

## 📥 下载与安装（手把手教程）

不用装 Python、不用装 ImageJ、不用装 Java——下载一个安装包、双击、下一步下一步，装完就能用。下面按你的电脑对号入座，照着做就行。

### 第 0 步：下载哪个文件？

先在 [Releases 下载页](https://github.com/DrFermion/LabToolbox/releases) 找到最上面标着 **Latest** 的那个版本，展开它的 **Assets** 列表，按你的电脑选：

| 你的电脑 | 下载这个 | 说明 |
|---|---|---|
| 🪟 Windows 10/11（64 位） | `LabToolbox-Setup-<版本>.exe` | **推荐**，安装版，开始菜单有入口、可在设置里卸载 |
| 🪟 Windows 10/11（64 位） | `LabToolbox-Windows-x64.zip` | 便携版，不想安装/没有管理员权限时用，解压就能用 |
| 🍎 Mac（Apple 芯片 M1/M2/M3/M4） | `LabToolbox-macOS-AppleSilicon.dmg` | 原生 Apple 芯片版 |
| 🍎 Mac（Intel 处理器） | `LabToolbox-macOS-Intel.dmg` | 老款 Intel Mac 用 |

- **不确定 Mac 是哪种芯片？** 点屏幕左上角的苹果图标 →「关于本机」，看「芯片」那一行：写着 Apple M… 就用 AppleSilicon，写着 Intel 就用 Intel。
- **不确定 Windows 是不是 64 位？** 设置 → 系统 → 系统信息，看「系统类型」：写着「64 位操作系统」就行（32 位不支持）。

---

### 一、Windows 安装版（推荐，大约 3 分钟）

**第 1 步：下载**
在下载页 Assets 里点 `LabToolbox-Setup-<版本>.exe`，存到「下载」文件夹。如果浏览器提示「此文件可能有害 / 不常下载」→ 点「保留」或「仍要下载」。

**第 2 步：双击运行**
双击刚下载的 `LabToolbox-Setup-<版本>.exe`。如果弹出蓝色的 **「Windows 已保护你的电脑」**，点 **更多信息** → **仍要运行**。
（原因：这是个人维护的免费工具，没有花钱买微软的代码签名证书，Windows 对没签名的程序都会这么提示，不是病毒。）

**第 3 步：允许管理员权限**
如果弹出 **「你要允许此应用对你的设备进行更改吗？」** → 点 **是**。

**第 4 步：选择安装语言**
如果先弹出一个小小的 **Select Setup Language / 选择安装语言** 窗口 → 选 **中文(简体)** → 点 **确定**。

**第 5 步：一路「下一步」**
1. 欢迎页 → 点 **下一步**
2. 安装位置 → 保持默认的 `C:\Program Files\LabToolbox`，直接点 **下一步**
3. 附加任务 → 想往桌面放图标就勾上「创建桌面快捷方式」（不勾也没关系，开始菜单里也有）→ **下一步**
4. 点 **安装** → 等进度条走完（大约 10–30 秒）→ **完成**
   （最后一页的「运行 LabToolbox」默认勾着，点完成就会自动打开；没勾就去开始菜单找）

**第 6 步：确认装好了**
从开始菜单（或桌面快捷方式）打开 **LabToolbox**。看到窗口标题是「🧪 实验室工具箱 LabToolbox」，下面有一排 10 个标签页（…生长曲线 …命名解析），最底部状态栏是绿字「就绪…」——装好了。
可以顺手点一下 **🔬 LIVE/DEAD 细胞计数** 标签页，看到「ImageJ: …」后面跟着白色路径文字，说明内置的 ImageJ 正常。

**第 7 步：卸载（不需要了就删）**
设置 → 应用 → 已安装的应用 → 找到 **LabToolbox** → 卸载。

---

### 二、Windows 便携版（不想安装 / 没有管理员权限）

1. 下载 `LabToolbox-Windows-x64.zip`。
2. **右键压缩包 → 「全部解压缩…」** → 选个文件夹 → 解压。
   ⚠️ 一定要「全部解压缩」，不要只把里面的 `LabToolbox.exe` 单独拖出来——程序需要旁边的 `_internal` 等文件夹一起才能跑。
3. 打开解压出来的文件夹，双击里面的 `LabToolbox.exe`（第一次打开可能等几秒，系统在扫描新程序）。
4. 不需要安装、不会写注册表；不用了直接把这个文件夹删掉即可。

---

### 三、macOS

1. 按第 0 步选好对应芯片的 `.dmg` 并下载。
2. 双击打开 `.dmg` → 把 **LabToolbox** 图标拖进右侧的 **应用程序（Applications）** 文件夹。
3. 第一次打开：进「应用程序」文件夹，**右键点击（或按住 Control 键点按）LabToolbox → 打开 → 再点「打开」**。
   如果右键没有「打开」：打开 系统设置 → 隐私与安全性 → 拉到最下面 → 点 **仍要打开** → 输入开机密码 → 打开。
   也可以在「终端」里执行这一行（效果一样，不是文件坏了，是苹果对没公证的软件先拦一下）：
   ```bash
   xattr -dr com.apple.quarantine /Applications/LabToolbox.app
   ```
4. 之后再打开就可以正常双击了。卸载：把「应用程序」里的 LabToolbox 拖到废纸篓。

---

### 四、以后升级到新版

重新下载新版安装包再装一遍即可（覆盖安装，之前的结果和设置不受影响）；便携版就解压新版本的 zip。**不用先卸载旧版**。

---

### 五、装不上 / 打不开？对照这张表

| 遇到的情况 | 怎么做 |
|---|---|
| Windows 弹「Windows 已保护你的电脑」 | 点 **更多信息** → **仍要运行** |
| 浏览器提示文件可能有害/不常下载 | 点「保留」/「仍要下载」 |
| 杀毒软件报病毒/拦截 | 添加到信任区后重新运行（未签名的个人程序常被启发式误报；介意的话可以把安装包传 VirusTotal 扫一下） |
| 双击后半天没反应 | 等 10–30 秒（首次启动在解压/扫描）；确认是 64 位 Windows 10/11；不要从压缩包里直接双击，要先解压 |
| 便携版报错缺文件 / 找不到 imagej | 没解压完整——删掉重新「全部解压缩」，确保 `_internal` 文件夹和 `LabToolbox.exe` 在同一个目录 |
| 安装版提示找不到 ImageJ | 正常不应出现（已内置）；先确认装的是安装版不是只拷了 exe；仍不行请反馈 |
| Mac 提示「已损坏，无法打开」或「无法验证开发者」 | 不是文件坏了，按上面第三步用右键「打开」或 `xattr` 命令放行 |
| 32 位 Windows / 很老的系统 | 不支持，需要 64 位 Windows 10/11 或 macOS 11 及以上 |

更细的说明（签名、内置 ImageJ/Java 的路径、许可证等）见 **[docs/INSTALL.md](docs/INSTALL.md)**。

---

### 六、给会用命令行的人（可选）

不想用安装包，也可以从源码运行（需要 Python 3.9+）：

```bash
pip install -e .                  # 基础依赖
pip install -e ".[image]"         # 需要图像处理模块 (opencv/Pillow) 时加装
python -m labtoolbox.gui          # 打开图形界面
labtoolbox --help                 # 或命令行
```

不需要命令行的同学请直接忽略这一节。

## 📦 已整合模块

| 模块 | 功能 | 依赖 |
|---|---|---|
| `growth_curve` | 细菌生长曲线拟合与 OD/CFU 分析 (E. coli, S. aureus) | numpy, scipy, matplotlib |
| `lipss_dloa` | SEM 图像 LIPSS 周期/取向角分析 (DLOA) | numpy, scipy, opencv, matplotlib |
| `xdlvo` | XDLVO 理论细菌粘附预测 (接触角 → 表面能 → ΔG) | numpy, scipy |
| `livedead` | LIVE/DEAD 荧光统计 (存活率, 双因素 ANOVA) | pandas, statsmodels, openpyxl |
| `livedead_cellcounter` | LIVE/DEAD 荧光图像细胞计数 (repeat/时间/区域, 汇总+ANOVA) | numpy, opencv, Pillow |
| `livedead_visualizer` | **计数大屏**: LIVE/DEAD 逐视野扫描动画 (单文件 HTML) + 实时模式 (本地服务逐视野真算推送) | numpy, scipy, tifffile, Pillow, (opencv 画连片轮廓) |
| `contact_angle` | 接触角/表面自由能计算 (OWRK 等) | numpy, scipy |
| `surfmetrics` | AFM/SEM 高度图 → 3D 图 + 粗糙度 (Sa/Sq/Sz) + 表面积 (Sdr) | numpy, scipy, tifffile, igor2* |
| `contact_schematic` | **AFM 流程末端**: 实测几何 (周期/纹深/尖峰间距/柱高) → 细菌黏附 3D 示意图 + 接触几何图 | numpy, scipy, matplotlib, igor2* |
| `semtexture` | **多块样品一致性**: SEM 织构周期/取向/相干度 + 分块合格区面积 + 缺陷密度 + 批量一致性判据 (周期 CV / 取向 SD / ICC) | numpy, scipy, pandas, matplotlib, Pillow |
| `naming` | **命名助手**: 目录/文件名 → 结构化字段 (物种/重复/时间/条件/通道/视野) 预览; 规则优先, 可选用户自填 API 或本地模型 (OpenAI 兼容) 兜底 | 仅标准库 (无新增依赖) |
| `fumehood20` | **ASTRA 筛查流程**: 通风橱 20 min LIVE/DEAD — 5–100 px 特征筛查 (ASTRA 5 项阈值) + >100 px 冻结视觉共识 (100–500 px artifact=1) + 人工复核并入 + 离群剔除合并报告 | numpy, scipy, pandas, tifffile, opencv*, (python-docx/Word 导出) |

> *`.ibw` 读取使用 `igor2`：`pip install -e ".[surf]"`。

> **当前版本迁移**：[计算口径、单位与旧表兼容性](docs/analysis-contracts.md)。`python -m labtoolbox --version` 查看版本。

## 🚀 快速开始

```bash
pip install -e .
# 或带图像处理依赖
pip install -e ".[image]"

# 🖥️ 图形界面 (推荐! 点点点就能用)
python -m labtoolbox.gui

# 命令行入口
labtoolbox --help
labtoolbox growth-curve --data data/growth_Ecoli.xlsx
labtoolbox lipss-dloa --folder data/sem_images/
labtoolbox sem-texture --folder data/sem_images/ --output 结果目录   # 织构一致性
labtoolbox xdlvo --angles '{"theta_diiodo":48.2,"theta_water":72.3,"theta_form":60.0}'
labtoolbox livedead --file data/livedead.xlsx
labtoolbox livedead-cellcounter examples/livedead_counter_demo --output 结果目录   # LIVE/DEAD 图像计数 (默认 ImageJ)
labtoolbox livedead-visualizer --repdir "repeat 1" --counts-csv livedead_raw_counts.csv --out 结果目录  # 计数大屏 (回放 HTML)
labtoolbox livedead-visualizer --repdir "repeat 1" --live --pace 0.8   # 计数大屏 (实时: 逐视野真算 + 浏览器)
labtoolbox fumehood20 screen --dataset "通风橱20min数据目录" --out 结果目录/screen   # ASTRA 5–100 px 特征筛查
labtoolbox fumehood20 count --repdir "repeat 1" --features 结果目录/screen/fumehood20_small_object_features.csv --annotations 标注表.csv --out 结果目录/count_r1
labtoolbox fumehood20 report --repeat1 结果目录/count_r1 --repeat2 结果目录/count_r2 --exclusions 剔除表.csv --out 结果目录/report   # 合并报告
labtoolbox contact-angle --theta1 72.3 --theta2 48.2
labtoolbox surfmetrics --folder "AFM 数据目录" --output 结果目录   # 批量: .ibw 直读, 自动校准
# 通道默认自动选 ZSR (ZSensor Retrace, 表面粗糙度分析要求); 旧口径用 --channel height
# 参考线: --profile-mode cross (LIPSS 一条跨纹线) / hv (横纵两条) / auto; 条纹搜索带 --stripe-band 258 772
labtoolbox surfmetrics --file sample.ibw                          # 单文件
labtoolbox schematic --input "AFM 数据目录" --out 结果目录 --label "515 nm"   # 细菌-织构接触示意图 (AFM 末端步骤)
```

## 🖥️ GUI 界面 (tkinter, 零额外依赖)

```
🧪 实验室工具箱 LabToolbox
┌──────────────────────────────────────────────┐
│ [📈 生长曲线] [🔬 LIPSS/DLOA] [🧫 XDLVO] [🦠 LIVE/DEAD] [💧 接触角] [🔬 细胞计数] [🏔️ 表面形貌] [🧭 织构一致性] [📐 接触示意] [🧠 命名解析] [🎬 计数大屏] │
│                                                                      │
│  每个标签页 = 一个模块的配置面板                                     │
│  (选文件/填参数 → 点"运行" → 结果自动输出)                          │
└──────────────────────────────────────────────┘
```

- 启动: `python -m labtoolbox.gui`
- 11 个独立标签页（含接触几何示意图、织构一致性、命名解析与计数大屏）, 参数可视化填写
- 分析结果自动保存到输出目录, 完成弹窗提示

## 🧩 模块化设计 (为扩展而生)

```
labtoolbox/
├── common/          # 共享工具: 文件 IO, 拟合, 统计, 绘图
├── growth_curve/    # 生长曲线
├── lipss_dloa/      # LIPSS/DLOA
├── xdlvo/           # XDLVO
├── livedead/        # LIVE/DEAD
├── livedead_cellcounter/  # LIVE/DEAD 荧光图像细胞计数
├── livedead_visualizer/   # LIVE/DEAD 计数可视化大屏 (回放 + 实时)
├── fumehood20/            # ASTRA 5–100 px 筛查 + >100 px 视觉 + 人工并入 + 合并报告
├── contact_angle/   # 接触角/表面能
├── cli.py           # 统一命令行入口
└── __init__.py
```

**如何添加新模块**: 在 `labtoolbox/` 下新建包 (如 `raman/`), 实现 `run(config) -> dict` 接口, 在 `cli.py` 注册子命令即可 — 无需改动其他模块。

## 🔬 数据说明

- 原始数据保留在 OneDrive 共享文件夹 (不提交到仓库)
- `data/examples/` 提供示例数据 (脱敏)
- `examples/` 提供 GUI "打开范例表格" 按钮用到的范例文件 (生长曲线 / LIVE/DEAD)
- 所有模块支持 Excel/CSV 输入, 图表输出到 `output/`

## 🧠 命名助手 (naming)

输入文件命名不统一时，先把「目录/文件名 → 结构化字段」预览出来再计数：

```bash
labtoolbox naming <图像根文件夹>                  # 只用内置规则解析 (离线, 免费, 瞬时)
labtoolbox naming <图像根文件夹> --out plan.csv   # 导出可编辑映射表 (物种/重复/时间/条件/通道/视野/置信/来源)
labtoolbox naming <图像根文件夹> --ai             # 规则解析不了的项交给已配置的 AI 端点兜底
labtoolbox livedead-cellcounter <图像根文件夹> --plan plan.csv  # 用 (人工修正后的) 映射表计数
labtoolbox livedead-cellcounter <图像根文件夹> --use-ai         # 一步: 命名助手 + 计数
```

- **两级解析**：先跑确定性规则（离线、可复现，覆盖 `1-g1.tif`、`c-r3`、`3.5dry-g1`、`E.coli/repeat 1/3h/1-g2.tif` 等）；
  只有置信度低/缺通道或缺视野编号的行（预览表里标「待检查」）才会在勾选 AI 时发给模型。
- **AI 只做命名建议**：只发送相对路径名（不发图像/像素），返回固定 schema 的 JSON；本地校验枚举值（通道只认 g/r 等），
  低置信照实标注，不会静默采信；最终以你在映射表里确认的为准。
- **API 设置**（GUI「🧠 命名解析」标签页或 `%APPDATA%\LabToolbox\ai.json`）：
  `base_url` / `model` / `api_key`，OpenAI 兼容接口（DeepSeek、OpenAI…）。
  本地模型（Ollama / LM Studio / llama.cpp server）同一接口，如 `http://localhost:11434/v1`，无需 key。
  环境变量 `LABTOOLBOX_AI_BASE_URL / _MODEL / _API_KEY` 可覆盖。
  不填 AI 也能用：规则引擎 + 导出映射表手工补正是默认路径。

## 📚 模块文档

每个模块的完整实现文档（English + 中文：用途、输入输出、算法与公式、参数默认值、
实现细节、假设与局限、参考文献）：

**[docs/modules/README.md](docs/modules/README.md)** — 索引 + 9 个模块页面
(`growth_curve` / `lipss_dloa` / `xdlvo` / `livedead` / `livedead_cellcounter` /
`contact_angle` / `surfmetrics` / `contact_schematic` / `semtexture`)。

## 🛠️ 从源码构建与打包

```bash
pip install -e ".[build]"        # pyinstaller + igor2 (Bruker .ibw 直读)
python scripts/fetch_imagej.py   # 下载 ImageJ 1.54 + 本机原生 Temurin 11 JRE -> vendor/imagej
pyinstaller labtoolbox.spec --noconfirm
python scripts/verify_bundle.py  # 校验 dist: imagej/ij.jar、jre、计数宏、igor2
```

CI (GitHub Actions) 在 `v*` tag 上自动构建 **Windows x64 安装包 + 便携 zip**、
**macOS Intel DMG**、**macOS Apple Silicon DMG** 三个产物并发布到 Releases；
手动触发 `workflow_dispatch` 只构建不发布。未签名，无公证步骤。

## 📄 License

MIT (待定)

## 🧰 开源工具后端 (2026-09-08)

科研可信性: 计数与 AFM 处理可切换到审稿人认可的开源工具内核, 与自研 Python 交叉验证一致。

- **ImageJ 计数 (默认引擎)**: `livedead_cellcounter.run()` 默认 `backend="imagej"` — 经典 ImageJ 1.54
  批处理 (自适应阈值背景众数+40 + Analyze Particles 3-500px)。宏在 `scripts/imagej/count_livedead.ijm`。
  **发布版已内置** ImageJ 1.54 与原生 Java 运行时 (无需安装 Java/ImageJ, 离线可用, 宏只读不再复制)；
  源码运行时可用环境变量 `LABTOOLBOX_IMAGEJ_DIR` 指向本机 ImageJ 安装目录 (经典 1.54, 非 Fiji)。
  引擎缺失时会报错并列出候选路径；旧 OpenCV 引擎需显式传 `--backend opencv`（不会自动回退）。
  旧的 Python/OpenCV 分水岭引擎保留为 `backend="opencv"`, 仅供故障排查/回归对照 —
  方法学与交付统一走 ImageJ (2026-09-11 定), 不再做 Python/ImageJ 双引擎交叉验证。
  历史对比: 515nm 组 160 配对, ImageJ vs 旧 OpenCV 引擎差异主因 = 旧引擎缺通道陷阱修正。
- **Gwyddion AFM 内核**: `labtoolbox surfmetrics --backend gwyddion` — WSL Ubuntu 内 Gwyddion 2.67
  内核 (pygwy, python2.7 编译), 真·平面扣除 + ISO 统计。批处理脚本 `scripts/gwy_batch.py` 部署于
  WSL `/usr/local/bin/gwy_batch.py`。对比: 515 样品 20 ibw, Python vs Gwyddion raw 100% 逐位一致;
  ZS 通道 level 修正未展平文件 (Sa 16.1→3.8 nm)。
- 对比复现: `scripts/compare_count_backends.py` (计数), `scripts/compare_surf_515.py` / 
  `compare_surf_515_zs.py` (AFM), 输出在 `scripts/output/` (不入库)。
