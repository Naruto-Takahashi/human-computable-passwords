#!/usr/bin/env python3
r"""実験R2（N=50 での外部検証）の鍵の選別。設計は docs/experiment_index.md の「実験R2」。

  python3 experiments/select_R2_keys.py      # results/path_c/R2_keys.json を書く（学習の前にコミットする）

- 鍵は `make_dataset` と同じ `default_rng(seed).integers(0, 10, 50)`。
- 層: ランダムな N=50 の鍵 2,000,000 本（seed 0）の $I_1$ の 1% 点〜99.99% 点を，$\log I_1$ で10の等幅の層に分ける。
- 連番の seed から1本ずつ引き，所属する層の枠（各層3本）が空いていれば採る。選ぶ基準は $I_1$ だけ。
- 較正30本・試験30本を重ならない seed の範囲で決める（f22: 80000000〜／82000000〜，f13: 81000000〜／83000000〜）。
"""
import json
import os
import sys

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "experiments"))
sys.path.insert(0, os.path.join(REPO, "src"))
from signal_strength import digit_dist, first_order_signal  # noqa: E402

N = 50
N_BINS = 10
PER_BIN = 3
POP_DRAWS = 2_000_000
POP_SEED = 0
FUNCS = {"f22": (2, 2), "f13": (1, 3)}
ALGO = {"f22": "func_22_k50", "f13": "func_13_k50"}
BASE = {"f22": {"cal": 80000000, "test": 82000000}, "f13": {"cal": 81000000, "test": 83000000}}
OUT = os.path.join(REPO, "results/path_c/R2_keys.json")


def key_of(seed, n=N):
    return np.random.default_rng(seed).integers(0, 10, n)


def i1_of(keys, k1, k2):
    return first_order_signal(digit_dist(keys), k1, k2)[0]


def population(n=N, draws=POP_DRAWS, seed=POP_SEED, chunk=200_000):
    """ランダムな鍵の I1（関数ごと）。両関数で同じ鍵を使う。"""
    rng = np.random.default_rng(seed)
    out = {fn: [] for fn in FUNCS}
    for _ in range(draws // chunk):
        P = digit_dist(rng.integers(0, 10, (chunk, n)))
        for fn, (k1, k2) in FUNCS.items():
            out[fn].append(first_order_signal(P, k1, k2)[0])
    return {fn: np.concatenate(v) for fn, v in out.items()}


def make_edges(I1, n_bins=N_BINS):
    lo, hi = np.percentile(I1, 1), np.percentile(I1, 99.99)
    return np.exp(np.linspace(np.log(lo), np.log(hi), n_bins + 1))


def stratum(i1, edges):
    """層の番号 0..n_bins-1。範囲外は -1。"""
    s = int(np.searchsorted(edges, i1, side="right")) - 1
    return s if 0 <= s < len(edges) - 1 and i1 < edges[-1] else -1


def select(k1, k2, edges, base_seed, per_bin=PER_BIN, n=N, chunk=20_000):
    """連番の seed から，各層 per_bin 本が埋まるまで採る。[(seed, I1, 層)] を seed の昇順で返す。"""
    quota = [0] * (len(edges) - 1)
    out, seed = [], base_seed
    while min(quota) < per_bin:
        seeds = np.arange(seed, seed + chunk)
        keys = np.stack([key_of(int(s), n) for s in seeds])
        I1 = i1_of(keys, k1, k2)
        for s, v in zip(seeds, I1):
            b = stratum(float(v), edges)
            if b >= 0 and quota[b] < per_bin:
                quota[b] += 1
                out.append((int(s), float(v), b))
                if min(quota) >= per_bin:
                    break
        seed += chunk
    return out


def features(seed, fn, n=N):
    from analyze_R1 import key_features
    return key_features(key_of(seed, n), fn)


def main():
    from hcp.algorithms import get_algorithm
    from train_pathC import make_dataset
    pop = population()
    out = {"rule": "I1 の 1% 点〜99.99% 点（ランダムな N=50 の鍵 2,000,000 本，seed 0）を log で10等分，各層3本を連番 seed から採る",
           "n": N, "n_bins": N_BINS, "per_bin": PER_BIN, "pop_draws": POP_DRAWS, "pop_seed": POP_SEED, "functions": {}}
    for fn, (k1, k2) in FUNCS.items():
        edges = make_edges(pop[fn])
        pop_frac = [float(((pop[fn] >= edges[i]) & (pop[fn] < edges[i + 1])).mean()) for i in range(N_BINS)]
        spec = {"algorithm": ALGO[fn], "edges": [float(e) for e in edges], "pop_fraction": pop_frac}
        algo = get_algorithm(ALGO[fn])
        for part in ("cal", "test"):
            sel = select(k1, k2, edges, BASE[fn][part])
            keys = []
            for s, v, b in sel:
                f = features(s, fn)
                assert abs(f["I1"] - v) < 1e-9
                assert list(make_dataset(algo, 1, s)[2]) == list(key_of(s)), s      # 学習側の鍵と一致
                keys.append({"key_seed": s, "stratum": b, **f})
            spec[part] = keys
            print(f"{fn} {part}: {len(keys)} 本，seed {keys[0]['key_seed']}〜{keys[-1]['key_seed']}，"
                  f"I1 {min(k['I1'] for k in keys):.5f}〜{max(k['I1'] for k in keys):.5f}")
        out["functions"][fn] = spec
        print(f"  {fn} 層の境界 {edges[0]:.5f}〜{edges[-1]:.4f}，母集団比率 %: {np.round(100 * np.array(pop_frac), 2)}")
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"保存: {OUT}（学習を回す前にコミットする）")


if __name__ == "__main__":
    main()
