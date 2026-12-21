# -*- coding: utf-8 -*-
"""
实验室工具箱 GUI 界面 (tkinter) - 支持中英文切换
- 10 个标签页, 每个模块一个独立配置面板
- 顶部 中/EN 切换按钮; 字体按平台自动选 (Windows 雅黑 / macOS PingFang / Linux Noto)
- 统一入口: python -m labtoolbox.gui
"""
import os
import sys
import threading
import tkinter as tk
from tkinter import ttk, filedialog, messagebox

from labtoolbox.growth_curve import run as gc_run
from labtoolbox.lipss_dloa import run as dloa_run
from labtoolbox.xdlvo import run as xdlvo_run
from labtoolbox.livedead import run as ld_run
from labtoolbox.contact_angle import run as ca_run
from labtoolbox.livedead_cellcounter import run as ldc_run
from labtoolbox.livedead_cellcounter.cellcounter import imagej_status
from labtoolbox.surfmetrics import run as sm_run
from labtoolbox.semtexture import run as stx_run
from labtoolbox.contact_schematic import run as schematic_run
from labtoolbox.common.fonts import pick_tk_font
from labtoolbox.common.inputs import parse_channel, parse_period_band, positive_float
from labtoolbox.i18n import tr


DEFAULT_SEM_PIXEL_NM = ""  # read calibration from the sidecar unless explicitly supplied


