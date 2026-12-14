# 卒論の章立てと素材の所在

> 卒論の章立てと，各章の素材の所在。本文は [chapters/](chapters/) に LaTeX で置く
>
> 📚 [ドキュメント索引](../README.md) ／ 関連: [執筆の約束](style.md) ・ [第1章 貢献の主張](ch1_contribution.md) ・ [実験の一覧](../experiment_index.md) ・ [研究計画](../plan.md)

**本文は [chapters/](chapters/) の `ch*.tex`，このファイルは章立てと素材の所在。** 2026-12-12 に執筆を始め，
2026-12-14 に Markdown + Typst から LaTeX へ移した（先生や共著者が Overleaf などで直接直せるように）。
`docs/` の他の文書は素材として残し，本文へ移すときに書き換えない
（リポジトリの価値は失敗が残っていることにあり，論文に要らないものを消す圧力から守るため）。

| | |
|---|---|
| 本文 | [chapters/](chapters/) の `ch1_*.tex`〜`ch8_*.tex`（[main.tex](main.tex) が順に読む。ch8 は付録） |
| 図 | [figures/](figures/) の TikZ（`*.tex`）。第5章のグラフは pgfplots で描き，数値は `data/*.csv` に置く |
| 表紙の情報・参考文献 | [meta.tex](meta.tex)・[refs.bib](refs.bib) |
| 体裁 | [thesis.sty](thesis.sty)（学科の指定に従う。文書クラスは ltjsreport） |
| 書き方 | [style.md](style.md) |
| PDF | 研究室 PC で `make thesis`（全体。組んだあと [tools/check_thesis.py](../../tools/check_thesis.py) で未定義の参照・はみ出し・内部の呼び名を検査）・`make thesis-cover`（表紙のみ。Moodle 用）。`docs/thesis/` で `latexmk` と打っても同じ PDF ができる |
| Overleaf | `docs/thesis/` を上げ，メニューのコンパイラを **LuaLaTeX** にする（既定の pdfLaTeX では組めない）。Overleaf の実機では未確認（2026-12-14 時点。`latexmkrc` を使わず lualatex → biber → lualatex ×2 で組めることは研究室 PC で確かめた） |

提出締切は 2027-02-09（火）15:00，試問は 2027-02-16（火）。

## 章立て

研究室の卒論（R6 池田・R7 小川）で一致している7章構成に従う。
2026-10-30 に経路C主軸（[../plan.md](../plan.md) v3）へ組み替えた。
2026-12-12 時点で実験（C1〜C7・G1・R1・R2）はすべて終わっている。

執筆の順は 4 → 3 → 5 → 2・6 → 1・7 → 概要（素材のそろった章から）。各章は
書く → Codex による独立レビュー（数値の照合・論理・引用の根拠）→ 修正 → PDF で確認，の順に進める。

| 章 | 中身 | いま書けるか | 状態 |
|---|---|---|---|
| 1 緒論 | 背景・系譜・問題の所在・**本研究の情報学的な貢献** | **書ける**（主張は [ch1_contribution.md](ch1_contribution.md)。Murata ら（WISA 2022）は 2026-12-14 に読んだ） | 初稿（貢献は評価方針まで） |
| 2 背景知識 | 認証・ニューラルネットワークの学習（CNN・Transformer）・情報量 | **書ける** | 初稿（2026-12-14） |
| 3 既存研究 | HCP・学習による評価の系譜・古典的な攻撃 | **書ける** | 初稿（2026-12-14） |
| 4 研究手法 | 学習実験の構成・成功率・鍵ごとのベースライン・鍵の信号 | **書ける** | 初稿（2026-12-12） |
| 5 結果 | 学習できる → 鍵が決める → 介入 → 予測 → 同じ鍵の CNN → 古典的な攻撃との比較（付録に補足） | 追加の実験の後 | **骨組み**（全文の初稿は 2098c05） |
| 6 考察 | 鍵の偏りと理論 → 弱い鍵の割合 → 先行研究の読み直し → 古典的な攻撃 → 対策と代償 → 説明しきれない結果 → 限界 | 第5章の後 | **骨組み**（全文の初稿は 2098c05） |
| 7 結論 | | 書ける | 未着手 |

「本研究の情報学的な貢献」は R6 池田（5.1）・R7 小川（1.2）の両方にある節で，研究室の慣例とみて置く。

---

## 第1章 緒論

**書くこと**: 研究背景（パスワード認証 → HCP）／学習による評価の系譜／問題の所在／本研究の貢献

**素材**: [ch1_contribution.md](ch1_contribution.md)（中心主張・貢献の表・言わないこと・結果による分岐），
[../authentication_background.md](../authentication_background.md)

**足りないもの**: なし（Murata ら（WISA 2022）と R4 の卒論の差分は [ch1_contribution.md](ch1_contribution.md) の「先行研究との差分」）

## 第2章 背景知識

**構成**（初稿 2026-12-14）: 2.1 ユーザー認証（要素・パスワードの問題・チャレンジレスポンス・補う技術・HCP の位置）／
2.2 ニューラルネットワークの学習（分類・損失と最適化・埋め込み・CNN・Transformer）／2.3 エントロピーと相互情報量（第4章の $`I_1`$ の前提）

