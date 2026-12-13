// =============================================================================
// 卒業論文の体裁（pandoc --pdf-engine=typst 用テンプレート）
//
// 学科の指定（令和8年度 卒業論文の提出について，2026-10-28）に従う。
//   - A4，余白は上下 30 mm・左右 25 mm
//   - 構成は 表紙 → 目次 → 本文
//   - 表紙は 標題／氏名・令和 年 月／電気情報工学科 の順。指導教員の確認印の欄を空ける
//   - ページ番号は本文を 1,2,3… で通す。目次は本文と別の表記（i, ii, iii…）にする
//
// 中身は週次報告と同じく Typst の "js" パッケージ（jsarticle/jsbook 相当）に任せ，
// このファイルは「学科の指定を満たすための差分」だけを持つ。
//
// 使い方（Makefile 参照）:
//   make thesis         表紙・目次・本文を1本の PDF にする
//   make thesis-cover   表紙1ページだけの PDF を作る（Moodle へ出す分）
//                       同じテンプレートを -V cover-only=true で呼ぶので，
//                       表紙の体裁が二重に存在しない
// =============================================================================

#import "@preview/js:0.1.3": *

#show: js.with(
  lang: "ja",
  seriffont: "New Computer Modern",
  seriffont-cjk: "Source Han Serif",
  sansfont: "Source Han Sans",
  sansfont-cjk: "Source Han Sans",
  paper: "a4",
  fontsize: $if(fontsize)$$fontsize$$else$10.5pt$endif$,
  cols: 1,
)

// (1) 余白は学科の標準（上下 30 mm，左右 25 mm）。js の既定を上書きする。
#set page(margin: (top: 30mm, bottom: 30mm, x: 25mm))

// (2) 章は「第1章」，節以下は「1.1」「1.1.1」。章は新しいページから始める。
//     番号は Markdown の見出しに手で打たず，ここで振る（二重になるため）。
#set heading(numbering: (..n) => {
  let p = n.pos()
  if p.len() == 1 { "第" + str(p.at(0)) + "章" } else { p.map(str).join(".") }
})
#show heading: set text(weight: "bold")
// 節の参照（@sec:名前）は番号だけを出し，「節」「項」は地の文に書く
#set heading(supplement: none)
#show heading.where(level: 1): it => {
  pagebreak(weak: true)
  // 図・表・式の番号を章ごとに振り直す（図4.1，表4.1，式(4.1)）
  counter(figure.where(kind: image)).update(0)
  counter(figure.where(kind: table)).update(0)
  counter(math.equation).update(0)
  v(1.5em)
  it
  v(0.8em)
}

// (2b) 図・表・式の番号は「章.通し番号」。参考文献の章（番号なし）では使わない前提。
#let chap-num(fmt) = n => numbering(fmt, counter(heading).get().first(), n)
#set figure(numbering: chap-num("1.1"))
#set math.equation(numbering: chap-num("(1.1)"))
#show figure.where(kind: table): set figure.caption(position: top)

// (3) 表は三本線（週次報告と同じ）。
#set table(
  inset: (x: 0.6em, y: 0.45em),
  stroke: (x, y) => (
    top: if y == 0 { 0.08em } else if y == 1 { 0.05em } else { 0.02em + luma(160) },
    bottom: 0.08em,
  ),
)
#show table.cell.where(y: 0): strong
// 表のセルは狭いので両端揃えにしない（字間が不自然に空くため）。
#show table.cell: set par(justify: false)

#set smartquote(enabled: false)

#let horizontalrule = line(start: (25%, 0%), end: (75%, 0%))

$for(header-includes)$
$header-includes$

$endfor$
// ---------------------------------------------------------------------------
// 表紙：標題 → 学籍番号・氏名・日付 → 所属。印は押印の余白として空けてある。
// 学科の様式は所属を「電気情報工学科」とだけ示すが，研究室の先輩（丸野・池田・小川）に
// ならって学籍番号と「九州大学 工学部」を足している。
// ---------------------------------------------------------------------------
#let cover = page(numbering: none, footer: none)[
  #set align(center)
  #set par(first-line-indent: 0em, justify: false)
  #v(5.5cm)
  // 題目が2行に折り返したとき行が接しないよう，行送りを広げる
  #block[
    #set text(1.9em, weight: "bold")
    #set par(leading: 0.8em)
    $title$
  ]
$if(subtitle)$
  #v(1em)
  #text(1.1em)[$subtitle$]
$endif$
  #v(1fr)
  #text(1.25em)[$if(student-id)$$student-id$#h(1em)$endif$$for(author)$$author$$sep$，$endfor$]
  #v(0.6em)
  #text(1.1em)[$date$]
  #v(1.4em)
  #text(1.1em)[九州大学 工学部 電気情報工学科]
  #v(2.2cm)
]

#cover

$if(cover-only)$
$else$
// ---------------------------------------------------------------------------
// 目次（i, ii, iii…）→ 本文（1, 2, 3…）。本文の頭でページ番号を 1 に戻す。
// ---------------------------------------------------------------------------
#set page(numbering: "i")
#counter(page).update(1)
#outline(depth: $if(toc-depth)$$toc-depth$$else$2$endif$)

#set page(numbering: "1")
#counter(page).update(1)

$for(include-before)$
$include-before$

$endfor$
$body$

$if(bibliography)$
// (4) 参考文献は Typst の bibliography に任せ，番号順（IEEE 形式）にする。
//     pandoc は --citeproc を付けなければ [@key] を Typst の引用に変換する。
//     参考文献の章には番号を振らない。
#show bibliography: set heading(numbering: none)
#[
  #set text(lang: "en")  // 英語の文献に「と」「編」が混ざるのを防ぐ（日本語の文献は単著のため影響しない）
  #bibliography(($for(bibliography)$"$bibliography$"$sep$, $endfor$), title: "参考文献", style: "ieee")
]
$endif$

$for(include-after)$

$include-after$
$endfor$
$endif$
