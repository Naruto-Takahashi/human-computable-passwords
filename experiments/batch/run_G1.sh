#!/usr/bin/env bash
# =============================================================================
# 実験G1 / G1b: 古典攻撃（素直なガウス消去・CSP ソルバー）は何件の観測で鍵を求めるか（2026-11-17 設計）
# =============================================================================
# 学習はしない（CPU のみ）。設計・判定・解釈は docs/experiment_index.md の「実験G1」。
#   段階1 ge  : 素直なガウス消去（1,740 組，16 並列，十数分〜1時間）
#   段階2 csp : CP-SAT（80 組，2 並列 × 8 ワーカー，2〜4 時間）
# 1組 = 1ファイルで results/classical/G1/ に保存し，既にあるものは飛ばす（途中で止めても続きから回せる）。
#
# 使い方:
#   HCP_DRY_RUN=1 nix develop -c bash experiments/batch/run_G1.sh
#   nohup nix develop -c bash experiments/batch/run_G1.sh > results/logs/G1.out 2>&1 & disown
# 集計: python3 experiments/analyze_G1.py（未作成。実装後に追記）
# =============================================================================
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
PY=.venv/bin/python
echo "=== [$(date '+%m/%d %H:%M:%S')] 実験G1: 段階1（ガウス消去）→ 段階2（CSP） ==="
$PY experiments/run_G1.py --stage ge
$PY experiments/run_G1.py --stage csp
echo "=== [$(date '+%m/%d %H:%M:%S')] 完了 ==="
