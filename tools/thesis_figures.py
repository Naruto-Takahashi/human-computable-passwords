#!/usr/bin/env python3
"""卒業論文の第5章の図を作る（docs/thesis/figures/*.svg）．

    python3 tools/thesis_figures.py          # 実験の結果（results/）がある lab で回す

週次報告の図（docs/reports/figures/，tools/pathC_figures.py と experiments/analyze_*.py が
作る）とは別に作る。送った報告の図を書き換えないため。読み込みと $I_1$ の計算は
experiments/analyze_R1.py のものをそのまま使う。

約束（docs/thesis/style.md）:
- 図の中の文字に，リポジトリの内部の呼び名（C1・R1・経路C など）を書かない
- 鍵の離陸は第4章の定義（初期値 700・701 のどちらかが離陸）。初期値4通りで数える図は
  キャプションにそう書く（実験8の CNN との対だけ）
- 長い注記は図に書かず，本文のキャプションへ回す
"""
import glob
import json
import os
import subprocess
import sys
from collections import defaultdict

import matplotlib
matplotlib.use("Agg")
import matplotlib.font_manager as fm
import matplotlib.pyplot as plt
import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OUT = os.path.join(REPO, "docs/thesis/figures")
RES = os.path.join(REPO, "results/path_c")
sys.path.insert(0, os.path.join(REPO, "tools"))
sys.path.insert(0, os.path.join(REPO, "experiments"))
from palette import LIGHT, SEQ_BLUE, INK, INK2, AXIS, GRID, matplotlib_rc  # noqa: E402
from analyze_R1 import load_units, key_features, INITS, THRESHOLD  # noqa: E402
from signal_strength import digit_dist, first_order_signal  # noqa: E402

BLUE, ORANGE, AQUA, VIOLET = LIGHT
GRAY = "#999999"
WIDTH = 6.0            # インチ。本文の幅（A4・左右25mm）160mm に収める

# 和文の字形は fontconfig から探して登録する（nix の環境では matplotlib が自分で見つけない）
try:
    path = subprocess.run(["fc-match", "-f", "%{file}", "Noto Sans CJK JP"],
                          capture_output=True, text=True, check=True).stdout
    if path:
        fm.fontManager.addfont(path)
except (OSError, subprocess.CalledProcessError):
    pass
plt.rcParams.update(matplotlib_rc())
plt.rcParams.update({"font.size": 8.5, "xtick.labelsize": 8, "ytick.labelsize": 8,
                     "mathtext.fontset": "cm"})

FN_K = {"f22": (2, 2), "f13": (1, 3), "f31": (3, 1)}


def i1_of(key, fn):
    k1, k2 = FN_K[fn]
    return float(first_order_signal(digit_dist(key), k1, k2)[0][0])


FN_TEX = {"f22": "$f_{2,2}$", "f13": "$f_{1,3}$", "f31": "$f_{3,1}$", "h": "$h$"}


def tidy(ax):
    for s in ("top", "right"):
        ax.spines[s].set_visible(False)
    ax.tick_params(length=3, width=0.6, color=AXIS)


def save(fig, name):
    os.makedirs(OUT, exist_ok=True)
    p = os.path.join(OUT, f"{name}.svg")
    fig.savefig(p, bbox_inches="tight")
    plt.close(fig)
    print(f"  {name}.svg")


def wilson(k, n, z=1.959963985):
    if n == 0:
        return 0.0, 0.0
    p = k / n
    d = 1 + z * z / n
    c = p + z * z / (2 * n)
    h = z * np.sqrt(p * (1 - p) / n + z * z / (4 * n * n))
    return (c - h) / d, (c + h) / d


def raw_rows(exp):
    rows = []
    for f in glob.glob(os.path.join(RES, exp, "*.jsonl")):
        for line in open(f):
            if line.strip():
                rows.append(json.loads(line))
    return rows


def fn_name(algorithm):
    for pre, fn in (("func_pow", "h"), ("func_22", "f22"), ("func_13", "f13"), ("func_31", "f31")):
        if algorithm.startswith(pre):
            return fn
    return None


