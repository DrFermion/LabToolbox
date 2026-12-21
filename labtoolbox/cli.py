# -*- coding: utf-8 -*-
"""实验室工具箱统一命令行入口 (可扩展: 注册新子命令即可)"""
import argparse
import json
import sys

from . import __version__
from .common.inputs import parse_channel as _channel_arg, positive_float


def cmd_growth_curve(args):
    from .growth_curve import run as gc_run
    result = gc_run(path=args.data, output_dir=args.output)
    print(f"✅ 生长曲线分析完成")
    print(f"   拟合参数: {result['csv']}")
    print(f"   曲线图: {result['figure']}")
    return 0


def cmd_lipss_dloa(args):
    from .lipss_dloa import run as dloa_run
    result = dloa_run(folder=args.folder, output_dir=args.output,
                      pixel_size_um=1.0 / args.pixel_per_um)
    print(f"✅ LIPSS/DLOA 分析完成: {len(result['results'])} 张图像")
    for r in result["results"]:
        print(f"   {r['file']}: lipss_angle={r['lipss_angle_deg']:.1f}°, "
              f"spacing={r['spacing_nm']:.1f} nm, FWHM={r['fwhm_2dtheta_deg']:.1f}°")
    print(f"   CSV: {result['csv']}")
    return 0


def cmd_sem_texture(args):
    from .semtexture import run as tex_run
    result = tex_run(folder=args.folder, output_dir=args.output,
                     pixel_nm=args.pixel_nm, tile=args.tile, tile_um=args.tile_um,
                     figures=not args.no_figures, exclude=args.exclude,
                     band_nm=args.band_nm)
    print(f"✅ 织构一致性分析完成: {result['n_images']} 张图像, {len(result['stats'])} 组")
    print(f"   报告: {result['markdown']}")
    if args.annotate_dir:
        from .semtexture import annotate_folder
        ann = annotate_folder(args.folder, args.annotate_dir,
                              pixel_nm=args.pixel_nm, tile=args.tile,
                              tile_um=args.tile_um, exclude=args.exclude,
                              band_nm=args.band_nm)
        print(f"   标注图 {ann['n']} 张 → {ann['output_dir']}")
    return 0


def cmd_xdlvo(args):
    from .xdlvo import run as xd_run
    ca = json.loads(args.angles)
    result = xd_run(contact_angles=ca, radius_nm=args.radius, I_M=args.ionic,
                    zeta_m=args.zeta_m, zeta_f=args.zeta_f, output_dir=args.output)
    print(f"✅ XDLVO 分析完成")
    print(f"   表面能: {result['surface_energy']}")
    dg = result["delta_g"]
    print(f"   ΔG_LW={dg['LW']:.2f}, ΔG_AB={dg['AB']:.2f} mJ/m²")
    if "EL" in dg:
        print(f"   ΔG_EL={dg['EL']:.2f}, ΔG_TOT={dg['TOT']:.2f} mJ/m²")
    prof = result["profile"]
    if prof["barrier"] is not None:
        print(f"   能量势垒: {prof['barrier']:.2f} kT @ {prof['barrier_position']:.2f} nm")
    else:
        print("   能量势垒: 网格内未超过 0.5 kT")
    print(f"   能量曲线: {result['figure']}")
    return 0


def cmd_livedead(args):
    from .livedead import run as ld_run
    result = ld_run(path=args.file, sheet=args.sheet, output_dir=args.output)
    print(f"✅ LIVE/DEAD 分析完成")
    print(f"   存活率柱状图: {result['figure']}")
    print(f"   汇总: {result['summary_csv']}")
    if result["anova"] and result["anova"]["table"] is not None:
        aov = result["anova"]
        print(f"   双因素 ANOVA: Group p={aov['factor1_p']}, Time p={aov['factor2_p']}, "
              f"交互 p={aov['interaction_p']}")
    elif result.get("anova_error"):
        print(f"   ANOVA 未估计: {result['anova_error']}")
    return 0


