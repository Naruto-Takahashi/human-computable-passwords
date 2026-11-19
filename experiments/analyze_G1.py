"""実験G1 / G1b の集計（判定の手順は docs/experiment_index.md の「実験G1」で事前に決めたもの）。

  python3 experiments/analyze_G1.py          # 表を表示し，results/classical/G1_summary.json に保存

m* は「持続」（成功が以降の格子点でも続く最小の m）。None（最後まで成功しない）は右側打ち切りで，中央値では +∞ として扱う。
"""
import collections
import glob
import json
import os
import sys

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIR = os.path.join(REPO, "results/classical/G1")
TRANSFORMER = 40_000            # Transformer の離陸する観測数（C1: 8,000件は 0/20，40,000件は C2 で 11/20 f13・15/20 f22）
GRID_STEP = np.log(1.2)         # G1 の格子の1点分
B = 10_000
rng = np.random.default_rng(20261119)
FIG = os.path.join(REPO, "docs/reports/figures/g1_classical.svg")
sys.path.insert(0, os.path.join(REPO, "tools"))

# 事前のシミュレーションの 5%点・95%点（experiments/sim_G1_rank.py，設計の表）。範囲は ×1.5 に広げて照合する
SIM = {("f13", 26): (430, 890), ("f22", 26): (5500, 11600), ("f13", 30): (620, 1280),
       ("f22", 30): (9500, 23700), ("f13", 104): (9500, 16500)}


def load():
    R = collections.defaultdict(list)
    for f in sorted(glob.glob(os.path.join(DIR, "*.json"))):
        r = json.load(open(f))
        R[(r["stage"], r["fn"], r["N"], r["arm"])].append(r)
    return R


def val(r, key="sustained"):
    return np.inf if r[key] is None else float(r[key])


def med_ci(x, B=B):
    x = np.asarray(x, float)
    idx = rng.integers(0, len(x), (B, len(x)))
    m = np.median(x[idx], axis=1)
    return float(np.median(x)), float(np.percentile(m, 2.5)), float(np.percentile(m, 97.5))


def judge_ratio(lo, hi):
    if hi <= 0.1:
        return "桁違い（比の上限が 0.1 以下）"
    if lo >= 0.5:
        return "同程度かそれ以上（比の下限が 0.5 以上）"
    return "数倍少ない（0.1 超 0.5 未満）"


