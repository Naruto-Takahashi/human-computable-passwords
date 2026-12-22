#!/usr/bin/env python3
"""実験C9 の段A0: 回す前に実装を確かめる（十数分。研究室 PC で。GPU は使わない）．

1. 既定の経路が C8 と同じ: `--arm` を付けない位置注意と通常の Transformer を2エポック回し，
   研究室 PC に保存済みの C8 の記録（B1・A1 の鍵 20260927・初期値700）の先頭2エポックと
   履歴がビット単位で一致する
2. 各腕を1エポック・少ないデータで `train_pathC.py` から JSONL の書き出しまで通す
3. 構成: D1 に層正規化が無い，D2 の射影後の初期の標準偏差が B1 の埋め込みの ±10% 以内
   （初期値 700〜704 の平均），D3・D4 に CLS が無い，D4 の帯の外の重みが 1e-6 未満
4. 各腕で，1エポック学習したあとの2層目の出力が位置ごとに異なる（1つのベクトルにつぶれていない）
5. `analyze_C9.py` の判定を人工のデータで確かめる

すべて通れば終了コード0。1つでも落ちれば1。
"""
import json
import os
import subprocess
import sys

import numpy as np

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))
sys.path.insert(0, os.path.join(REPO_ROOT, "experiments"))

FAILED = []
ENV = dict(os.environ, OMP_NUM_THREADS="2", TF_NUM_INTRAOP_THREADS="2", TF_NUM_INTEROP_THREADS="1")
COMMON = ["--readout", "cls", "--d_model", "32", "--num_layers", "2", "--runs", "1",
          "--init_seed_base", "700", "--key_seeds", "20260927"]


def check(name, ok, detail=""):
    print(f"  [{'OK' if ok else 'NG'}] {name} {detail}", flush=True)
    if not ok:
        FAILED.append(name)


def train(exp, extra, algorithm="func_22", datasize="50000", epochs="2"):
    """train_pathC.py を別プロセスで回し，書き出された最後の行を返す．"""
    out_dir = os.path.join(REPO_ROOT, "results", "path_c", exp)
    before = set(os.listdir(out_dir)) if os.path.isdir(out_dir) else set()
    cmd = [sys.executable, os.path.join(REPO_ROOT, "experiments", "train_pathC.py"),
           "--algorithm", algorithm, "--datasize", datasize, "--epochs", epochs,
           "--experiment", exp] + COMMON + extra
    subprocess.run(cmd, check=True, env=ENV, stdout=subprocess.DEVNULL)
    new = sorted(set(os.listdir(out_dir)) - before)
    rows = [json.loads(l) for f in new if f.endswith(".jsonl")
            for l in open(os.path.join(out_dir, f), encoding="utf-8")]
    return rows[-1]


def check_default_path():
    from analyze_C8 import load
    refs = {
        "transformer_pos": ([r for r in load("C8b") if r["model"] == "transformer_pos"], ["--attention", "positional"]),
        "transformer": ([r for r in load("C8a") if r["model"] == "transformer"], []),
    }
    for model, (rows, extra) in refs.items():
        ref = next((r for r in rows if r["algorithm"] == "func_22" and r["key_seed"] == 20260927
                    and r["init_seed"] == 700), None)
        if ref is None:
            check(f"{model}: C8 の記録がある", False, "（results/path_c/C8a・C8b を確かめる）")
            continue
        row = train(f"C9a0_{model}", extra)
        same = all(row["history"][k] == ref["history"][k][:2] for k in row["history"])
        check(f"{model}: 2エポックの履歴が C8 の記録の先頭2エポックとビット単位で一致", same,
              f"(検証 {row['history']['val_accuracy']} / {ref['history']['val_accuracy'][:2]})")
        check(f"{model}: 記録のモデル名と鍵が従来どおり", row["model"] == model and "arm" not in row)