def _load_naming_packed(args):
    """--plan / --use-ai → (structure, parse_fn, warnings) 或 None."""
    from .naming import (make_parse_fn, plan_folder, plan_to_livedead, read_plan_csv)
    if getattr(args, "plan", None):
        plan_df = read_plan_csv(args.plan)
        source = f"映射表 {args.plan}"
    elif getattr(args, "use_ai", False):
        plan_df = plan_folder(args.folder, use_ai=True)
        source = "命名助手 (规则 + AI 兜底)"
    else:
        return None
    packed = plan_to_livedead(plan_df, args.folder)
    print(f"🧠 命名解析: {source} → {packed['n_used']}/{packed['n_rows']} 行进入计数")
    for w in packed["warnings"]:
        print(f"   ⚠️ {w}")
    return packed["structure"], make_parse_fn(packed)


def cmd_naming(args):
    """命名助手: 扫描目录 → 字段预览 (规则优先, 可选 AI 兜底) → 可编辑映射表."""
    import pandas as pd
    from .naming import plan_folder, plan_summary, write_plan_csv
    df = plan_folder(args.folder, use_ai=args.ai)
    s = plan_summary(df)
    print(f"🧠 命名解析: {s['n']} 张图 → {s['ok']} 张可直接用, {s['check']} 张待检查"
          + (f" (其中 {s['ai_rows']} 张经 AI)" if s["ai_rows"] else ""))
    r = s["reasons"]
    if s["check"]:
        print(f"   待检查原因: 无通道 {r['no_channel']}, 无视野编号 {r['no_field_no']}, "
              f"无时间 {r['no_time']}, 置信低 {r['low_confidence']}")
    pd.set_option("display.width", 240)
    pd.set_option("display.max_colwidth", 46)
    show = df.head(args.limit) if args.limit else df
    out = show[["rel_path", "species", "repeat", "time_h", "condition", "channel",
                "field_no", "dry", "confidence", "source", "status"]].copy()
    out["confidence"] = out["confidence"].map(lambda v: "" if pd.isna(v) else f"{float(v):.2f}")
    print(out.to_string(index=False))
    if len(df) > len(show):
        print(f"   ... 其余 {len(df) - len(show)} 行用 --limit 0 查看全部, 或 --out 存 CSV")
    if args.out:
        write_plan_csv(df, args.out)
        print(f"   映射表已保存: {args.out}  (可手工改 species/condition/channel/field_no/time_h 后 "
              f"用 livedead-cellcounter <folder> --plan {args.out})")
    if args.json:
        import json
        print(json.dumps(df.to_dict("records"), ensure_ascii=False, default=str))
    return 0


def cmd_livedead_cellcounter(args):
    """荧光图像 LIVE/DEAD 计数 (repeat/time/area 结构, ImageJ 引擎默认)."""
    from .livedead_cellcounter import run as ldc_run
    engine_kw = {}
    if args.min_size is not None:
        engine_kw["min_size"] = args.min_size
    if args.qc_dir:
        if args.backend == "imagej":
            engine_kw["qc_dir"] = args.qc_dir
        else:
            print("⚠️ --qc-dir 仅在 imagej 引擎下生效, 已忽略 (opencv 引擎无数圈 QC)", file=sys.stderr)
    packed = _load_naming_packed(args)
    if packed:
        engine_kw["structure"], engine_kw["parse_fn"] = packed
    result = ldc_run(folder=args.folder, output_dir=args.output,
                     backend=args.backend,
                     skip_repeats=tuple(args.skip_repeats or ()), **engine_kw)
    print(f"✅ LIVE/DEAD 细胞计数完成 (backend={args.backend})")
    summ = result["summary"]
    for _, row in summ.iterrows():
        live = f"{row['live_mean']:.1f} ± {row['live_sd']:.1f}"
        dead = f"{row['dead_mean']:.1f} ± {row['dead_sd']:.1f}"
        via = row["viability_pct"]
        via_s = f"{via:.1f} %" if via == via else "n/a"
        print(f"   {row['species']} {row['area_label']} @ {row['time']}: live {live}, dead {dead}, "
              f"viability {via_s} (fields={int(row['n'])}, repeats={int(row['n_repeats'])})")
    print(f"   原始计数: {result['raw_csv']}")
    print(f"   汇总表: {result['summary_csv']}")
    if result.get("anova_error"):
        print(f"   ANOVA 未估计: {result['anova_error']}")
    else:
        print(f"   ANOVA: {result['anova_csv']}")
    if result["figure"]:
        print(f"   柱状图: {result['figure']}")
    else:
        print("   无完整配对，未绘图。")
    return 0


