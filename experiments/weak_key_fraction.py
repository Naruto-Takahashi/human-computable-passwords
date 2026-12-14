#!/usr/bin/env python3
r"""ランダムな鍵のうち，事前に決めた閾値以上の $I_1$ を持つ鍵の割合（卒論 第6章）。

  python3 experiments/weak_key_fraction.py

- 閾値は R1（$t_{26}$）と R2（$t_{50}$）で学習の前に決めたもの（results/path_c/R1_prereg.json・R2_prereg.json）。
- 鍵は `make_dataset` と同じく各記号に 0〜9 を一様に割り当てる。母集団は R2 の層と同じ作り方
  （`select_R2_keys.population`：seed 0・2,000,000 本）を各 $N$ で使う。
- 「閾値以上の割合」は離陸する割合ではない（R1 の $f_{2,2}$ は閾値未満でも離陸し，R2 の $f_{1,3}$ は閾値以上でも多くが離陸しない）。
"""
import json
import os
import sys

import numpy as np

REPO = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO, "experiments"))
from select_R2_keys import FUNCS, population  # noqa: E402

NS = (26, 30, 50, 104)


def thresholds(name):
    d = json.load(open(os.path.join(REPO, "results/path_c", name)))
    return {fn: d["functions"][fn]["threshold"] for fn in FUNCS}


def main():
    t26, t50 = thresholds("R1_prereg.json"), thresholds("R2_prereg.json")
    print(f"t26={t26}  t50={t50}")
    for n in NS:
        pop = population(n=n)
        for fn in FUNCS:
            x = pop[fn]
            print(f"N={n:>3} {fn}  >=t26 {np.mean(x >= t26[fn]) * 100:7.3f}%   >=t50 {np.mean(x >= t50[fn]) * 100:7.3f}%   "
                  f"median I1={np.median(x):.3g}   (keys={len(x)})")


if __name__ == "__main__":
    main()
