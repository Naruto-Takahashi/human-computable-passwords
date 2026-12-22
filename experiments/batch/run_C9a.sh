#!/usr/bin/env bash
# =============================================================================
# 実験C9 段A（関門）: 再現の確認と，各腕の関門（2026-12-23 設計，docs/experiment_index.md の実験C9）
# =============================================================================
# 段A0（experiments/check_C9.py）は回す前に通しておくこと。
#
# 2段で回す:
#   1. 再現の確認: 位置注意モデル（B1 と同じ，--arm なし），f22，鍵 20260927〜20260931 × 初期値700 = 5 run
#      analyze_C9.py repro で C8 の B1 と val_accuracy_max・best_epoch が数値で一致するかを見る。
#      一致しなければ終了コード1 で止め，2 は回さない
#   2. 関門: D1〜D4 × {func_pow（小川らの h）, narrowptr_k26_m1} × 鍵20本 × 初期値700 = 160 run
#
# 構成は C8 の B1 と同じ（50,000件・100エポック・cls・d_model 32・2層・2スレッド）。2スレッド × 10並列。
# run 数: 5 + 160 = 165。1 run 約17分として約5時間。
#
# 使い方（研究室 PC。nix の開発環境の中で）:
#   HCP_DRY_RUN=1 nix develop -c bash experiments/batch/run_C9a.sh
#   nohup nix develop -c bash experiments/batch/run_C9a.sh > results/logs/C9a.out 2>&1 & disown
#
# 標準エラーは results/logs/C9a.err に残す（冒頭で空にする）。最後に（model, algorithm, key_seed, init_seed）
# の組が予定どおり重複なくそろっていることと Traceback が無いことを確かめ，終了コードを返す。
# 集計: python3 experiments/analyze_C9.py gate
# =============================================================================
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
JOBS=${HCP_JOBS:-10}
THREADS=${HCP_THREADS:-2}
PY=.venv/bin/python
ERR=results/logs/C9a.err

COMMON="--datasize 50000 --epochs 100 --readout cls --d_model 32 --num_layers 2 --experiment C9a"

plan_repro() {
  for s in $(seq 20260927 20260931); do
    echo "--algorithm func_22 --key_seeds $s --init_seed_base 700 --runs 1 --attention positional $COMMON"
  done
}

plan_gate() {
  # 1プロセス = 1鍵 × 1初期値。鍵ごとに4腕を並べる
  for a in func_pow narrowptr_k26_m1; do
    for s in $(seq 20260927 20260946); do
      for arm in d1_noln d2_sym3 d3_flatten d4_local; do
        echo "--algorithm $a --key_seeds $s --init_seed_base 700 --runs 1 --attention positional --arm $arm $COMMON"
      done
    done
  done
}

run_plan() {
  "$1" | xargs -P "$JOBS" -I{} sh -c \
    'set -o pipefail; OMP_NUM_THREADS='"$THREADS"' TF_NUM_INTRAOP_THREADS='"$THREADS"' TF_NUM_INTEROP_THREADS=1 \
    TF_CPP_MIN_LOG_LEVEL=2 '"$PY"' experiments/train_pathC.py {} 2>>'"$ERR"' | grep -E "run[0-9]|±"'
}

echo "=== [$(date '+%m/%d %H:%M:%S')] 実験C9 段A: 再現の確認 $(plan_repro | wc -l) run → 関門 $(plan_gate | wc -l) run を ${JOBS} 並列・${THREADS} スレッド ==="
echo "    コミット: $(git rev-parse --short HEAD)$(git diff --quiet HEAD -- src experiments || echo '（未コミットの変更あり）')"
"$PY" -c "import keras, tensorflow as tf, numpy as np; print('    keras', keras.__version__, '/ tensorflow', tf.__version__, '/ numpy', np.__version__)" 2>/dev/null
"$PY" -m pip freeze > results/logs/C9a_pip_freeze.txt 2>/dev/null || true
{ plan_repro; plan_gate; } | nl
if [ "${HCP_DRY_RUN:-}" = "1" ]; then
  echo "HCP_DRY_RUN=1 のため学習はしない"
  exit 0
fi
: > "$ERR"

echo "--- [$(date '+%m/%d %H:%M:%S')] 1. 再現の確認"
run_plan plan_repro
if ! "$PY" experiments/analyze_C9.py repro; then
  echo "=== 再現の確認が C8 と一致しない。関門は回さずに止める（docs/experiment_index.md の実験C9「再現の確認」）==="
  exit 1
fi

echo "--- [$(date '+%m/%d %H:%M:%S')] 2. 関門"
run_plan plan_gate
echo "=== [$(date '+%m/%d %H:%M:%S')] 完了 ==="

# 完走の確認
"$PY" - <<'EOF'
import collections, glob, json, sys
rows = [json.loads(l) for f in glob.glob("results/path_c/C9a/runs_*.jsonl") for l in open(f, encoding="utf-8")]
keys = collections.Counter((r["model"], r["algorithm"], r["key_seed"], r["init_seed"]) for r in rows)
want = {("transformer_pos", "func_22", s, 700) for s in range(20260927, 20260932)}
want |= {(f"transformer_pos_{a}", f, s, 700) for a in ("d1", "d2", "d3", "d4")
         for f in ("func_pow", "narrowptr_k26_m1") for s in range(20260927, 20260947)}
missing, dup, extra = want - set(keys), [k for k, n in keys.items() if n > 1], set(keys) - want
print(f"行 {len(rows)}／予定 {len(want)}。欠け {len(missing)}・重複 {len(dup)}・予定外 {len(extra)}")
for k in sorted(missing)[:10]:
    print("  欠け:", k)
sys.exit(0 if not missing and not dup and not extra else 1)
EOF
OK_ROWS=$?
if grep -q Traceback "$ERR"; then
  echo "標準エラーに Traceback がある: $ERR"
  exit 1
fi
[ "$OK_ROWS" -eq 0 ] || exit 1
echo "集計: python3 experiments/analyze_C9.py gate"