def cmd_livedead_visualizer(args):
    """LIVE/DEAD 计数可视化大屏: 回放 build (单文件 HTML) / --live 实时 (本地服务 + SSE)."""
    from .livedead_visualizer import build_replay, live_run
    common = dict(repdir=args.repdir, counts_csv=args.counts_csv, summary_csv=args.summary_csv,
                  coords_g=args.coords_g, coords_r=args.coords_r, acq_csv=args.acq_csv,
                  minpx=args.minpx, maxpx=args.maxpx, bg_offset=args.bg_offset,
                  prominence=args.prominence, img_scale=args.img_scale, gamma=args.gamma,
                  area_um2=args.area_um2, px_per_um=args.px_per_um,
                  title=args.title or "", subtitle=args.subtitle or "", notes=args.notes or "")
    if args.live:
        return live_run(port=args.port, pace=args.pace, open_browser=not args.no_browser, **common)

    def prog(i, n, msg):
        print(f"[{i}/{n}] {msg}", flush=True)

    res = build_replay(out=args.out, progress=prog, **common)
    print(f"✅ LIVE/DEAD 计数大屏已生成: {res['index_html']} ({res['html_bytes'] / 1e6:.2f} MB)")
    print(f"   {res['n_fields']} fields · live {res['total_live']} · dead {res['total_dead']} · "
          f"pooled viability {res['viability']:.1f} %")
    print(f"   data.json: {res['data_json']}")
    print(f"   README:    {res['readme']}")
    return 0


def cmd_contact_angle(args):
    from .contact_angle import run as ca_run
    result = ca_run(args.theta1, args.theta2, args.liquid1, args.liquid2)
    print(f"✅ 接触角/表面能计算完成")
    print(f"   {result['liquid1']} θ={args.theta1}°, {result['liquid2']} θ={args.theta2}°")
    print(f"   表面能: {result['surface_energy']}")
    return 0


def cmd_surfmetrics(args):
    from .surfmetrics import run as sm_run
    result = sm_run(file=args.file, folder=args.folder, channel=args.channel,
                    px=args.px, py=args.py, output_dir=args.output, z_mode=args.z_mode,
                    backend=args.backend, level=not args.no_level,
                    profiles=not args.no_profiles,
                    profile_row=args.profile_row, profile_col=args.profile_col)
    print(f"✅ 表面形貌分析完成: {len(result['results'])} 个文件")
    for r in result["results"]:
        tag = f" [{r.get('backend', 'python')}" + (", level]" if r.get("level") else "]")
        sa = f"{r['Sa_nm']:.2f}" if r.get("Sa_nm") is not None else "?"
        sq = f"{r['Sq_nm']:.2f}" if r.get("Sq_nm") is not None else "?"
        sz = f"{r['Sz_nm']:.1f}" if r.get("Sz_nm") is not None else "?"
        print(f"   {r['file']}: Sa={sa} nm, Sq={sq} nm, Sz={sz} nm{tag}")
    print(f"   汇总 CSV: {result['csv']}")
    if result["grid"]:
        print(f"   汇总 3D 网格图: {result['grid']}")
    return 0


def cmd_schematic(args):
    """AFM 流程末端: 实测几何 → 细菌黏附 3D 示意图 + 接触几何图."""
    from .contact_schematic.__main__ import main as schematic_main
    argv = ["--input", args.input, "--out", args.out, "--label", args.label,
            "--channel", args.channel, "--lambda", str(args.lam), "--dpi", str(args.dpi)]
    if args.no_render:
        argv.append("--no-render")
    return schematic_main(argv)


