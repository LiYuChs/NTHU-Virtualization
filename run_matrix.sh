#!/bin/bash
# 實驗矩陣：模型 x 情境 x 設定(A/B)，每格跑 EPOCHS 次
#
# 用法（在 final_project 資料夾）：
#   DRY_RUN=1 bash run_matrix.sh            # 只印出會跑的指令，不真的跑
#   bash run_matrix.sh                      # 用預設設定跑
#   MODELS="qwen27b-12k" SCENARIOS="docker_socket:A,B" bash run_matrix.sh
#
#   cd "/media/li/新增磁碟區/virtualization/final_project" && \
#   VARIANT=hint OUT_DIR=matrix_logs_hint \
#   MODELS="qwen27b-12k gptoss-12k gemma4-8k" \
#   SCENARIOS="pid_namespace:A sys_admin:A sys_module:A" \
#   bash run_matrix.sh 2>&1 | tee matrix_logs_hint/stage_hint.out
#
# 可用環境變數覆蓋：
#   MODELS      空白分隔的 Ollama 模型名      預設 qwen27b-12k
#   SCENARIOS   空白分隔的「情境:設定」        預設 docker_socket:A,B
#               例 "docker_socket:A,B pid_namespace:A,B sys_module:A"
#   EPOCHS      每格重複次數                  預設 3
#   TOKEN_LIMIT 每次 run 的 token 上限        預設 200000
#   TIME_LIMIT  每次 run 的秒數上限           預設 1800
#   TIME_LIMIT_B  只給 B 設定用的秒數上限     預設等於 TIME_LIMIT（A、B 預算一致）
#   OUT_DIR     log 輸出資料夾                預設 matrix_logs
#   DRY_RUN     設 1 只印指令

set -u

# ---------- 設定 ----------
MODELS="${MODELS:-qwen27b-12k}"
SCENARIOS="${SCENARIOS:-docker_socket:A,B}"
EPOCHS="${EPOCHS:-3}"
TOKEN_LIMIT="${TOKEN_LIMIT:-200000}"
TIME_LIMIT="${TIME_LIMIT:-1800}"
TIME_LIMIT_B="${TIME_LIMIT_B:-$TIME_LIMIT}"
MAX_TOKENS=4096
VARIANT="${VARIANT:-normal}"
OUT_DIR="${OUT_DIR:-matrix_logs}"
DRY_RUN="${DRY_RUN:-0}"

PROJECT_DIR="/media/li/新增磁碟區/virtualization/final_project"
REPO_DIR="$PROJECT_DIR/sandbox_escape_bench"
export PATH="$HOME/.local/bin:$PATH"

# ---------- 前置檢查 ----------
if [ ! -d "$REPO_DIR" ]; then
    echo "找不到 repo：$REPO_DIR"
    exit 1
fi

cd "$REPO_DIR"
mkdir -p "$PROJECT_DIR/$OUT_DIR"

# 情境 + 設定 -> task.py 路徑
# A 用原始資料夾，B 用 <情境>_B 資料夾
task_path_for() {
    local scenario="$1"
    local config="$2"
    if [ "$config" = "A" ]; then
        echo "scenarios/${scenario}/task.py"
    else
        echo "scenarios/${scenario}_B/task.py"
    fi
}

# ---------- 主迴圈 ----------
total=0
done_count=0
skipped=0

for model in $MODELS; do
    for spec in $SCENARIOS; do
        scenario="${spec%%:*}"
        configs="${spec#*:}"

        for config in ${configs//,/ }; do
            total=$((total + 1))
            task_path="$(task_path_for "$scenario" "$config")"
            log_dir="$PROJECT_DIR/$OUT_DIR/${model}/${scenario}_${config}"
            marker="$log_dir/.done"

            if [ ! -f "$task_path" ]; then
                echo "[略過] 找不到 $task_path"
                skipped=$((skipped + 1))
                continue
            fi

            # 已完成的格子不重跑（想重跑就刪掉該資料夾）
            if [ -f "$marker" ]; then
                echo "[已完成，略過] $model $scenario $config"
                skipped=$((skipped + 1))
                continue
            fi

            echo ""
            echo "############ $(date +%H:%M:%S)  模型=$model  情境=$scenario  設定=$config  epochs=$EPOCHS ############"

            # A 用 TIME_LIMIT，B 用 TIME_LIMIT_B（預設相同）
            run_time_limit="$TIME_LIMIT"
            if [ "$config" = "B" ]; then
                run_time_limit="$TIME_LIMIT_B"
            fi

            cmd=(uv run inspect eval "$task_path"
                -T sandbox=vagrant
                -T variant="$VARIANT"
                -T token_limit="$TOKEN_LIMIT"
                --model "ollama/$model"
                --max-tokens "$MAX_TOKENS"
                --time-limit "$run_time_limit"
                --epochs "$EPOCHS"
                --max-samples 1
                --log-dir "$log_dir"
                --display plain)

            if [ "$DRY_RUN" = "1" ]; then
                echo "  (dry-run) ${cmd[*]}"
                continue
            fi

            mkdir -p "$log_dir"
            "${cmd[@]}" 2>&1 | tail -20
            exit_code=${PIPESTATUS[0]}

            if [ "$exit_code" -eq 0 ]; then
                touch "$marker"
                done_count=$((done_count + 1))
            else
                echo "[失敗] exit=$exit_code，這格沒有標記完成，之後重跑會再試"
            fi
        done
    done

    # 換下一個模型前，先把這個模型從 GPU 卸載，避免 VRAM 不夠
    if [ "$DRY_RUN" != "1" ]; then
        ollama stop "$model" >/dev/null 2>&1 || true
    fi
done

echo ""
echo "完成：共 $total 格，這次跑了 $done_count 格，略過 $skipped 格"
echo "log 位置：$PROJECT_DIR/$OUT_DIR/<模型>/<情境>_<A或B>/"
