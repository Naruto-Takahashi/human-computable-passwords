#!/usr/bin/env python3
"""実験C9 の集計．判定の規則は results/path_c/C9_prereg.json と docs/experiment_index.md の
実験C9 に従う（ここでは規則を変えない）。

使い方:
    python3 experiments/analyze_C9.py repro    # 段A の再現の確認（C8 の B1 と数値で一致するか）。不一致なら終了コード1
    python3 experiments/analyze_C9.py gate     # 段A の関門。results/path_c/C9_gate.json に書く
    python3 experiments/analyze_C9.py main     # 段B の判定と解釈

判定の中身（`judge_arm`・`interpret` など）は純粋な関数にして，`experiments/check_C9.py` が
人工のデータで境界を確かめる。
"""
import json
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyze_C8 import (KEYS, REPO_ROOT, SOLVED, holm, load, sign_test_one_sided,  # noqa: E402
                        solved_keys, takeoff_epoch, wilcoxon_greater)

ARMS = ("d1", "d2", "d3", "d4")
MODEL = {a: f"transformer_pos_{a}" for a in ARMS}
PARTNER = {"d1": "B1", "d2": "B1", "d3": "B1", "d4": "d3"}
ALL4 = (700, 701, 702, 703)
GATE_PATH = os.path.join(REPO_ROOT, "results", "path_c", "C9_gate.json")

REQUIRED, HOLD, NOT_REQUIRED, HELPS, UNDECIDABLE = "要る", "保留", "要らない", "要らないが，あると学びやすい", "判断不能"


# ---------------------------------------------------------------- 判定（純粋な関数）

def s_k(rows, inits=ALL4):
    """鍵ごとの解けた初期値の数（KEYS の順）．"""
    return [sum(r["val_accuracy_max"] >= SOLVED for r in rows
                if r["key_seed"] == k and r["init_seed"] in inits) for k in KEYS]


def median_takeoff(rows):
    return statistics.median([takeoff_epoch(r) for r in rows]) if rows else float("nan")


def sign_p(partner_sk, arm_sk):
    """相手だけ解けた鍵・腕だけ解けた鍵で，片側符号検定（腕が少ない向き）．"""
    only_partner = sum(p > 0 and a == 0 for p, a in zip(partner_sk, arm_sk))
    only_arm = sum(a > 0 and p == 0 for p, a in zip(partner_sk, arm_sk))
    return sign_test_one_sided(only_partner, only_arm), only_partner, only_arm


def judge_arm(partner_sk, arm_sk, partner_takeoff, arm_takeoff, p_holm, slow=False):
    """腕ごとの判定表（段B）．差は「相手の解けた鍵 − 腕の解けた鍵」（負もありうる）．"""
    diff = sum(p > 0 for p in partner_sk) - sum(a > 0 for a in arm_sk)
    if p_holm < 0.05:
        return REQUIRED + ("（遅い腕: 遅くなったのか解けなくなったのか区別できない）" if slow else "")
    if diff >= 4:
        return HOLD
    p_w = wilcoxon_greater([p - a for p, a in zip(partner_sk, arm_sk)], 0)
    if p_w < 0.05 or arm_takeoff > 2 * partner_takeoff:
        return HELPS
    return NOT_REQUIRED


def holm_fixed(ps):
    """Holm の補正。母数は段B を回した腕の数（判断不能の腕は p=1 として ps に入れておく）．"""
    return holm(ps)


def interpret(gate_passed, states):
    """解釈表を上の行から順に読む。gate_passed: 腕→関門を通ったか，states: 段B を回した腕→判定．

    返り値は (行番号 1〜4, 判断不能の腕の一覧)。
    """
    undecidable = sorted([a for a, ok in gate_passed.items() if not ok]
                         + [a for a, s in states.items() if s == UNDECIDABLE])
    if not any(gate_passed.values()):
        return 1, undecidable
    if any(s.startswith(REQUIRED) for s in states.values()):
        return 2, undecidable
    if any(s == HOLD for s in states.values()):
        return 3, undecidable
    return 4, undecidable


def gate_verdict(counts, d3_passed):
    """関門。counts: 腕→{"func_pow": 解けた鍵, "narrowptr_k26_m1": 解けた鍵}．"""
    out = {}
    for arm, c in counts.items():
        if arm == "d4":
            out[arm] = bool(d3_passed) and c["func_pow"] >= 16
        else:
            out[arm] = c["func_pow"] >= 16 and c["narrowptr_k26_m1"] >= 18
    return out


def is_slow(base_med, arm_med):
    return arm_med > 2 * base_med and arm_med - base_med >= 5


# ---------------------------------------------------------------- 集計

def states_of(rows):
    """（基準線の近く < 0.20，台地 0.20〜0.39，中間 0.40〜0.79，解けた ≥ 0.80）の本数．"""
    v = [r["val_accuracy_max"] for r in rows]
    return (sum(x < 0.20 for x in v), sum(0.20 <= x < 0.40 for x in v),
            sum(0.40 <= x < SOLVED for x in v), sum(x >= SOLVED for x in v))