# 子命令注册表: 新增模块在这里加一行即可
COMMANDS = {
    "growth-curve": (cmd_growth_curve, "生长曲线分析 (OD600/CFU 拟合)"),
    "lipss-dloa": (cmd_lipss_dloa, "LIPSS/DLOA 取向角分析"),
    "sem-texture": (cmd_sem_texture, "SEM 织构一致性: 周期/取向/有序度 + 合格区面积 + 批量一致性判据"),
    "xdlvo": (cmd_xdlvo, "XDLVO 细菌粘附预测"),
    "livedead": (cmd_livedead, "LIVE/DEAD 存活率统计"),
    "contact-angle": (cmd_contact_angle, "接触角/表面能计算"),
    "surfmetrics": (cmd_surfmetrics, "AFM 表面形貌: 3D 图 + 粗糙度 (Sa/Sq/Sz) + 表面积 (Sdr)"),
    "schematic": (cmd_schematic, "细菌-织构接触示意图 (AFM 流程末端: 3D 黏附图 + 接触几何)"),
    "livedead-cellcounter": (cmd_livedead_cellcounter,
                             "LIVE/DEAD 荧光图像细胞计数 (repeat/time/area, 默认 ImageJ 引擎)"),
    "livedead-visualizer": (cmd_livedead_visualizer,
                            "LIVE/DEAD 计数可视化大屏 (逐视野回放 build / 实时 --live)"),
    "naming": (cmd_naming,
               "命名助手: 目录/文件名 → 结构化字段预览 (规则优先, 可选 API/本地模型兜底)"),
}


