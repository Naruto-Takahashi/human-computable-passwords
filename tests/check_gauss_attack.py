"""実験G1（ガウス消去 G1・CSP G1b）の実装テスト。設計は docs/experiment_index.md の「実験G1」。
make test から呼ばれる。実験の前に通すこと。"""
import itertools
import os
import sys

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "src"))
sys.path.insert(0, os.path.join(REPO, "experiments"))

import gauss_attack as ga          # noqa: E402
import csp_attack as ca            # noqa: E402
from hcp.algorithms import get_algorithm   # noqa: E402

FUNCS = {(1, 3): "func_13_k26", (2, 2): "func_22"}


def brute_solutions(ch, z, k1, k2, N):
    """N が小さいとき，10^N 通りの鍵の全探索で観測すべてを満たす鍵の一覧。"""
    K = np.array(list(itertools.product(range(10), repeat=N)), dtype=np.int64)       # (10^N, N)
    X = K[:, ch.astype(np.int64)]                                                     # (10^N, m, 14)
    j = X[:, :, 10:10 + k1].sum(axis=2) % 10
    xj = np.take_along_axis(X, j[:, :, None], axis=2)[:, :, 0]
    zz = (xj + X[:, :, 10 + k1:10 + k1 + k2].sum(axis=2)) % 10
    ok = np.all(zz == z[None, :], axis=1)
    return K[ok]


def naive_solve_mod_p(A, b, p):
    """素朴なガウス消去（比較用）。ランクが列数と等しく矛盾が無ければ解。"""
    M = np.hstack([A % p, (b % p).reshape(-1, 1)]).astype(np.int64)
    rows, n = M.shape[0], A.shape[1]
    r = 0
    for c in range(n):
        piv = next((i for i in range(r, rows) if M[i, c] % p), None)
        if piv is None:
            return None
        M[[r, piv]] = M[[piv, r]]
        M[r] = (M[r] * pow(int(M[r, c]), -1, p)) % p
        for i in range(rows):
            if i != r and M[i, c]:
                M[i] = (M[i] - M[i, c] * M[r]) % p
        r += 1
    if np.any(M[r:, n]):
        return None
    return M[:n, n]


def t1_recover():
    """1. 十分な観測を与えれば真の鍵が復元できる（N=10・ランダムな鍵20本・2関数）。"""
    for (k1, k2) in FUNCS:
        for seed in range(20):
            rng = np.random.default_rng(seed)
            key = rng.integers(0, 10, 10)
            ch = ga.stream_challenges(10, seed, 6000)
            z = ga.respond(ch, key, k1, k2)
            res = ga.attack(ch, z, k1, k2, 10)
            assert ga.is_success(res, key), (k1, k2, seed, res["passed"], res["n_rank_ok"])
    print("  1. 復元: OK")


def t2_t3_wrong_g_and_insufficient():
    """2. 誤った仮定は検算で落ちる／3. 観測が足りなければ失敗と報告する。"""
    rng = np.random.default_rng(0)
    key = rng.integers(0, 10, 26)
    ch = ga.stream_challenges(26, 0, 20000)
    z = ga.respond(ch, key, 2, 2)
    res = ga.attack(ch, z, 2, 2, 26)
    assert res["passed"] == [tuple(int(v) for v in key)]
    res = ga.attack(ch[:100], z[:100], 2, 2, 26)           # ピボットの観測が N=26 行に届かない
    assert not ga.is_success(res, key) and res["passed"] == [], res
    print("  2・3. 誤った仮定の棄却・不足時の失敗: OK")


def t4_respond_matches_fn():
    """4. ベクトル化した f が Algorithm.fn と1万件で一致する。"""
    for name, (k1, k2), N in [("func_13_k26", (1, 3), 26), ("func_22", (2, 2), 26),
                              ("func_13_k104", (1, 3), 104), ("func_22_k30", (2, 2), 30)]:
        alg = get_algorithm(name)
        rng = np.random.default_rng(1)
        key = rng.integers(0, 10, N)
        ch = ga.stream_challenges(N, 5, 10000)
        z = ga.respond(ch, key, k1, k2)
        zz = np.array([alg.compute([int(v) for v in c], [int(v) for v in key]) for c in ch], dtype=np.int8)
        assert np.array_equal(z, zz), name
    print("  4. respond = Algorithm.fn（4関数×1万件）: OK")


