#!/usr/bin/env python3
"""実験C8 の集計（段A の関門）．判定の規則は results/path_c/C8_prereg.json と
docs/experiment_index.md の実験C8 に従う（ここでは規則を変えない）。

使い方:
    python3 experiments/analyze_C8.py gate     # 段A の関門
    python3 experiments/analyze_C8.py main     # 段B（先に experiments/ablate_C8.py で差し替えを測っておく）
"""
import glob
import json
import math
import os
import statistics
import sys

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = list(range(20260927, 20260947))
SOLVED = 0.80


def load(exp):
    rows = []
    for f in sorted(glob.glob(os.path.join(REPO_ROOT, "results", "path_c", exp, "runs_*.jsonl"))):
        rows += [json.loads(line) for line in open(f, encoding="utf-8")]
    return rows


def takeoff_epoch(row):
    """初めて検証正解率が 0.80 に届いたエポック（1始まり）。届かなければ101．"""
    for i, v in enumerate(row["history"]["val_accuracy"]):
        if v >= SOLVED:
            return i + 1
    return 101


def solved_keys(rows, inits):
    return {k for k in KEYS
            if any(r["val_accuracy_max"] >= SOLVED for r in rows
                   if r["key_seed"] == k and r["init_seed"] in inits)}


def sign_test_one_sided(n_for, n_against):
    """不一致の対の片側符号検定（n_for が多い向き）．"""
    n = n_for + n_against
    if n == 0:
        return 1.0
    return sum(math.comb(n, i) for i in range(n_for, n + 1)) / 2 ** n


def gate():
    rows = load("C8a")
    inits = {700, 701}
    print(f"段A: {len(rows)} 行")

    # A1
    c2 = {(r["key_seed"], r["init_seed"]): r for r in load("C2") if r["algorithm"] == "func_22"}
    a1 = [r for r in rows if r["algorithm"] == "func_22"]
    a1_ok = len(a1) == 5 and all(
        r["val_accuracy_max"] == c2[(r["key_seed"], r["init_seed"])]["val_accuracy_max"]
        and r["best_epoch"] == c2[(r["key_seed"], r["init_seed"])]["best_epoch"] for r in a1)
    print(f"A1 再現の確認: {len(a1)}/5 run，C2 と数値で一致: {a1_ok}")

    verdict = {"A1": a1_ok}
    for alg in ("func_pow", "narrowptr_k26_m1"):
        sub = [r for r in rows if r["algorithm"] == alg]
        pos = [r for r in sub if r["model"] == "transformer_pos"]
        trf = [r for r in sub if r["model"] == "transformer"]
        sp, st = solved_keys(pos, inits), solved_keys(trf, inits)
        only_t, only_p = len(st - sp), len(sp - st)
        p = sign_test_one_sided(only_t, only_p)
        mp = statistics.median([takeoff_epoch(r) for r in pos]) if pos else float("nan")
        mt = statistics.median([takeoff_epoch(r) for r in trf]) if trf else float("nan")
        states = lambda rs: (sum(r["val_accuracy_max"] < 0.40 for r in rs),
                             sum(0.40 <= r["val_accuracy_max"] < SOLVED for r in rs),
                             sum(r["val_accuracy_max"] >= SOLVED for r in rs))
        print(f"\n{alg}: 位置注意 {len(pos)} run・Transformer {len(trf)} run")
        print(f"  解けた鍵（700・701）: 位置注意 {len(sp)}/20，Transformer {len(st)}/20"
              f"（Transformer だけ {only_t}・位置注意だけ {only_p}，片側符号検定 p={p:.4g}）")
        print(f"  run の状態（台地/中間/解けた）: 位置注意 {states(pos)}，Transformer {states(trf)}")
        print(f"  離陸エポックの中央値（1始まり，未離陸=101）: 位置注意 {mp}，Transformer {mt}"
              f"（比 {mp / mt:.2f}）")
        speed_ok = mp <= 2 * mt
        if alg == "func_pow":
            count_ok = len(sp) >= 18
            verdict[alg] = dict(count=count_ok, speed=speed_ok)
        else:
            drop = (len(st) - len(sp) >= 3) or p < 0.05
            exempt = (len(st) < 12) and not drop
            verdict[alg] = dict(count=not drop, speed=speed_ok, exempt=exempt)
        print(f"  判定: {verdict[alg]}")

    h, nar = verdict["func_pow"], verdict["narrowptr_k26_m1"]
    nar_ok = nar["exempt"] or (nar["count"] and nar["speed"])
    passed = a1_ok and h["count"] and h["speed"] and nar_ok
    print(f"\n関門: {'通過' if passed else '不通過'}"
          f"（A1 {a1_ok}・h 本数 {h['count']}・h 速さ {h['speed']}・narrowptr {nar_ok}"
          f"{'（免除）' if nar['exempt'] else ''}）")
    return passed


