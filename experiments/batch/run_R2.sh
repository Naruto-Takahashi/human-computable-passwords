#!/usr/bin/env bash
# =============================================================================
# 実験R2: N=50 での外部検証（2026-11-19 設計。docs/experiment_index.md「実験R2」）
# =============================================================================
# 段を引数で選ぶ。鍵は results/path_c/R2_keys.json（学習前にコミット済み）から読む。
#   A : 較正（実験名 R2A）。f22・f13 各30本 × 初期値2 = 120 run。閾値 t50 を決めるため
#   B : 試験（実験名 R2B）。R2_prereg.json で run_B が true の関数だけ。最大120 run
#
# 構成・予算は R1・C2 と同一（d_model 32・2層・cls・lr 1e-3・50,000件 × 100エポック，初期値 700・701）。
# アルゴリズムは func_22_k50・func_13_k50。1プロセス = 1鍵 × 初期値2通り。10並列・2スレッド。
# 2関数を交互に並べる（途中で止めても両関数がそろう）。
#
# 使い方:
#   HCP_DRY_RUN=1 bash experiments/batch/run_R2.sh A
#   nohup bash experiments/batch/run_R2.sh A > results/logs/R2A.out 2>&1 & disown
#   python3 experiments/analyze_R2.py threshold      # A の後。R2_prereg.json をコミットしてから B
#   nohup bash experiments/batch/run_R2.sh B > results/logs/R2B.out 2>&1 & disown
#
# 集計: python3 experiments/analyze_R2.py evaluate
# =============================================================================
set -uo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/../.."
STAGE=${1:-}
case "$STAGE" in A) PART=cal ;; B) PART=test ;; *) echo "使い方: run_R2.sh A|B" >&2; exit 2 ;; esac
EXP="R2${STAGE}"
JOBS=${HCP_JOBS:-10}
THREADS=${HCP_THREADS:-2}
PY=.venv/bin/python

COMMON="--datasize 50000 --epochs 100 --readout cls --d_model 32 --num_layers 2 \
--learning_rate 0.001 --warmup_epochs 0 --init_seed_base 700 --runs 2 --experiment $EXP"

plan() {
  $PY - "$PART" "$STAGE" <<'PYEOF'
import json, sys
part, stage = sys.argv[1], sys.argv[2]
keys = json.load(open("results/path_c/R2_keys.json"))["functions"]
if stage == "B":
    pre = json.load(open("results/path_c/R2_prereg.json"))["functions"]
    use = [f for f in keys if pre[f]["run_B"]]
else:
    use = list(keys)
lists = {f: [k["key_seed"] for k in keys[f][part]] for f in use}
for i in range(30):
    for f in use:
        print(f"--algorithm {keys[f]['algorithm']} --key_seeds {lists[f][i]}")
PYEOF
}

LINES=$(plan | sed "s|\$| $COMMON|")
N=$(printf '%s\n' "$LINES" | grep -c .)
echo "=== [$(date '+%m/%d %H:%M:%S')] 実験${EXP}: ${N} プロセス / $((N * 2)) run を ${JOBS} 並列 ==="
printf '%s\n' "$LINES" | nl
if [ "${HCP_DRY_RUN:-}" = "1" ]; then
  echo "HCP_DRY_RUN=1 のため学習はしない"
  exit 0
fi
export OMP_NUM_THREADS=$THREADS TF_NUM_INTRAOP_THREADS=$THREADS TF_NUM_INTEROP_THREADS=1
printf '%s\n' "$LINES" | xargs -P "$JOBS" -I{} sh -c \
  "$PY experiments/train_pathC.py {} 2>/dev/null | grep -E 'run[0-9]|±'"
echo "=== [$(date '+%m/%d %H:%M:%S')] 完了 ==="
