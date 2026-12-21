#!/usr/bin/env python3
"""実験C8: 学習済みの重みで，注意を平均の重みに差し替えたときの試験正解率を測る．

`train_pathC.py --save_weights` が残した重み（jsonl の `weights_path`）を読み，
データを鍵 seed から作り直して，試験5,000件で次を測る（docs/experiment_index.md の実験C8）。

| 条件 | 差し替える注意の行 |
|---|---|
| none | 差し替えない（比較の相手。同じ計算経路で測る） |
| M2 | 2層目の CLS のクエリ |
| M1p | 1層目の元の位置0〜9のクエリ |
| M1c | 1層目の CLS のクエリ |

平均は標本の軸だけで取り，ヘッドとクエリの位置は分けたまま。

使い方:
    python3 experiments/ablate_C8.py results/path_c/C8b/runs_*.jsonl --out results/path_c/C8b/ablation.jsonl
"""
import argparse
import json
import os
import sys

import numpy as np

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))
sys.path.insert(0, os.path.join(REPO_ROOT, "experiments"))

from hcp.algorithms import get_algorithm  # noqa: E402
from train_pathC import _ATTENTION, make_dataset, split_8_1_1  # noqa: E402


def build(row):
    from baseline_ml.models import Models
    algorithm = get_algorithm(row["algorithm"])
    model = Models.embed_transformer(
        n_images=algorithm.challenge_domain(), d_model=row["d_model"],
        num_heads=row["num_heads"], num_layers=row["num_layers"], ff_dim=row["ff_dim"],
        readout=row["readout"], learning_rate=row["learning_rate"],
        positional_layers=_ATTENTION[row.get("attention", "content")][0],
    )
    model.load_weights(os.path.join(REPO_ROOT, row["weights_path"]))
    return algorithm, model


def ablate(row):
    from baseline_ml.attention_probe import ABLATIONS, forward, mean_ablation
    algorithm, model = build(row)
    x, y, key = make_dataset(algorithm, row["datasize"], row["key_seed"], row.get("tile_key", 1),
                             row.get("balanced_key", False), None)
    if list(key) != list(row["key"]):
        raise RuntimeError(f"鍵が保存値と一致しない: {row['key_seed']}")
    _, _, (xte, yte) = split_8_1_1(x, y, row["key_seed"])
    out = {k: row[k] for k in ("algorithm", "model", "key_seed", "init_seed", "val_accuracy_max",
                               "test_accuracy_final", "weights_path")}
    probs, _ = forward(model, xte)
    out["acc_none"] = float((probs.argmax(1) == yte).mean())
    for name, (layer, queries) in ABLATIONS.items():
        probs, _ = forward(model, xte, override=mean_ablation(layer, queries))
        out[f"acc_{name}"] = float((probs.argmax(1) == yte).mean())
    return out


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("jsonl", nargs="+")
    ap.add_argument("--out", required=True)
    args = ap.parse_args()
    rows = [json.loads(line) for f in args.jsonl for line in open(f, encoding="utf-8")]
    rows = [r for r in rows if r.get("weights_path")]
    print(f"{len(rows)} run を評価する")
    with open(args.out, "a", encoding="utf-8") as f:
        for r in rows:
            o = ablate(r)
            f.write(json.dumps(o, ensure_ascii=False) + "\n")
            print(f"  {o['model']:20s} k{o['key_seed']} i{o['init_seed']} 差し替え無し {o['acc_none']:.4f} "
                  f"M2 {o['acc_M2']:.4f} M1p {o['acc_M1p']:.4f} M1c {o['acc_M1c']:.4f} "
                  f"（記録の試験 {o['test_accuracy_final']:.4f}）", flush=True)


if __name__ == "__main__":
    main()
