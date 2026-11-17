"""実験G1 / G1b の実行（設計は docs/experiment_index.md の「実験G1」）。

条件の一覧（設計の表）を（鍵，観測列）の組に展開し，1組 = 1ファイルで results/classical/G1/ に保存する。
既にあるファイルは飛ばす（途中で止めても続きから回せる）。学習はしない（CPU のみ）。

  python3 experiments/run_G1.py --stage ge  --jobs 16
  python3 experiments/run_G1.py --stage csp --jobs 16
  HCP_DRY_RUN=1 python3 experiments/run_G1.py --stage ge         # 件数だけ表示
"""
import argparse
import json
import multiprocessing as mp
import os
import sys
import time

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "experiments"))
OUT = os.path.join(REPO, "results/classical/G1")

FUNCS = {"f13": (1, 3), "f22": (2, 2)}
ALGO = {("f13", 26): "func_13_k26", ("f22", 26): "func_22",
        ("f13", 30): "func_13_k30", ("f22", 30): "func_22_k30",
        ("f13", 104): "func_13_k104", ("f22", 104): "func_22_k104"}


# ---------------------------------------------------------------- 鍵（学習側 make_dataset と同じ引き方）

def key_n26(i):                                   # C2 の鍵（seed 20260927+i，i=0..19）
    return np.random.default_rng(20260927 + i).integers(0, 10, 26)


def c5_keys(fn):
    d = json.load(open(os.path.join(REPO, "results/path_c/C5_keys.json")))[f"func_{'13' if fn == 'f13' else '22'}_k30"]
    out = {}
    for arm in ("balanced", "random", "skewed"):
        ks = []
        for e in d[arm]:
            rng = np.random.default_rng(e["key_seed"])
            ks.append(rng.permutation(np.repeat(np.arange(10), 3)) if arm == "balanced"
                      else rng.integers(0, 10, 30))
        out[arm] = ks
    return out


def key_twin(i):                                  # C3 の双子の鍵: C2 の鍵を4回並べた N=104
    return np.tile(key_n26(i), 4)


def key_rand104(i):                               # C3 のランダムな N=104（seed 40000000+i）
    return np.random.default_rng(40000000 + i).integers(0, 10, 104)


# ---------------------------------------------------------------- 条件 → タスク

# 格子の起点 m0 と上限 m_max（設計の表。起点は5%点の 1/4 程度に置き，左側打ち切りを避ける）
GE_M0 = {("f13", 26): 100, ("f22", 26): 1000, ("f13", 30): 200, ("f22", 30): 2000,
         ("f13", 104): 3000, ("f22", 104): 30000}
GE_MAX = {("f13", 26): 50_000, ("f22", 26): 300_000, ("f13", 30): 50_000, ("f22", 30): 1_000_000,
          ("f13", 104): 500_000, ("f22", 104): 4_000_000}
CSP_M0 = {26: 100, 30: 100, 104: 1000}
CSP_MAX = {("f13", 26): 5_000, ("f22", 26): 5_000, ("f22", 30): 10_000, ("f13", 104): 20_000, ("f22", 104): 20_000}


def tasks_ge():
    T = []
    for fn in FUNCS:
        for i in range(200):                                              # ① N=26
            T.append(dict(stage="ge", fn=fn, N=26, arm="c2", key=("c2", i % 20), stream=i))
        for arm in ("balanced", "random", "skewed"):                      # ② N=30
            for i in range(200):
                T.append(dict(stage="ge", fn=fn, N=30, arm=arm, key=("c5", arm, i % 15), stream=i))
        for i in range(50 if True else 0):                                # ③ N=104 双子
            T.append(dict(stage="ge", fn=fn, N=104, arm="twin", key=("twin", i % 20), stream=i))
        for i in range(20):                                               # ③ N=104 ランダム
            T.append(dict(stage="ge", fn=fn, N=104, arm="rand104", key=("rand104", i % 10), stream=100 + i))
    return T


def tasks_csp():
    T = []
    for fn in FUNCS:                                                      # ①' 鍵20本 × 観測列1
        for k in range(20):
            T.append(dict(stage="csp", fn=fn, N=26, arm="c2", key=("c2", k), stream=1000 + k))
    for arm in ("balanced", "random", "skewed"):                          # ②' f22 N=30（各腕の先頭10本 × 1）
        for k in range(10):
            T.append(dict(stage="csp", fn="f22", N=30, arm=arm, key=("c5", arm, k), stream=2000 + k))
    for fn in FUNCS:                                                      # ③' N=104 ランダム5本
        for k in range(5):
            T.append(dict(stage="csp", fn=fn, N=104, arm="rand104", key=("rand104", k), stream=3000 + k))
    return T


