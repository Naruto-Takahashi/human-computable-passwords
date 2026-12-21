#!/usr/bin/env python3
"""実験C8 の集計（段A の関門）．判定の規則は results/path_c/C8_prereg.json と
docs/experiment_index.md の実験C8 に従う（ここでは規則を変えない）。

使い方:
    python3 experiments/analyze_C8.py gate     # 段A の関門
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


if __name__ == "__main__":
    if len(sys.argv) < 2 or sys.argv[1] != "gate":
        sys.exit(__doc__)
    sys.exit(0 if gate() else 1)