def t5_t12_field_solver():
    """5・12. 体の上のガウス消去が全探索・素朴な実装と一致する（矛盾・ランク不足・重複した係数を含む）。"""
    rng = np.random.default_rng(2)
    n_unique = n_none = 0
    for p in (2, 5):
        for _ in range(300):
            n = int(rng.integers(2, 5))
            rows = int(rng.integers(1, 9))
            A = rng.integers(0, p, (rows, n))
            if rng.random() < 0.3:
                A[rows - 1] = A[0]                               # 重複した行
            b = rng.integers(0, p, rows)
            sols = [x for x in itertools.product(range(p), repeat=n)
                    if np.array_equal((A @ np.array(x)) % p, b % p)]
            got = ga.solve_mod_p(A, b, p)
            naive = naive_solve_mod_p(A, b, p)
            if len(sols) == 1:
                n_unique += 1
                assert got is not None and tuple(got) == sols[0], (A, b, p)
            else:
                n_none += 1
                assert got is None, (A, b, p, sols)
            assert (got is None) == (naive is None)
            if got is not None:
                assert np.array_equal(got, naive)
    assert n_unique > 50 and n_none > 50, (n_unique, n_none)
    print(f"  5・12. 体上の解法 vs 全探索・素朴実装: OK（一意 {n_unique} 件，解なし/不定 {n_none} 件）")


def t6_pivot_row_regression():
    """6. ピボット行を落とすと f13 の mod 2 で解けない（各行の重みが偶数 → 全ビット反転が核に残る）。"""
    k1, k2, N = 1, 3, 10
    rng = np.random.default_rng(3)
    key = rng.integers(0, 10, N)
    ch = ga.stream_challenges(N, 3, 20000)
    z = ga.respond(ch, key, k1, k2)
    pi, idx = ga.pivot_tuple(ch, k1, N)
    g = int(key[pi[0]])
    A = ga._rows(ch, idx, g, k1, k2, N)
    assert ga.solve_mod_p(A, z[idx].astype(np.int64), 2) is None      # ピボット行なし → 解けない
    pivot_row = np.zeros(N, dtype=np.int64)
    pivot_row[pi[0]] = 1
    A2 = np.vstack([A, pivot_row])
    b2 = np.concatenate([z[idx].astype(np.int64), [g]])
    assert ga.solve_mod_p(A2, b2, 2) is not None                       # ピボット行あり → 解ける
    print("  6. ピボット行の回帰: OK")


def t7_key_independence():
    """7. 成否は鍵に「仮定 g（ピボット和）」を通してだけ依る: 同じ観測列・同じ m で，同じ g になる鍵は成否が同じ。
    （g ごとに使う列 C_g が違うので，ランクは g に依る。鍵の値そのものには依らない。）"""
    n_pairs = 0
    for (k1, k2), N, m0, mmax in [((1, 3), 26, 100, 3000), ((2, 2), 10, 100, 4000)]:
        ch = ga.stream_challenges(N, 11, mmax)
        keys = [np.random.default_rng(100 + s).integers(0, 10, N) for s in range(20)]
        seen = {}
        for m in ga.grid(m0, mmax):
            pi, _ = ga.pivot_tuple(ch[:m], k1, N)
            for key in keys:
                g = int(sum(key[i] for i in pi) % 10)
                z = ga.respond(ch[:m], key, k1, k2)
                ok = ga.is_success(ga.attack(ch[:m], z, k1, k2, N), key)
                if (m, g) in seen:
                    assert seen[(m, g)] == ok, (k1, k2, m, g)
                    n_pairs += 1
                seen.setdefault((m, g), ok)
    assert n_pairs > 100, n_pairs
    print(f"  7. 成否は g だけを通して鍵に依る: OK（同じ (m, g) の組 {n_pairs} 件で一致）")