**出典**: [../authentication_background.md](../authentication_background.md) の「要確認」5項目は，一次資料
（Menezes ら HAC 10章・NIST SP 800-63B-4・RFC 6238・WebAuthn Level 3・Das ら・Bonneau ら）に当たって確定した。
第2章のために足した14本は [refs.bib](refs.bib) の末尾にあり，2026-12-14 に Zotero の「HCP」コレクションへ登録した（引用キーは同じ）

## 第3章 既存研究

**書くこと**: 3.1 人間計算可能なパスワード（定義・関数族・$`s(f)`$・$`r(f)`$）／3.2 学習による安全性評価の系譜／
3.3 古典的な攻撃（CSP ソルバー・ガウス消去・スペクトル法）／3.4 勾配学習の理論（短く）

**素材**
- 3.1 → [../hcp_background.md](../hcp_background.md)，
  [../literature/related_work_survey.md](../literature/related_work_survey.md) §2
- 3.2 → [../literature/lab_theses.md](../literature/lab_theses.md)
- 3.3 → [../literature/related_work_survey.md](../literature/related_work_survey.md) §2・§5
- 3.4 → [../literature/related_work_survey.md](../literature/related_work_survey.md) §6
- 各論文の事実（手法・条件・数値）は非公開の論文ノートにある

**足りないもの**
- 加地ら(2025)の代数的な表現を 3.1 に入れるか 3.2 に入れるかは未決

## 第4章 研究手法

**書くこと**: 4.1 脅威モデル（関数は既知・鍵は未知。Transformer は $`f`$ を使わない攻撃者）／
4.2 実験の構成／4.3 学習攻撃の成否の測り方（成功率・鍵ごとのベースライン・鍵と初期値の分離）／
4.4 鍵の信号（$`I_1`$ と，学習せずに計算できること）

**素材**
- 構成 → [../experiment_index.md](../experiment_index.md) の実験C1・C2，[../cli_reference.md](../cli_reference.md)
- 測り方 → [../experiment_index.md](../experiment_index.md) の方法論上の規則8項目，
  [../measurement_audit.md](../measurement_audit.md)
- 鍵の信号 → [../experiment_index.md](../experiment_index.md) の実験C3「1変数信号 $`I_1`$」，
  `experiments/signal_strength.py`

**足りないもの**
- 規則8項目は経路Bで得たもの。経路Bを本文に出さずに，規則の根拠をどこまで書くか（付録に回すか）を決める

## 第5章 結果

**構成**（骨組み。2026-12-14 に全文の初稿を書いたが，追加の実験を控えて骨組みに戻した。全文はコミット 2098c05）: 5.1 学習できる（実験1）→ 5.2 鍵が決める（実験2）→ 5.3 介入（実験3〜5）→
5.4 予測（実験6・7）→ 5.5 同じ鍵の CNN（実験8）→ 5.6 古典的な攻撃（実験9）。補助の数値は付録（[chapters/ch8_appendix.tex](chapters/ch8_appendix.tex)）。
数える単位は鍵（初期値 700・701）。数え直しの記録は [../experiment_index.md](../experiment_index.md) の末尾。

**残っていること**
- 付録は参考文献の前に出る（pandoc のテンプレートが本文のあとに参考文献を置くため）。参考文献のあとに回すかは体裁を整えるときに決める
- C2・C2.1 の $`I_1`$ の相関は事後の分析（$`I_1`$ の定義より前の実験）。書き直すときにもそう断る
- 追加の実験が終わったら，「何を見せないか」「どの順番で見せるか」を決めてから書く（本文の図は5〜6枚に絞る）

## 第6章 考察 / 第7章 結論

考察で扱う論点（一部はいま書ける）。

- 原論文の $`r(f)=k_2+1`$ と，ランダムな鍵で崩れる分が学習の足がかりになること
- SGD の学習可能性の理論（leap・merged-staircase）との対応と，前提のずれ
  （[../literature/related_work_survey.md](../literature/related_work_survey.md) §6）
- 弱い鍵の割合が $`N`$ とともにどう減るか（C3 の $`I_1`$ の表）
- 対策（数字をそろえた鍵）と代償（鍵の空間），ガウス消去には効かないこと
- $`N`$ の効果が関数によって残る理由（C3 の $`f_{1,3}`$，未特定）
- 限界: 学習器は1種類，予算の範囲，$`N`$ は小さい

---

## いま進めるべきこと

1. 追加の実験を回す。第1章・第7章・概要と第5章・第6章は，実験が終わって筋を固めてから書く（第2〜4章は初稿済み。主張の上限は [../plan.md](../plan.md) 2.3 の「言わないこと」）
2. ~~Murata ら（WISA 2022）の本文の入手~~（2026-12-14 に読んだ。手元の PDF は LNCS の組版前の版なので，言い回しを引くときは公刊版と照らす）
3. 2.1 の出典の確定（「要確認」5項目）
4. 題目の確定（[meta.tex](meta.tex) は仮題）

---

## 次に読む

| | |
|---|---|
| [第1章 貢献の主張](ch1_contribution.md) | 何を主張するか |
| [研究計画](../plan.md) | 問い・実験計画・スケジュール |
| [実験の一覧](../experiment_index.md) | 第5章の素材 |

📚 [ドキュメント索引](../README.md) へ戻る
