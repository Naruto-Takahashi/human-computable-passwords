"""実験R2（N=50 での外部検証）の実装テスト。設計は docs/experiment_index.md の「実験R2」。make test から呼ばれる。"""
import glob
import json
import os
import sys

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "experiments"))

import select_R2_keys as sk       # noqa: E402
import analyze_R2 as an           # noqa: E402
from hcp.algorithms import get_algorithm  # noqa: E402
from train_pathC import make_dataset      # noqa: E402


def t_selection():
    """層の枠・決定性・seed の昇順・学習側の鍵との一致。"""
    k1, k2 = sk.FUNCS["f13"]
    pop = sk.population(draws=200_000)["f13"]
    edges = sk.make_edges(pop)
    a = sk.select(k1, k2, edges, 5_000_000, per_bin=1, chunk=5_000)
    b = sk.select(k1, k2, edges, 5_000_000, per_bin=1, chunk=5_000)
    assert a == b, "同じ入力で選別が変わる"
    assert sorted(x[2] for x in a) == list(range(sk.N_BINS)), "各層ちょうど1本のはず"
    assert [x[0] for x in a] == sorted(x[0] for x in a), "seed の昇順で採るはず"
    algo = get_algorithm("func_13_k50")
    for s, v, bn in a:
        assert list(make_dataset(algo, 1, s)[2]) == list(sk.key_of(s))
        assert sk.stratum(v, edges) == bn
    assert sk.stratum(edges[0] * 0.5, edges) == -1 and sk.stratum(edges[-1] * 2, edges) == -1
    print("  1. 鍵の選別（枠・決定性・昇順・学習側の鍵と一致・範囲外）: OK")


def _unit(i1, takeoff):
    return {"I1": i1, "takeoff": takeoff, "n_takeoff": int(takeoff) * 2}


def t_gate():
    """関門1・2の判定（学習の前に決めた規則どおりか）。"""
    test = [{"I1": x} for x in np.geomspace(1e-4, 1e-1, 30)]
    sep = [_unit(x, x >= 1e-2) for x in np.geomspace(1e-4, 1e-1, 30)]
    d = an.decide(sep, test)
    assert d["gate1"] and d["gate2"] and d["run_B"] and 8e-3 < d["threshold"] < 1.2e-2, d
    assert d["n_test_above"] + d["n_test_below"] == 30
    all_up = [_unit(x, True) for x in np.geomspace(1e-4, 1e-1, 30)]
    d = an.decide(all_up, test)
    assert not d["gate1"] and not d["run_B"] and d["threshold"] is None and "条件1" in d["reason"]
    few = [_unit(x, x >= 1e-2) for x in np.geomspace(1e-4, 1e-1, 30)]
    few = few[:25] + [_unit(1e-1, False)] * 0 + few[25:]
    for k in range(3):                                               # 離陸3本・しない27本（4本未満）
        few = [_unit(x, False) for x in np.geomspace(1e-4, 1e-1, 27)] + [_unit(0.1, True)] * 3
    d = an.decide(few, test)
    assert not d["gate1"], d
    high = [{"I1": x} for x in np.geomspace(1e-4, 5e-3, 30)]         # 試験の鍵がすべて閾値未満
    d = an.decide(sep, high)
    assert d["gate1"] and not d["gate2"] and not d["run_B"] and "条件2" in d["reason"], d
    print("  2. 関門の判定（偏り・範囲外・通過）: OK")


def t_weighted():
    """層の母集団比率の重み付き混同行列。"""
    units = []
    for b in range(2):
        for i1, to in ((0.001, False), (0.001, False), (0.1, True)):
            units.append({"I1": i1, "takeoff": to, "stratum": b})
    w = an.weighted_confusion(units, 0.01, [0.9, 0.1])
    assert abs(w["accuracy"] - 1.0) < 1e-12 and abs(w["sensitivity"] - 1.0) < 1e-12 and abs(w["specificity"] - 1.0) < 1e-12
    units[0]["takeoff"] = True                                       # 層0の1本を外す
    w = an.weighted_confusion(units, 0.01, [0.9, 0.1])
    assert abs(w["accuracy"] - (1 - 0.9 / 3)) < 1e-12, w
    print("  3. 母集団比率の重み付き正答率: OK")


def t_keys_file():
    """R2_keys.json: 本数・層・seed の重なり無し・既存の run との衝突無し。"""
    p = os.path.join(REPO, "results/path_c/R2_keys.json")
    if not os.path.exists(p):
        print("  4. R2_keys.json: 未作成のため省略")
        return
    d = json.load(open(p))
    seeds = set()
    for fn, spec in d["functions"].items():
        for part in ("cal", "test"):
            ks = spec[part]
            assert len(ks) == 30 and sorted(np.bincount([k["stratum"] for k in ks])) == [3] * 10, (fn, part)
            s = {k["key_seed"] for k in ks}
            assert not (s & seeds), "較正・試験・関数の間で seed が重なっている"
            seeds |= s
            assert all(abs(float(sk.i1_of(sk.key_of(k["key_seed"])[None, :], *sk.FUNCS[fn])[0]) - k["I1"]) < 1e-9 for k in ks)
    used = set()
    for f in glob.glob(os.path.join(REPO, "results/path_c/*/*.jsonl")):
        if "/R2A/" in f or "/R2B/" in f:
            continue
        for line in open(f):
            if '"key_seed"' in line:
                used.add(json.loads(line)["key_seed"])
    assert not (seeds & used), f"既存の run と seed が衝突: {sorted(seeds & used)[:5]}"
    print(f"  4. R2_keys.json（各30本 × 4 集合，seed 衝突なし，既存 {len(used)} 種の seed と非衝突）: OK")


if __name__ == "__main__":
    print("check_R2:")
    t_selection()
    t_gate()
    t_weighted()
    t_keys_file()
    print("check_R2: すべて OK")