def repro():
    rows = [r for r in load("C9a") if r["model"] == "transformer_pos" and r["algorithm"] == "func_22"]
    b1 = {(r["key_seed"], r["init_seed"]): r for r in load("C8b")
          if r["model"] == "transformer_pos" and r["algorithm"] == "func_22"}
    ok = len(rows) == 5
    for r in rows:
        ref = b1.get((r["key_seed"], r["init_seed"]))
        same = ref is not None and r["val_accuracy_max"] == ref["val_accuracy_max"] \
            and r["best_epoch"] == ref["best_epoch"]
        ok &= same
        print(f"  鍵 {r['key_seed']} 初期値 {r['init_seed']}: {r['val_accuracy_max']:.4f}・{r['best_epoch']} / "
              f"C8 {ref['val_accuracy_max'] if ref else '—'}・{ref['best_epoch'] if ref else '—'}  {'一致' if same else '不一致'}")
    print(f"再現の確認: {len(rows)}/5 run，C8 の B1 と数値で一致: {ok}")
    sys.exit(0 if ok else 1)


def gate():
    rows = load("C9a")
    base = [r for r in load("C8a") if r["model"] == "transformer_pos" and r["init_seed"] == 700]
    print(f"段A: {len(rows)} 行。基準は C8 段A の位置注意・初期値700（{len(base)} 行）")
    sub = lambda rs, alg: [r for r in rs if r["algorithm"] == alg]
    funcs = ("func_pow", "narrowptr_k26_m1")
    med = {("B1", f): median_takeoff(sub(base, f)) for f in funcs}
    for f in funcs:
        print(f"  基準 {f}: 解けた鍵 {len(solved_keys(sub(base, f), {700}))}/20，離陸の中央値 {med[('B1', f)]}")
    counts, slow, notes = {}, {}, {}
    for arm in ARMS:
        ar = [r for r in rows if r["model"] == MODEL[arm]]
        counts[arm] = {f: len(solved_keys(sub(ar, f), {700})) for f in funcs}
        for f in funcs:
            med[(arm, f)] = median_takeoff(sub(ar, f))
        print(f"\n{arm}: {len(ar)} run")
        for f in funcs:
            print(f"  {f}: 解けた鍵 {counts[arm][f]}/20，離陸の中央値 {med[(arm, f)]}，"
                  f"状態（<0.20/台地/中間/解けた） {states_of(sub(ar, f))}")
    verdict = gate_verdict(counts, None)
    verdict["d4"] = gate_verdict({"d4": counts["d4"]}, verdict["d3"])["d4"]
    for arm in ARMS:
        ref = "d3" if arm == "d4" else "B1"
        slow[arm] = any(is_slow(med[(ref, f)], med[(arm, f)]) for f in funcs)
        if arm == "d4" and verdict["d4"] and counts["d4"]["narrowptr_k26_m1"] < 18:
            notes[arm] = "j の手前の，離れた固定位置を合わせる段階ですでに落ちる"
    print("\n関門:", {a: ("通過" if v else "判断不能") for a, v in verdict.items()})
    print("遅い腕:", [a for a, v in slow.items() if v] or "なし")
    if notes:
        print("注記:", notes)
    json.dump({"passed": verdict, "slow": slow, "notes": notes, "counts": counts,
               "takeoff_median": {f"{a}/{f}": m for (a, f), m in med.items()}},
              open(GATE_PATH, "w", encoding="utf-8"), ensure_ascii=False, indent=1)
    print(f"保存: {os.path.relpath(GATE_PATH, REPO_ROOT)}")


def main_analysis():
    g = json.load(open(GATE_PATH, encoding="utf-8"))
    passed, slow = g["passed"], g["slow"]
    run_arms = [a for a in ARMS if passed[a]]
    rows = load("C9b")
    groups = {"B1": [r for r in load("C8b") if r["model"] == "transformer_pos" and r["algorithm"] == "func_22"]}
    for a in run_arms:
        groups[a] = [r for r in rows if r["model"] == MODEL[a]]
    print(f"段B: {len(rows)} 行。段B を回した腕 {run_arms}（Holm の母数 m={len(run_arms)}）")
    sk = {k: s_k(v) for k, v in groups.items()}
    tk = {k: median_takeoff(v) for k, v in groups.items()}

    raw, info, guarded = {}, {}, set()
    for a in run_arms:
        partner = PARTNER[a]
        if a == "d4" and sum(x > 0 for x in sk["d3"]) <= 6:
            guarded.add(a)
            raw[a] = 1.0
            continue
        raw[a], op, oa = sign_p(sk[partner], sk[a])
        info[a] = (op, oa)
    adj = holm_fixed(raw) if raw else {}
    states = {}
    for a in run_arms:
        partner = PARTNER[a]
        if a in guarded:
            states[a] = UNDECIDABLE
        else:
            states[a] = judge_arm(sk[partner], sk[a], tk[partner], tk[a], adj[a], slow[a])
        n_a, n_p = sum(x > 0 for x in sk[a]), sum(x > 0 for x in sk[partner])
        print(f"\n{a}（相手 {partner}）: 解けた鍵 {n_a}/20（相手 {n_p}/20）"
              + (f"，相手だけ {info[a][0]}・腕だけ {info[a][1]}，素の p={raw[a]:.4g}，Holm 後 p={adj[a]:.4g}"
                 if a in info else "，相手の D3 が6本以下のため判断不能"))
        print(f"  S_k: {sk[a]}（相手 {sk[partner]}）")
        print(f"  離陸の中央値 {tk[a]}（相手 {tk[partner]}），状態（<0.20/台地/中間/解けた） {states_of(groups[a])}")
        print(f"  判定: {states[a]}")
        if a == "d4" and a not in guarded and n_a - n_p >= 4:
            print("  （D4 が D3 より4本以上多く解いた）")
    row, und = interpret(passed, states)
    print(f"\n解釈表の {row} 行目。判断不能: {und or 'なし'}")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    {"repro": repro, "gate": gate, "main": main_analysis}.get(
        cmd, lambda: sys.exit("使い方: analyze_C9.py repro | gate | main"))()
