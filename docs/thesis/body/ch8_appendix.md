```{=typst}
// ここから付録．章の番号を「付録A」，図・表・式の番号を「A.1」にする
#counter(heading).update(0)
#set heading(numbering: (..n) => {
  let p = n.pos()
  if p.len() == 1 { "付録" + numbering("A", p.at(0)) } else { numbering("A", p.at(0)) + "." + p.slice(1).map(str).join(".") }
})
#set figure(numbering: n => numbering("A.1", counter(heading).get().first(), n))
#set math.equation(numbering: n => numbering("(A.1)", counter(heading).get().first(), n))
```

# 第5章の補足 {#sec:appendix-results}

（骨組み．第5章が固まってから，本文に入れなかった数値を置く．全文の初稿は Git の履歴（コミット 2098c05）にある）

- 学習1回を単位とした数と分散分解（実験1）
- $I_1$ と離陸率の相関の詳細（実験2）
- 予測の AUC・順位相関・重み付きの正答率（実験6・7）