def t8_determinism_and_grid():
    """8. ピボットは順序なしの組で，同数なら辞書順で最小。格子と持続の判定。"""
    N, k1 = 10, 2
    ch = np.zeros((6, 14), dtype=np.uint8)
    ch[:, 10:12] = [[3, 1], [1, 3], [5, 2], [2, 5], [4, 4], [0, 9]]    # (1,3)×2・(2,5)×2・他
    pi, idx = ga.pivot_tuple(ch, k1, N)
    assert pi == (1, 3) and list(idx) == [0, 1], (pi, idx)              # 順序なしで数える・辞書順で最小
    assert ga.grid(100, 300) == [100, 120, 144, 173, 208, 250, 300]
    pts = [1, 2, 3, 4, 5]
    assert ga.sustained(pts, [False, True, False, True, True]) == 4
    assert ga.sustained(pts, [True, True, True, True, True]) == 1
    assert ga.sustained(pts, [True, True, True, True, False]) is None
    assert ga.sustained(pts, [False] * 5) is None
    print("  8. ピボットの決定性・格子・持続の判定: OK")


def t9_soundness_vs_bruteforce():
    """9. N=5 の全探索と照合: 攻撃が通した鍵は必ず全探索の解の中にあり，解が1つなら多くの場合に見つかる。"""
    k1, k2, N = 1, 3, 5
    found = total_unique = 0
    for seed in range(30):
        key = np.random.default_rng(200 + seed).integers(0, 10, N)
        ch = ga.stream_challenges(N, 200 + seed, 400)
        z = ga.respond(ch, key, k1, k2)
        sols = {tuple(int(v) for v in s) for s in brute_solutions(ch, z, k1, k2, N)}
        res = ga.attack(ch, z, k1, k2, N)
        assert set(res["passed"]) <= sols
        if len(sols) == 1:
            total_unique += 1
            found += ga.is_success(res, key)
    assert total_unique >= 25 and found / total_unique >= 0.8, (found, total_unique)
    print(f"  9. 全探索との整合（N=5）: OK（解が一意 {total_unique} 件のうち成功 {found} 件）")


def t10_t11_csp():
    """10. CSP のモデルが fn と一致する／11. 一意性の判定が全探索の解の数と一致する。"""
    from ortools.sat.python import cp_model
    k1, k2, N = 1, 3, 5
    for seed in range(5):
        key = np.random.default_rng(300 + seed).integers(0, 10, N)
        ch = ga.stream_challenges(N, 300 + seed, 40)
        z = ga.respond(ch, key, k1, k2)
        mod, s = ca.build_model(ch, z, k1, k2, N)
        for v, kv in zip(s, key):
            mod.Add(v == int(kv))
        assert ca._solver(10).Solve(mod) in (cp_model.OPTIMAL, cp_model.FEASIBLE)      # 真の鍵はモデルを満たす
        z_bad = z.copy()
        z_bad[0] = (z_bad[0] + 1) % 10
        mod, s = ca.build_model(ch, z_bad, k1, k2, N)
        for v, kv in zip(s, key):
            mod.Add(v == int(kv))
        assert ca._solver(10).Solve(mod) == cp_model.INFEASIBLE                         # 1件でも違えば満たさない
    n_u = n_m = 0
    for m in (3, 4, 5, 6, 10, 30):
        for seed in range(6):
            key = np.random.default_rng(400 + seed).integers(0, 10, N)
            ch = ga.stream_challenges(N, 400 + seed, m)
            z = ga.respond(ch, key, k1, k2)
            nsol = len(brute_solutions(ch, z, k1, k2, N))
            res = ca.solve(ch, z, k1, k2, N, time_limit=30)
            assert (res["status"] == "unique") == (nsol == 1), (m, seed, nsol, res["status"])
            if nsol == 1:
                n_u += 1
                assert res["key"] == [int(v) for v in key]
                assert ca.is_success(res, key, ch, z, k1, k2)
            else:
                n_m += 1
                assert not ca.is_success(res, key, ch, z, k1, k2)
    assert n_u >= 3 and n_m >= 3, (n_u, n_m)
    print(f"  10・11. CSP のモデル・一意性（全探索と照合）: OK（一意 {n_u} 件，複数 {n_m} 件）")


if __name__ == "__main__":
    print("check_gauss_attack:")
    t1_recover()
    t2_t3_wrong_g_and_insufficient()
    t4_respond_matches_fn()
    t5_t12_field_solver()
    t6_pivot_row_regression()
    t7_key_independence()
    t8_determinism_and_grid()
    t9_soundness_vs_bruteforce()
    t10_t11_csp()
    print("check_gauss_attack: すべて OK")