def main():
    R = load()
    out = {}
    print("== 条件ごとの m*（持続）==")
    print(f"{'段階':4} {'関数':4} {'N':>4} {'腕':8} {'組':>4} {'中央値':>9} {'5%':>8} {'95%':>8} {'打切':>5} {'最初の成功の中央値':>14}")
    for k in sorted(R):
        v = R[k]
        s = np.array([val(r) for r in v])
        fin = s[np.isfinite(s)]
        f1 = [r["first"] for r in v if r["first"] is not None]
        med = np.median(s)
        print(f"{k[0]:4} {k[1]:4} {k[2]:>4} {k[3]:8} {len(v):>4} {med:>9.0f} "
              f"{np.percentile(fin, 5) if len(fin) else float('nan'):>8.0f} {np.percentile(fin, 95) if len(fin) else float('nan'):>8.0f} "
              f"{int((~np.isfinite(s)).sum()):>3}/{len(v):<3} {np.median(f1) if f1 else float('nan'):>10.0f}")
        out["_".join(map(str, k))] = {"n": len(v), "median": None if not np.isfinite(med) else float(med),
                                      "censored": int((~np.isfinite(s)).sum())}

    print("\n== 見込みの範囲との照合（G1，N=26・30・104 の f13，N=26・30 の f22。5〜95% を ×1.5 に広げた範囲に中央値が入るか）==")
    for (fn, N), (lo, hi) in SIM.items():
        for arm in sorted({k[3] for k in R if k[:3] == ("ge", fn, N)}):
            s = np.array([val(r) for r in R[("ge", fn, N, arm)]])
            med = np.median(s)
            ok = lo / 1.5 <= med <= hi * 1.5
            print(f"  {fn} N={N} {arm:8} 中央値 {med:>9.0f}  範囲 [{lo/1.5:.0f}, {hi*1.5:.0f}]  {'範囲内' if ok else '**範囲外**'}")
            out[f"range_{fn}_{N}_{arm}"] = bool(ok)

    print(f"\n== H-G1b: 素直なガウス消去（N=26）を Transformer の離陸（{TRANSFORMER}件）と比べる ==")
    for fn in ("f13", "f22"):
        s = [val(r) for r in R[("ge", fn, 26, "c2")]]
        m, lo, hi = med_ci(s)
        j = judge_ratio(lo / TRANSFORMER, hi / TRANSFORMER)
        print(f"  {fn}: 中央値 {m:.0f}（95%区間 {lo:.0f}〜{hi:.0f}）／{TRANSFORMER} = {m/TRANSFORMER:.4f}"
              f"（区間 {lo/TRANSFORMER:.4f}〜{hi/TRANSFORMER:.4f}） → {j}")
        out[f"H-G1b_{fn}"] = {"median": m, "ci": [lo, hi], "ratio": m / TRANSFORMER,
                              "ratio_ci": [lo / TRANSFORMER, hi / TRANSFORMER], "judgment": j}

    print("\n== H-G1c: CSP（G1b，N=26，（鍵，観測列）20組）==")
    for fn in ("f13", "f22"):
        s = [val(r) for r in R[("csp", fn, 26, "c2")]]
        m, lo, hi = med_ci(s)
        j = judge_ratio(lo / TRANSFORMER, hi / TRANSFORMER)
        print(f"  {fn}: 中央値 {m:.0f}（95%区間 {lo:.0f}〜{hi:.0f}）／{TRANSFORMER} = {m/TRANSFORMER:.5f}"
              f"（区間 {lo/TRANSFORMER:.5f}〜{hi/TRANSFORMER:.5f}） → {j}"
              f"{'  ← H-G1c（f22）' if fn == 'f22' else '（記述）'}")
        print(f"        分布: {sorted(int(x) for x in s if np.isfinite(x))}")
        out[f"H-G1c_{fn}"] = {"median": m, "ci": [lo, hi], "ratio": m / TRANSFORMER,
                              "ratio_ci": [lo / TRANSFORMER, hi / TRANSFORMER], "judgment": j}

    print("\n== H-G1a: 素直なガウス消去の m* は鍵の分布の腕（そろえた・ランダム・偏りの大きい）で同等か（N=30，同じ観測列で対）==")
    for fn in ("f13", "f22"):
        arms = {a: {r["stream"]: val(r) for r in R[("ge", fn, 30, a)]} for a in ("balanced", "random", "skewed")}
        for a, b in [("balanced", "random"), ("balanced", "skewed"), ("random", "skewed")]:
            common = sorted(set(arms[a]) & set(arms[b]))
            d = np.array([np.log(arms[a][s] / arms[b][s]) for s in common])
            md, lo, hi = med_ci(d)
            within = float(np.mean(np.abs(d) <= GRID_STEP + 1e-9))
            eq = (lo >= -GRID_STEP) and (hi <= GRID_STEP)
            print(f"  {fn} {a} vs {b}: log比の中央値 {md:+.4f}（95%区間 {lo:+.4f}〜{hi:+.4f}，同等の幅 ±{GRID_STEP:.4f}）"
                  f"→ {'同等' if eq else '同等とは言えない'}／格子1点以内の観測列 {within:.1%}")
            out[f"H-G1a_{fn}_{a}_{b}"] = {"median_log_ratio": md, "ci": [lo, hi], "equivalent": bool(eq), "within_one_step": within}

    print("\n== 二段目: N=104（ランダムな鍵）で，Transformer が離陸しなかった予算 160,000 件より少ないか ==")
    for fn in ("f13", "f22"):
        g = [val(r) for r in R[("ge", fn, 104, "rand104")]]
        c = [val(r) for r in R[("csp", fn, 104, "rand104")]]
        print(f"  {fn}: ガウス消去 中央値 {np.median(g):.0f}（{'160,000 件より少ない' if np.median(g) < 160000 else '160,000 件より多い'}），"
              f"CSP（上限 2万件・60秒・8ワーカー）未解決 {int(sum(not np.isfinite(x) for x in c))}/{len(c)}")
        out[f"N104_{fn}"] = {"ge_median": float(np.median(g)), "csp_unsolved": int(sum(not np.isfinite(x) for x in c)), "csp_n": len(c)}

    print("\n== N に対する増え方（ガウス消去の中央値の対数勾配。N=26 → N=104（双子の鍵）。理論は f13 で 2，f22 で 3）==")
    for fn in ("f13", "f22"):
        a = np.median([val(r) for r in R[("ge", fn, 26, "c2")]])
        b = np.median([val(r) for r in R[("ge", fn, 104, "twin")]])
        sl = np.log(b / a) / np.log(104 / 26)
        print(f"  {fn}: {a:.0f} → {b:.0f}  勾配 {sl:.2f}")
        out[f"slope_{fn}"] = float(sl)

    print("\n== 最初の成功と持続の差（G1，持続でない成功の割合）==")
    for k in sorted(R):
        if k[0] == "ge":
            v = R[k]
            diff = np.mean([r["first"] != r["sustained"] for r in v])
            print(f"  {k[1]} N={k[2]} {k[3]:8} 最初≠持続 {diff:.1%}")

    print("\n== CSP の鍵ごとの違い（N=30 f22，記述）==")
    for arm in ("balanced", "random", "skewed"):
        s = sorted(int(val(r)) if np.isfinite(val(r)) else -1 for r in R[("csp", "f22", 30, arm)])
        print(f"  {arm:8} {s}")
        out[f"csp_N30_{arm}"] = s

    json.dump(out, open(os.path.join(REPO, "results/classical/G1_summary.json"), "w"), ensure_ascii=False, indent=1)
    figure(R)


