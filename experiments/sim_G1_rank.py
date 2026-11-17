"""実験G1 の事前の見込み: 鍵を使わない人工ストリームで，素直なガウス消去の必要観測数 m* を見積もる（docs/experiment_index.md の実験G1）。
行列の階数は鍵に依らない（チャレンジだけで決まる）。真の仮定 g の系だけを見る。"""
import sys, numpy as np
rng = np.random.default_rng(0)

def rank_mod(A, p):
    A = A.copy() % p; r = 0
    rows, cols = A.shape
    for c in range(cols):
        piv = None
        for i in range(r, rows):
            if A[i, c] % p: piv = i; break
        if piv is None: continue
        A[[r, piv]] = A[[piv, r]]
        inv = pow(int(A[r, c]), -1, p)
        A[r] = (A[r] * inv) % p
        nz = np.nonzero(A[:, c])[0]
        for i in nz:
            if i != r: A[i] = (A[i] - A[i, c] * A[r]) % p
        r += 1
        if r == rows: break
    return r

def attempt(N, k1, k2, m, ch):
    P = ch[:m, 10:10 + k1]
    key = np.sort(P, axis=1)
    code = np.zeros(m, dtype=np.int64)
    for i in range(k1): code = code * N + key[:, i]
    u, inv, cnt = np.unique(code, return_inverse=True, return_counts=True)
    piv = cnt.argmax()
    S = np.nonzero(inv == piv)[0]
    pi = key[S[0]]
    rows = []
    for t in S:
        r = np.zeros(N, dtype=np.int64)
        r[ch[t, 0]] += 1                      # C_g （スロット0で代表）
        for i in range(10 + k1, 10 + k1 + k2): r[ch[t, i]] += 1
        rows.append(r)
    r = np.zeros(N, dtype=np.int64)
    for a in pi: r[a] += 1                    # ピボット行 sum sigma[pi] = g
    rows.append(r)
    A = np.array(rows)
    return all(rank_mod(A, p) == N for p in (2, 5))

def mstar(N, k1, k2, Mmax, ratio=1.2):
    ch = rng.integers(0, N, (Mmax, 14))
    grid = []; m = 100
    while m <= Mmax: grid.append(int(m)); m *= ratio
    ok = [attempt(N, k1, k2, g, ch) for g in grid]
    # 以降すべて成功する最初の点 / 最初の成功
    first = next((g for g, o in zip(grid, ok) if o), None)
    sustained = None
    for i in range(len(grid)):
        if all(ok[i:]): sustained = grid[i]; break
    return first, sustained

for name, k1, k2, N, Mmax, reps in (("f13", 1, 3, 26, 20000, 100), ("f22", 2, 2, 26, 200000, 60),
                                    ("f13", 1, 3, 30, 20000, 100), ("f22", 2, 2, 30, 300000, 40),
                                    ("f13", 1, 3, 104, 100000, 40)):
    res = [mstar(N, k1, k2, Mmax) for _ in range(reps)]
    f = np.array([r[0] for r in res if r[0]]); s = np.array([r[1] for r in res if r[1]])
    q = lambda a: np.percentile(a, [5, 50, 95]).round(-1).astype(int).tolist() if len(a) else None
    print(name, "N=%d" % N, "最初の成功 5/50/95%%:", q(f), "持続 5/50/95%%:", q(s), "未達 %d/%d" % (reps - len(s), reps), flush=True)