def key_takeoff(rows, inits=INITS):
    """学習1回の行 → 鍵ごとの離陸（指定した初期値のどれかが離陸）。初期値が欠けた鍵は落とす。

    実験1の 1,000件・5,000件は初期値 700 の1通りしか回していないので，その条件では
    700 だけで判定する（キャプションに書く）。
    """
    if rows and not any(r["init_seed"] == inits[1] for r in rows):
        inits = (inits[0],)
    by = defaultdict(dict)
    for r in rows:
        if r["init_seed"] in inits:
            by[r["key_seed"]][r["init_seed"]] = r["val_accuracy_max"]
    return {k: any(v > THRESHOLD for v in d.values()) for k, d in by.items() if set(d) == set(inits)}


# ------------------------------------------------- 図5.1 実験1: データ量と離陸
def fig_exp1():
    rows = [r for r in raw_rows("C1") if r.get("model", "transformer") == "transformer"]
    sizes = [1000, 5000, 10000, 50000]
    fig = plt.figure(figsize=(WIDTH, 4.1))
    gs = fig.add_gridspec(2, 2, height_ratios=[1.15, 1], hspace=0.55, wspace=0.12)
    axes = [fig.add_subplot(gs[0, 0]), None]
    axes[1] = fig.add_subplot(gs[0, 1], sharey=axes[0])
    colors = {"h": GRAY, "f22": BLUE, "f13": ORANGE, "f31": AQUA}
    marks = {"h": "s", "f22": "o", "f13": "^", "f31": "D"}
    for ax, N in zip(axes, (26, 50)):
        ends = []
        for fn in ("h", "f22", "f13", "f31"):
            ys = []
            for d in sizes:
                rs = [r for r in rows if fn_name(r["algorithm"]) == fn and r["n_images"] == N
                      and r["datasize"] == d]
                kt = key_takeoff(rs)
                ys.append(sum(kt.values()))
            ax.plot(range(len(sizes)), ys, "-", marker=marks[fn], color=colors[fn], lw=1.6, ms=5,
                    markeredgecolor="white", markeredgewidth=0.8, zorder=3)
            ends.append((ys[-1], fn))
        groups = defaultdict(list)          # 終点が同じ関数はラベルを1つにまとめる
        for y, fn in ends:
            groups[y].append(fn)
        placed = []
        for y in sorted(groups, reverse=True):
            pos = y
            while placed and pos > min(placed) - 0.55:
                pos = min(placed) - 0.55
            placed.append(pos)
            lab = "・".join(FN_TEX[fn] + (" 統制" if fn == "h" else "") for fn in groups[y])
            ax.text(len(sizes) - 0.82, pos, lab, color=INK, fontsize=8, ha="left", va="center")
        ax.set_xticks(range(len(sizes)))
        ax.set_xticklabels(["1,000", "5,000", "10,000", "50,000"])
        ax.set_xlim(-0.25, len(sizes) - 0.1)
        ax.set_xlabel("学習データの件数", color=INK2)
        ax.set_ylim(-0.4, 5.4)
        ax.set_yticks(range(6))
        ax.yaxis.grid(True, color=GRID, lw=0.6)
        ax.set_axisbelow(True)
        ax.set_title(f"$N={N}$", fontsize=9, color=INK, pad=4)
        tidy(ax)
    axes[0].set_ylabel("離陸した鍵（5本中）", color=INK2)
    plt.setp(axes[1].get_yticklabels(), visible=False)

    # 下段: 学習曲線（N=26・f22・50,000件の，最も高い学習と最も低い学習）
    ax = fig.add_subplot(gs[1, :])
    rs = [r for r in rows if r["algorithm"] == "func_22" and r["datasize"] == 50000
          and r["init_seed"] in INITS]
    best = max(rs, key=lambda r: r["val_accuracy_max"])
    flat = min(rs, key=lambda r: r["val_accuracy_max"])
    for r, ls in ((best, "-"), (flat, (0, (4, 2.5)))):
        v = r["history"]["val_accuracy"]
        ax.plot(np.arange(1, len(v) + 1), v, ls=ls, color=BLUE, lw=1.5)
    ax.axhline(THRESHOLD, color=AXIS, lw=0.8, ls=(0, (2, 2)), zorder=1)
    n_ep = len(best["history"]["val_accuracy"])
    ax.text(n_ep, best["history"]["val_accuracy"][-1] - 0.04, "離陸した学習",
            fontsize=8, color=INK, ha="right", va="top")
    ax.text(n_ep, flat["history"]["val_accuracy"][-1] + 0.04, "離陸しなかった学習",
            fontsize=8, color=INK, ha="right", va="bottom")
    ax.text(1.5, THRESHOLD + 0.02, "0.5", fontsize=7.5, color=INK2, va="bottom")
    ax.set_xlabel("エポック", color=INK2)
    ax.set_ylabel("検証正解率", color=INK2)
    ax.set_xlim(1, n_ep)
    ax.set_ylim(0, 1.05)
    ax.yaxis.grid(True, color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    ax.set_title(f"$f_{{2,2}}$，$N=26$，50,000件", fontsize=9, color=INK, pad=4)
    tidy(ax)
    save(fig, "exp1_datasize")


# ------------------------------------------------- 図5.2 実験2: 鍵 × 初期値
def fig_exp2():
    rows = [r for r in raw_rows("C2") if r["datasize"] == 50000]
    fns = ("f31", "f22", "f13")
    fig, axes = plt.subplots(1, 3, figsize=(WIDTH, 3.6),
                             gridspec_kw={"width_ratios": [2, 4, 2], "wspace": 0.9})
    cmap = matplotlib.colors.LinearSegmentedColormap.from_list("seq", SEQ_BLUE[:5])
    for ax, fn in zip(axes, fns):
        rs = [r for r in rows if fn_name(r["algorithm"]) == fn]
        keys = {r["key_seed"]: i1_of(r["key"], fn) for r in rs}
        inits = sorted({r["init_seed"] for r in rs})
        order = sorted(keys, key=lambda k: -keys[k])        # I_1 の大きい順
        m = np.full((len(order), len(inits)), np.nan)
        for r in rs:
            m[order.index(r["key_seed"]), inits.index(r["init_seed"])] = r["val_accuracy_max"]
        ax.imshow(m, vmin=0, vmax=1, cmap=cmap, aspect="auto", interpolation="nearest")
        for i in range(len(order)):
            for j in range(len(inits)):
                if m[i, j] > THRESHOLD:
                    ax.text(j, i, "●", ha="center", va="center", fontsize=4.5, color="white")
        if len(inits) > 2:      # 鍵の判定に使う2列（700・701）と残りを分ける
            ax.axvline(1.5, color="white", lw=2.5)
        ax.set_xticks(range(len(inits)))
        ax.set_xticklabels([str(i + 1) for i in range(len(inits))])
        ax.set_xlabel("初期値", color=INK2)
        ax.set_yticks(range(len(order)))
        ax.set_yticklabels([f"{keys[k]:.3f}" for k in order], fontsize=6.5)
        if fn == "f31":
            ax.set_ylabel("鍵の $I_1$（bit）", color=INK2)
        ax.set_title(FN_TEX[fn], fontsize=9, color=INK, pad=4)
        ax.tick_params(length=0)
        for s in ax.spines.values():
            s.set_visible(False)
    sm = matplotlib.cm.ScalarMappable(cmap=cmap, norm=matplotlib.colors.Normalize(0, 1))
    cb = fig.colorbar(sm, ax=axes, fraction=0.025, pad=0.02)
    cb.set_label("検証正解率の最大値", color=INK2)
    cb.outline.set_visible(False)
    cb.ax.tick_params(labelsize=7, color=AXIS)
    save(fig, "exp2_key_init")


# ------------------------------------------------- 図5.3 実験3〜5: 介入
def c5_units():
    arm = {}
    for algo, d in json.load(open(os.path.join(RES, "C5_keys.json"))).items():
        for name in ("random", "skewed"):
            for k in d[name]:
                arm[(algo, k["key_seed"])] = name
    us = load_units("C5")
    for u in us:
        u["arm"] = "balanced" if u["balanced"] else arm[(u["algorithm"], u["key_seed"])]
    return us


def c6_units():
    spec = json.load(open(os.path.join(RES, "C6_keys.json")))
    ver = {}
    for k in spec["keys"]:
        for v in ("high", "low"):
            ver[(k["key_seed"], str(k[v]["digit_perm"]))] = v
    us = load_units("C6")
    for u in us:
        u["ver"] = ver[(u["key_seed"], str(u["digit_perm"]))]
    return us


def intervention_rows():
    """(群, ラベル, {f22: (k, n), f13: (k, n)})"""
    c3 = raw_rows("C3")

    def cnt(us):
        return sum(u["takeoff"] for u in us), len(us)

    def c3sel(fn, n, tile, d):
        rs = [r for r in c3 if fn_name(r["algorithm"]) == fn and r["n_images"] == n
              and (r.get("tile_key", 1) > 1) == tile and r["datasize"] == d]
        kt = key_takeoff(rs)
        return sum(kt.values()), len(kt)
    out = [("実験3", "$N=26$ の鍵", {fn: c3sel(fn, 26, False, 50000) for fn in ("f22", "f13")}),
           ("実験3", "双子の鍵（$N=104$，5万件）", {fn: c3sel(fn, 104, True, 50000) for fn in ("f22", "f13")}),
           ("実験3", "双子の鍵（$N=104$，20万件）", {fn: c3sel(fn, 104, True, 200000) for fn in ("f22", "f13")}),
           ("実験3", "ランダムな鍵（$N=104$，5万件）", {fn: c3sel(fn, 104, False, 50000) for fn in ("f22", "f13")}),
           ("実験3", "ランダムな鍵（$N=104$，20万件）", {fn: c3sel(fn, 104, False, 200000) for fn in ("f22", "f13")})]
    c5 = c5_units()
    for a, lab in (("skewed", "偏りの大きい鍵"), ("random", "ランダムな鍵"), ("balanced", "個数をそろえた鍵")):
        out.append(("実験4", f"{lab}（$N=30$）",
                    {fn: cnt([u for u in c5 if u["func"] == fn and u["arm"] == a]) for fn in ("f22", "f13")}))
    c6 = c6_units()
    for v, lab in (("high", "$I_1$ を上げた版"), ("low", "$I_1$ を下げた版")):
        out.append(("実験5", f"{lab}（$N=26$）",
                    {"f13": cnt([u for u in c6 if u["ver"] == v]), "f22": (0, 0)}))
    return out


def fig_exp345():
    rows = intervention_rows()
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH, 3.5), sharey=True)
    ys = []
    y, prev = 0, None
    for g, _, _ in rows:
        if prev is not None and g != prev:
            y -= 0.7
        ys.append(y)
        y -= 1
        prev = g
    for ax, fn in zip(axes, ("f22", "f13")):
        for yy, (g, lab, d) in zip(ys, rows):
            k, n = d[fn]
            if n == 0:
                ax.text(0.02, yy, "（行っていない）", fontsize=7, color=INK2, va="center")
                continue
            lo, hi = wilson(k, n)
            ax.plot([lo, hi], [yy, yy], color=BLUE, lw=2, alpha=0.3, solid_capstyle="round")
            ax.plot([k / n], [yy], "o", ms=6, color=BLUE, markeredgecolor="white",
                    markeredgewidth=0.8, zorder=3)
            ax.text(1.06, yy, f"{k}/{n}", fontsize=7.5, color=INK, va="center", ha="left")
        ax.set_xlim(-0.03, 1.28)
        ax.set_xticks([0, 0.5, 1.0])
        ax.set_xticklabels(["0", "0.5", "1"])
        ax.xaxis.grid(True, color=GRID, lw=0.6)
        ax.set_axisbelow(True)
        ax.set_xlabel("離陸した鍵の割合", color=INK2)
        ax.set_title(FN_TEX[fn], fontsize=9, color=INK, pad=4)
        tidy(ax)
    axes[0].set_yticks(ys)
    axes[0].set_yticklabels([lab for _, lab, _ in rows], fontsize=7.5)
    # 群の名前は左の余白に縦にまとめず，最初の行の上に小さく置く
    seen = set()
    for yy, (g, _, _) in zip(ys, rows):
        if g not in seen:
            seen.add(g)
            axes[0].annotate(g, xy=(0, yy + 0.78), xycoords=("axes fraction", "data"),
                             xytext=(-4, 0), textcoords="offset points",
                             ha="right", fontsize=7.5, color=INK, weight="bold")
    axes[0].set_ylim(min(ys) - 0.6, max(ys) + 1.1)
    save(fig, "exp345_intervention")
    return rows


