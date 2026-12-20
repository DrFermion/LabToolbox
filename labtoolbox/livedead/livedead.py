# -*- coding: utf-8 -*-
"""
LIVE/DEAD 荧光统计模块
- 输入: Excel (各样品 × 重复 × 时间点的 live/dead 计数)
- 输出: 存活率 (%), 汇总统计, 双因素 ANOVA (log10 转换可选), 柱状图
整合自共享文件夹 Live_Dead Bacteria Test 分析流程。
"""
import numpy as np
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt

from ..common.io_utils import load_table, save_figure, save_csv, ensure_output_dir
from ..common.stats import anova_two_way


class LiveDeadAnalyzer:
    def __init__(self, live_col="live", dead_col="dead", time_col="time",
                 group_col="group", replicate_col="repeat"):
        self.live_col = live_col
        self.dead_col = dead_col
        self.time_col = time_col
        self.group_col = group_col
        self.replicate_col = replicate_col

    def load(self, path, sheet=None):
        df = load_table(path, sheet=sheet)
        for col in (self.live_col, self.dead_col):
            if col not in df.columns:
                raise ValueError(f"缺少列: {col} (可用: {list(df.columns)})")
        self.data = df.dropna(subset=[self.live_col, self.dead_col]).copy()
        self.data[self.live_col] = self.data[self.live_col].astype(float)
        self.data[self.dead_col] = self.data[self.dead_col].astype(float)

        if not np.isfinite(self.data[[self.live_col, self.dead_col]].to_numpy()).all():
            raise ValueError("Non-finite counts")

        # ==== 计数机制校验 (2026-08-24 增强) ====
        # 1. 负值检查: 细胞计数不可能为负
        neg_live = (self.data[self.live_col] < 0).sum()
        neg_dead = (self.data[self.dead_col] < 0).sum()
        if neg_live > 0 or neg_dead > 0:
            raise ValueError(
                f"发现负计数: live 负值 {neg_live} 条, dead 负值 {neg_dead} 条。"
                "细胞计数不应为负数, 请检查数据。"
            )
        # 2. 非整数警告: 细胞计数应为整数 (允许极小浮点误差)
        nonint_live = (~np.isclose(self.data[self.live_col], np.round(self.data[self.live_col]))).sum()
        nonint_dead = (~np.isclose(self.data[self.dead_col], np.round(self.data[self.dead_col]))).sum()
        if nonint_live > 0 or nonint_dead > 0:
            import warnings
            warnings.warn(
                f"发现非整数计数: live {nonint_live} 条, dead {nonint_dead} 条。"
                "细胞计数应为整数, 请确认是否为计数数据或归一化数据。"
            )
        # 3. 存活率合理性: 0/0 保持 NaN, 全 0 行应被标记而非算作 0%
        total = self.data[self.live_col] + self.data[self.dead_col]
        self.data["total"] = total
        self.data["dead_rate"] = self.data[self.dead_col] / total.replace(0, np.nan)
        self.data["viability_pct"] = self.data[self.live_col] / total.replace(0, np.nan) * 100
        # 全 0 行: 计数无效, 标记并排除统计
        zero_rows = (self.data[self.live_col] == 0) & (self.data[self.dead_col] == 0)
        if zero_rows.sum() > 0:
            import warnings
            warnings.warn(
                f"发现 {zero_rows.sum()} 行 live=dead=0 (无细胞计数), 这些行不参与统计。"
            )
            self.data = self.data[~zero_rows].copy()
        if self.data.empty:
            raise ValueError("No complete observations with a positive total")
        return self

    def summary(self, group_col=None, time_col=None, log10=False):
        """按组+时间汇总存活率 (合并计数法 pooled: Σlive/Σtotal×100)"""
        g = group_col or self.group_col
        t = time_col or self.time_col
        keys = [col for col in (g, t) if col in self.data]
        if not keys:
            keys = ["_all"]
            data = self.data.assign(_all=0)
        else:
            data = self.data
        # Group on the actual columns, not a lossy concatenation of their labels.
        out = data.groupby(keys, observed=True).agg(
            n=("total", "size"), live_sum=(self.live_col, "sum"), dead_sum=(self.dead_col, "sum"),
        ).reset_index()
        out["viability_pct"] = 100 * out["live_sum"] / (out["live_sum"] + out["dead_sum"])
        if self.replicate_col in data:
            out["n_repeats"] = data.groupby(keys, observed=True)[self.replicate_col].nunique().to_numpy()
        else:
            out["n_repeats"] = np.nan
        if keys == [g, t]:
            return out.rename(columns={g: "group", t: "time"})[
                ["viability_pct", "n", "live_sum", "dead_sum", "group", "time", "n_repeats"]]
        return out[[col for col in keys if col != "_all"] + ["viability_pct", "n", "n_repeats"]]

    def _units(self, keys):
        """Pool rows within each labelled repeat before estimating variation."""
        if self.replicate_col not in self.data:
            return self.data
        if self.data[self.replicate_col].isna().any():
            raise ValueError("Incomplete design: missing repeat labels")
        cols = [self.live_col, "total"]
        data = self.data.groupby([*keys, self.replicate_col], observed=True)[cols].sum().reset_index()
        data["viability_pct"] = 100 * data[self.live_col] / data["total"]
        return data

    def anova(self, factor1=None, factor2=None, log10=False):
        """Two-way test of unit-level percentages, assuming independent units."""
        keys = [factor1 or self.group_col, factor2 or self.time_col]
        if not set(keys).issubset(self.data.columns):
            raise ValueError("Incomplete design: missing factor columns")
        return anova_two_way(self._units(keys), "viability_pct", *keys, log10=log10)

    def plot(self, output_dir="output"):
        """Bar = pooled fraction. Dots = individual observational units."""
        ensure_output_dir(output_dir)
        data = self._units([c for c in (self.group_col, self.time_col) if c in self.data])
        groups = sorted(data[self.group_col].unique()) if self.group_col in data else ["all"]
        times = sorted(data[self.time_col].unique()) if self.time_col in data else [""]

        fig, ax = plt.subplots(figsize=(max(6, len(times)*1.8), 5))
        width = 0.8 / max(len(groups), 1)
        colors = plt.cm.tab10(np.linspace(0, 1, max(len(groups), 1)))

        for gi, g in enumerate(groups):
            means, values = [], []
            for t in times:
                mask = np.ones(len(data), dtype=bool)
                if self.group_col in data:
                    mask &= (data[self.group_col] == g)
                if self.time_col in data:
                    mask &= (data[self.time_col] == t)
                sub = data.loc[mask]
                if len(sub) == 0 or sub["total"].sum() == 0:
                    means.append(np.nan)
                    values.append([])
                else:
                    # 合并计数法 (pooled): Σlive/Σtotal×100
                    pct = sub[self.live_col].sum() / sub["total"].sum() * 100
                    means.append(pct)
                    values.append(sub["viability_pct"].to_numpy())
            xpos = np.arange(len(times)) + gi * width
            ax.bar(xpos, means, width=width, label=g, color=colors[gi], alpha=0.8)
            for x, pct in zip(xpos, values):
                ax.scatter(np.full(len(pct), x), pct, s=13, facecolors="white",
                           edgecolors="black", linewidths=0.6, zorder=3)

        ax.set_xticks(np.arange(len(times)) + width * (len(groups) - 1) / 2)
        ax.set_xticklabels([str(t) for t in times])
        ax.set_xlabel("Time", fontsize=12)
        ax.set_ylabel("Viability (%)", fontsize=12)
        ax.set_title("Viability: pooled counts (bars) and observations (dots)", fontsize=12)
        ax.legend(frameon=False)
        ax.tick_params(direction="in")
        ax.set_ylim(0, 110)
        plt.tight_layout()
        path = save_figure(fig, f"{output_dir}/livedead_viability.png")
        plt.close(fig)
        return path

    def report(self, output_dir="output"):
        ensure_output_dir(output_dir)
        fig_path = self.plot(output_dir)
        reason = None
        try:
            aov = self.anova()
            aov_csv = save_csv(aov["table"].reset_index(), f"{output_dir}/livedead_anova.csv")
        except ValueError as exc:
            aov, aov_csv, reason = None, None, str(exc)
        summ = self.summary()
        summ_csv = save_csv(summ, f"{output_dir}/livedead_summary.csv")
        return {"figure": fig_path, "anova": aov, "anova_csv": aov_csv,
                "summary": summ, "summary_csv": summ_csv, "anova_error": reason}


def run(path, sheet=None, output_dir="output", **kwargs):
    """一键 LIVE/DEAD 分析"""
    analyzer = LiveDeadAnalyzer(**kwargs)
    analyzer.load(path, sheet=sheet)
    return analyzer.report(output_dir)