def build_parser():
    parser = argparse.ArgumentParser(
        prog="labtoolbox",
        description="实验室工具箱 - Ruinong Pan's biomedical lab analysis tools",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", help="子命令")

    p = sub.add_parser("growth-curve", help=COMMANDS["growth-curve"][1])
    p.add_argument("--data", required=True, help="Excel/CSV 数据文件")
    p.add_argument("--output", default="output", help="输出目录")

    p = sub.add_parser("lipss-dloa", help=COMMANDS["lipss-dloa"][1])
    p.add_argument("--folder", required=True, help="SEM 图像文件夹")
    p.add_argument("--pixel-per-um", type=positive_float, default=32.0, help="每微米像素数 (默认 32)")
    p.add_argument("--output", default="output", help="输出目录")

    p = sub.add_parser("sem-texture", help=COMMANDS["sem-texture"][1])
    p.add_argument("--folder", required=True, help="SEM 图像根目录 (子文件夹 = 分组, 如 LIPSS_regions)")
    p.add_argument("--pixel-nm", type=positive_float, default=None, dest="pixel_nm",
                   help="像素尺寸 nm (默认读 JSM *.txt sidecar, 没有则 31.25 = 3k 图)")
    p.add_argument("--band-nm", type=float, nargs=2, default=None, dest="band_nm",
                   metavar=("LO", "HI"),
                   help="允许的条纹周期带 nm (默认 240 800 = 515nm LIPSS 族; 650nm 织构用 380 1200)")
    p.add_argument("--tile-um", type=positive_float, default=2.0, dest="tile_um",
                   help="判定窗边长 (µm, 默认 2 µm = 3k 图上 64 px)")
    p.add_argument("--tile", type=int, default=None,
                   help="判定窗边长 (px, 给定则覆盖 --tile-um)")
    p.add_argument("--output", default="output", help="输出目录")
    p.add_argument("--exclude", nargs="*", default=None,
                   help="跳过路径含这些字符串的图片 (如 650nm), 用于只跑某一批")
    p.add_argument("--no-figures", action="store_true", help="不出分块分类图与汇总图")
    p.add_argument("--annotate-dir", default=None, dest="annotate_dir",
                   help="另存一份标注图 (原图副本 + 质量差的区域着色/斜线) 到该目录")

    p = sub.add_parser("xdlvo", help=COMMANDS["xdlvo"][1])
    p.add_argument("--angles", required=True,
                   help='JSON: {"theta_diiodo":48.2,"theta_water":72.3,"theta_form":60.0}')
    p.add_argument("--radius", type=positive_float, default=500.0, help="细菌半径 (nm)")
    p.add_argument("--ionic", type=float, default=0.01, help="离子强度 (M)")
    p.add_argument("--zeta-m", type=float, default=None, help="材料 zeta 电位 (mV)")
    p.add_argument("--zeta-f", type=float, default=None, help="细菌 zeta 电位 (mV)")
    p.add_argument("--output", default="output", help="输出目录")

    p = sub.add_parser("livedead", help=COMMANDS["livedead"][1])
    p.add_argument("--file", required=True, help="LIVE/DEAD Excel 文件")
    p.add_argument("--sheet", default=None, help="工作表名")
    p.add_argument("--output", default="output", help="输出目录")

    p = sub.add_parser("contact-angle", help=COMMANDS["contact-angle"][1])
    p.add_argument("--theta1", type=float, required=True, help="液体1 接触角 (度)")
    p.add_argument("--theta2", type=float, required=True, help="液体2 接触角 (度)")
    p.add_argument("--liquid1", default="water", help="液体1 (默认 water)")
    p.add_argument("--liquid2", default="diiodomethane", help="液体2 (默认 diiodomethane)")

    p = sub.add_parser("schematic", help=COMMANDS["schematic"][1])
    p.add_argument("--input", required=True, help="AFM 原始数据 (.ibw 文件或目录, 递归)")
    p.add_argument("--out", default="output", help="输出目录")
    p.add_argument("--label", default="515 nm", help="样品标签 (进标题)")
    p.add_argument("--channel", default="zsr", help=".ibw 通道 (默认 zsr)")
    p.add_argument("--lam", type=float, default=515.0, help="激光波长 nm (FFT 物理窗口用)")
    p.add_argument("--dpi", type=int, default=190)
    p.add_argument("--no-render", action="store_true", help="只测量出表, 不画图")

    p = sub.add_parser("naming", help=COMMANDS["naming"][1])
    p.add_argument("folder", help="图像根文件夹 (递归扫描; 输出子目录 figures/qc/imagej_counts 自动跳过)")
    p.add_argument("--ai", action="store_true", help="规则解析不了的项交给已配置的 AI 端点 (OpenAI 兼容)")
    p.add_argument("--out", default=None, help="保存可编辑映射表 CSV (供 livedead-cellcounter --plan 使用)")
    p.add_argument("--limit", type=int, default=25, help="终端最多显示多少行 (0=全部; 默认 25)")
    p.add_argument("--json", action="store_true", help="同时输出 JSON (便于脚本调用)")

    p = sub.add_parser("livedead-cellcounter", help=COMMANDS["livedead-cellcounter"][1])
    p.add_argument("folder", help="图像根文件夹 (含 repeat1/2/3 → 1h/3h → 区域-通道编号.tif)")
    p.add_argument("--output", default="output", help="输出目录")
    p.add_argument("--plan", default=None, help="命名助手导出的映射表 CSV (或人工修正后的表)")
    p.add_argument("--use-ai", action="store_true", dest="use_ai",
                   help="用命名助手解析非标准命名 (规则 + 已配置的 AI 兜底)")
    p.add_argument("--backend", default="imagej", choices=["imagej", "opencv"],
                   help="计数引擎: imagej (默认, 方法学口径) / opencv (旧 Python 引擎, 仅排查对照)")
    p.add_argument("--min-size", type=int, default=None, dest="min_size",
                   help="最小粒子面积 px (缺省用引擎默认: imagej 3 / opencv 10)")
    p.add_argument("--skip-repeats", nargs="*", default=None, dest="skip_repeats",
                   metavar="REPEAT", help="跳过无效 repeat, 如 repeat2 (可写多个)")
    p.add_argument("--qc-dir", default=None, dest="qc_dir",
                   help="QC 圈图输出目录 (仅 imagej 引擎: 每张图存 <stem>_qc.png)")

    p = sub.add_parser("livedead-visualizer", help=COMMANDS["livedead-visualizer"][1])
    p.add_argument("--repdir", required=True,
                   help="repeat 文件夹 (含 3h/g1.tif, 3h/r1.tif 这类时间子目录)")
    p.add_argument("--counts-csv", default=None, dest="counts_csv",
                   help="livedead_raw_counts.csv (给了就逐视野核对 live/dead)")
    p.add_argument("--summary-csv", default=None, dest="summary_csv",
                   help="livedead_summary.csv (缺省按视野重算 mean/SD/viability)")
    p.add_argument("--coords-g", default=None, dest="coords_g",
                   help="ImageJ Find Maxima 峰坐标 CSV (绿通道; 缺省自动跑 ImageJ 宏)")
    p.add_argument("--coords-r", default=None, dest="coords_r",
                   help="ImageJ Find Maxima 峰坐标 CSV (红通道)")
    p.add_argument("--acq-csv", default=None, dest="acq_csv",
                   help="acquisition_qc.csv (每视野曝光时间, 可选)")
    p.add_argument("--out", default="output/livedead_visualizer", help="build 输出目录")
    p.add_argument("--live", action="store_true",
                   help="实时模式: 逐视野真算并推给浏览器 (本地 HTTP + SSE; 不起浏览器加 --no-browser)")
    p.add_argument("--port", type=int, default=0, help="live 监听端口 (0 = 自动挑空闲)")
    p.add_argument("--pace", type=float, default=0.8,
                   help="live: 每视野最短展示秒数 (0 = 全速; 计算耗时不改)")
    p.add_argument("--no-browser", action="store_true", dest="no_browser",
                   help="live: 不自动打开浏览器")
    p.add_argument("--title", default="")
    p.add_argument("--subtitle", default="", help="副标题 (默认 = repeat 文件夹名)")
    p.add_argument("--notes", default="", help="汇总表脚注 (如 单 coupon 说明)")
    p.add_argument("--img-scale", type=float, default=0.75, dest="img_scale",
                   help="内嵌显示图相对原图的比例 (默认 0.75)")
    p.add_argument("--gamma", type=float, default=0.60)
    p.add_argument("--minpx", type=int, default=3, help="最小对象面积 px (默认 3)")
    p.add_argument("--maxpx", type=int, default=500, help="区域计数上限 px (默认 500; 超过改数 Find Maxima 峰)")
    p.add_argument("--bg-offset", type=int, default=40, dest="bg_offset",
                   help="阈值 = 众数 + bg_offset (默认 40)")
    p.add_argument("--prominence", type=float, default=40.0, help="Find Maxima prominence (默认 40)")
    p.add_argument("--area-um2", type=float, default=46946.10, dest="area_um2",
                   help="40X 视野面积 µm² (默认 46946.10)")
    p.add_argument("--px-per-um", type=float, default=5.4, dest="px_per_um",
                   help="像素/µm (默认 5.4 = 0.185 µm/px)")

    p = sub.add_parser("surfmetrics", help=COMMANDS["surfmetrics"][1])
    inputs = p.add_mutually_exclusive_group(required=True)
    inputs.add_argument("--file", default=None, help="高度图文件 (.ibw/.tif/.txt/.xyz/.csv)")
    inputs.add_argument("--folder", default=None, help="批量: 文件夹内所有 .ibw (如 AFM 原始数据目录)")
    p.add_argument("--channel", type=_channel_arg, default=None,
                   help=".ibw 通道: 索引 或名字 (默认自动选 zsr = ZSensor Retrace; 要用旧口径给 height)")
    p.add_argument("--px", type=positive_float, default=None, help="像素尺寸 X (nm; .ibw 自动读取, 其他格式建议给)")
    p.add_argument("--py", type=positive_float, default=None, help="像素尺寸 Y (nm, 默认=px)")
    p.add_argument("--output", default="output", help="输出目录")
    p.add_argument("--z-mode", default="real", dest="z_mode",
                   help="3D 图 z 轴模式: real (默认, z 与 XY 同比例, 不做纵向夸张) / "
                        "auto (z 约 xy 尺度的 25%%, 起伏扁平时看得清) / 数值放大系数")
    p.add_argument("--no-profiles", action="store_true",
                   help="不出参考线剖面图 (默认会出: 左 3D 等比例 + 横/纵参考线, 右 沿线的深度曲线)")
    p.add_argument("--profile-row", type=int, default=None, help="横参考线所在行 (默认正中)")
    p.add_argument("--profile-col", type=int, default=None, help="纵参考线所在列 (默认正中)")
    p.add_argument("--backend", default="python", choices=["python", "gwyddion"],
                   help="python (默认, 自研) / gwyddion (WSL Gwyddion 2.67 内核真处理)")
    p.add_argument("--no-level", action="store_true",
                   help="gwyddion backend 时跳过平面扣除 (默认 level)")

    return parser


def main(argv=None):
    parser = build_parser()
    args = parser.parse_args(argv)
    if not args.command:
        parser.print_help()
        return 0
    if args.command not in COMMANDS:
        print(f"未知命令: {args.command}", file=sys.stderr)
        return 1
    try:
        return COMMANDS[args.command][0](args)
    except Exception as e:
        print(f"❌ 错误: {e}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
