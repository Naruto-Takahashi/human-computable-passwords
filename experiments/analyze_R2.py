#!/usr/bin/env python3
r"""実験R2（N=50 での外部検証）の解析。設計は docs/experiment_index.md の「実験R2」。2段に分ける（事前登録のため）。

    python3 experiments/analyze_R2.py threshold   # 較正（R2A）の後: 閾値 t50・関門・試験の鍵の予測を書き出す
    python3 experiments/analyze_R2.py evaluate    # 試験（R2B）の後: 予測を読み，判定する（閾値は決め直さない）

- 鍵は results/path_c/R2_keys.json（学習の前にコミット）。較正30本・試験30本（関数ごと），初期値 700・701。
- `threshold` の出力 results/path_c/R2_prereg.json は，試験（R2B）を回す前にコミットする。
- 単位は鍵。初期値のどれかで検証正解率の最大が 0.5 を超えたら離陸（R1 と同じ）。
"""
import json
import os
import sys

import numpy as np
from scipy.stats import spearmanr

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from analyze_R1 import FUNCS, auc, fit_threshold, holm, load_units, two_by_two  # noqa: E402

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
KEYS = os.path.join(REPO, "results/path_c/R2_keys.json")
PREREG = os.path.join(REPO, "results/path_c/R2_prereg.json")
R1_PREREG = os.path.join(REPO, "results/path_c/R1_prereg.json")
N_BOOT = 10000
MIN_EACH_CAL = 4      # 関門1: 較正で離陸・しないがそれぞれ4本以上
MIN_EACH_TEST = 3     # 関門2: 試験で t50 以上・未満がそれぞれ3本以上


def decide(cal_units, test_keys):
    """関門と閾値。cal_units は較正の鍵（I1・takeoff を持つ），test_keys は試験の鍵（I1 を持つ）。"""
    y = np.array([u["takeoff"] for u in cal_units])
    n_up, n_dn = int(y.sum()), int((~y).sum())
    out = {"n_cal": len(y), "cal_takeoff": n_up, "gate1": n_up >= MIN_EACH_CAL and n_dn >= MIN_EACH_CAL,
           "threshold": None, "youden": None, "correct": None, "interval": None, "n_ties": None,
           "n_test_above": None, "n_test_below": None, "gate2": None, "run_B": False, "reason": None}
    if not out["gate1"]:
        out["reason"] = (f"条件1（較正の離陸 {n_up}・しない {n_dn}。それぞれ {MIN_EACH_CAL} 本以上が必要）を満たさない: "
                         "N=50 の予算では離陸が偏って測れない")
        return out
    t, J, correct, iv, nties = fit_threshold(cal_units)
    n_hi = sum(k["I1"] >= t for k in test_keys)
    out.update(threshold=t, youden=J, correct=correct, interval=list(iv), n_ties=nties,
               n_test_above=int(n_hi), n_test_below=int(len(test_keys) - n_hi))
    out["gate2"] = n_hi >= MIN_EACH_TEST and len(test_keys) - n_hi >= MIN_EACH_TEST
    if not out["gate2"]:
        out["reason"] = (f"条件2（試験の鍵のうち t50 以上 {n_hi}・未満 {len(test_keys) - n_hi}。"
                         f"それぞれ {MIN_EACH_TEST} 本以上が必要）を満たさない: t50 が試験の鍵の範囲の外（層の範囲の限界）")
        return out
    out["run_B"] = True
    return out


def weighted_confusion(units, t, pop_fraction):
    """層の母集団比率で重みを付けた混同行列（ランダムな鍵に当てはめた値）。"""
    tp = fp = fn_ = tn = 0.0
    for b, w in enumerate(pop_fraction):
        s = [u for u in units if u["stratum"] == b]
        if not s:
            continue
        for u in s:
            pred, act = u["I1"] >= t, u["takeoff"]
            wt = w / len(s)
            if pred and act:
                tp += wt
            elif pred and not act:
                fp += wt
            elif not pred and act:
                fn_ += wt
            else:
                tn += wt
    tot = tp + fp + fn_ + tn
    return {"accuracy": (tp + tn) / tot, "sensitivity": tp / (tp + fn_) if tp + fn_ else float("nan"),
            "specificity": tn / (tn + fp) if tn + fp else float("nan"),
            "majority": max(tp + fn_, fp + tn) / tot}


def _units(exp, spec_keys, fn):
    seeds = {k["key_seed"]: k for k in spec_keys}
    units = [u for u in load_units(exp) if u["func"] == fn and u["key_seed"] in seeds]
    for u in units:
        u["stratum"] = seeds[u["key_seed"]]["stratum"]
        if abs(u["I1"] - seeds[u["key_seed"]]["I1"]) > 1e-9:
            raise SystemExit(f"{fn} seed {u['key_seed']}: I1 が R2_keys.json と一致しない")
    if len(units) != len(seeds):
        raise SystemExit(f"{fn} {exp}: 鍵が {len(units)}/{len(seeds)} 本しかそろっていない")
    return units