def check_arms_end_to_end():
    expect = {"d1_noln": ("cls", 15), "d2_sym3": ("cls", 15), "d3_flatten": ("flatten", 14), "d4_local": ("flatten", 14)}
    for arm, (readout, length) in expect.items():
        row = train(f"C9a0_{arm}", ["--attention", "positional", "--arm", arm],
                    algorithm="func_pow", datasize="2000", epochs="1")
        rows_ent = np.array(row["positional_entropy_rows"])
        ok = (row["model"] == f"transformer_pos_{arm.split('_')[0]}" and row["readout"] == readout
              and row["arm"] == arm and rows_ent.shape == (2, 4, length))
        check(f"{arm}: JSONL まで通り，モデル名・読み出し・行ごとのエントロピーの形が正しい", ok,
              f"({row['model']}, {row['readout']}, {rows_ent.shape})")
        if arm == "d4_local":
            check("d4_local: 行ごとのエントロピーが log 3 以下（帯の外に重みが無い）",
                  float(rows_ent.max()) <= np.log(3) + 1e-5, f"(最大 {rows_ent.max():.4f})")
    r = subprocess.run([sys.executable, os.path.join(REPO_ROOT, "experiments", "train_pathC.py"),
                        "--attention", "positional", "--arm", "d1_noln", "--probe_attention",
                        "--algorithm", "func_pow", "--experiment", "C9a0_x"] + COMMON,
                       env=dict(ENV, HCP_DRY_RUN="1"), capture_output=True)
    check("--arm と --probe_attention の併用は引数の段階でエラー", r.returncode != 0)


def build(arm, seed=700):
    import keras
    from baseline_ml.models import Models
    from train_pathC import _ARMS
    a = dict(_ARMS.get(arm, {}))
    readout = a.pop("readout", "cls")
    keras.utils.set_random_seed(seed)
    return Models.embed_transformer(n_images=26, d_model=32, num_layers=2, readout=readout,
                                    positional_layers=(0, 1), **a)


def check_structure():
    import keras
    from keras.layers import Embedding, LayerNormalization
    from baseline_ml.models import PositionalAttention, PrependClsToken

    m = build("d1_noln")
    check("D1 に層正規化が無い", not any(isinstance(l, LayerNormalization) for l in m.layers))

    ratios = []
    for seed in range(700, 705):
        base = build(None, seed)
        e32 = next(l for l in base.layers if isinstance(l, Embedding)).get_weights()[0]
        d2 = build("d2_sym3", seed)
        e3 = next(l for l in d2.layers if isinstance(l, Embedding)).get_weights()[0]
        w = d2.get_layer("symbol_projection").get_weights()[0]
        ratios.append(float((e3 @ w).std() / e32.std()))
    check("D2 の射影後の初期の標準偏差が B1 の埋め込みの ±10% 以内（5通りの平均）",
          abs(np.mean(ratios) - 1) < 0.10, f"(比 {np.round(ratios, 3).tolist()}，平均 {np.mean(ratios):.3f})")

    for arm in ("d3_flatten", "d4_local"):
        m = build(arm)
        check(f"{arm} に CLS が無い", not any(isinstance(l, PrependClsToken) for l in m.layers))

    m = build("d4_local")
    rng = np.random.default_rng(0)
    worst = 0.0
    idx = np.arange(14)
    outside = np.abs(idx[:, None] - idx[None, :]) > 1
    for l in m.layers:
        if isinstance(l, PositionalAttention):
            l.logits.assign(rng.normal(scale=3.0, size=l.logits.shape).astype("float32"))
            w = keras.ops.convert_to_numpy(l.attention_weights())
            worst = max(worst, float(w[:, outside].max()))
    check("D4 の帯の外の重みが 1e-6 未満（ロジットを乱数で動かしても）", worst < 1e-6, f"(最大 {worst:.2e})")


def check_no_collapse():
    import keras
    from baseline_ml.models import PrependClsToken  # noqa: F401
    from hcp.algorithms import get_algorithm
    from train_pathC import make_dataset

    x, y, _ = make_dataset(get_algorithm("func_22"), 2000, 20260927)
    for arm in (None, "d1_noln", "d2_sym3", "d3_flatten", "d4_local"):
        m = build(arm)
        m.fit(x, keras.utils.to_categorical(y, 10), batch_size=64, epochs=1, verbose=0)
        # 読み出しの直前（SliceFirstToken か Flatten の入力）＝2層目の出力
        head = next(l for l in m.layers if type(l).__name__ in ("SliceFirstToken", "Flatten"))
        sub = keras.Model(m.inputs, head.input)
        h = keras.ops.convert_to_numpy(sub(x[:200], training=False))   # (n, length, d)
        spread = float(h.std(axis=1).mean() / (np.abs(h).mean() + 1e-12))
        check(f"{arm or 'B1'}: 2層目の出力が位置ごとに異なる", spread > 1e-3, f"(位置の間の広がり {spread:.3g})")


