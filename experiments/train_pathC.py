#!/usr/bin/env python3
"""
経路C: Transformer を1から学習させる（実験C1 の実行器）．

引き継いだ `experiments/train_baseline.py` は測定値を壊す欠陥を4つ持っており，
そのまま経路C に使えない（docs/experiment_index.md の実験C1 を参照）．

| # | 旧実装の欠陥 | 本実装 |
|---|---|---|
| 1 | `Models.list_models()` がモデルを1度だけ構築し，関数ループ内で `fit` を呼び続ける → **前の条件の重みが残る** | 1 run ごとに新規構築 |
| 2 | 生成器の `seed` 既定値が 42 固定 → **鍵1本・引き1通り** | run ごとに独立な seed |
| 3 | メタデータが最終エポックのみ → 小川ら（各run の最大）と揃わない | 最大・最終・全履歴 |
| 4 | `except Exception: continue` → 失敗が静かに流れる | 捕まえない |

さらに2つ足している．

- **試験集合を分ける**（訓練:検証:試験 = 8:1:1）．「検証最大」は検証集合で選んだ
  値なので汎化性能として読めない．最大のエポックでの試験正解率も記録する．
- **鍵ごとの基準線**（同じ鍵での最頻値予測器の正解率）．偶然水準 0.1 と比べる
  設計は実験2で否定されている．

使い方:

    python3 experiments/train_pathC.py --algorithm func_22 --datasize 10000 --runs 3
    HCP_DRY_RUN=1 python3 experiments/train_pathC.py --algorithm func_22   # 疎通確認

本モジュールは GPU を掴まない（TensorFlow が CUDA を見つけられない環境のため
CPU で動く）．経路A・B の GPU 実験と並行して回せる．
"""
import argparse
import json
import os
import sys
import time
from datetime import datetime

import numpy as np

REPO_ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, os.path.join(REPO_ROOT, "src"))

from hcp.algorithms import get_algorithm  # noqa: E402

DRY_RUN = os.environ.get("HCP_DRY_RUN") == "1"
_INIT_SEED_ORIGIN = 700  # init_index の原点（--init_seed_base の既定値）


