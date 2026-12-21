#!/usr/bin/env bash
# =============================================================================
# 実験C8 段A（関門）: 再現の確認と対照（2026-12-21 設計，docs/experiment_index.md の実験C8）
# =============================================================================
# 段B（位置注意の本番）を回す前に，実装と対照を確かめる。段A0（experiments/check_C8.py）は
# 回す前に通しておくこと（記録の有無で学習がビット単位で一致するか等）。
#
# このバッチで回すもの（順に）:
#   A1 再現の確認: Transformer，f22，鍵 20260927〜20260931 × 初期値700 = 5 run
#      C2 と val_accuracy_max・best_epoch が数値で一致するかを見る
#   A2 対照（主）: narrowptr_k26_m1（f22 から j による参照だけを抜いた形）
#      位置注意・Transformer × 鍵20本 × 初期値 700・701 = 80 run
#   A3 対照（系譜）: func_pow（小川らの h）
#      位置注意・Transformer × 鍵20本 × 初期値 700・701 = 80 run
#
# 構成は C2 と同じ（50,000件・100エポック・cls・d_model 32・2層）。スレッド数も C2 と同じ2
# （C2 は HCP_JOBS=8 HCP_THREADS=2 で実行した）。2スレッド × 10並列で20コアに収める。
# run 数: 5 + 80 + 80 = 165。1 run 約17分として約5時間。
#
# 使い方（研究室 PC。nix の開発環境の中で）:
#   HCP_DRY_RUN=1 nix develop -c bash experiments/batch/run_C8a.sh
#   nohup nix develop -c bash experiments/batch/run_C8a.sh > results/logs/C8a.out 2>&1 & disown
#
# 集計: results/path_c/C8a/*.jsonl を model（transformer / transformer_pos）・algorithm・key_seed で仕分ける。
# 関門の判定は docs/experiment_index.md の実験C8「関門（段A）」と results/path_c/C8_prereg.json に従う。
# =============================================================================
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
JOBS=${HCP_JOBS:-10}
THREADS=${HCP_THREADS:-2}
PY=.venv/bin/python

COMMON="--datasize 50000 --epochs 100 --readout cls --d_model 32 --num_layers 2 --experiment C8a"

plan() {
  # A1: C2 と同じ Transformer（記録なし。C2 の行と同じ形）
  for s in $(seq 20260927 20260931); do
    echo "--algorithm func_22 --key_seeds $s --init_seed_base 700 --runs 1 $COMMON"
  done
  # A2・A3: 1プロセス = 1鍵 × 初期値2通り。鍵ごとに位置注意と Transformer を並べる
  for a in narrowptr_k26_m1 func_pow; do
    for s in $(seq 20260927 20260946); do
      for att in positional content; do
        echo "--algorithm $a --key_seeds $s --init_seed_base 700 --runs 2 --attention $att --probe_attention $COMMON"
      done
    done
  done
}

N=$(plan | wc -l)
echo "=== [$(date '+%m/%d %H:%M:%S')] 実験C8 段A: ${N} プロセス / 165 run を ${JOBS} 並列・${THREADS} スレッド ==="
echo "    A1 再現の確認 5 run → A2 narrowptr_k26_m1 80 run → A3 func_pow 80 run"
echo "    コミット: $(git rev-parse --short HEAD)"
"$PY" -c "import keras, tensorflow as tf, numpy as np; print('    keras', keras.__version__, '/ tensorflow', tf.__version__, '/ numpy', np.__version__)" 2>/dev/null
"$PY" -m pip freeze > results/logs/C8a_pip_freeze.txt 2>/dev/null || true
plan | nl
if [ "${HCP_DRY_RUN:-}" = "1" ]; then
  echo "HCP_DRY_RUN=1 のため学習はしない"
  exit 0
fi
plan | xargs -P "$JOBS" -I{} sh -c \
  'OMP_NUM_THREADS='"$THREADS"' TF_NUM_INTRAOP_THREADS='"$THREADS"' TF_NUM_INTEROP_THREADS=1 \
  '"$PY"' experiments/train_pathC.py {} 2>/dev/null | grep -E "run[0-9]|±"'
echo "=== [$(date '+%m/%d %H:%M:%S')] 完了 ==="
echo "集計: A1 を C2 と数値で突き合わせ，A2・A3 で位置注意と Transformer の解けた鍵・離陸エポックを比べる"
