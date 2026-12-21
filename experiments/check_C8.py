#!/usr/bin/env python3
"""実験C8 の段A0: 回す前に実装を確かめる（数分。研究室 PC で）．

1. 記録の有無で学習が変わらない: Transformer・$f_{2,2}$・鍵 20260927・初期値700・2エポックを，
   `--probe_attention` あり・なしで回し，検証正解率と損失の履歴がビット単位で一致する
2. `attention_probe.forward` がモデルの出力と一致する（通常の注意・位置注意の両方）
3. 位置注意のモデルでは，集中度 C が機械精度で0 になり，平均の注意への差し替えで出力が変わらない
4. 通常の注意のモデルでは，差し替えで出力が変わる（差し替えが効いていることの確認）

すべて通れば終了コード0。1つでも落ちれば1。
"""
import json
import os
import subprocess
import sys
import tempfile

import numpy as np

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))
sys.path.insert(0, os.path.join(REPO_ROOT, "experiments"))

FAILED = []


def check(name, ok, detail=""):
    print(f"  [{'OK' if ok else 'NG'}] {name} {detail}", flush=True)
    if not ok:
        FAILED.append(name)


def train_twice():
    """記録あり・なしで同じ run を回し，履歴を比べる（別プロセス。C2 と同じ2スレッド）．"""
    env = dict(os.environ, OMP_NUM_THREADS="2", TF_NUM_INTRAOP_THREADS="2", TF_NUM_INTEROP_THREADS="1")
    hist = {}
    for probe in (False, True):
        exp = f"C8a0_{'probe' if probe else 'plain'}"
        out_dir = os.path.join(REPO_ROOT, "results", "path_c", exp)
        before = set(os.listdir(out_dir)) if os.path.isdir(out_dir) else set()
        cmd = [sys.executable, os.path.join(REPO_ROOT, "experiments", "train_pathC.py"),
               "--algorithm", "func_22", "--datasize", "50000", "--epochs", "2", "--readout", "cls",
               "--d_model", "32", "--num_layers", "2", "--key_seeds", "20260927", "--runs", "1",
               "--init_seed_base", "700", "--experiment", exp]
        if probe:
            cmd += ["--probe_attention", "--save_weights"]
        subprocess.run(cmd, check=True, env=env, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        new = sorted(set(os.listdir(out_dir)) - before)
        rows = [json.loads(l) for f in new if f.endswith(".jsonl")
                for l in open(os.path.join(out_dir, f), encoding="utf-8")]
        hist[probe] = rows[-1]
    a, b = hist[False], hist[True]
    same = all(a["history"][k] == b["history"][k] for k in a["history"])
    check("記録の有無で履歴がビット単位で一致", same,
          f"(検証 {a['history']['val_accuracy']} / {b['history']['val_accuracy']})")
    check("記録ありの行に probe と weights_path がある",
          "probe" in b and len(b["probe"]) == 2 and "C" in b["probe"][0] and "weights_path" in b)
    check("記録なしの行は従来の形のまま（attention などの鍵が無い）",
          not any(k in a for k in ("attention", "probe", "weights_path")) and a["model"] == "transformer")
    return b


def check_forward_and_ablation():
    import keras
    from baseline_ml.attention_probe import (ABLATIONS, cls_concentration, forward, mean_ablation,
                                             pointer_j)
    from baseline_ml.models import Models
    from hcp.algorithms import get_algorithm
    from train_pathC import make_dataset

    algorithm = get_algorithm("func_22")
    x, _, key = make_dataset(algorithm, 2000, 20260927)
    x = x[:500]
    j = pointer_j(x, key)
    for label, layers in (("通常の注意", ()), ("位置注意", (0, 1))):
        keras.utils.set_random_seed(1)
        model = Models.embed_transformer(n_images=26, d_model=32, num_layers=2, readout="cls",
                                         **({"positional_layers": layers} if layers else {}))
        if layers:
            # 一様のままだと自明に一致するので，ロジットを乱数で動かしてから確かめる
            rng = np.random.default_rng(0)
            for l in model.layers:
                if hasattr(l, "logits"):
                    l.logits.assign(rng.normal(size=l.logits.shape).astype("float32"))
        ref = keras.ops.convert_to_numpy(model(x, training=False))
        probs, ws = forward(model, x)
        diff = float(np.abs(probs - ref).max())
        check(f"{label}: forward がモデルの出力と一致", diff < 1e-5, f"(最大差 {diff:.2e})")
        C = [float(np.abs(cls_concentration(w, j)).max()) for w in ws]
        if layers:
            check("位置注意: 集中度 C が0", max(C) < 1e-6, f"(|C| 最大 {max(C):.2e})")
        changed = []
        for name, (layer, queries) in ABLATIONS.items():
            p2, _ = forward(model, x, override=mean_ablation(layer, queries))
            changed.append(float(np.abs(p2 - probs).max()))
        if layers:
            check("位置注意: 平均の注意への差し替えで出力が変わらない", max(changed) < 1e-5,
                  f"(最大差 {max(changed):.2e})")
        else:
            check("通常の注意: 差し替えで出力が変わる", min(changed) > 1e-6,
                  f"(M2/M1p/M1c の最大差 {[f'{c:.1e}' for c in changed]})")


def check_ablate_script(row):
    """保存した重みを ablate_C8.py が読み，差し替え無しの正解率が記録の試験正解率と一致する．"""
    from ablate_C8 import ablate
    o = ablate(row)
    check("ablate_C8: 差し替え無しの試験正解率が記録と一致",
          abs(o["acc_none"] - o["test_accuracy_final"]) < 1e-6,
          f"({o['acc_none']:.4f} / {o['test_accuracy_final']:.4f})")


def main():
    print("1. 記録の有無で学習が変わらないか（2エポック × 2）")
    row = train_twice()
    print("2〜4. forward・集中度・差し替え")
    check_forward_and_ablation()
    print("5. 差し替えの評価スクリプト")
    check_ablate_script(row)
    print("通った" if not FAILED else f"落ちた: {FAILED}")
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    main()
