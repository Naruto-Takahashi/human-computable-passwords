"""実験G1: 素直なガウス消去攻撃（Blocki ら Algorithm 4，付録 G.2 の簡約版）。

設計は docs/experiment_index.md の「実験G1」。攻撃者は f（k1, k2）を知り，チャレンジと応答の組を見る。

手順（m 件の観測）:
  1. ポインタ位置 X10..X_{9+k1} の記号の「順序なしの組」で最頻のもの π をピボットに選ぶ（同数なら辞書順で最小）。
  2. Σσ[π_i] ≡ g (mod 10) を仮定する（g = 0..9）。π を持つ観測の j は g で決まるので，
     σ[C_g] + Σσ[C_add] ≡ Z (mod 10) という σ の線形式になる。ピボット行 Σσ[π_i] = g も加える。
  3. mod 10 を mod 2 と mod 5 に分け，それぞれ体の上でガウス消去する（galois）。ランクが N のものだけ解を採る。
  4. 中国剰余定理で鍵を組み立て，全 m 件で f(C)=Z を確かめる。
成功 = 検算を通った鍵が1つ以上あり，すべて同一で真の鍵と一致する。
"""
import numpy as np
import galois

_GF = {2: galois.GF(2), 5: galois.GF(5)}
RATIO = 1.2


# ---------------------------------------------------------------- 観測の生成

def stream_challenges(N: int, stream_id: int, m_max: int, seed_base: int = 20261117) -> np.ndarray:
    """観測列 stream_id のチャレンジ（m_max × 14，各位置は 0..N-1 の一様・独立）。鍵の seed に依らない。"""
    rng = np.random.default_rng([seed_base, stream_id])
    return rng.integers(0, N, (m_max, 14), dtype=np.uint8 if N <= 256 else np.int32)


def respond(ch: np.ndarray, key: np.ndarray, k1: int, k2: int) -> np.ndarray:
    """ベクトル化した f_{k1,k2}（Algorithm.fn と同じ式）。"""
    x = key[ch.astype(np.int64)]
    j = x[:, 10:10 + k1].sum(axis=1) % 10
    xj = x[np.arange(len(ch)), j]
    return ((xj + x[:, 10 + k1:10 + k1 + k2].sum(axis=1)) % 10).astype(np.int8)


def grid(m0: int, m_max: int, ratio: float = RATIO) -> list:
    pts, m = [], m0
    while m <= m_max:
        pts.append(m)
        m = int(np.ceil(m * ratio))
    return pts


# ---------------------------------------------------------------- ピボット

def pivot_tuple(ch: np.ndarray, k1: int, N: int):
    """最頻のポインタ記号の順序なしの組 π と，それを持つ観測の添字。"""
    ptr = np.sort(ch[:, 10:10 + k1].astype(np.int64), axis=1)
    code = np.zeros(len(ch), dtype=np.int64)
    for c in range(k1):
        code = code * N + ptr[:, c]
    uniq, counts = np.unique(code, return_counts=True)
    best = uniq[int(np.argmax(counts))]        # np.unique は昇順 → 同数なら辞書順で最小
    pi = []
    b = int(best)
    for _ in range(k1):
        pi.append(b % N)
        b //= N
    pi = pi[::-1]
    return tuple(pi), np.flatnonzero(code == best)


# ---------------------------------------------------------------- 体の上のガウス消去

def solve_mod_p(A: np.ndarray, b: np.ndarray, p: int):
    """A x = b (mod p)（p は素数 2 または 5）。ランクが列数に等しく矛盾が無ければ解（長さ N の配列），そうでなければ None。"""
    n = A.shape[1]
    GF = _GF[p]
    M = GF(np.hstack([A % p, (b % p).reshape(-1, 1)]).astype(np.int64))
    R = np.array(M.row_reduce(ncols=n))
    # 階段形の行 i が列 i に主成分を持つ ⇔ ランク n
    if R.shape[0] < n or not np.array_equal(R[:n, :n], np.eye(n, dtype=R.dtype)):
        return None
    if R.shape[0] > n and np.any(R[n:, n]):      # 0 = 非0 の矛盾
        return None
    return R[:n, n].astype(np.int64)


def _rows(ch, idx, g, k1, k2, N):
    """仮定 g のときの線形式の係数行列（重複した記号は係数を足す）。"""
    sub = ch[idx].astype(np.int64)
    A = np.zeros((len(idx), N), dtype=np.int64)
    cols = [g] + list(range(10 + k1, 10 + k1 + k2))
    for c in cols:
        np.add.at(A, (np.arange(len(idx)), sub[:, c]), 1)
    return A


def crt(a2: np.ndarray, a5: np.ndarray) -> np.ndarray:
    return (5 * a2 + 6 * a5) % 10


def attack(ch: np.ndarray, z: np.ndarray, k1: int, k2: int, N: int) -> dict:
    """m 件の観測から鍵を求める。返り値: 検算を通った鍵（重複なし）の一覧など。"""
    m = len(ch)
    pi, idx = pivot_tuple(ch, k1, N)
    passed, n_rank = [], 0
    pivot_row = np.zeros(N, dtype=np.int64)
    for s in pi:
        pivot_row[s] += 1
    for g in range(10):
        A = np.vstack([_rows(ch, idx, g, k1, k2, N), pivot_row])
        b = np.concatenate([z[idx].astype(np.int64), [g]])
        s2 = solve_mod_p(A, b, 2)
        if s2 is None:
            continue
        s5 = solve_mod_p(A, b, 5)
        if s5 is None:
            continue
        n_rank += 1
        key = crt(s2, s5)
        if np.array_equal(respond(ch, key, k1, k2), z):      # 全 m 件の検算
            t = tuple(int(v) for v in key)
            if t not in passed:
                passed.append(t)
    return {"m": m, "pivot": pi, "n_pivot_obs": int(len(idx)), "n_rank_ok": n_rank, "passed": passed}


def is_success(res: dict, key) -> bool:
    key = tuple(int(v) for v in key)
    return len(res["passed"]) >= 1 and all(k == key for k in res["passed"])


def m_star(ch: np.ndarray, z: np.ndarray, key, k1: int, k2: int, N: int, m0: int, m_max: int) -> dict:
    """格子の各 m で攻撃を行い，最初の成功と持続の成功（以降の全格子点で成功する最小の m）を返す。"""
    pts = grid(m0, min(m_max, len(ch)))
    succ = [is_success(attack(ch[:m], z[:m], k1, k2, N), key) for m in pts]
    first = next((m for m, s in zip(pts, succ) if s), None)
    return {"first": first, "sustained": sustained(pts, succ), "grid": pts, "success": [bool(s) for s in succ]}


def sustained(pts: list, succ: list):
    """成功が以降のすべての格子点で続く最初の m。最後の格子点で失敗していれば None（右側打ち切り）。"""
    for i in range(len(pts)):
        if all(succ[i:]):
            return pts[i]
    return None
