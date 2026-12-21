#!/usr/bin/env bash
# =============================================================================
# 実験C8 段B（本番）: 位置注意で f22 を学べるか・Transformer は注意で j を読むか
# （2026-12-21 設計，12-22 段A の関門を通過。docs/experiment_index.md の実験C8）
# =============================================================================
# このバッチで回すもの（順に。1プロセス = 1鍵 × 初期値2通り）:
#   B1 主: 位置注意（2層とも），f22 × 鍵20本 × 初期値 700・701（40 run）
#   B3 観察: Transformer（C2 と同じ）＋注意の記録，f22 × 鍵20本 × 初期値 700・701（40 run）
#      C2 の40 run と val_accuracy_max・best_epoch が数値で一致するはず（再現の確認を兼ねる）
#   B2 層ごと: 1層目だけ・2層目だけ位置注意，f22 × 鍵20本 × 初期値 700・701（80 run）
#   B1 の残り: 位置注意，初期値 702・703（40 run）
# すべて --probe_attention --save_weights（最良の重みを results/path_c/C8b/weights/ に保存）。
# 差し替えの評価は終了後に experiments/ablate_C8.py で行う。
#
# 構成・スレッド数は段A と同じ（C2 と同じ2スレッド，10並列で20コア）。
# run 数: 40 + 40 + 80 + 40 = 200。1 run 約17分として約6時間。
#
# 使い方（研究室 PC。nix の開発環境の中で）:
#   HCP_DRY_RUN=1 nix develop -c bash experiments/batch/run_C8b.sh
#   nohup nix develop -c bash experiments/batch/run_C8b.sh > results/logs/C8b.out 2>&1 & disown
# =============================================================================
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
JOBS=${HCP_JOBS:-10}
THREADS=${HCP_THREADS:-2}
PY=.venv/bin/python

COMMON="--datasize 50000 --epochs 100 --readout cls --d_model 32 --num_layers 2 --experiment C8b"

plan() {
  B="--algorithm func_22 --runs 2 --probe_attention --save_weights $COMMON"
  for s in $(seq 20260927 20260946); do echo "--key_seeds $s --init_seed_base 700 --attention positional $B"; done
  for s in $(seq 20260927 20260946); do echo "--key_seeds $s --init_seed_base 700 --attention content $B"; done
  for att in positional_l1 positional_l2; do
    for s in $(seq 20260927 20260946); do echo "--key_seeds $s --init_seed_base 700 --attention $att $B"; done
  done
  for s in $(seq 20260927 20260946); do echo "--key_seeds $s --init_seed_base 702 --attention positional $B"; done
}

N=$(plan | wc -l)
echo "=== [$(date '+%m/%d %H:%M:%S')] 実験C8 段B: ${N} プロセス / 200 run を ${JOBS} 並列・${THREADS} スレッド ==="
echo "    B1 位置注意 700・701 → B3 Transformer＋記録 → B2 層ごと → B1 702・703"
echo "    コミット: $(git rev-parse --short HEAD)"
"$PY" -c "import keras, tensorflow as tf, numpy as np; print('    keras', keras.__version__, '/ tensorflow', tf.__version__, '/ numpy', np.__version__)" 2>/dev/null
"$PY" -m pip freeze > results/logs/C8b_pip_freeze.txt 2>/dev/null || true
plan | nl
if [ "${HCP_DRY_RUN:-}" = "1" ]; then
  echo "HCP_DRY_RUN=1 のため学習はしない"
  exit 0
fi
plan | xargs -P "$JOBS" -I{} sh -c \
  'OMP_NUM_THREADS='"$THREADS"' TF_NUM_INTRAOP_THREADS='"$THREADS"' TF_NUM_INTEROP_THREADS=1 \
  '"$PY"' experiments/train_pathC.py {} 2>/dev/null | grep -E "run[0-9]|±"'
echo "=== [$(date '+%m/%d %H:%M:%S')] 完了 ==="
echo "集計: B3 を C2 と数値で突き合わせ，ablate_C8.py で差し替えを測ってから，主な比較 (a) と副次 (b)〜(d) を事前の規則どおりに判定する"
