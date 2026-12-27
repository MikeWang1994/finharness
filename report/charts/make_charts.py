#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
finharness 报告出图脚本。

输入：report_data/ 下四张 CSV（列名严格对齐契约第 5 节与任务约定；宽表也兼容）：
  - scores_long.csv            长表 model_id,model_version,group,question_type,question_id,dim,value
                               （宽表 element/ref/version/refusal 列会被自动拆成长表）
  - matrix.csv                 model_id,question_type,n,element_mean,ref_mean,version_mean,refusal_mean
  - box_by_group.csv           group,dim,n,min,q1,median,q3,max
                               （宽表原始判分列会被自动回算五数概括）
  - scatter_size_vs_score.csv model_id,param_billion,element_mean,n

产物：
  - fig1_box_by_group          四组得分分布箱线（PNG；matplotlib 不可用时退化为五数概括 CSV）
  - fig2_bar_by_type           按题型的正确率分组柱状（PNG；否则 CSV）
  - fig3_scatter_size_vs_score 参数规模与得分散点（PNG；否则 CSV；规模列缺失时跳过）
  - tab1_model_type_matrix     逐模型逐题型得分矩阵（CSV + Markdown 表）

依赖：Python 标准库 + 可选 matplotlib。matplotlib 缺失时不崩，数值类产物照常写 CSV，
原因写入 stderr。数据目录不存在或为空时打印提示并以退出码 0 正常结束。
"""

import argparse
import csv
import datetime
import os
import statistics
import sys
from collections import defaultdict

try:
    import matplotlib

    matplotlib.use("Agg")
    import matplotlib.pyplot as plt

    HAVE_MPL = True
    _MPL_IMPORT_ERROR = None
except Exception as exc:  # pragma: no cover - 依赖缺失属运行环境分支
    HAVE_MPL = False
    _MPL_IMPORT_ERROR = exc

# 中文字形：默认字体没有 CJK 字形，标题会变成方框。按平台可选字体逐个探测，
# 找不到就告警（图仍出，但中文可能是方框），不静默出一个看不懂的图。
CJK_FONT_CANDIDATES = [
    "Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "Source Han Sans SC",
    "PingFang SC", "WenQuanYi Zen Hei", "Heiti SC", "Arial Unicode MS",
]


def _setup_cjk_font():
    if not HAVE_MPL:
        return None
    from matplotlib import font_manager, rcParams

    available = {f.name for f in font_manager.fontManager.ttflist}
    for name in CJK_FONT_CANDIDATES:
        if name in available:
            rcParams["font.sans-serif"] = [name] + [
                f for f in rcParams["font.sans-serif"] if f != name
            ]
            rcParams["axes.unicode_minus"] = False
            return name
    print("[环境] 未找到中文字体（试过 " + ", ".join(CJK_FONT_CANDIDATES) + "），图中中文可能显示为方框",
          file=sys.stderr)
    return None


CJK_FONT = _setup_cjk_font()

REPORT_DATE = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%d")

CSV_SCHEMA = {
    "scores_long.csv": [
        "model_id", "model_version", "group", "question_type",
        "question_id", "dim", "value",
    ],
    "matrix.csv": [
        "model_id", "question_type", "n", "element_mean", "ref_mean",
        "version_mean", "refusal_mean",
    ],
    "box_by_group.csv": [
        "group", "dim", "n", "min", "q1", "median", "q3", "max",
    ],
    "scatter_size_vs_score.csv": [
        "model_id", "model_version", "param_billion", "n",
        "element_mean", "ref_mean", "response_chars_mean",
    ],
}

DIMENSION_FIELDS = ["element", "ref", "version", "refusal"]
MATRIX_DIM_COLS = ["element_mean", "ref_mean", "version_mean", "refusal_mean"]
DIM_LABEL = {
    "element": "要素级",
    "ref": "引文级",
    "version": "版本时效",
    "refusal": "拒答级",
    "element_mean": "要素级",
    "ref_mean": "引文级",
    "version_mean": "版本时效",
    "refusal_mean": "拒答级",
}


def to_float(value):
    """空值或不可解析返回 None；不把缺失记为 0。"""
    if value is None:
        return None
    value = str(value).strip()
    if value == "" or value.lower() in {"null", "nan", "na", "n/a"}:
        return None
    try:
        return float(value)
    except ValueError:
        return None


def load_csv(path):
    """读取 CSV，返回 (rows, fieldnames, missing_cols)。文件不存在返回 ([], [], [])。"""
    if not os.path.isfile(path):
        return [], [], []
    rows = []
    with open(path, newline="", encoding="utf-8-sig") as f:
        reader = csv.DictReader(f)
        fieldnames = reader.fieldnames or []
        expected = CSV_SCHEMA.get(os.path.basename(path), [])
        missing = [c for c in expected if c not in fieldnames]
        for row in reader:
            rows.append(row)
    return rows, fieldnames, missing


def write_csv(path, fieldnames, rows):
    with open(path, "w", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames, extrasaction="ignore")
        writer.writeheader()
        for row in rows:
            writer.writerow({k: row.get(k, "") for k in fieldnames})


def normalize_long(rows, fieldnames):
    """把长表（dim/value）或宽表（element/ref/version/refusal 列）统一拆成长表记录。

    产出键：model_id, model_version, group, question_type, question_id, dim, value。
    """
    long_rows = []
    if not rows:
        return long_rows
    has_long = "dim" in fieldnames and "value" in fieldnames
    for row in rows:
        if has_long:
            v = to_float(row.get("value"))
            if v is None:
                continue
            long_rows.append({
                "model_id": row.get("model_id", ""),
                "model_version": row.get("model_version", ""),
                "group": row.get("group", ""),
                "question_type": row.get("question_type", ""),
                "question_id": row.get("question_id", ""),
                "dim": row.get("dim", "element"),
                "value": v,
            })
        else:
            for dim in DIMENSION_FIELDS:
                v = to_float(row.get(dim))
                if v is None:
                    continue
                long_rows.append({
                    "model_id": row.get("model_id", ""),
                    "model_version": row.get("model_version", ""),
                    "group": row.get("group", ""),
                    "question_type": row.get("question_type", ""),
                    "question_id": row.get("question_id", ""),
                    "dim": dim,
                    "value": v,
                })
    return long_rows


def _quantile(sorted_x, p):
    """线性插值分位数（type-7），避免各 Python 版本 statistics.quantiles 方法差异。"""
    n = len(sorted_x)
    if n == 1:
        return sorted_x[0]
    pos = (n - 1) * p
    lo = int(pos)
    hi = min(lo + 1, n - 1)
    frac = pos - lo
    return sorted_x[lo] * (1 - frac) + sorted_x[hi] * frac


def five_number(values):
    ordered = sorted(values)
    return {
        "min": min(values),
        "q1": _quantile(ordered, 0.25),
        "median": statistics.median(values),
        "q3": _quantile(ordered, 0.75),
        "max": max(values),
    }


def fig_caption(n, extra=""):
    note = f"样本量 n={n}；数据日期 {REPORT_DATE}"
    if extra:
        note = f"{note}；{extra}"
    return note


# ---------- 产物 1：fig1_box_by_group ----------

def make_fig1(data_dir, out_dir):
    box_rows, box_fields, box_missing = load_csv(os.path.join(data_dir, "box_by_group.csv"))
    long_rows, long_fields, _ = load_csv(os.path.join(data_dir, "scores_long.csv"))

    stats = []  # 每组一个五数概括
    total_n = 0
    five_number_ready = bool(box_rows) and {"min", "q1", "median", "q3", "max"} <= set(box_fields)

    if five_number_ready:
        dims_present = {r.get("dim", "") for r in box_rows}
        pick_dim = "element" if "element" in dims_present else next(iter(dims_present), "")
        for row in box_rows:
            if pick_dim and row.get("dim", "") != pick_dim:
                continue
            values = [to_float(row[k]) for k in ("min", "q1", "median", "q3", "max")]
            if any(v is None for v in values):
                continue
            n = to_float(row.get("n")) or 0
            stats.append({
                "group": row["group"], "dim": pick_dim, "n": int(n),
                "min": values[0], "q1": values[1], "median": values[2],
                "q3": values[3], "max": values[4],
            })
            total_n += int(n)
    else:
        # 宽表原始判分记录或长表：回算五数概括；优先 box 来源，避免与长表重复计数
        sources = normalize_long(box_rows, box_fields) or normalize_long(long_rows, long_fields)
        by_group = defaultdict(list)
        for rec in sources:
            if rec["dim"] in {"", "element"}:
                by_group[rec["group"]].append(rec["value"])
        for group, values in by_group.items():
            fn = five_number(values)
            stats.append({"group": group, "dim": "element", "n": len(values), **fn})
            total_n += len(values)

    if not stats:
        print("[fig1] 跳过：box_by_group.csv 与 scores_long.csv 均无可用数据", file=sys.stderr)
        return

    stats.sort(key=lambda s: s["group"])

    csv_path = os.path.join(out_dir, "fig1_box_fivenum.csv")
    write_csv(csv_path, ["group", "dim", "n", "min", "q1", "median", "q3", "max"], stats)

    if not HAVE_MPL:
        print(f"[fig1] matplotlib 不可用（{_MPL_IMPORT_ERROR}），五数概括已写 {csv_path}", file=sys.stderr)
        return

    mpl_stats = [{
        "med": s["median"], "q1": s["q1"], "q3": s["q3"],
        "whislo": s["min"], "whishi": s["max"], "fliers": [], "label": s["group"],
    } for s in stats]
    fig, ax = plt.subplots(figsize=(8, 5))
    ax.bxp(mpl_stats, showfliers=False)
    ax.set_ylabel("得分（0–1）")
    ax.set_title("四组得分分布（箱线）\n" + fig_caption(total_n))
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    fig.tight_layout()
    png_path = os.path.join(out_dir, "fig1_box_by_group.png")
    fig.savefig(png_path, dpi=150)
    plt.close(fig)
    print(f"[fig1] 已写 {png_path}")


# ---------- 产物 2：fig2_bar_by_type ----------

def make_fig2(data_dir, out_dir):
    matrix_rows, matrix_fields, matrix_missing = load_csv(os.path.join(data_dir, "matrix.csv"))
    long_rows, long_fields, _ = load_csv(os.path.join(data_dir, "scores_long.csv"))

    by_type = defaultdict(lambda: defaultdict(list))
    total_n = 0
    dims = []

    if matrix_rows:
        if matrix_missing:
            print(f"[fig2] matrix.csv 缺列 {matrix_missing}，按可用列处理", file=sys.stderr)
        for row in matrix_rows:
            qtype = row["question_type"]
            n = to_float(row.get("n") or row.get("judged_n")) or 0
            total_n += int(n)
            for col in MATRIX_DIM_COLS:
                v = to_float(row.get(col))
                if v is not None:
                    by_type[qtype][col].append(v)
        dims = MATRIX_DIM_COLS
    else:
        for rec in normalize_long(long_rows, long_fields):
            by_type[rec["question_type"]][rec["dim"]].append(rec["value"])
        dims = sorted({d for vals in by_type.values() for d in vals})
        total_n = len(normalize_long(long_rows, long_fields))

    if not by_type:
        print("[fig2] 跳过：matrix.csv 与 scores_long.csv 均无可用数据", file=sys.stderr)
        return

    types = sorted(by_type)
    summary = []
    for qtype in types:
        for dim in dims:
            values = by_type[qtype].get(dim)
            if not values:
                continue
            summary.append({
                "question_type": qtype,
                "dim": dim,
                "mean": statistics.mean(values),
                "n": len(values),
            })

    csv_path = os.path.join(out_dir, "fig2_bar_by_type.csv")
    write_csv(csv_path, ["question_type", "dim", "mean", "n"], summary)

    if not HAVE_MPL:
        print(f"[fig2] matplotlib 不可用（{_MPL_IMPORT_ERROR}），汇总已写 {csv_path}", file=sys.stderr)
        return

    try:
        import numpy as np
    except Exception:
        print("[fig2] numpy 不可用，柱状图跳过，CSV 已保留", file=sys.stderr)
        return

    x = np.arange(len(types))
    width = 0.8 / max(len(dims), 1)
    fig, ax = plt.subplots(figsize=(9, 5))
    for i, dim in enumerate(dims):
        means = [statistics.mean(by_type[t][dim]) if by_type[t].get(dim) else float("nan") for t in types]
        ax.bar(x + i * width - 0.4 + width / 2, means, width, label=DIM_LABEL.get(dim, dim))
    ax.set_xticks(x)
    ax.set_xticklabels(types, rotation=20)
    ax.set_ylabel("平均得分（0–1）")
    ax.set_title("按题型的正确率分组柱状\n" + fig_caption(total_n))
    ax.legend(fontsize=8)
    ax.grid(axis="y", linestyle="--", alpha=0.4)
    fig.tight_layout()
    png_path = os.path.join(out_dir, "fig2_bar_by_type.png")
    fig.savefig(png_path, dpi=150)
    plt.close(fig)
    print(f"[fig2] 已写 {png_path}")


# ---------- 产物 3：fig3_scatter_size_vs_score ----------

def make_fig3(data_dir, out_dir):
    rows, fieldnames, missing = load_csv(os.path.join(data_dir, "scatter_size_vs_score.csv"))
    if not rows:
        print("[fig3] 跳过：scatter_size_vs_score.csv 无可用数据", file=sys.stderr)
        return

    # 两条路径：真实参数规模（param_billion）优先；缺失时退化为响应长度，且图内必须标注口径。
    param_points = []
    char_points = []
    total_n = 0
    for row in rows:
        score = to_float(row.get("element_mean"))
        if score is None:
            score = to_float(row.get("element"))
        if score is None:
            continue
        n = to_float(row.get("n") or row.get("judged_n")) or 0
        mid = row.get("model_id", "")
        param = to_float(row.get("param_billion"))
        chars = to_float(row.get("response_chars_mean"))
        if param is not None and param > 0:
            param_points.append({"model_id": mid, "x": param, "element_mean": score, "n": int(n)})
            total_n += int(n)
        elif chars is not None:
            char_points.append({"model_id": mid, "x": chars, "element_mean": score, "n": int(n)})
            total_n += int(n)

    if param_points:
        points, x_col, x_label = param_points, "param_billion", "参数规模（十亿参数）"
        x_note = ""
    elif char_points:
        points, x_col, x_label = char_points, "response_chars_mean", "平均响应长度（字符）"
        x_note = "规模字段缺失：横轴为响应长度，非参数量"
        print("[fig3] param_billion 全空，按响应长度降级出图（图内已标注口径）", file=sys.stderr)
    else:
        print("[fig3] 跳过：既无 param_billion 也无 response_chars_mean 可用数值", file=sys.stderr)
        return

    csv_path = os.path.join(out_dir, "fig3_scatter_size_vs_score.csv")
    write_csv(csv_path, ["model_id", x_col, "element_mean", "n"],
              [{"model_id": p["model_id"], x_col: p["x"], "element_mean": p["element_mean"], "n": p["n"]}
               for p in points])

    if not HAVE_MPL:
        print(f"[fig3] matplotlib 不可用（{_MPL_IMPORT_ERROR}），数据已写 {csv_path}", file=sys.stderr)
        return

    fig, ax = plt.subplots(figsize=(8, 5))
    ax.scatter([p["x"] for p in points], [p["element_mean"] for p in points])
    for p in points:
        ax.annotate(p["model_id"], (p["x"], p["element_mean"]),
                    fontsize=7, xytext=(4, 3), textcoords="offset points")
    ax.set_xlabel(x_label)
    ax.set_ylabel("要素级平均得分（0–1）")
    title = "模型参数规模与得分散点" if not x_note else "模型响应长度与得分散点（非参数规模）"
    ax.set_title(title + "\n" + fig_caption(total_n, x_note), fontsize=11)
    ax.margins(x=0.18, y=0.12)  # 给模型名标注留边距，避免文字被裁掉
    ax.grid(linestyle="--", alpha=0.4)
    fig.tight_layout()
    png_path = os.path.join(out_dir, "fig3_scatter_size_vs_score.png")
    fig.savefig(png_path, dpi=150)
    plt.close(fig)
    print(f"[fig3] 已写 {png_path}" + ("" if not x_note else "（响应长度口径）"))


# ---------- 产物 4：tab1_model_type_matrix ----------

def make_tab1(data_dir, out_dir):
    rows, fieldnames, missing = load_csv(os.path.join(data_dir, "matrix.csv"))
    if not rows:
        print("[tab1] 跳过：matrix.csv 无可用数据", file=sys.stderr)
        return
    if missing:
        print(f"[tab1] matrix.csv 缺列 {missing}，按可用列输出", file=sys.stderr)

    cols = [c for c in fieldnames if c]
    csv_path = os.path.join(out_dir, "tab1_model_type_matrix.csv")
    write_csv(csv_path, cols, rows)

    md_path = os.path.join(out_dir, "tab1_model_type_matrix.md")
    headers = [DIM_LABEL.get(c, c) for c in cols]
    lines = [
        "| " + " | ".join(headers) + " |",
        "| " + " | ".join(["---"] * len(cols)) + " |",
    ]
    for row in rows:
        lines.append("| " + " | ".join(str(row.get(c, "")) for c in cols) + " |")
    total_n = sum(int(to_float(r.get("n") or r.get("judged_n")) or 0) for r in rows)
    lines += ["", f"样本量 n={total_n}；数据日期 {REPORT_DATE}"]
    with open(md_path, "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print(f"[tab1] 已写 {csv_path} 与 {md_path}")


def main():
    parser = argparse.ArgumentParser(description="finharness 报告出图脚本")
    parser.add_argument("--data-dir", default="report_data", help="report_data 目录")
    parser.add_argument("--out", default="report/charts/out", help="产物输出目录")
    args = parser.parse_args()

    if not os.path.isdir(args.data_dir) or not any(
        name.endswith(".csv") for name in os.listdir(args.data_dir)
    ):
        print("report_data/ 不存在或为空，先跑 finharness run/score/report")
        return 0

    os.makedirs(args.out, exist_ok=True)

    if not HAVE_MPL:
        print(f"[环境] matplotlib 不可用（{_MPL_IMPORT_ERROR}）：图片产物跳过，数值/表格产物照常输出", file=sys.stderr)

    make_fig1(args.data_dir, args.out)
    make_fig2(args.data_dir, args.out)
    make_fig3(args.data_dir, args.out)
    make_tab1(args.data_dir, args.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