def load_key(spec, fn, N):
    if spec[0] == "c2":
        return key_n26(spec[1])
    if spec[0] == "c5":
        return c5_keys(fn)[spec[1]][spec[2]]
    if spec[0] == "twin":
        return key_twin(spec[1])
    return key_rand104(spec[1])


def tag(t):
    k = "_".join(str(x) for x in t["key"])
    return f"{t['stage']}_{t['fn']}_N{t['N']}_{t['arm']}_{k}_s{t['stream']}"


# ---------------------------------------------------------------- 1タスク

def run_one(args):
    t, out_dir = args
    path = os.path.join(out_dir, tag(t) + ".json")
    if os.path.exists(path):
        return tag(t), "skip"
    os.environ["OMP_NUM_THREADS"] = "1"
    import gauss_attack as ga
    import csp_attack as ca
    k1, k2 = FUNCS[t["fn"]]
    N = t["N"]
    key = load_key(t["key"], t["fn"], N)
    t0 = time.time()
    if t["stage"] == "ge":
        m_max = t.get("m_max") or GE_MAX[(t["fn"], N)]
        m0 = t.get("m0") or GE_M0[(t["fn"], N)]
        ch = ga.stream_challenges(N, t["stream"], m_max)
        z = ga.respond(ch, key, k1, k2)
        res = ga.m_star(ch, z, key, k1, k2, N, m0, m_max)
    else:
        m_max = t.get("m_max") or CSP_MAX[(t["fn"], N)]
        m0 = t.get("m0") or CSP_M0[N]
        ch = ga.stream_challenges(N, t["stream"], m_max)
        z = ga.respond(ch, key, k1, k2)
        res = ca.m_star(ch, z, key, k1, k2, N, m0, m_max, time_limit=t.get("time_limit", ca.TIME_LIMIT))
    rec = {**t, "algorithm": ALGO[(t["fn"], N)], "m0": m0, "m_max": m_max, "secs": round(time.time() - t0, 1), **res}
    os.makedirs(out_dir, exist_ok=True)
    tmp = path + ".tmp"
    json.dump(rec, open(tmp, "w"), ensure_ascii=False)
    os.replace(tmp, path)
    return tag(t), f"first={res['first']} sustained={res['sustained']} {rec['secs']}s"


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--stage", choices=["ge", "csp", "all"], default="all")
    ap.add_argument("--jobs", type=int, default=None,
                    help="同時に走らせる組の数。既定は ge=16，csp=2（CSP は1組が8スレッドを使う）")
    ap.add_argument("--out_dir", default=OUT)
    ap.add_argument("--smoke", action="store_true", help="疎通確認: 各条件の最初の1組だけ，上限を小さくして回す")
    a = ap.parse_args()
    if a.stage == "all":
        raise SystemExit("--stage は ge か csp（並列数が違うので別々に回す）")
    T = tasks_ge() if a.stage == "ge" else tasks_csp()
    a.jobs = a.jobs or (16 if a.stage == "ge" else 2)
    if a.smoke:
        seen, S = set(), []
        for t in T:
            c = (t["stage"], t["fn"], t["N"], t["arm"])
            if c not in seen:
                seen.add(c)
                S.append({**t, "m_max": 2000 if t["N"] < 100 else 6000, "m0": t.get("m0") or (200 if t["stage"] == "ge" else 100),
                          "time_limit": 10})
        T = S
    print(f"=== [{time.strftime('%m/%d %H:%M:%S')}] 実験G1 stage={a.stage}: {len(T)} 組を {a.jobs} 並列 → {a.out_dir} ===")
    by = {}
    for t in T:
        by[(t["stage"], t["fn"], t["N"], t["arm"])] = by.get((t["stage"], t["fn"], t["N"], t["arm"]), 0) + 1
    for k, v in by.items():
        print(f"    {k}: {v} 組")
    if os.environ.get("HCP_DRY_RUN") == "1":
        print("HCP_DRY_RUN=1 のため実行しない")
        return
    jobs = [(t, a.out_dir) for t in T]
    n = 0
    with mp.get_context("spawn").Pool(a.jobs) as pool:
        for name, msg in pool.imap_unordered(run_one, jobs):
            n += 1
            print(f"[{time.strftime('%m/%d %H:%M')}] [{n}/{len(jobs)}] {name}  {msg}", flush=True)
    print(f"=== [{time.strftime('%m/%d %H:%M:%S')}] 完了 ===")


if __name__ == "__main__":
    main()