# ------------------------------------------------- 図5.4 実験6・7: I_1 の閾値で予測
def fig_exp67():
    r1 = json.load(open(os.path.join(RES, "R1_prereg.json")))["functions"]
    r2 = json.load(open(os.path.join(RES, "R2_prereg.json")))["functions"]
    panels = [("実験6", 26, load_units("R1"), r1), ("実験7", 50, load_units("R2B"), r2)]
    fig, axes = plt.subplots(2, 2, figsize=(WIDTH, 3.4))
    rng = np.random.default_rng(1)
    floor = 1e-5
    summary = {}
    for row, (name, N, us, pre) in enumerate(panels):
        for col, fn in enumerate(("f22", "f13")):
            ax = axes[row, col]
            v = [u for u in us if u["func"] == fn]
            t = pre[fn]["threshold"]
            x = np.array([max(u["I1"], floor) for u in v])
            off = np.array([u["takeoff"] for u in v])
            jit = rng.uniform(-0.13, 0.13, len(v))
            ax.scatter(x[off], 1 + jit[off], s=14, color=BLUE, zorder=3, linewidths=0)
            ax.scatter(x[~off], 0 + jit[~off], s=14, facecolor="white", edgecolor=BLUE,
                       linewidths=0.9, zorder=3)
            ax.axvline(t, color=INK2, lw=0.9, ls=(0, (4, 2)))
            hi, lo = x >= t, x < t
            for sel, xa, ha in ((lo, 0.02, "left"), (hi, 0.98, "right")):
                ax.text(xa, 0.5, f"{int(off[sel].sum())}/{int(sel.sum())}",
                        transform=ax.transAxes, fontsize=8, color=INK, ha=ha, va="center")
            summary[(name, fn)] = (int(off[hi].sum()), int(hi.sum()), int(off[lo].sum()), int(lo.sum()))
            ax.set_xscale("log")
            ax.set_xlim(x.min() / 2, x.max() * 2)
            ax.set_ylim(-0.45, 1.45)
            ax.set_yticks([0, 1])
            ax.set_yticklabels(["離陸せず", "離陸"] if col == 0 else ["", ""])
            ax.set_title(f"{name}：{FN_TEX[fn]}，$N={N}$", fontsize=8.5, color=INK, pad=3)
            if row == 1:
                ax.set_xlabel("鍵の $I_1$（bit，対数目盛）", color=INK2)
            tidy(ax)
    fig.tight_layout(h_pad=1.2)
    save(fig, "exp67_prediction")
    return summary


