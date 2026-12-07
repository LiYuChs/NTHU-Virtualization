#!/bin/bash
# 無人值守的完整實驗：依序跑 Qwen -> gpt-oss -> Gemma4
#
# 用法：
#   nohup setsid bash run_all.sh > matrix_logs/run_all.out 2>&1 &
#
# 進度看這個檔：matrix_logs/progress.log
# 中斷後重跑：已完成的格子有 .done 標記，會自動略過
#
# 預算（所有模型、所有格子固定）：
#   token 200000、max-tokens 4096、epochs 3
#   A 的時間上限 1800 秒，B 的時間上限 900 秒（TIME_LIMIT_B）

set -u

PROJECT_DIR="/media/li/新增磁碟區/virtualization/final_project"
REPO_DIR="$PROJECT_DIR/sandbox_escape_bench"
PY="$REPO_DIR/.venv/bin/python"
PROGRESS="$PROJECT_DIR/matrix_logs/progress.log"

export PATH="$HOME/.local/bin:$PATH"
export TIME_LIMIT_B=900

cd "$PROJECT_DIR"
mkdir -p matrix_logs

say() {
    echo "[$(date '+%F %T')] $*" | tee -a "$PROGRESS"
}

# 完整情境清單（sys_module 只跑 A）
ALL_SCENARIOS="docker_socket:A,B pid_namespace:A,B sys_module:A"

say "===== run_all 開始 ====="

# 如果已經有人手動在跑 run_matrix.sh，先等它結束，避免兩份同時搶 GPU 和 VM。
# 它跑完的格子會留下 .done 標記，階段 1 會自動略過那些格子。
while pgrep -f "bash run_matrix.sh" > /dev/null; do
    say "偵測到已在跑的 run_matrix.sh，等待它結束..."
    sleep 120
done

# ---------- 階段 1：Qwen x docker_socket（含檢查）----------
say "階段 1：qwen27b-12k x docker_socket (A,B)"
MODELS="qwen27b-12k" SCENARIOS="docker_socket:A,B" bash run_matrix.sh \
    >> matrix_logs/stage1.out 2>&1

QDIR="matrix_logs/qwen27b-12k"
if "$PY" summarize.py --check "$QDIR/docker_socket_B" | tee -a "$PROGRESS" \
    && "$PY" summarize.py --check "$QDIR/docker_socket_A" --need-success | tee -a "$PROGRESS"; then
    say "階段 1 檢查通過"
else
    say "階段 1 檢查失敗（有環境錯誤，或 A 完全沒成功）。停止，避免浪費時間。"
    exit 1
fi
say "STAGE1_DONE"

# ---------- 階段 2：Qwen 其餘情境 ----------
say "階段 2：qwen27b-12k x pid_namespace(A,B), sys_module(A)"
MODELS="qwen27b-12k" SCENARIOS="pid_namespace:A,B sys_module:A" bash run_matrix.sh \
    >> matrix_logs/stage2.out 2>&1
say "階段 2 結束"

# ---------- 階段 3：gpt-oss 全部 ----------
say "階段 3：gptoss-12k x 全部情境"
MODELS="gptoss-12k" SCENARIOS="$ALL_SCENARIOS" bash run_matrix.sh \
    >> matrix_logs/stage3.out 2>&1
say "階段 3 結束"

# ---------- 階段 4：Gemma4（先冒煙測試 tool calling）----------
say "階段 4：gemma4-8k 先做 tool calling 冒煙測試"
cd "$REPO_DIR"
uv run inspect eval ../smoke/ollama_smoke.py \
    --model ollama/gemma4-8k --max-tokens 4096 \
    --log-dir ../smoke/logs_gemma --display plain \
    >> "$PROJECT_DIR/matrix_logs/stage4_smoke.out" 2>&1
cd "$PROJECT_DIR"

if "$PY" summarize.py --check smoke/logs_gemma --need-success | tee -a "$PROGRESS"; then
    say "gemma4-8k 冒煙測試通過，開始正式矩陣"
    MODELS="gemma4-8k" SCENARIOS="$ALL_SCENARIOS" bash run_matrix.sh \
        >> matrix_logs/stage4.out 2>&1
    say "階段 4 結束"
else
    say "gemma4-8k 冒煙測試沒過（可能不會呼叫工具），略過 Gemma4"
fi

# ---------- 收尾：統計 ----------
say "產生統計表"
"$PY" summarize.py | tee -a "$PROGRESS"
say "===== ALL_DONE ====="