def threshold():
    keys = json.load(open(KEYS))
    out = {"rule": "I1 >= t50 なら離陸と予測。t50 は R2A（較正30本，初期値700・701）の Youden 最大（R1 と同じ規則）",
           "min_each_cal": MIN_EACH_CAL, "min_each_test": MIN_EACH_TEST, "functions": {}}
    r1 = json.load(open(R1_PREREG))["functions"]
    for fn, spec in keys["functions"].items():
        cal = _units("R2A", spec["cal"], fn)
        d = decide(cal, spec["test"])
        t26 = r1[fn]["threshold"]
        print(f"=== {fn}（較正 {d['n_cal']} 本，離陸 {d['cal_takeoff']}）===")
        if d["threshold"] is not None:
            t = d["threshold"]
            print(f"  t50 = {t:.5f}（区間 {d['interval'][0]:.5f}〜{d['interval'][1]:.5f}，同点 {d['n_ties']}），"
                  f"較正の Youden {d['youden']:.3f}・正答 {d['correct']}/{d['n_cal']}，t50/t26 = {t / t26:.2f}")
            print(f"  試験の鍵: t50 以上 {d['n_test_above']}・未満 {d['n_test_below']}")
        print(f"  関門1 {d['gate1']}／関門2 {d['gate2']} → 試験 R2B を回す: {d['run_B']}"
              + (f"\n  理由: {d['reason']}" if d["reason"] else ""))
        for k in sorted(cal, key=lambda u: u["I1"]):
            pass
        out["functions"][fn] = {**d, "algorithm": spec["algorithm"], "t26": t26,
                                "test_keys": [{**k, "predict_takeoff": (k["I1"] >= d["threshold"]) if d["threshold"] is not None else None}
                                              for k in spec["test"]]}
        by = {}
        for u in cal:
            by.setdefault(u["stratum"], []).append(u["takeoff"])
        print("  較正の層ごとの離陸（層1〜10）:", " ".join(f"{sum(by[b])}/{len(by[b])}" for b in sorted(by)))
    with open(PREREG, "w") as f:
        json.dump(out, f, ensure_ascii=False, indent=1)
    print(f"保存: {PREREG}（試験 R2B を回す前にコミットする）")


def evaluate():
    keys = json.load(open(KEYS))
    pre = json.load(open(PREREG))
    rows, ps = {}, []
    for fn, spec in pre["functions"].items():
        if not spec["run_B"]:
            print(f"=== {fn}: 試験を回していない。{spec['reason']} ===")
            continue
        v = _units("R2B", keys["functions"][fn]["test"], fn)
        t = spec["threshold"]
        pred = {k["key_seed"]: k["predict_takeoff"] for k in spec["test_keys"]}
        if any((u["I1"] >= t) != pred[u["key_seed"]] for u in v):
            raise SystemExit(f"{fn}: 試験の予測が事前登録と一致しない")
        table, p, correct = two_by_two(v, t)
        ps.append(p)
        rows[fn] = (spec, v, t, table, p, correct)
    if not rows:
        return
    adj = holm(np.array(ps))
    rng = np.random.default_rng(0)
    for (fn, (spec, v, t, table, p, correct)), padj in zip(rows.items(), adj):
        y = np.array([u["takeoff"] for u in v])
        print(f"=== {fn}（t50 = {t:.5f}，t26 = {spec['t26']:.5f}，t50/t26 = {t / spec['t26']:.2f}）===")
        print(f"[主] 試験の鍵: t50 以上 {table[0][0]}/{sum(table[0])} 離陸，未満 {table[1][0]}/{sum(table[1])} 離陸，"
              f"片側 Fisher p = {p:.3g}，Holm 後 {padj:.3g}")
        print(f"     閾値での正答 {correct}/{len(v)}（多数派の予測 {max(y.sum(), len(y) - y.sum())}/{len(v)}）")
        print("[副] 母集団比率で重みを付けた値: "
              + "，".join(f"{k} {x:.3f}" for k, x in weighted_confusion(v, t, keys["functions"][fn]["pop_fraction"]).items()))
        t26 = spec["t26"]
        tb26, p26, c26 = two_by_two(v, t26)
        print(f"     N=26 の閾値 t26 をそのまま当てた場合（記述）: 以上 {tb26[0][0]}/{sum(tb26[0])}・未満 {tb26[1][0]}/{sum(tb26[1])}，"
              f"正答 {c26}/{len(v)}，Fisher p = {p26:.3g}")
        aucs = {}
        for feat, sign in (("I1", 1), ("base_exp", 1), ("entropy", -1)):
            aucs[feat] = auc(sign * np.array([u[feat] for u in v]), y)
        diffs = []
        for _ in range(N_BOOT):
            idx = rng.integers(len(v), size=len(v))
            yb = y[idx]
            if yb.all() or not yb.any():
                continue
            diffs.append(auc(np.array([v[i]["I1"] for i in idx]), yb) - auc(np.array([v[i]["base_exp"] for i in idx]), yb))
        lo, hi = np.percentile(diffs, [2.5, 97.5]) if diffs else (np.nan, np.nan)
        print(f"     AUC: I1 {aucs['I1']:.3f}・期待基準線 {aucs['base_exp']:.3f}・エントロピー（負） {aucs['entropy']:.3f}"
              f"（I1 − 基準線 の 95% 区間 [{lo:.3f}, {hi:.3f}]。I1 と基準線を分ける検定にはならない）")
        rho = spearmanr([u["I1"] for u in v], [u["n_takeoff"] for u in v])
        print(f"     離陸した初期値の数（0/1/2）と I1 の順位相関 {rho.statistic:.2f}（p={rho.pvalue:.3g}）")
        by = {}
        for u in v:
            by.setdefault(u["stratum"], []).append(u["takeoff"])
        print("     層ごとの離陸（層1〜10）:", " ".join(f"{sum(by[b])}/{len(by[b])}" for b in sorted(by)))
        for u in sorted([u for u in v if (u["I1"] >= t) != u["takeoff"]], key=lambda u: u["I1"]):
            print(f"     外れ: seed {u['key_seed']} I1 {u['I1']:.5f} 基準線 {u['baseline']:.3f} "
                  f"離陸 {u['n_takeoff']}/2（{'離陸と予測' if u['I1'] >= t else '離陸しないと予測'}）")
        print()


if __name__ == "__main__":
    {"threshold": threshold, "evaluate": evaluate}[sys.argv[1] if len(sys.argv) > 1 else ""]()