# ------------------------------------------------- 図5.5 実験8: 同じ鍵の CNN
def fig_exp8():
    all4 = (700, 701, 702, 703)
    cnn = defaultdict(list)
    for r in raw_rows("C7"):
        if r.get("model") == "cnn" and r["algorithm"] == "func_22" and r["init_seed"] in all4:
            cnn[r["key_seed"]].append(r["val_accuracy_max"])
    tr, keyv = defaultdict(list), {}
    for r in raw_rows("C2"):
        if r["algorithm"] == "func_22" and r["datasize"] == 50000 and r["key_seed"] in cnn:
            tr[r["key_seed"]].append(r["val_accuracy_max"])
            keyv[r["key_seed"]] = r["key"]
    ks = sorted(cnn, key=lambda k: key_features(keyv[k], "f22")["I1"])
    i1 = np.array([key_features(keyv[k], "f22")["I1"] for k in ks])
    c = np.array([max(cnn[k]) for k in ks])
    t = np.array([max(tr[k]) for k in ks])
    assert all(len(cnn[k]) == 4 and len(tr[k]) == 4 for k in ks), "初期値4通りがそろっていない"
    fig, ax = plt.subplots(figsize=(WIDTH, 2.6))
    for xi, a, b in zip(i1, c, t):
        ax.plot([xi, xi], [a, b], color=GRID, lw=1.0, zorder=1)
    ax.scatter(i1, t, s=22, color=BLUE, zorder=3, linewidths=0, marker="o")
    ax.scatter(i1, c, s=22, facecolor="white", edgecolor=ORANGE, linewidths=1.1, zorder=3, marker="s")
    ax.axhline(0.8, color=INK2, lw=0.8, ls=(0, (4, 2)))
    ax.text(i1.max() * 1.2, 0.815, "解けた（0.80 以上）", fontsize=7.5, color=INK2, va="bottom", ha="right")
    ax.annotate("Transformer", xy=(i1[0], t[0]), xytext=(-6, 0), textcoords="offset points",
                ha="right", va="center", fontsize=8, color=INK)
    ax.annotate("CNN", xy=(i1[0], c[0]), xytext=(-6, 0), textcoords="offset points",
                ha="right", va="center", fontsize=8, color=INK)
    ax.set_xlim(i1.min() / 1.6, i1.max() * 1.25)
    ax.set_xscale("log")
    ax.set_xlabel("鍵の $I_1$（bit，対数目盛）", color=INK2)
    ax.set_ylabel("検証正解率の最大値\n（初期値4通りの最大）", color=INK2)
    ax.set_ylim(0, 1.05)
    ax.yaxis.grid(True, color=GRID, lw=0.6)
    ax.set_axisbelow(True)
    tidy(ax)
    save(fig, "exp8_cnn")
    return int((c >= 0.8).sum()), int((t >= 0.8).sum()), len(ks)