def figure(R):
    """N=26 の2関数について，素直なガウス消去（200観測列）と CSP（20組）の m* の分布を，Transformer の離陸（40,000件）と並べる。"""
    import matplotlib.pyplot as plt
    from palette import LIGHT, INK2, AXIS, matplotlib_rc
    plt.rcParams.update(matplotlib_rc())
    fig, axes = plt.subplots(1, 2, figsize=(7.2, 2.6), sharey=True)
    jr = np.random.default_rng(3)
    rows = [("素直なガウス消去（200観測列）", "ge", LIGHT[0]), ("CSP ソルバー（20組）", "csp", LIGHT[1])]
    for ax, fn, title in zip(axes, ("f13", "f22"), ("$f_{1,3}$（$N=26$）", "$f_{2,2}$（$N=26$）")):
        for yi, (label, st, col) in enumerate(rows):
            x = np.array([val(r) for r in R[(st, fn, 26, "c2")]])
            ax.scatter(x, yi + jr.uniform(-0.18, 0.18, len(x)), s=7, color=col, alpha=0.5, linewidths=0)
            ax.plot([np.median(x)] * 2, [yi - 0.3, yi + 0.3], color=col, lw=2)
            ax.text(np.median(x) * 1.15, yi + 0.33, f"{np.median(x):,.0f}", fontsize=7.5, color=INK2)
        ax.axvline(TRANSFORMER, color=INK2, lw=0.9, ls="--")
        ax.text(TRANSFORMER * 0.85, 1.55, "Transformer が離陸\n（40,000件）", fontsize=7.5, color=INK2, ha="right", va="top")
        ax.set_xscale("log")
        ax.set_xlim(60, 120000)
        ax.set_ylim(-0.6, 1.6)
        ax.set_title(title, fontsize=9)
        ax.set_xlabel("鍵を求めるのに要した観測数 $m^*$")
        ax.set_yticks(range(len(rows)))
        ax.set_yticklabels([r[0] for r in rows])
        for sp in ("top", "right"):
            ax.spines[sp].set_visible(False)
        ax.tick_params(color=AXIS)
    fig.text(0.5, -0.05, "点＝1組（観測列または（鍵，観測列）），太線＝中央値，破線＝Transformer の離陸する観測数。古典攻撃は $f$ を知り，Transformer は知らない",
             ha="center", fontsize=7.5, color=INK2)
    fig.tight_layout()
    os.makedirs(os.path.dirname(FIG), exist_ok=True)
    fig.savefig(FIG, bbox_inches="tight")
    print(f"図: {FIG}")


if __name__ == "__main__":
    main()