class LabToolboxApp:
    def __init__(self):
        self.lang = "zh"  # 'zh' | 'en'
        self._widgets = []  # (widget, text_key) 用于语言切换时刷新
        self._notebook_tabs = []  # (tab_frame, text_key) notebook 标签页标题

        self.root = tk.Tk()
        self.root.title("实验室工具箱 LabToolbox")
        self.root.geometry("780x580")
        self.root.configure(bg="#1e1e2e")
        self.root.attributes("-topmost", False)

        # 跨平台中文字体 (Windows 雅黑 / macOS PingFang / Linux Noto; 旧代码写死雅黑)
        self.font_family = pick_tk_font(self.root) or "TkDefaultFont"

        # 样式
        style = ttk.Style()
        style.theme_use("clam")
        style.configure("TNotebook", background="#1e1e2e", borderwidth=0)
        style.configure("TNotebook.Tab", background="#313244", foreground="#cdd6f4",
                        padding=(16, 8), font=(self.font_family, 10))
        style.map("TNotebook.Tab", background=[("selected", "#89b4fa")],
                  foreground=[("selected", "#11111b")])
        style.configure("TFrame", background="#1e1e2e")
        style.configure("TLabelframe", background="#181825", foreground="#cdd6f4")
        style.configure("TLabelframe.Label", background="#181825", foreground="#89b4fa",
                        font=(self.font_family, 10, "bold"))
        style.configure("TLabel", background="#181825", foreground="#cdd6f4",
                        font=(self.font_family, 10))
        style.configure("TButton", background="#45475a", foreground="#cdd6f4",
                        font=(self.font_family, 10), padding=(10, 6))
        style.map("TButton", background=[("active", "#585b70")])

        # 顶部栏: 标题 + 语言切换
        header = tk.Frame(self.root, bg="#1e1e2e")
        header.pack(fill="x", padx=10, pady=(8, 2))

        self.title_label = tk.Label(header, text=tr("🧪 实验室工具箱 LabToolbox", self.lang),
                                    bg="#1e1e2e", fg="#89b4fa",
                                    font=(self.font_family, 16, "bold"))
        self.title_label.pack(side="left")

        self.lang_btn = tk.Button(header, text="EN", command=self.toggle_lang,
                                  bg="#45475a", fg="#cdd6f4", relief="flat",
                                  activebackground="#89b4fa", activeforeground="#11111b",
                                  font=(self.font_family, 10, "bold"),
                                  cursor="hand2", padx=12, pady=2)
        self.lang_btn.pack(side="right")

        # 标签页
        self.notebook = ttk.Notebook(self.root)
        self.notebook.pack(fill="both", expand=True, padx=10, pady=5)

        self._build_all_tabs()
        self._fit_window_to_tabs()

        # 底部状态栏
        self.status_var = tk.StringVar(value=tr("就绪 - 选择一个模块配置并运行", self.lang))
        status = tk.Label(self.root, textvariable=self.status_var, bg="#1e1e2e",
                          fg="#a6e3a1", font=(self.font_family, 9), pady=6)
        status.pack(fill="x")

    def _fit_window_to_tabs(self):
        """按标签页标题实际宽度加宽窗口 (9 个标签页在旧 780px 下会被截断).

        只放宽, 不缩窄 (保留原 780x580 布局); 上限为屏幕可用宽度, 避免超出屏幕.
        """
        try:
            from tkinter import font as tkfont
            tab_font = tkfont.Font(family=self.font_family, size=10)
            need = sum(tab_font.measure(tr(text, self.lang)) + 36
                       for _, text in self._notebook_tabs) + 40
        except Exception:  # noqa: BLE001 - 量不出来就用原宽度
            need = 780
        screen = self.root.winfo_screenwidth() or need
        width = min(max(780, need), max(780, screen - 120))
        self.root.geometry(f"{width}x580")

    # ---------- 语言切换 ----------
    def toggle_lang(self):
        self.lang = "en" if self.lang == "zh" else "zh"
        self.lang_btn.config(text="中" if self.lang == "en" else "EN")
        self._refresh_all_texts()
        self._fit_window_to_tabs()
        self.status_var.set(tr("就绪 - 选择一个模块配置并运行", self.lang))

    def _refresh_all_texts(self):
        """刷新所有已注册控件的文本"""
        self.title_label.config(text=tr("🧪 实验室工具箱 LabToolbox", self.lang))
        for widget, key in self._widgets:
            try:
                widget.config(text=key(self.lang) if callable(key) else tr(key, self.lang))
            except Exception:
                pass
        # notebook 标签页标题需要专门 API 更新
        for tab_widget, key in self._notebook_tabs:
            try:
                self.notebook.tab(self.notebook.index(tab_widget), text=tr(key, self.lang))
            except Exception:
                pass

    def _T(self, text):
        """注册并返回翻译文本 (用于 Label/Button/Notebook tab)"""
        return tr(text, self.lang)

    # ---------- 通用组件 ----------
    def _file_row(self, parent, label, var, filetypes):
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=4)
        lbl = ttk.Label(row, text=tr(label, self.lang), width=18)
        lbl.pack(side="left")
        self._widgets.append((lbl, label))
        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True, padx=4)
        btn = ttk.Button(row, text=tr("浏览...", self.lang),
                         command=lambda: var.set(filedialog.askopenfilename(filetypes=filetypes)))
        btn.pack(side="left")
        self._widgets.append((btn, "浏览..."))
        return row

    def _folder_row(self, parent, label, var):
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=4)
        lbl = ttk.Label(row, text=tr(label, self.lang), width=18)
        lbl.pack(side="left")
        self._widgets.append((lbl, label))
        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True, padx=4)
        btn = ttk.Button(row, text=tr("浏览...", self.lang),
                         command=lambda: var.set(filedialog.askdirectory()))
        btn.pack(side="left")
        self._widgets.append((btn, "浏览..."))
        return row

    def _output_row(self, parent, var):
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=4)
        lbl = ttk.Label(row, text=tr("输出目录", self.lang), width=18)
        lbl.pack(side="left")
        self._widgets.append((lbl, "输出目录"))
        ttk.Entry(row, textvariable=var).pack(side="left", fill="x", expand=True, padx=4)
        btn = ttk.Button(row, text=tr("浏览...", self.lang),
                         command=lambda: var.set(filedialog.askdirectory()))
        btn.pack(side="left")
        self._widgets.append((btn, "浏览..."))
        return row

    def _invoke(self, callback):
        # Parsing entry widgets happens before the worker thread exists.
        try:
            callback()
        except (ValueError, ArithmeticError, tk.TclError) as exc:
            messagebox.showerror(tr("错误", self.lang), str(exc))

    def _run_button(self, parent, text, callback):
        btn = ttk.Button(parent, text=tr(text, self.lang), command=lambda: self._invoke(callback))
        btn.pack(pady=10)
        self._widgets.append((btn, text))
        return btn

    def _open_example(self):
        """打开生长曲线范例表格"""
        self._open_example_file("example_growth_curve.xlsx")

    def _open_example_ld(self):
        """打开 LIVE/DEAD 范例表格"""
        self._open_example_file("example_livedead.xlsx")

    def _open_example_file(self, name):
        """用系统默认程序打开 examples 目录下的范例文件"""
        import subprocess
        # 源码运行: 仓库根/examples; PyInstaller 打包: _MEIPASS/examples
        candidates = []
        if getattr(sys, "frozen", False):
            candidates.append(sys._MEIPASS)  # type: ignore
        candidates.append(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
        candidates.append(sys.prefix)  # data-files installed by pip
        path = None
        for base in candidates:
            p = os.path.join(base, "examples", name)
            if os.path.exists(p):
                path = p
                break
        if path is None:
            messagebox.showwarning(tr("提示", self.lang),
                                   tr("范例文件不存在: ", self.lang) + " / ".join(candidates))
            return
        try:
            if sys.platform.startswith("win"):
                os.startfile(path)  # type: ignore[attr-defined]
            elif sys.platform == "darwin":
                subprocess.run(["open", path], check=False)
            else:
                subprocess.run(["xdg-open", path], check=False)
        except Exception as e:  # noqa: BLE001 - 打不开就用提示兜底
            messagebox.showwarning(tr("提示", self.lang),
                                   tr("无法打开范例文件: ", self.lang) + f"{path} ({e})")

    def _run_async(self, fn, *args, **kwargs):
        """后台线程运行, 完成后更新状态 (关键字参数原样透传给 fn)。

        旧实现只收 *args, 而各标签页都用关键字调用 → 点运行按钮会 TypeError;
        这里补齐 **kwargs, 并把异常消息先存成普通变量 (Python 3 的 except 变量
        在块结束时被删除, 直接闭包引用会 NameError)。
        """
        self.status_var.set(tr("⏳ 运行中...", self.lang))

        def worker():
            try:
                result = fn(*args, **kwargs)
                self.root.after(0, lambda: self.status_var.set(
                    tr("✅ 完成! 输出见输出目录", self.lang)))
                if isinstance(result, dict):
                    figure = result.get("figure")
                    if not figure:
                        figures = result.get("figures") or []
                        figure = figures[0] if figures else None
                    if figure:
                        self.root.after(0, lambda f=figure: messagebox.showinfo(
                            tr("完成", self.lang),
                            f"{tr('分析完成!', self.lang)}\n{tr('图表: ', self.lang)}{f}"))
            except Exception as e:  # noqa: BLE001
                msg = str(e) or e.__class__.__name__
                self.root.after(0, lambda: self.status_var.set(f"❌ {msg}"))
                self.root.after(0, lambda: messagebox.showerror(
                    tr("错误", self.lang), msg))

        threading.Thread(target=worker, daemon=True).start()

    # ---------- 标签页 ----------
    def _build_all_tabs(self):
        self._build_growth_tab()
        self._build_dloa_tab()
        self._build_xdlvo_tab()
        self._build_livedead_tab()
        self._build_contact_tab()
        self._build_livedead_counter_tab()
        self._build_surfmetrics_tab()
        self._build_semtexture_tab()
        self._build_schematic_tab()
        self._build_naming_tab()
        self._build_livedead_visualizer_tab()

    def _build_growth_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=tr("📈 生长曲线", self.lang))
        self._notebook_tabs.append((tab, "📈 生长曲线"))  # notebook tab 文本单独处理
        inner = ttk.LabelFrame(tab, text=tr("细菌生长曲线拟合 (OD600 / CFU)", self.lang))
        inner.pack(fill="both", expand=True, padx=10, pady=10)
        self._widgets.append((inner, "细菌生长曲线拟合 (OD600 / CFU)"))

        self.gc_file = tk.StringVar()
        self._file_row(inner, "数据文件", self.gc_file,
                       [("Excel/CSV", "*.xlsx *.xls *.csv")])
        # 范例表格提示
        row = ttk.Frame(inner); row.pack(fill="x", pady=2)
        lbl = ttk.Label(row, text=tr("范例: ", self.lang), foreground="#a6adc8")
        lbl.pack(side="left"); self._widgets.append((lbl, "范例: "))
        ttk.Label(row, text="time_min, od600, cfu_ml", foreground="#f9e2af").pack(side="left")
        btn = ttk.Button(row, text=tr("打开范例表格", self.lang), command=self._open_example)
        btn.pack(side="left", padx=8)
        self._widgets.append((btn, "打开范例表格"))
        self.gc_out = tk.StringVar(value="output")
        self._output_row(inner, self.gc_out)
        self._run_button(inner, "🚀 运行生长曲线分析",
                         lambda: self._run_async(gc_run, path=self.gc_file.get(),
                                                 output_dir=self.gc_out.get()))

    def _build_dloa_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=tr("🔬 LIPSS/DLOA", self.lang))
        self._notebook_tabs.append((tab, "🔬 LIPSS/DLOA"))
        inner = ttk.LabelFrame(tab, text=tr("SEM 图像 LIPSS 周期与取向角分析", self.lang))
        inner.pack(fill="both", expand=True, padx=10, pady=10)
        self._widgets.append((inner, "SEM 图像 LIPSS 周期与取向角分析"))

        self.dloa_folder = tk.StringVar()
        self._folder_row(inner, "SEM 图像文件夹", self.dloa_folder)
        row = ttk.Frame(inner)
        row.pack(fill="x", pady=4)
        lbl = ttk.Label(row, text=tr("每微米像素数", self.lang), width=18)
        lbl.pack(side="left")
        self._widgets.append((lbl, "每微米像素数"))
        self.dloa_ppm = tk.StringVar(value="32.0")
        ttk.Entry(row, textvariable=self.dloa_ppm, width=12).pack(side="left", padx=4)
        lbl = ttk.Label(row, text=tr("(31.25 nm/px = 32)", self.lang), foreground="#a6adc8")
        lbl.pack(side="left"); self._widgets.append((lbl, "(31.25 nm/px = 32)"))
        self.dloa_out = tk.StringVar(value="output")
        self._output_row(inner, self.dloa_out)
        self._run_button(inner, "🚀 运行 DLOA 分析",
                         lambda: self._run_async(
                             dloa_run, folder=self.dloa_folder.get(),
                             output_dir=self.dloa_out.get(),
                             pixel_size_um=1.0 / positive_float(self.dloa_ppm.get())))

    def _build_semtexture_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=tr("🧭 织构一致性", self.lang))
        self._notebook_tabs.append((tab, "🧭 织构一致性"))
        inner = ttk.LabelFrame(tab, text=tr("SEM 织构一致性与合格区面积", self.lang))
        inner.pack(fill="both", expand=True, padx=10, pady=10)
        self._widgets.append((inner, "SEM 织构一致性与合格区面积"))

        self.stx_folder = tk.StringVar()
        self._folder_row(inner, "SEM 图像根目录（子文件夹=分组）", self.stx_folder)

        row = ttk.Frame(inner)
        row.pack(fill="x", pady=4)
        for label, var, width, key in [
                ("像素尺寸 nm（空=自动）", DEFAULT_SEM_PIXEL_NM, 10, "像素尺寸 nm（空=自动）"),
                ("判定窗边长 (µm)", "2", 8, "判定窗边长 (µm)")]:
            lbl = ttk.Label(row, text=tr(label, self.lang), width=22)
            lbl.pack(side="left")
            self._widgets.append((lbl, key))
            v = tk.StringVar(value=var)
            ttk.Entry(row, textvariable=v, width=width).pack(side="left", padx=(0, 12))
            if key.startswith("像素"):
                self.stx_pxnm = v
            else:
                self.stx_tile = v

        band_row = ttk.Frame(inner)
        band_row.pack(fill="x", pady=4)
        key = "周期范围 nm（下限 上限，默认 240 800）"
        label = ttk.Label(band_row, text=tr(key, self.lang))
        label.pack(side="left", padx=(0, 12))
        self._widgets.append((label, key))
        self.stx_band = tk.StringVar()
        ttk.Entry(band_row, textvariable=self.stx_band, width=16).pack(side="left")

        self.stx_out = tk.StringVar(value="output")
        self._output_row(inner, self.stx_out)
        self._run_button(inner, "🚀 运行一致性分析",
                         lambda: self._run_async(
                             stx_run, folder=self.stx_folder.get(),
                             output_dir=self.stx_out.get(),
                             pixel_nm=(positive_float(self.stx_pxnm.get()) if self.stx_pxnm.get().strip() else None),
                             band_nm=parse_period_band(self.stx_band.get()),
                             tile_um=positive_float(self.stx_tile.get() or 2)))

    def _build_xdlvo_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=tr("🧫 XDLVO", self.lang))
        self._notebook_tabs.append((tab, "🧫 XDLVO"))
        inner = ttk.LabelFrame(tab, text=tr("XDLVO 细菌粘附预测", self.lang))
        inner.pack(fill="both", expand=True, padx=10, pady=10)
        self._widgets.append((inner, "XDLVO 细菌粘附预测"))

        row = ttk.Frame(inner); row.pack(fill="x", pady=4)
        lbl = ttk.Label(row, text=tr("θ 二碘甲烷 (°)", self.lang), width=18)
        lbl.pack(side="left"); self._widgets.append((lbl, "θ 二碘甲烷 (°)"))
        self.xd_t1 = tk.StringVar(value="48.2")
        ttk.Entry(row, textvariable=self.xd_t1, width=10).pack(side="left")

        row = ttk.Frame(inner); row.pack(fill="x", pady=4)
        lbl = ttk.Label(row, text=tr("θ 水 (°)", self.lang), width=18)
        lbl.pack(side="left"); self._widgets.append((lbl, "θ 水 (°)"))
        self.xd_t2 = tk.StringVar(value="72.3")
        ttk.Entry(row, textvariable=self.xd_t2, width=10).pack(side="left")

        row = ttk.Frame(inner); row.pack(fill="x", pady=4)
        lbl = ttk.Label(row, text=tr("θ 甲酰胺 (°)", self.lang), width=18)
        lbl.pack(side="left"); self._widgets.append((lbl, "θ 甲酰胺 (°)"))
        self.xd_t3 = tk.StringVar(value="60.0")
        ttk.Entry(row, textvariable=self.xd_t3, width=10).pack(side="left")

        row = ttk.Frame(inner); row.pack(fill="x", pady=4)
        lbl = ttk.Label(row, text=tr("细菌半径 (nm)", self.lang), width=18)
        lbl.pack(side="left"); self._widgets.append((lbl, "细菌半径 (nm)"))
        self.xd_r = tk.StringVar(value="500")
        ttk.Entry(row, textvariable=self.xd_r, width=10).pack(side="left")
        lbl = ttk.Label(row, text=tr("离子强度 (M)", self.lang), foreground="#a6adc8")
        lbl.pack(side="left", padx=(12, 0)); self._widgets.append((lbl, "离子强度 (M)"))
        self.xd_i = tk.StringVar(value="0.01")
        ttk.Entry(row, textvariable=self.xd_i, width=10).pack(side="left")

        self.xd_out = tk.StringVar(value="output")
        self._output_row(inner, self.xd_out)
        self._run_button(inner, "🚀 运行 XDLVO 分析",
                         lambda: self._run_async(
                             xdlvo_run,
                             contact_angles=(float(self.xd_t1.get()),
                                             float(self.xd_t2.get()),
                                             float(self.xd_t3.get())),
                             radius_nm=float(self.xd_r.get()),
                             I_M=float(self.xd_i.get()),
                             output_dir=self.xd_out.get()))

    def _build_livedead_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=tr("🦠 LIVE/DEAD", self.lang))
        self._notebook_tabs.append((tab, "🦠 LIVE/DEAD"))
        inner = ttk.LabelFrame(tab, text=tr("LIVE/DEAD 存活率统计 + 双因素 ANOVA", self.lang))
        inner.pack(fill="both", expand=True, padx=10, pady=10)
        self._widgets.append((inner, "LIVE/DEAD 存活率统计 + 双因素 ANOVA"))

        self.ld_file = tk.StringVar()
        self._file_row(inner, "数据文件", self.ld_file,
                       [("Excel/CSV", "*.xlsx *.xls *.csv")])
        # 范例表格提示
        row = ttk.Frame(inner); row.pack(fill="x", pady=2)
        lbl = ttk.Label(row, text=tr("范例: ", self.lang), foreground="#a6adc8")
        lbl.pack(side="left"); self._widgets.append((lbl, "范例: "))
        ttk.Label(row, text="group, time, repeat, live, dead", foreground="#f9e2af").pack(side="left")
        btn = ttk.Button(row, text=tr("打开范例表格", self.lang), command=self._open_example_ld)
        btn.pack(side="left", padx=8)
        self._widgets.append((btn, "打开范例表格"))
        row = ttk.Frame(inner); row.pack(fill="x", pady=4)
        lbl = ttk.Label(row, text=tr("工作表名 (可选)", self.lang), width=18)
        lbl.pack(side="left"); self._widgets.append((lbl, "工作表名 (可选)"))
        self.ld_sheet = tk.StringVar()
        ttk.Entry(row, textvariable=self.ld_sheet, width=20).pack(side="left", padx=4)
        self.ld_out = tk.StringVar(value="output")
        self._output_row(inner, self.ld_out)
        self._run_button(inner, "🚀 运行 LIVE/DEAD 分析",
                         lambda: self._run_async(
                             ld_run, path=self.ld_file.get(),
                             sheet=self.ld_sheet.get() or None,
                             output_dir=self.ld_out.get()))

    def _build_contact_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=tr("💧 接触角/表面能", self.lang))
        self._notebook_tabs.append((tab, "💧 接触角/表面能"))
        inner = ttk.LabelFrame(tab, text=tr("OWRK 表面自由能计算", self.lang))
        inner.pack(fill="both", expand=True, padx=10, pady=10)
        self._widgets.append((inner, "OWRK 表面自由能计算"))

        row = ttk.Frame(inner); row.pack(fill="x", pady=4)
        lbl = ttk.Label(row, text=tr("液体1 接触角 (°)", self.lang), width=18)
        lbl.pack(side="left"); self._widgets.append((lbl, "液体1 接触角 (°)"))
        self.ca_t1 = tk.StringVar(value="72.3")
        ttk.Entry(row, textvariable=self.ca_t1, width=10).pack(side="left")
        lbl2 = ttk.Label(row, text=tr("液体1", self.lang), foreground="#a6adc8")
        lbl2.pack(side="left", padx=(12, 0)); self._widgets.append((lbl2, "液体1"))
        self.ca_l1 = tk.StringVar(value="water")
        ttk.Combobox(row, textvariable=self.ca_l1, width=14,
                     values=["water", "diiodomethane", "formamide", "glycerol", "ethylene_glycol"]).pack(side="left")

        row = ttk.Frame(inner); row.pack(fill="x", pady=4)
        lbl = ttk.Label(row, text=tr("液体2 接触角 (°)", self.lang), width=18)
        lbl.pack(side="left"); self._widgets.append((lbl, "液体2 接触角 (°)"))
        self.ca_t2 = tk.StringVar(value="48.2")
        ttk.Entry(row, textvariable=self.ca_t2, width=10).pack(side="left")
        lbl2 = ttk.Label(row, text=tr("液体2", self.lang), foreground="#a6adc8")
        lbl2.pack(side="left", padx=(12, 0)); self._widgets.append((lbl2, "液体2"))
        self.ca_l2 = tk.StringVar(value="diiodomethane")
        ttk.Combobox(row, textvariable=self.ca_l2, width=14,
                     values=["water", "diiodomethane", "formamide", "glycerol", "ethylene_glycol"]).pack(side="left")

        self._run_button(inner, "🚀 计算表面能",
                         lambda: self._run_async(
                             ca_run, theta1=float(self.ca_t1.get()),
                             theta2=float(self.ca_t2.get()),
                             liquid1=self.ca_l1.get(), liquid2=self.ca_l2.get()))

    def _build_livedead_counter_tab(self):
        """荧光显微镜 LIVE/DEAD 细胞计数 (repeat 文件夹结构)"""
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=tr("🔬 LIVE/DEAD 细胞计数", self.lang))
        self._notebook_tabs.append((tab, "🔬 LIVE/DEAD 细胞计数"))
        inner = ttk.LabelFrame(tab, text=tr(
            "荧光图像计数: repeat1/2/3 → 1h/3h → area-channelN", self.lang))
        inner.pack(fill="both", expand=True, padx=10, pady=10)
        self._widgets.append((inner, "荧光图像计数: repeat1/2/3 → 1h/3h → area-channelN"))

        self.ldc_folder = tk.StringVar()
        self._folder_row(inner, "图像根文件夹", self.ldc_folder)

        # 结构说明
        tip = ttk.Label(inner, foreground="#a6adc8", wraplength=650, justify="left",
                        text=tr("结构: 根文件夹/repeat1/1h/1-g1.tif (g=活菌) + 1-r1.tif (r=死菌)\n"
                                "文件名: {区域}-{g|r}{编号}, 区域 c=Control, 1/2/3=测试区\n"
                                "引擎: imagej (默认方法学: ImageJ 1.54 自适应阈值 + Analyze Particles) / "
                                "opencv (旧 Python 引擎, 仅排查对照; 阈值/圆形度只对它生效)", self.lang))
        tip.pack(fill="x", padx=8, pady=4)
        self._widgets.append((tip, "结构: 根文件夹/repeat1/1h/1-g1.tif (g=活菌) + 1-r1.tif (r=死菌)\n"
                                   "文件名: {区域}-{g|r}{编号}, 区域 c=Control, 1/2/3=测试区\n"
                                   "引擎: imagej (默认方法学: ImageJ 1.54 自适应阈值 + Analyze Particles) / "
                                   "opencv (旧 Python 引擎, 仅排查对照; 阈值/圆形度只对它生效)"))

        # 引擎选择: imagej = 默认方法学口径; opencv = 旧 Python 引擎, 仅排查/回归对照
        erow = ttk.Frame(inner)
        erow.pack(fill="x", pady=3)
        elbl = ttk.Label(erow, text=tr("计数引擎", self.lang), width=14)
        elbl.pack(side="left")
        self._widgets.append((elbl, "计数引擎"))
        self.ldc_backend = tk.StringVar(value="imagej")
        ttk.Combobox(erow, textvariable=self.ldc_backend, width=10, state="readonly",
                     values=["imagej", "opencv"]).pack(side="left")
        self.ldc_ij_status = ttk.Label(erow, text=self._imagej_status_text(),
                                       foreground="#a6adc8")
        self.ldc_ij_status.pack(side="left", padx=(12, 0))
        self._widgets.append((self.ldc_ij_status, self._imagej_status_text))

        # 参数 (可调)
        row = ttk.Frame(inner); row.pack(fill="x", pady=3)
        lbl = ttk.Label(row, text=tr("最小面积(px)", self.lang), width=14)
        lbl.pack(side="left"); self._widgets.append((lbl, "最小面积(px)"))
        self.ldc_min = tk.StringVar(value="4")
        ttk.Entry(row, textvariable=self.ldc_min, width=8).pack(side="left")
        lbl = ttk.Label(row, text=tr("圆形度", self.lang), width=10)
        lbl.pack(side="left", padx=(10, 0)); self._widgets.append((lbl, "圆形度"))
        self.ldc_round = tk.StringVar(value="0.4")
        ttk.Entry(row, textvariable=self.ldc_round, width=8).pack(side="left")
        lbl = ttk.Label(row, text=tr("绿阈值", self.lang), width=10)
        lbl.pack(side="left", padx=(10, 0)); self._widgets.append((lbl, "绿阈值"))
        self.ldc_gt = tk.StringVar(value="15")
        ttk.Entry(row, textvariable=self.ldc_gt, width=8).pack(side="left")
        lbl = ttk.Label(row, text=tr("红阈值", self.lang), width=10)
        lbl.pack(side="left", padx=(10, 0)); self._widgets.append((lbl, "红阈值"))
        self.ldc_rt = tk.StringVar(value="15")
        ttk.Entry(row, textvariable=self.ldc_rt, width=8).pack(side="left")

        self.ldc_out = tk.StringVar(value="output")
        self._output_row(inner, self.ldc_out)

        def _run_counter():
            # 只传当前引擎用得到的参数 (imagej 用不上阈值/圆形度; 方法学未改动)
            backend = self.ldc_backend.get()
            engine_kw = {"min_size": int(self.ldc_min.get())}
            if backend == "opencv":
                engine_kw.update(min_roundness=float(self.ldc_round.get()),
                                 green_thresh=int(self.ldc_gt.get()),
                                 red_thresh=int(self.ldc_rt.get()))
            self._run_async(ldc_run, folder=self.ldc_folder.get(),
                            output_dir=self.ldc_out.get(),
                            backend=backend, **engine_kw)

        self._run_button(inner, "🚀 运行细胞计数分析", _run_counter)

    def _build_surfmetrics_tab(self):
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=tr("🏔️ 表面形貌", self.lang))
        self._notebook_tabs.append((tab, "🏔️ 表面形貌"))
        inner = ttk.LabelFrame(
            tab,
            text=tr("AFM/SEM 高度图 → 3D 图 + 粗糙度 (Sa/Sq/Sz) + 表面积 (Sdr)", self.lang))
        inner.pack(fill="both", expand=True, padx=10, pady=10)
        self._widgets.append(
            (inner, "AFM/SEM 高度图 → 3D 图 + 粗糙度 (Sa/Sq/Sz) + 表面积 (Sdr)"))

        self.sm_file = tk.StringVar()
        self._file_row(inner, "高度图文件", self.sm_file,
                       [("AFM/高度图", "*.ibw *.tif *.tiff *.txt *.xyz *.csv")])
        self.sm_folder = tk.StringVar()
        self._folder_row(inner, "批量文件夹 (.ibw)", self.sm_folder)

        row = ttk.Frame(inner)
        row.pack(fill="x", pady=4)
        lbl = ttk.Label(row, text=tr("通道 (空=自动)", self.lang), width=18)
        lbl.pack(side="left")
        self._widgets.append((lbl, "通道 (空=自动)"))
        self.sm_ch = tk.StringVar(value="")
        ttk.Entry(row, textvariable=self.sm_ch, width=12).pack(side="left", padx=4)

        row = ttk.Frame(inner)
        row.pack(fill="x", pady=4)
        lbl = ttk.Label(row, text=tr("像素尺寸 X (nm, 空=自动)", self.lang), width=18)
        lbl.pack(side="left")
        self._widgets.append((lbl, "像素尺寸 X (nm, 空=自动)"))
        self.sm_px = tk.StringVar(value="")
        ttk.Entry(row, textvariable=self.sm_px, width=12).pack(side="left", padx=4)
        lbl_ibw = ttk.Label(row, text=tr("(.ibw 自动读取)", self.lang), foreground="#a6adc8")
        lbl_ibw.pack(side="left")
        self._widgets.append((lbl_ibw, "(.ibw 自动读取)"))

        self.sm_out = tk.StringVar(value="output")
        self._output_row(inner, self.sm_out)
        self._run_button(
            inner, "🚀 运行表面分析",
            lambda: self._run_async(
                sm_run,
                file=self.sm_file.get().strip() or None,
                folder=self.sm_folder.get().strip() or None,
                channel=parse_channel(self.sm_ch.get()),
                px=positive_float(self.sm_px.get()) if self.sm_px.get().strip() else None,
                py=None,
                output_dir=self.sm_out.get()))

    def _build_schematic_tab(self):
        """AFM 流程末端: 实测几何 → 细菌黏附 3D 示意图 + 接触几何图 (第 9 标签页)"""
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=tr("📐 接触几何示意", self.lang))
        self._notebook_tabs.append((tab, "📐 接触几何示意"))
        inner = ttk.LabelFrame(tab, text=tr("细菌-织构接触几何示意图 (AFM 流程末端)", self.lang))
        inner.pack(fill="both", expand=True, padx=10, pady=10)
        self._widgets.append((inner, "细菌-织构接触几何示意图 (AFM 流程末端)"))

        self.sc_folder = tk.StringVar()
        self._folder_row(inner, "AFM 数据目录", self.sc_folder)

        row = ttk.Frame(inner)
        row.pack(fill="x", pady=4)
        lbl = ttk.Label(row, text=tr("样品标签", self.lang), width=18)
        lbl.pack(side="left")
        self._widgets.append((lbl, "样品标签"))
        self.sc_label = tk.StringVar(value="515 nm")
        ttk.Entry(row, textvariable=self.sc_label, width=12).pack(side="left", padx=4)
        lbl2 = ttk.Label(row, text=tr("(进标题, 如 515 nm)", self.lang), foreground="#a6adc8")
        lbl2.pack(side="left")
        self._widgets.append((lbl2, "(进标题, 如 515 nm)"))

        tip = ttk.Label(inner, foreground="#a6adc8", wraplength=650, justify="left",
                        text=tr("输出: fig1/2/3 接触示意图 + geometry_measurements.csv + README.md", self.lang))
        tip.pack(fill="x", padx=8, pady=4)
        self._widgets.append((tip, "输出: fig1/2/3 接触示意图 + geometry_measurements.csv + README.md"))

        self.sc_out = tk.StringVar(value="output")
        self._output_row(inner, self.sc_out)
        self._run_button(inner, "🚀 运行接触几何示意",
                         lambda: self._run_async(
                             schematic_run,
                             folder=self.sc_folder.get(),
                             output_dir=self.sc_out.get(),
                             label=self.sc_label.get().strip() or "515 nm"))

    def _build_naming_tab(self):
        """命名助手: 文件夹/文件名 → 结构化字段预览 (规则优先, 可选 AI 兜底)."""
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=tr("🧠 命名解析", self.lang))
        self._notebook_tabs.append((tab, "🧠 命名解析"))
        inner = ttk.LabelFrame(tab, text=tr("命名助手: 规则优先, 可选 AI 兜底 (只发送文件名, 不传图像)", self.lang))
        inner.pack(fill="both", expand=True, padx=10, pady=10)
        self._widgets.append((inner, "命名助手: 规则优先, 可选 AI 兜底 (只发送文件名, 不传图像)"))

        self.nm_folder = tk.StringVar()
        self._folder_row(inner, "图像根文件夹", self.nm_folder)

        # ---- AI 设置 (用户自填 API; 本机 Ollama 走同一接口, 不用填 key) --------
        try:
            from labtoolbox.naming import load_ai_config
            _cfg = load_ai_config()
        except Exception:  # noqa: BLE001
            _cfg = {"base_url": "", "model": "", "api_key": ""}
        self.nm_base = tk.StringVar(value=_cfg.get("base_url", ""))
        self.nm_model = tk.StringVar(value=_cfg.get("model", ""))
        self.nm_key = tk.StringVar(value=_cfg.get("api_key", ""))

        arow = ttk.Frame(inner)
        arow.pack(fill="x", pady=(6, 0))
        self.nm_ai = tk.BooleanVar(value=False)
        cbtn = tk.Checkbutton(arow, text=tr("启用 AI 兜底（只把规则解析不了的路径名发给模型）", self.lang),
                              variable=self.nm_ai, bg="#181825", fg="#cdd6f4",
                              selectcolor="#313244", activebackground="#181825",
                              activeforeground="#cdd6f4", highlightthickness=0,
                              font=(self.font_family, 10))
        cbtn.pack(side="left")
        self._widgets.append((cbtn, "启用 AI 兜底（只把规则解析不了的路径名发给模型）"))

        for label, var, show in (("API base URL", self.nm_base, ""),
                                 ("模型 model", self.nm_model, ""),
                                 ("API key", self.nm_key, "*")):
            row = ttk.Frame(inner)
            row.pack(fill="x", pady=2)
            lbl = ttk.Label(row, text=tr(label, self.lang), width=18)
            lbl.pack(side="left")
            self._widgets.append((lbl, label))
            ttk.Entry(row, textvariable=var, show=show).pack(side="left", fill="x",
                                                             expand=True, padx=4)

        brow = ttk.Frame(inner)
        brow.pack(fill="x", pady=4)
        b_save = ttk.Button(brow, text=tr("保存 AI 设置", self.lang), command=self._nm_save)
        b_save.pack(side="left", padx=(0, 6))
        self._widgets.append((b_save, "保存 AI 设置"))
        b_test = ttk.Button(brow, text=tr("测试连接", self.lang), command=self._nm_test)
        b_test.pack(side="left", padx=(0, 6))
        self._widgets.append((b_test, "测试连接"))
        b_run = ttk.Button(brow, text=tr("🔎 分析命名", self.lang), command=self._nm_analyze)
        b_run.pack(side="left")
        self._widgets.append((b_run, "🔎 分析命名"))

        # ---- 预览表 -----------------------------------------------------------
        cols = ("file", "species", "repeat", "time", "condition", "channel",
                "field", "conf", "source", "status")
        box = ttk.Frame(inner)
        box.pack(fill="both", expand=True, pady=6)
        self.nm_tree = ttk.Treeview(box, columns=cols, show="headings", height=8)
        heads = {"file": "文件", "species": "物种", "repeat": "重复", "time": "时间h",
                 "condition": "条件", "channel": "通道", "field": "视野",
                 "conf": "置信", "source": "来源", "status": "状态"}
        widths = {"file": 150, "species": 70, "repeat": 46, "time": 50, "condition": 74,
                  "channel": 40, "field": 40, "conf": 44, "source": 56, "status": 44}
        for c in cols:
            self.nm_tree.heading(c, text=tr(heads[c], self.lang))
            self.nm_tree.column(c, width=widths[c], stretch=(c == "file"), anchor="w")
        ysb = ttk.Scrollbar(box, orient="vertical", command=self.nm_tree.yview)
        self.nm_tree.configure(yscrollcommand=ysb.set)
        self.nm_tree.pack(side="left", fill="both", expand=True)
        ysb.pack(side="right", fill="y")
        self.nm_tree.tag_configure("check", background="#4a3f22")

        self.nm_status = tk.StringVar(value="")
        slbl = tk.Label(inner, textvariable=self.nm_status, bg="#181825", fg="#a6adc8",
                        anchor="w", font=(self.font_family, 9))
        slbl.pack(fill="x")
        self._nm_plan = None

        frow = ttk.Frame(inner)
        frow.pack(fill="x", pady=4)
        b_exp = ttk.Button(frow, text=tr("💾 导出映射 CSV", self.lang), command=self._nm_export)
        b_exp.pack(side="left", padx=(0, 6))
        self._widgets.append((b_exp, "💾 导出映射 CSV"))
        b_cnt = ttk.Button(frow, text=tr("🚀 用映射运行 LIVE/DEAD 计数", self.lang),
                           command=self._nm_run_counter)
        b_cnt.pack(side="left")
        self._widgets.append((b_cnt, "🚀 用映射运行 LIVE/DEAD 计数"))

    def _build_livedead_visualizer_tab(self):
        """LIVE/DEAD 计数可视化大屏: 逐视野扫描动画 (回放 HTML) 或 实时 (本地服务)."""
        tab = ttk.Frame(self.notebook)
        self.notebook.add(tab, text=tr("🎬 计数大屏", self.lang))
        self._notebook_tabs.append((tab, "🎬 计数大屏"))
        inner = ttk.LabelFrame(tab, text=tr("LIVE/DEAD 计数可视化大屏 (回放 build / 实时 live)", self.lang))
        inner.pack(fill="both", expand=True, padx=10, pady=10)
        self._widgets.append((inner, "LIVE/DEAD 计数可视化大屏 (回放 build / 实时 live)"))

        self.viz_folder = tk.StringVar()
        self._folder_row(inner, "图像文件夹 (repeat)", self.viz_folder)
        self.viz_counts = tk.StringVar()
        self._file_row(inner, "计数值 CSV (可选)", self.viz_counts, [("CSV", "*.csv")])
        self.viz_summary = tk.StringVar()
        self._file_row(inner, "汇总 CSV (可选)", self.viz_summary, [("CSV", "*.csv")])
        self.viz_cg = tk.StringVar()
        self._file_row(inner, "峰坐标CSV-g (可选)", self.viz_cg, [("CSV", "*.csv")])
        self.viz_cr = tk.StringVar()
        self._file_row(inner, "峰坐标CSV-r (可选)", self.viz_cr, [("CSV", "*.csv")])

        self.viz_sub = tk.StringVar()
        srow = ttk.Frame(inner)
        srow.pack(fill="x", pady=4)
        slbl = ttk.Label(srow, text=tr("副标题 (可选)", self.lang), width=18)
        slbl.pack(side="left")
        self._widgets.append((slbl, "副标题 (可选)"))
        ttk.Entry(srow, textvariable=self.viz_sub).pack(side="left", fill="x", expand=True, padx=4)

        self.viz_out = tk.StringVar(value=os.path.join("output", "livedead_visualizer"))
        self._output_row(inner, self.viz_out)

        brow = ttk.Frame(inner)
        brow.pack(fill="x", pady=6)
        b_build = ttk.Button(brow, text=tr("🚀 生成大屏 (回放)", self.lang), command=self._viz_build)
        b_build.pack(side="left", padx=(0, 8))
        self._widgets.append((b_build, "🚀 生成大屏 (回放)"))
        b_live = ttk.Button(brow, text=tr("🟢 实时大屏 (live)", self.lang), command=self._viz_live)
        b_live.pack(side="left")
        self._widgets.append((b_live, "🟢 实时大屏 (live)"))

        self.viz_status = tk.StringVar(value="")
        tb = ttk.Label(inner, textvariable=self.viz_status, foreground="#a6adc8", wraplength=650,
                       justify="left")
        tb.pack(fill="x", pady=2)

    def _viz_kwargs(self):
        return dict(repdir=self.viz_folder.get().strip(),
                    counts_csv=self.viz_counts.get().strip() or None,
                    summary_csv=self.viz_summary.get().strip() or None,
                    coords_g=self.viz_cg.get().strip() or None,
                    coords_r=self.viz_cr.get().strip() or None,
                    subtitle=self.viz_sub.get().strip() or "")

    def _viz_build(self):
        kw = self._viz_kwargs()
        if not kw["repdir"]:
            messagebox.showwarning(tr("提示", self.lang), tr("请先选择图像文件夹 (repeat)", self.lang))
            return
        out = self.viz_out.get().strip() or os.path.join("output", "livedead_visualizer")
        self.viz_status.set(tr("⏳ 生成大屏中...", self.lang))

        def worker():
            from labtoolbox.livedead_visualizer import build_replay
            try:
                res = build_replay(out=out, **kw)
                self.root.after(0, lambda: self.viz_status.set(
                    f"✅ {tr('大屏已生成: ', self.lang)}{res['index_html']} ({res['html_bytes'] / 1e6:.2f} MB)"))
            except Exception as e:  # noqa: BLE001
                m = str(e) or e.__class__.__name__
                self.root.after(0, lambda: self.viz_status.set("❌ " + m))
                self.root.after(0, lambda: messagebox.showerror(tr("错误", self.lang), m))
        threading.Thread(target=worker, daemon=True).start()

    def _viz_live(self):
        kw = self._viz_kwargs()
        if not kw["repdir"]:
            messagebox.showwarning(tr("提示", self.lang), tr("请先选择图像文件夹 (repeat)", self.lang))
            return
        self.viz_status.set(tr("⏳ 启动实时服务...", self.lang))

        def worker():
            from labtoolbox.livedead_visualizer import LiveSession
            try:
                sess = LiveSession(kw["repdir"], counts_csv=kw["counts_csv"],
                                   summary_csv=kw["summary_csv"], coords_g=kw["coords_g"],
                                   coords_r=kw["coords_r"], subtitle=kw["subtitle"]).start()
                url = sess.url
                self.root.after(0, lambda: self.viz_status.set(
                    f"🟢 {tr('实时大屏: ', self.lang)}{url} {tr('(算完会显示 RUN COMPLETE)', self.lang)}"))
                try:
                    import webbrowser
                    webbrowser.open(url)
                except Exception:  # noqa: BLE001
                    pass
                sess.wait()
                self.root.after(0, lambda: self.viz_status.set(
                    f"✅ {tr('实时一轮完成', self.lang)} ({sess.total_ms} ms) — {url} {tr('仍在服务', self.lang)}"))
            except Exception as e:  # noqa: BLE001
                m = str(e) or e.__class__.__name__
                self.root.after(0, lambda: self.viz_status.set("❌ " + m))
                self.root.after(0, lambda: messagebox.showerror(tr("错误", self.lang), m))
        threading.Thread(target=worker, daemon=True).start()

    def _nm_cfg(self):
        return {"base_url": self.nm_base.get().strip(), "model": self.nm_model.get().strip(),
                "api_key": self.nm_key.get().strip(), "timeout": 60}

    def _nm_save(self):
        from labtoolbox.naming import save_ai_config
        try:
            pth = save_ai_config(self._nm_cfg())
            self.nm_status.set(f"✅ {tr('AI 设置已保存: ', self.lang)}{pth}")
        except Exception as e:  # noqa: BLE001
            self.nm_status.set(f"❌ {e}")

    def _nm_test(self):
        cfg = self._nm_cfg()
        self.nm_status.set(tr("⏳ 测试连接中...", self.lang))

        def worker():
            from labtoolbox.naming import test_connection
            try:
                msg = test_connection(cfg)
                self.root.after(0, lambda: messagebox.showinfo(tr("AI 连接测试", self.lang), msg))
                self.root.after(0, lambda: self.nm_status.set("✅ " + msg))
            except Exception as e:  # noqa: BLE001
                m = str(e) or e.__class__.__name__
                self.root.after(0, lambda: messagebox.showerror(tr("AI 连接失败", self.lang), m))
                self.root.after(0, lambda: self.nm_status.set("❌ " + m))
        threading.Thread(target=worker, daemon=True).start()

    def _nm_analyze(self):
        folder = self.nm_folder.get().strip()
        if not folder:
            messagebox.showwarning(tr("提示", self.lang), tr("请先选择图像根文件夹", self.lang))
            return
        use_ai = bool(self.nm_ai.get())
        cfg = self._nm_cfg() if use_ai else None
        self.nm_status.set(tr("⏳ 解析中...", self.lang))
        self._nm_plan = None

        def worker():
            from labtoolbox.naming import plan_folder
            try:
                df = plan_folder(folder, use_ai=use_ai, cfg=cfg)
                self.root.after(0, lambda: self._nm_show(df))
            except Exception as e:  # noqa: BLE001
                m = str(e) or e.__class__.__name__
                self.root.after(0, lambda: self.nm_status.set("❌ " + m))
                self.root.after(0, lambda: messagebox.showerror(tr("错误", self.lang), m))
        threading.Thread(target=worker, daemon=True).start()

    def _nm_show(self, df):
        from labtoolbox.naming import plan_summary
        self._nm_plan = df
        for iid in self.nm_tree.get_children():
            self.nm_tree.delete(iid)

        def cell(v, nd=0):
            if v is None:
                return "—"
            try:
                import pandas as pd
                if pd.isna(v):
                    return "—"
            except Exception:  # noqa: BLE001
                pass
            return f"{float(v):.{nd}f}" if nd else str(v)

        for _, r in df.head(500).iterrows():
            vals = (r["file"], cell(r["species"]), cell(r["repeat"]), cell(r["time_h"]),
                    cell(r["condition"]), cell(r["channel"]), cell(r["field_no"]),
                    f"{float(r['confidence']):.2f}" if r["confidence"] == r["confidence"] else "—",
                    str(r["source"]), tr("OK", self.lang) if r["status"] == "ok" else tr("待检查", self.lang))
            tags = () if r["status"] == "ok" else ("check",)
            self.nm_tree.insert("", "end", values=vals, tags=tags)
        s = plan_summary(df)
        extra = tr("（表内只显示前 500 行）", self.lang) if len(df) > 500 else ""
        self.nm_status.set(
            f"{tr('共', self.lang)} {s['n']} {tr('张图:', self.lang)} {s['ok']} {tr('可直接用', self.lang)}, "
            f"{s['check']} {tr('待检查', self.lang)}" + (f", {s['ai_rows']} {tr('张经 AI', self.lang)}"
                                                         if s["ai_rows"] else "") + extra)

    def _nm_export(self):
        if self._nm_plan is None:
            messagebox.showwarning(tr("提示", self.lang), tr("请先分析命名", self.lang))
            return
        from labtoolbox.naming import write_plan_csv
        pth = filedialog.asksaveasfilename(defaultextension=".csv",
                                           initialfile="naming_plan.csv",
                                           filetypes=[("CSV", "*.csv")])
        if not pth:
            return
        write_plan_csv(self._nm_plan, pth)
        self.nm_status.set(f"✅ {tr('映射表已保存: ', self.lang)}{pth}")

    def _nm_run_counter(self):
        if self._nm_plan is None:
            messagebox.showwarning(tr("提示", self.lang), tr("请先分析命名", self.lang))
            return
        from labtoolbox.naming import make_parse_fn, plan_to_livedead
        folder = self.nm_folder.get().strip()
        try:
            packed = plan_to_livedead(self._nm_plan, folder)
        except Exception as e:  # noqa: BLE001
            messagebox.showerror(tr("错误", self.lang), str(e))
            return
        out = getattr(self, "ldc_out", None)
        out_dir = out.get() if out is not None else "output"
        self.nm_status.set(f"🧠 {packed['n_used']}/{packed['n_rows']} → "
                           + tr("运行 LIVE/DEAD 计数 (imagej)", self.lang))
        self._run_async(ldc_run, folder=folder, output_dir=out_dir, backend="imagej",
                        structure=packed["structure"], parse_fn=make_parse_fn(packed))

    def _imagej_status_text(self, lang=None):
        """ImageJ 探测状态 (细胞计数标签页提示; 语言切换时作为 callable 刷新)."""
        lang = lang or self.lang
        try:
            st = imagej_status()
        except Exception:  # noqa: BLE001 - 状态提示失败不影响使用
            st = {"found": False, "dir": None}
        if st.get("found") and st.get("dir"):
            return f"ImageJ: {st['dir']}"
        return "ImageJ: " + tr("未找到 (可设 LABTOOLBOX_IMAGEJ_DIR)", lang)

    def run(self):
        self.root.mainloop()


def main(argv=None):
    args = sys.argv[1:] if argv is None else argv
    if args == ["--check-scipy"]:
        # Run inside the actual frozen application without creating a Tk window.
        import math
        from scipy import stats
        values = (stats.t.cdf(0, 3), stats.f.sf(1, 2, 2), stats.binom.cdf(1, 3, 0.5))
        return 0 if all(math.isclose(v, 0.5, abs_tol=1e-12) for v in values) else 1
    app = LabToolboxApp()
    app.run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
