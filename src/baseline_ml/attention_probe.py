"""実験C8: 学習済みの `embed_transformer`（`readout="cls"`）の注意を取り出し・差し替える．

学習のグラフには手を入れない。学習済みのモデルの層を順に呼び直す
`forward` を持ち，各層の注意の重みを返し，必要なら重みを差し替えて出力を計算する。

- 乱数に触れない（`training=False`，dropout なし，`predict` を使わない）。
  学習中のコールバックから呼んでも，学習の乱数の消費を変えない
- 「差し替え無し」も同じ `forward` で測る（Keras の `MultiHeadAttention` は
  `return_attention_scores` の有無で計算の経路が変わるため，比較の相手を
  同じ経路にそろえる）

位置の番号: CLS が先頭に入るので，元の入力の位置 p は配列の p+1 番目。
"""
from __future__ import annotations

import numpy as np
from keras import ops
from keras.layers import Dense, Embedding, LayerNormalization, MultiHeadAttention

from baseline_ml.models import PositionalAttention, PositionalEmbedding, PrependClsToken


def _layers(model):
    """`embed_transformer`（cls 読み出し）の層を役割ごとに取り出す．"""
    layers = model.layers
    embed = next(l for l in layers if isinstance(l, Embedding))
    cls = next(l for l in layers if isinstance(l, PrependClsToken))
    pos = next(l for l in layers if isinstance(l, PositionalEmbedding))
    attns = [l for l in layers if isinstance(l, (MultiHeadAttention, PositionalAttention))]
    norms = [l for l in layers if isinstance(l, LayerNormalization)]
    denses = [l for l in layers if isinstance(l, Dense)]
    n = len(attns)
    if len(norms) != 2 * n or len(denses) != 2 * n + 2:
        raise ValueError("embed_transformer（readout=cls）の構成ではない")
    blocks = [
        dict(attn=attns[i], ln1=norms[2 * i], ff1=denses[2 * i], ff2=denses[2 * i + 1],
             ln2=norms[2 * i + 1])
        for i in range(n)
    ]
    return embed, cls, pos, blocks, denses[2 * n], denses[2 * n + 1]


def forward(model, x, override=None):
    """層を順に呼び直して出力を計算する．

    override(layer_index, weights) -> weights を渡すと，その層の注意の重み
    （numpy，形 (batch, heads, query, key)）を差し替える。

    戻り値: (確率 (batch, 10) の numpy, 各層の注意の重みのリスト)
    """
    embed, cls, pos, blocks, head1, head2 = _layers(model)
    h = pos(cls(embed(x)))
    weights_per_layer = []
    for i, blk in enumerate(blocks):
        attn = blk["attn"]
        if isinstance(attn, MultiHeadAttention):
            _, w = attn(h, h, return_attention_scores=True, training=False)
            v = attn._value_dense(h)                       # (b, k, h, d)
        else:
            w0 = attn.attention_weights()                  # (h, q, k)
            batch = ops.shape(h)[0]
            w = ops.broadcast_to(w0[None], (batch,) + tuple(w0.shape))
            v = attn.project_value(h)
        w = ops.convert_to_numpy(w)
        if override is not None:
            w = override(i, w)
        weights_per_layer.append(w)
        wt = ops.convert_to_tensor(w)
        if isinstance(attn, MultiHeadAttention):
            out = attn._output_dense(ops.einsum("bhqk,bkhd->bqhd", wt, v))
        else:
            out = attn.combine(wt, v)
        h = blk["ln1"](h + out)
        h = blk["ln2"](h + blk["ff2"](blk["ff1"](h)))
    probs = head2(head1(h[:, 0, :]))
    return ops.convert_to_numpy(probs), weights_per_layer


def pointer_j(x, key):
    """$f_{2,2}$ の参照先 j = (σ(x10) + σ(x11)) mod 10（元の位置，0〜9）．"""
    key = np.asarray(key)
    return (key[x[:, 10]] + key[x[:, 11]]) % 10


def cls_concentration(w, j):
    """CLS→j の集中度 C_h（入れ替えの基準線を引いたもの。乱数を使わない閉じた形）．

    w: (batch, heads, query, key)，j: (batch,) 元の位置 0〜9。
    C_h = mean_n [ a_h(x_n)[CLS→j_n] − abar_h[j_n] ]，abar_h[k] は CLS→k の標本平均。
    内容に依らない注意では（機械精度で）0 になる。
    """
    row = w[:, :, 0, 1:11]                                # (b, h, 10) CLS→元の位置0〜9
    abar = row.mean(axis=0)                                # (h, 10)
    n = np.arange(len(j))
    a_j = row[n, :, j]                                     # (b, h)
    return (a_j - abar[:, j].T).mean(axis=0)               # (h,)


def index_mass(w):
    """位置0〜9 のクエリから位置10・11 への重みの和の平均（ヘッドごと）．"""
    return w[:, :, 1:11, 11:13].sum(axis=-1).mean(axis=(0, 2))


def _attention_layers(model):
    """注意の層（通常・位置注意）を作成順に．`_layers` と違い構成を決め打ちしない（実験C9）．"""
    return [l for l in model.layers if isinstance(l, (MultiHeadAttention, PositionalAttention))]


def positional_entropy_rows(model):
    """位置注意の層ごと・ヘッドごと・行（クエリ）ごとのエントロピー（実験C9）．

    帯のマスクの外は重みがちょうど0 なので寄与しない。有効な行の選び出しや，帯の中の要素数
    $K_q$ による正規化は集計側で行う。通常の注意の層は None。
    """
    out = []
    for attn in _attention_layers(model):
        if isinstance(attn, PositionalAttention):
            p = ops.convert_to_numpy(attn.attention_weights())
            out.append((-(p * np.log(p + 1e-12)).sum(-1)).round(6).tolist())
        else:
            out.append(None)
    return out


def positional_entropy(model):
    """位置注意の層ごと・ヘッドごとの，行のエントロピーの平均（一様なら log 長さ）．

    実験C9 で `_layers`（CLS 読み出しの構成を決め打ちで検査する）を通さない形に直した。
    CLS 読み出しのモデルでは従来と同じ値を返す。
    """
    out = []
    for attn in _attention_layers(model):
        if isinstance(attn, PositionalAttention):
            p = ops.convert_to_numpy(attn.attention_weights())
            out.append((-(p * np.log(p + 1e-12)).sum(-1)).mean(-1).tolist())
        else:
            out.append(None)
    return out


def mean_ablation(layer_index, queries):
    """指定した層・クエリの行を，標本の軸だけで平均した重みに差し替える override．

    ヘッドとクエリの位置は分けたまま平均する。queries は配列の番号（CLS=0，元の位置 p は p+1）。
    """
    def override(i, w):
        if i != layer_index:
            return w
        w = w.copy()
        w[:, :, queries, :] = w[:, :, queries, :].mean(axis=0, keepdims=True)
        return w
    return override


ABLATIONS = {
    "M2": (1, [0]),                    # 2層目の CLS
    "M1p": (0, list(range(1, 11))),    # 1層目の元の位置0〜9
    "M1c": (0, [0]),                   # 1層目の CLS
}