def check_analysis():
    from analyze_C9 import (HELPS, HOLD, NOT_REQUIRED, REQUIRED, UNDECIDABLE, gate_verdict, holm_fixed,
                            interpret, is_slow, judge_arm, sign_p)
    b1 = [4] * 20
    # m=4 で最も p の小さい腕は13本以下で要る，14本では要らない側に届かず保留
    for solved, m, want in ((13, 4, True), (14, 4, False), (15, 1, True), (16, 1, False)):
        arm = [4] * solved + [0] * (20 - solved)
        p, _, _ = sign_p(b1, arm)
        adj = holm_fixed({"x": p, **{f"o{i}": 1.0 for i in range(m - 1)}})["x"]
        check(f"判定: B1 20/20 に対し {solved} 本・m={m} で要る={want}", (adj < 0.05) == want, f"(Holm 後 p={adj:.4f})")
    arm = [4] * 16 + [0] * 4
    p, _, _ = sign_p(b1, arm)
    check("判定: 16本（差4）で有意でなければ保留", judge_arm(b1, arm, 30, 30, p * 1) == HOLD)
    arm = [4] * 18 + [0] * 2
    check("判定: 差2・S_k 同じ・離陸同じなら要らない", judge_arm(b1, arm, 30, 30, 0.5) == NOT_REQUIRED)
    check("判定: 差2 でも離陸が2倍を超えれば学びやすい", judge_arm(b1, arm, 30, 61, 0.5) == HELPS)
    arm = [1] * 20
    check("判定: 差0 でも S_k が有意に少なければ学びやすい", judge_arm(b1, arm, 30, 30, 1.0) == HELPS)
    d3 = [2] * 11 + [0] * 9
    d4 = [2] * 16 + [0] * 4
    check("判定: D4 が D3 より多く解いても（差が負）要らない側に落ちる",
          judge_arm(d3, d4, 40, 40, 1.0) in (NOT_REQUIRED, HELPS))
    check("判定: 要るで遅い腕なら注記が付く", judge_arm(b1, [0] * 20, 30, 101, 0.001, slow=True).startswith(REQUIRED + "（"))
    check("関門: D4 は D3 が落ちたら判断不能",
          gate_verdict({"d4": {"func_pow": 20, "narrowptr_k26_m1": 20}}, False)["d4"] is False)
    check("関門: D4 は narrowptr が落ちても h が通れば進む",
          gate_verdict({"d4": {"func_pow": 16, "narrowptr_k26_m1": 3}}, True)["d4"] is True)
    check("関門: D1 は narrowptr 17本で落ちる",
          gate_verdict({"d1": {"func_pow": 20, "narrowptr_k26_m1": 17}}, None)["d1"] is False)
    check("遅い腕: 2倍かつ差5以上", is_slow(2, 7) and not is_slow(2, 5) and not is_slow(11, 20))
    g = {"d1": True, "d2": True, "d3": True, "d4": True}
    check("解釈: どれも関門を通らなければ1行目", interpret({a: False for a in g}, {})[0] == 1)
    check("解釈: 要るが1つでもあれば2行目",
          interpret(g, {"d1": REQUIRED, "d2": HOLD, "d3": NOT_REQUIRED, "d4": UNDECIDABLE})[0] == 2)
    check("解釈: 要るが無く保留があれば3行目", interpret(g, {"d1": HOLD, "d2": NOT_REQUIRED, "d3": HELPS, "d4": NOT_REQUIRED})[0] == 3)
    r, und = interpret({**g, "d3": False, "d4": False}, {"d1": NOT_REQUIRED, "d2": HELPS})
    check("解釈: 残りがすべて要らないなら4行目で，判断不能の腕を並べる", r == 4 and und == ["d3", "d4"])


def main():
    print("1. 既定の経路が C8 と同じか（2エポック × 2）")
    check_default_path()
    print("2. 各腕を JSONL まで通す（1エポック × 4）")
    check_arms_end_to_end()
    print("3. 構成")
    check_structure()
    print("4. 全位置が1つのベクトルにつぶれていないか")
    check_no_collapse()
    print("5. 集計の判定")
    check_analysis()
    print("通った" if not FAILED else f"落ちた: {FAILED}")
    sys.exit(1 if FAILED else 0)


if __name__ == "__main__":
    main()