def make_dataset(algorithm, datasize: int, seed: int, tile: int = 1, balanced: bool = False,
                 digit_perm=None):
    """鍵とチャレンジを seed から独立に引く．

    小川らも「$\\sigma$ は実行ごとに独立生成」としている（多対一写像であり
    全単射ではない）．旧実装は seed=42 固定で，鍵が1本しか出てこなかった．

    **この seed は鍵の seed であり，重みの初期化とは分けてある**（2026-09-27）．
    分ける前は離陸した run の seed が2つに偏っており，「この鍵が易しい」のか
    「この初期値が当たり」なのかを切り分けられなかった（実験5b・7 と同じ穴）．
    """
    rng = np.random.default_rng(seed)
    if balanced and tile > 1:
        raise ValueError("balanced と tile は同時に指定できない")
    if balanced:
        # そろえた鍵（実験C5）: 0〜9 を key_size/10 個ずつ並べ，seed で位置を並べ替える。
        # 数字の分布が厳密に一様になり，k2+1 個未満の位置と答えが無相関になる
        if algorithm.key_size % 10:
            raise ValueError(f"key_size {algorithm.key_size} は 10 で割り切れない")
        key = rng.permutation(np.repeat(np.arange(10), algorithm.key_size // 10)).tolist()
    elif tile > 1:
        # 双子の鍵（実験C3）: 長さ key_size/tile の鍵を tile 回並べる。最初に引く数が
        # 同じなので，同じ seed の N=key_size/tile の鍵と数字の並びが完全に一致する
        if algorithm.key_size % tile:
            raise ValueError(f"key_size {algorithm.key_size} は tile {tile} で割り切れない")
        key = np.tile(rng.integers(0, 10, algorithm.key_size // tile), tile).tolist()
    else:
        key = rng.integers(0, 10, algorithm.key_size).tolist()
    if digit_perm is not None:
        # 数字の付け替え（実験C6）: 鍵の数字 d を digit_perm[d] に置き換える。どの位置どうしが
        # 同じ数字かとヒストグラムの形は変わらない。乱数は消費しないので，チャレンジは元の鍵と同じになる
        key = [int(digit_perm[d]) for d in key]
    n_values = algorithm.challenge_domain()
    challenges = rng.integers(0, n_values, (datasize, algorithm.challenge_len))
    z = np.array(
        [algorithm.compute([int(v) for v in ch], key) for ch in challenges],
        dtype=np.int64,
    )
    return challenges, z, key


def split_8_1_1(x, y, seed: int):
    rng = np.random.default_rng(seed + 1)
    idx = rng.permutation(len(x))
    n_val = n_test = len(x) // 10
    test, val, train = idx[:n_test], idx[n_test:n_test + n_val], idx[n_test + n_val:]
    return (x[train], y[train]), (x[val], y[val]), (x[test], y[test])


def majority_baseline(y_train, y_eval) -> float:
    """鍵ごとの基準線: 訓練集合の最頻値を常に答える予測器の正解率．

    偶然水準 0.1 ではなくこれと比べる（実験2）．鍵の数字ヒストグラムが偏って
    いると偶然水準より高くなるため，0.1 と比べると「学習した」と誤判定する．
    """
    most = np.bincount(y_train, minlength=10).argmax()
    return float((y_eval == most).mean())


class _KeepBestWeights:
    """検証正解率が最良だったエポックの重みを覚えておく．

    Keras の `restore_best_weights` は EarlyStopping に付いているが，打ち切りは
    したくない（予算を run ごとに変えると測定値に混ざる）．重みだけ保持する．
    """

    def __init__(self):
        self.best = -1.0
        self.best_weights = None
        self.model = None

    def set_model(self, model):
        self.model = model

    def set_params(self, params):
        pass

    def on_epoch_end(self, epoch, logs=None):
        acc = (logs or {}).get("val_accuracy")
        if acc is not None and acc > self.best:
            self.best = acc
            self.best_weights = self.model.get_weights()

    def __getattr__(self, name):
        # 上で定義していないコールバックメソッドは何もしない
        if name.startswith("on_") or name in ("_implements_train_batch_hooks",):
            return lambda *a, **k: False if name.startswith("_implements") else None
        raise AttributeError(name)


# 実験C8: --attention の値 → 位置注意に替える層（0始まり）と，記録に残すモデル名
_ATTENTION = {
    "content": ((), "transformer"),
    "positional": ((0, 1), "transformer_pos"),
    "positional_l1": ((0,), "transformer_pos_l1"),
    "positional_l2": ((1,), "transformer_pos_l2"),
}


# 実験C9: --arm の値 → 位置注意モデル（--attention positional）から外すもの（embed_transformer の引数）
_ARMS = {
    "d1_noln": {"layer_norm": False},
    "d2_sym3": {"symbol_dim": 3},
    "d3_flatten": {"readout": "flatten"},
    "d4_local": {"readout": "flatten", "local_window": 1},
}


def _model_name(args) -> str:
    if args.model == "cnn":
        return "cnn"
    name = _ATTENTION[args.attention][1]
    return f"{name}_{args.arm.split('_')[0]}" if args.arm else name


class _ProbeAttention(_KeepBestWeights):
    """毎エポックの終わりに注意を測る（実験C8）．学習の乱数に触れない．

    検証データの先頭500件を `attention_probe.forward` で流す（`predict` は使わない）。
    $f_{2,2}$ 系の関数のときだけ CLS→j の集中度を測る（j が定義できるため）。
    """

    def __init__(self, x, key, with_pointer: bool):
        super().__init__()
        self.x = x
        self.j = None
        if with_pointer:
            from baseline_ml.attention_probe import pointer_j
            self.j = pointer_j(x, key)
        self.records = []

    def on_epoch_end(self, epoch, logs=None):
        from baseline_ml.attention_probe import cls_concentration, forward, index_mass
        _, ws = forward(self.model, self.x)
        rec = {"index_mass": [index_mass(w).round(5).tolist() for w in ws]}
        if self.j is not None:
            rec["C"] = [cls_concentration(w, self.j).round(5).tolist() for w in ws]
        self.records.append(rec)


def one_run(args, algorithm, run_index: int) -> dict:
    """1 run ＝ 1つの鍵 × 1つの初期値．

    `--runs R` は「鍵 `--n_keys` 本 × 初期値 R/n_keys 通り」に展開する．
    離陸率だけでなく，ばらつきのどれだけが鍵由来でどれだけが初期化由来かを
    分解できる（実験7 は「離陸したか」までしか言えなかった）．
    """
    import keras

    from baseline_ml.models import Models

    key_index = run_index % args.n_keys
    key_seed = (args.key_seeds_parsed[key_index] if args.key_seeds_parsed
                else args.key_seed_base + key_index)
    init_seed = args.init_seed_base + run_index // args.n_keys
    # init_index は「初期値の通し番号」。--init_seed_base をずらして分割起動すると
    # run_index // n_keys は各プロセス内で 0 に戻るため，seed から引く
    # （2026-09-28 修正。分解の集計が全ブロックを1列に潰していた）。
    init_index = init_seed - _INIT_SEED_ORIGIN

    x, y, key = make_dataset(algorithm, args.datasize, key_seed, args.tile_key, args.balanced_key,
                             args.digit_perm_parsed)
    (xtr, ytr), (xva, yva), (xte, yte) = split_8_1_1(x, y, key_seed)

    # 鍵とデータを引き終えてから初期化の seed を置く（順序を変えると
    # 初期値が鍵に依存してしまう）
    keras.utils.set_random_seed(init_seed)

    steps_per_epoch = -(-len(xtr) // args.batch_size)  # ceil
    warmup_steps = round(args.warmup_epochs * steps_per_epoch)
    if args.model == "cnn":
        # 小川らの埋め込み＋CNN（実験C7）。学習率は原典どおり Adam の既定（1e-3）で，
        # 構成の引数（d_model など）は使わない
        model = Models.embed_cnn(n_images=algorithm.challenge_domain(), summary=False)
    else:
        positional_layers, _ = _ATTENTION[args.attention]
        arm = {k: v for k, v in _ARMS.get(args.arm, {}).items() if k != "readout"}
        model = Models.embed_transformer(          # 欠陥1: run ごとに新規構築
            n_images=algorithm.challenge_domain(),
            d_model=args.d_model,
            num_heads=args.num_heads,
            num_layers=args.num_layers,
            ff_dim=args.ff_dim,
            readout=args.readout,
            learning_rate=args.learning_rate,
            warmup_steps=warmup_steps,
            **({"positional_layers": positional_layers} if positional_layers else {}),
            **arm,    # 実験C9。readout は main で args.readout に反映済み
        )
    n_params = int(model.count_params())

    to_cat = keras.utils.to_categorical
    keep_best = _KeepBestWeights()
    callbacks = [keep_best]
    probe = None
    if args.probe_attention:
        # 実験C8。主モデルを作ったあとに作り，乱数に触れない
        probe = _ProbeAttention(xva[:500], key, algorithm.name.startswith("func_22"))
        callbacks.append(probe)
    start = time.time()
    hist = model.fit(
        xtr, to_cat(ytr, 10),
        batch_size=args.batch_size,
        epochs=args.epochs,
        verbose=2 if args.verbose else 0,
        validation_data=(xva, to_cat(yva, 10)),
        callbacks=callbacks,
    ).history
    elapsed = time.time() - start

    val_acc = hist["val_accuracy"]
    best_epoch = int(np.argmax(val_acc))

    # 検証最良エポックの重みで試験集合を測る（2026-09-27 に修正）．
    # それまでは最終エポックの重みで測っており，離陸後に劣化した run で
    # 試験正解率を過小評価していた．最終重みでの値も残して差を見る．
    test_acc_last = float(model.evaluate(xte, to_cat(yte, 10), verbose=0)[1])
    if keep_best.best_weights is not None:
        model.set_weights(keep_best.best_weights)
    test_acc_final = float(model.evaluate(xte, to_cat(yte, 10), verbose=0)[1])

    extra = {}
    if args.model == "transformer" and (args.attention != "content" or args.probe_attention):
        # 実験C8。既定の経路では何も足さない（既存の集計の行と同じ形のまま）
        from baseline_ml.attention_probe import positional_entropy, positional_entropy_rows
        extra["attention"] = args.attention
        extra["positional_entropy"] = positional_entropy(model)   # 最良の重みで
        if args.arm:
            # 実験C9。腕と，embed_transformer に渡した引数をすべて残す
            extra["arm"] = args.arm
            extra["layer_norm"] = _ARMS[args.arm].get("layer_norm", True)
            extra["symbol_dim"] = _ARMS[args.arm].get("symbol_dim")
            extra["local_window"] = _ARMS[args.arm].get("local_window")
            extra["positional_entropy_rows"] = positional_entropy_rows(model)
        if probe is not None:
            extra["probe"] = probe.records
        if args.save_weights:
            wdir = os.path.join(REPO_ROOT, "results", "path_c", args.experiment, "weights")
            os.makedirs(wdir, exist_ok=True)
            wpath = os.path.join(
                wdir, f"{_model_name(args)}_{algorithm.name}_k{key_seed}_i{init_seed}.weights.h5")
            model.save_weights(wpath)                     # 最良の重み（上で戻した）
            extra["weights_path"] = os.path.relpath(wpath, REPO_ROOT)

    model_name = _model_name(args)
    return {
        "algorithm": algorithm.name,
        "model": model_name,
        "run_index": run_index,
        "key_seed": key_seed,
        "init_seed": init_seed,
        "key_index": key_index,
        "init_index": init_index,
        "n_images": algorithm.challenge_domain(),
        "key": key,
        "tile_key": args.tile_key,
        "balanced_key": args.balanced_key,
        "digit_perm": args.digit_perm,
        "datasize": args.datasize,
        "epochs": args.epochs,
        "batch_size": args.batch_size,
        "d_model": args.d_model,
        "num_heads": args.num_heads,
        "num_layers": args.num_layers,
        "ff_dim": args.ff_dim,
        "readout": args.readout,
        "learning_rate": args.learning_rate,
        "warmup_epochs": args.warmup_epochs,
        "warmup_steps": warmup_steps,
        "n_params": n_params,
        "elapsed_seconds": round(elapsed, 1),
        # 欠陥3: 最大・最終・全履歴のすべてを残す
        "val_accuracy_max": float(max(val_acc)),
        "val_accuracy_final": float(val_acc[-1]),
        "best_epoch": best_epoch,
        "train_accuracy_max": float(max(hist["accuracy"])),
        "train_accuracy_final": float(hist["accuracy"][-1]),
        "test_accuracy_final": test_acc_final,
        "test_accuracy_last_epoch": test_acc_last,
        # 鍵ごとの基準線
        "baseline_majority_val": majority_baseline(ytr, yva),
        "baseline_majority_test": majority_baseline(ytr, yte),
        "history": {k: [float(v) for v in vs] for k, vs in hist.items()},
        **extra,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--algorithm", nargs="+", required=True)
    ap.add_argument("--datasize", type=int, default=10000)
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--batch_size", type=int, default=64)
    ap.add_argument("--runs", type=int, default=3, help="反復数（1条件1run にしない）")
    ap.add_argument("--key_seed_base", type=int, default=20260927)
    ap.add_argument("--init_seed_base", type=int, default=700)
    ap.add_argument("--n_keys", type=int, default=5,
                    help="鍵の本数．--runs はこれで割って初期値の通り数になる")
    ap.add_argument("--key_seeds", type=str, default=None,
                    help="鍵seedを明示的に指定（コンマ区切り）。基準線を揃えて選んだ"
                         "鍵など，連番にならない鍵集合を使うとき（実験C2.1）。"
                         "指定時は --n_keys・--key_seed_base を上書きする")
    ap.add_argument("--tile_key", type=int, default=1,
                    help="鍵を key_size/tile_key 桁で引き，tile_key 回並べる（実験C3 の双子の鍵）。"
                         "数字の分布が N=key_size/tile_key の同じ seed の鍵と厳密に一致する")
    ap.add_argument("--balanced_key", action="store_true",
                    help="0〜9 を同じ個数ずつ持つ鍵を seed で並べ替えて作る（実験C5 のそろえた鍵）。"
                         "key_size は 10 の倍数に限る")
    ap.add_argument("--digit_perm", type=str, default=None,
                    help="生成した鍵の数字 d を digit_perm[d] に付け替える（実験C6）。"
                         "0〜9 の並べ替えを10桁の文字列で渡す（例: 3012456789）")
    ap.add_argument("--model", default="transformer", choices=("transformer", "cnn"),
                    help="cnn は小川らの埋め込み＋CNN（実験C7）。--d_model から --warmup_epochs までは"
                         "使わない（学習率も Adam の既定 1e-3 で固定）")
    ap.add_argument("--d_model", type=int, default=64)
    ap.add_argument("--num_heads", type=int, default=4)
    ap.add_argument("--num_layers", type=int, default=2)
    ap.add_argument("--ff_dim", type=int, default=128)
    ap.add_argument("--readout", default="mean", choices=("flatten", "mean", "cls"))
    ap.add_argument("--learning_rate", type=float, default=1e-3)
    ap.add_argument("--warmup_epochs", type=float, default=0.0,
                    help="線形warmupに使うエポック数（0ならwarmupなし，既定の定数学習率）。"
                         "post-LN構成でd_modelを大きくすると崩壊する現象の検証用")
    ap.add_argument("--attention", default="content", choices=tuple(_ATTENTION),
                    help="実験C8。positional は2層とも，positional_l1/_l2 はその層だけ，注意を入力の"
                         "内容に依らない位置だけの重みに替える。記録のモデル名は transformer_pos など")
    ap.add_argument("--probe_attention", action="store_true",
                    help="実験C8。毎エポック検証の先頭500件で注意を測って記録する（学習の乱数に触れない）")
    ap.add_argument("--save_weights", action="store_true",
                    help="実験C8。最良の重みを results/path_c/<experiment>/weights/ に保存する")
    ap.add_argument("--arm", default=None, choices=tuple(_ARMS),
                    help="実験C9。位置注意モデル（--attention positional --readout cls）から1つ外す。"
                         "d1_noln 層正規化，d2_sym3 記号の埋め込みを3次元，d3_flatten 読み出しを平坦化，"
                         "d4_local 平坦化に加えて前後1つだけを混ぜる。記録のモデル名は transformer_pos_d1 など")
    ap.add_argument("--experiment", default="C1pre0", help="results/ の仕分け用ラベル")
    ap.add_argument("--verbose", action="store_true")
    args = ap.parse_args()
    if args.model == "cnn" and (args.learning_rate != 1e-3 or args.warmup_epochs):
        ap.error("--model cnn は学習率 1e-3・warmup なしで固定（小川らの原典どおり）")
    if (args.attention != "content" or args.probe_attention or args.save_weights) and \
            (args.model != "transformer" or args.readout != "cls"):
        ap.error("--attention・--probe_attention・--save_weights は transformer の readout=cls だけ（実験C8）")
    if args.arm:
        if args.attention != "positional":
            ap.error("--arm は --attention positional のときだけ（実験C9）")
        if args.probe_attention:
            ap.error("--arm と --probe_attention は併用しない（位置注意だけなので集中度は0。"
                     "記録の処理は CLS 読み出しの構成を前提にしている）")
        # 記録の readout には実際の読み出しを書く
        args.readout = _ARMS[args.arm].get("readout", args.readout)

    args.digit_perm_parsed = None
    if args.digit_perm is not None:
        if sorted(args.digit_perm) != list("0123456789"):
            ap.error(f"--digit_perm は 0〜9 の並べ替えでなければならない: {args.digit_perm}")
        args.digit_perm_parsed = [int(c) for c in args.digit_perm]
    if args.key_seeds:
        args.key_seeds_parsed = [int(s) for s in args.key_seeds.split(",")]
        args.n_keys = len(args.key_seeds_parsed)
    else:
        args.key_seeds_parsed = None

    algorithms = [get_algorithm(name) for name in args.algorithm]
    out_dir = os.path.join(REPO_ROOT, "results", "path_c", args.experiment)

    print(f"条件: {len(algorithms)} 関数 × {args.runs} run = "
          f"{len(algorithms) * args.runs} run")
    print(f"  モデル: {args.model}" + (f"（注意: {args.attention}）" if args.model == "transformer" else "")
          + (f"（腕: {args.arm}，読み出し: {args.readout}）" if args.arm else ""))
    for a in algorithms:
        print(f"  {a.name}: 鍵{a.key_size}マス, 値域 0〜{a.challenge_domain() - 1}")
    if DRY_RUN:
        print("HCP_DRY_RUN=1 のため学習はしない")
        return

    os.makedirs(out_dir, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    # プロセス番号を入れる（実験C8 のレビューで修正）。並列に起動した複数のプロセスが
    # 同じ秒に始まると同じファイルに追記し，長い行が混ざって壊れうるため
    path = os.path.join(out_dir, f"runs_{stamp}_{os.getpid()}.jsonl")
    rows = []
    for algorithm in algorithms:
        for i in range(args.runs):
            row = one_run(args, algorithm, i)      # 欠陥4: 例外は捕まえない
            rows.append(row)
            with open(path, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
            print(f"  {row['algorithm']:18s} run{i} "
                  f"検証最大 {row['val_accuracy_max']:.4f} "
                  f"最終 {row['val_accuracy_final']:.4f} "
                  f"試験 {row['test_accuracy_final']:.4f} "
                  f"基準線 {row['baseline_majority_test']:.4f} "
                  f"訓練最大 {row['train_accuracy_max']:.4f} "
                  f"({row['elapsed_seconds']:.0f}s)", flush=True)

    print(f"\n{'関数':20s} {'検証最大(平均±sd)':>22s} {'試験最終':>18s} {'基準線':>8s}")
    for a in algorithms:
        v = np.array([r["val_accuracy_max"] for r in rows if r["algorithm"] == a.name])
        t = np.array([r["test_accuracy_final"] for r in rows if r["algorithm"] == a.name])
        b = np.array([r["baseline_majority_test"] for r in rows if r["algorithm"] == a.name])
        print(f"{a.name:20s} {v.mean():.4f}±{v.std(ddof=1) if len(v) > 1 else 0:.4f}"
              f"  最大{v.max():.4f}   {t.mean():.4f}±{t.std(ddof=1) if len(t) > 1 else 0:.4f}"
              f"   {b.mean():.4f}")
    print(f"\n保存: {path}")


if __name__ == "__main__":
    main()
