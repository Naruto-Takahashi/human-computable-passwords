"""実験G1b: CSP ソルバー（OR-Tools CP-SAT）による攻撃。設計は docs/experiment_index.md の「実験G1」。

全 m 観測を制約として渡す。鍵 σ[0..N-1] は 0〜9 の整数変数。観測ごとに
  s = σ[C10] + … + σ[C_{9+k1}]，j = s mod 10，X_j = σ[C_j]（AddElement），(X_j + Σσ[C_add]) mod 10 = Z。
成功 = 解が見つかり，かつ「解と異なる鍵」が実行不能と証明され（一意），その鍵が真の鍵と一致し，
Algorithm.fn による全観測の検算を通ること。時間切れ（UNKNOWN）は失敗（下限）。
"""
import time
import numpy as np
from ortools.sat.python import cp_model

TIME_LIMIT = 60.0
WORKERS = 8       # 1 ワーカーでは 60 秒で解けない（予備試行）。並行探索（ポートフォリオ）に頼るので 8 に固定する
RATIO = 1.5       # CSP の格子の公比（1回の探索が重いので G1 の 1.2 より粗くする）
SEED = 20261117


def build_model(ch: np.ndarray, z: np.ndarray, k1: int, k2: int, N: int):
    ch = ch.astype(np.int64)
    mod = cp_model.CpModel()
    s = [mod.NewIntVar(0, 9, f"s{i}") for i in range(N)]
    jvar = {}                                   # 同じポインタ記号の組（順序なし）は j を共有する
    for c, zz in zip(ch, z):
        key = tuple(sorted(int(v) for v in c[10:10 + k1]))
        if key not in jvar:
            sm = mod.NewIntVar(0, 9 * k1, "")
            mod.Add(sm == sum(s[v] for v in key))
            j = mod.NewIntVar(0, 9, "")
            mod.AddModuloEquality(j, sm, 10)
            jvar[key] = j
        xj = mod.NewIntVar(0, 9, "")
        mod.AddElement(jvar[key], [s[int(c[i])] for i in range(10)], xj)
        t = mod.NewIntVar(0, 9 * (1 + k2), "")
        mod.Add(t == xj + sum(s[int(c[i])] for i in range(10 + k1, 10 + k1 + k2)))
        mod.AddModuloEquality(int(zz), t, 10)
    return mod, s


def _solver(time_limit, workers=WORKERS, seed=SEED):
    sv = cp_model.CpSolver()
    sv.parameters.max_time_in_seconds = time_limit
    sv.parameters.num_workers = workers
    sv.parameters.random_seed = seed
    return sv


def solve(ch, z, k1, k2, N, time_limit=TIME_LIMIT, workers=WORKERS, seed=SEED) -> dict:
    """解を探し，見つかれば一意性を確かめる。返り値 status: 'unique' | 'multiple_or_unproven' | 'none' | 'timeout'。"""
    t0 = time.time()
    mod, s = build_model(ch, z, k1, k2, N)
    sv = _solver(time_limit, workers, seed)
    st = sv.Solve(mod)
    if st == cp_model.INFEASIBLE:
        return {"status": "none", "key": None, "secs": time.time() - t0}
    if st not in (cp_model.OPTIMAL, cp_model.FEASIBLE):
        return {"status": "timeout", "key": None, "secs": time.time() - t0}
    key = [int(sv.Value(v)) for v in s]
    diff = [mod.NewBoolVar("") for _ in s]
    for v, kv, b in zip(s, key, diff):
        mod.Add(v != kv).OnlyEnforceIf(b)
        mod.Add(v == kv).OnlyEnforceIf(b.Not())
    mod.AddBoolOr(diff)
    st2 = _solver(time_limit, workers, seed).Solve(mod)
    status = "unique" if st2 == cp_model.INFEASIBLE else "multiple_or_unproven"
    return {"status": status, "key": key, "secs": time.time() - t0}


def is_success(res: dict, true_key, ch, z, k1, k2) -> bool:
    from gauss_attack import respond
    if res["status"] != "unique":
        return False
    key = np.array(res["key"], dtype=np.int64)
    return list(res["key"]) == [int(v) for v in true_key] and bool(np.array_equal(respond(ch, key, k1, k2), z))


def m_star(ch, z, true_key, k1, k2, N, m0, m_max, need_after=2, time_limit=TIME_LIMIT, ratio=RATIO) -> dict:
    """格子を昇順にたどり，成功が以降 need_after 点も続く最小の m（持続）と最初の成功を返す。"""
    from gauss_attack import grid
    pts = grid(m0, min(m_max, len(ch)), ratio)
    succ, secs = [], []
    first = sustained = None
    for i, m in enumerate(pts):
        res = solve(ch[:m], z[:m], k1, k2, N, time_limit)
        ok = is_success(res, true_key, ch[:m], z[:m], k1, k2)
        succ.append(ok)
        secs.append(round(res["secs"], 1))
        if ok and first is None:
            first = m
        # 直近 need_after+1 点がすべて成功なら，その先頭が持続の m*
        if len(succ) > need_after and all(succ[-(need_after + 1):]):
            # 直前に連続成功の先頭を探す
            j = len(succ) - 1
            while j > 0 and succ[j - 1]:
                j -= 1
            sustained = pts[j]
            break
    return {"first": first, "sustained": sustained, "grid": pts[:len(succ)], "success": succ, "secs": secs}