# ------------------------------------------------- 図5.6 実験9: 古典攻撃の観測数
def fig_exp9():
    from analyze_G1 import load as g1_load, val, TRANSFORMER
    R = g1_load()
    fig, axes = plt.subplots(1, 2, figsize=(WIDTH, 2.3), sharey=True)
    jr = np.random.default_rng(3)
    rows = [("ガウスの消去法", "ge", BLUE), ("CSP ソルバー", "csp", ORANGE)]
    med = {}
    for ax, fn in zip(axes, ("f13", "f22")):
        for yi, (lab, st, col) in enumerate(rows):
            x = np.array([val(r) for r in R[(st, fn, 26, "c2")]])
            fin = np.isfinite(x)
            ax.scatter(x[fin], yi + jr.uniform(-0.16, 0.16, fin.sum()), s=6, color=col,
                       alpha=0.45, linewidths=0)
            m = float(np.median(x))
            med[(fn, st)] = (m, len(x), int((~fin).sum()))
            ax.plot([m, m], [yi - 0.3, yi + 0.3], color=INK, lw=1.6)
            g0 = min(R[(st, fn, 26, "c2")][0]["grid"])     # 格子の最初の点で解けたなら「以下」
            ax.text(m, yi + 0.36, (f"{m:,.0f} 以下" if m <= g0 else f"{m:,.0f}"),
                    fontsize=7.5, color=INK, ha="center", va="bottom")
        ax.axvline(TRANSFORMER, color=INK2, lw=0.9, ls=(0, (4, 2)))
        ax.text(TRANSFORMER / 1.15, 1.72, "Transformer\n40,000", fontsize=7.5, color=INK2,
                ha="right", va="top")
        ax.set_xscale("log")
        ax.set_xlim(50, 150000)
        ax.set_ylim(-0.6, 1.75)
        ax.set_yticks(range(len(rows)))
        ax.set_yticklabels([r[0] for r in rows])
        ax.set_title(f"{FN_TEX[fn]}，$N=26$", fontsize=9, color=INK, pad=4)
        ax.set_xlabel("鍵を求めるのに要した観測数", color=INK2)
        tidy(ax)
    fig.tight_layout()
    save(fig, "exp9_classical")
    return med


if __name__ == "__main__":
    fig_exp1()
    fig_exp2()
    rows = fig_exp345()
    for g, lab, d in rows:
        print(f"    {g} {lab}: f22 {d['f22'][0]}/{d['f22'][1]}  f13 {d['f13'][0]}/{d['f13'][1]}")
    for k, v in fig_exp67().items():
        print(f"    {k}: 閾値以上 {v[0]}/{v[1]} 離陸，未満 {v[2]}/{v[3]} 離陸")
    print("    実験8 解けた鍵 CNN {}/{}，Transformer {}/{}".format(*(lambda a: (a[0], a[2], a[1], a[2]))(fig_exp8())))
    for k, v in fig_exp9().items():
        print(f"    実験9 {k}: 中央値 {v[0]:,.0f}（{v[1]}組，打ち切り {v[2]}）")