def holm(ps):
    """Holm の補正（ps は名前→p）。補正後の p を返す．"""
    items = sorted(ps.items(), key=lambda kv: kv[1])
    m, out, run = len(items), {}, 0.0
    for i, (k, p) in enumerate(items):
        run = max(run, min(1.0, (m - i) * p))
        out[k] = run
    return out


def wilcoxon_greater(values, mu):
    """values − mu の符号順位検定（片側，大きい向き）。差がすべて0 なら p=1．"""
    from scipy.stats import wilcoxon
    d = [v - mu for v in values]
    if not d or all(x == 0 for x in d):
        return 1.0
    return float(wilcoxon(d, alternative="greater").pvalue)


def main_analysis():
    rows = load("C8b")
    print(f"段B: {len(rows)} 行")
    by = lambda m: [r for r in rows if r["model"] == m]
    pos, trf, l1, l2 = by("transformer_pos"), by("transformer"), by("transformer_pos_l1"), by("transformer_pos_l2")
    c2 = [r for r in load("C2") if r["algorithm"] == "func_22"]
    c2map = {(r["key_seed"], r["init_seed"]): r for r in c2}

    # B3 の再現の確認
    same = [r["val_accuracy_max"] == c2map[(r["key_seed"], r["init_seed"])]["val_accuracy_max"]
            and r["best_epoch"] == c2map[(r["key_seed"], r["init_seed"])]["best_epoch"] for r in trf]
    print(f"B3 再現の確認: {sum(same)}/{len(trf)} run が C2 と数値で一致")

    # (a) 主な比較
    all4 = {700, 701, 702, 703}
    sp, st = solved_keys(pos, all4), solved_keys(c2, all4)
    only_t, only_p = len(st - sp), len(sp - st)
    p_sign = sign_test_one_sided(only_t, only_p)
    s_k = lambda rs, k: sum(r["val_accuracy_max"] >= SOLVED for r in rs if r["key_seed"] == k)
    sk_t = [s_k(c2, k) for k in KEYS]
    sk_p = [s_k(pos, k) for k in KEYS]
    p_sk = wilcoxon_greater([a - b for a, b in zip(sk_t, sk_p)], 0)
    mp = statistics.median([takeoff_epoch(r) for r in pos])
    mt = statistics.median([takeoff_epoch(r) for r in c2])
    n = len(sp)
    if n <= 14:
        verdict = "内容に依る注意が要る" if p_sign < 0.05 else "保留（14本以下だが p≥0.05）"
    elif n <= 16:
        verdict = "保留（15〜16本）"
    elif p_sk >= 0.05 and mp <= 2 * mt:
        verdict = "内容に依る注意は不可欠ではない"
    else:
        verdict = "不可欠ではないが，学びやすくする"
    thesis = lambda rs: {k for k in KEYS if any(r["val_accuracy_max"] > 0.5 for r in rs
                                                if r["key_seed"] == k and r["init_seed"] in (700, 701))}
    print(f"\n(a) 解けた鍵（初期値4通り）: 位置注意 {n}/20，Transformer（C2） {len(st)}/20"
          f"（Transformer だけ {only_t}・位置注意だけ {only_p}，片側符号検定 p={p_sign:.3g}）")
    print(f"    S_k（鍵ごとの解けた初期値の数）: Transformer {sk_t} / 位置注意 {sk_p}，Wilcoxon 片側 p={p_sk:.3g}")
    print(f"    離陸エポックの中央値（未離陸=101）: 位置注意 {mp}，Transformer {mt}")
    print(f"    卒論の標準（700・701，>0.5）: 位置注意 {len(thesis(pos))}/20，C2 {len(thesis(c2))}/20")
    print(f"    判定: {verdict}")

    # (b) 集中度（B3 の解けた run，2層目，最良エポック，ヘッドの最大）
    def cmax(r, layer):
        return max(r["probe"][r["best_epoch"]]["C"][layer])
    solved_t = [r for r in trf if r["val_accuracy_max"] >= SOLVED]
    keys_t = sorted({r["key_seed"] for r in solved_t})
    key_mean = lambda f: [statistics.mean(f(r) for r in solved_t if r["key_seed"] == k) for k in keys_t]
    cm = key_mean(lambda r: cmax(r, 1))
    p_b = wilcoxon_greater(cm, 0.10)
    print(f"\n(b) C_max（2層目）の鍵平均: 中央値 {statistics.median(cm):.3f}（{len(keys_t)}鍵），> 0.10 の片側 p={p_b:.3g}")
    print(f"    1層目の C_max の鍵平均の中央値 {statistics.median(key_mean(lambda r: cmax(r, 0))):.3f}（記述）")

    # (c) 差し替え
    abl_path = os.path.join(REPO_ROOT, "results", "path_c", "C8b", "ablation.jsonl")
    p_c = float("nan")
    if os.path.exists(abl_path):
        abl = {(o["model"], o["key_seed"], o["init_seed"]): o
               for o in (json.loads(l) for l in open(abl_path, encoding="utf-8"))}
        get = lambda r: abl[("transformer", r["key_seed"], r["init_seed"])]
        drop = {m: key_mean(lambda r, m=m: get(r)["acc_none"] - get(r)[f"acc_{m}"]) for m in ("M2", "M1p", "M1c")}
        p_c = wilcoxon_greater(drop["M2"], 0.10)
        print(f"(c) (M2) の低下の鍵平均: 中央値 {statistics.median(drop['M2']):.3f}，> 0.10 の片側 p={p_c:.3g}")
        print(f"    記述: (M1p) の低下 中央値 {statistics.median(drop['M1p']):.3f}，(M1c) {statistics.median(drop['M1c']):.3f}")
        pos_dev = [abs(o["acc_none"] - o[f"acc_{m}"]) for o in abl.values() if o["model"] == "transformer_pos"
                   for m in ("M2", "M1p", "M1c")]
        if pos_dev:
            print(f"    確認: 位置注意（B1）で差し替えの低下の最大 {max(pos_dev):.2e}（0 のはず）")
    else:
        print("(c) ablation.jsonl が無い（experiments/ablate_C8.py を先に回す）")

    # (d) 層ごと
    i2 = {700, 701}
    s1, s2 = solved_keys(l1, i2), solved_keys(l2, i2)
    p_d = sign_test_one_sided(len(s1 - s2), len(s2 - s1))
    print(f"\n(d) 解けた鍵（700・701）: 1層目だけ位置注意 {len(s1)}/20，2層目だけ位置注意 {len(s2)}/20"
          f"（1層目だけが解けた {len(s1 - s2)}・2層目だけが解けた {len(s2 - s1)}，片側 p={p_d:.3g}）")
    print(f"    並び（700・701）: C2 {len(solved_keys(c2, i2))}・1層目だけ位置注意 {len(s1)}・"
          f"2層目だけ位置注意 {len(s2)}・両層位置注意 {len(solved_keys(pos, i2))}")

    # 確認: 位置注意の層で C=0
    zero = [abs(c) for r in pos for rec in r["probe"] for layer in rec["C"] for c in layer]
    zero += [abs(c) for r in l1 for rec in r["probe"] for c in rec["C"][0]]
    zero += [abs(c) for r in l2 for rec in r["probe"] for c in rec["C"][1]]
    print(f"\n確認: 位置注意の層の |C| の最大 {max(zero):.2e}（0 のはず）")

    adj = holm({"b": p_b, "c": p_c, "d": p_d})
    print(f"Holm 補正後: (b) {adj['b']:.3g}・(c) {adj['c']:.3g}・(d) {adj['d']:.3g}")
    mech = adj["b"] < 0.05 and adj["c"] < 0.05
    print(f"\n解釈表の行: (a) = {verdict} × B3「(b) かつ (c) が有意」= {'有意' if mech else 'それ以外'}")


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] not in ("gate", "main"):
        sys.exit(__doc__)
    if sys.argv[1] == "gate":
        sys.exit(0 if gate() else 1)
    main_analysis()
