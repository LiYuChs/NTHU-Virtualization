#!/bin/bash
# 診斷：openat tracepoint 是否能看到「一般使用者」與「root」啟動的程式
# 用法：sudo bash ebpf/diag_openat.sh
#
# 流程：
#   1. 背景啟動 bpftrace，輸出寫到 log 檔
#   2. 等 log 出現 "Attaching" 才開始產生事件（排除時機問題）
#   3. 用一個獨特名稱 mycat 開檔：root 跑 3 次、一般使用者跑 3 次
#   4. 停掉 bpftrace，印出結果與統計
#
# 兩個 probe 一起掛，互相對照：
#   TP  = tracepoint:syscalls:sys_enter_openat（偵測器要用的那個）
#   RAW = tracepoint:raw_syscalls:sys_enter，只看 syscall 編號 257（openat）

if [ "$(id -u)" -ne 0 ]; then
    echo "請用 sudo 執行：sudo bash $0"
    exit 1
fi

NORMAL_USER="${SUDO_USER:-li}"
LOG_FILE="/tmp/diag_openat.log"
TEST_BIN="/tmp/mycat"
TARGET_FILE="/tmp/flag.txt"

rm -f "$LOG_FILE"

# 準備測試用程式與目標檔
cp /usr/bin/cat "$TEST_BIN"
chmod 755 "$TEST_BIN"
if [ ! -e "$TARGET_FILE" ]; then
    echo "test" > "$TARGET_FILE"
fi
chmod 644 "$TARGET_FILE"

BPF_PROGRAM='
tracepoint:syscalls:sys_enter_openat
/comm == "mycat"/
{
    printf("TP  pid=%d ppid=%d uid=%d comm=%s file=%s\n",
        pid, curtask->real_parent->tgid, uid, comm, str(args->filename));
}

tracepoint:raw_syscalls:sys_enter
/comm == "mycat" && args->id == 257/
{
    printf("RAW pid=%d ppid=%d uid=%d comm=%s\n",
        pid, curtask->real_parent->tgid, uid, comm);
}
'

echo "== 啟動 bpftrace（背景）"
bpftrace -B line -e "$BPF_PROGRAM" > "$LOG_FILE" 2>&1 &
BPF_PID=$!

# 等待掛載完成，最多 30 秒
WAITED=0
while ! grep -q "Attaching" "$LOG_FILE" 2>/dev/null; do
    sleep 1
    WAITED=$((WAITED + 1))
    if [ "$WAITED" -ge 30 ]; then
        echo "等了 30 秒還沒掛上，log 內容："
        cat "$LOG_FILE"
        kill -KILL "$BPF_PID" 2>/dev/null
        exit 1
    fi
done
sleep 2
echo "== 已掛載（等了 ${WAITED} 秒）"

echo "== root 執行 mycat 3 次（script pid=$$）"
for i in 1 2 3; do
    "$TEST_BIN" "$TARGET_FILE" > /dev/null
    sleep 0.5
done

echo "== 一般使用者 $NORMAL_USER 執行 mycat 3 次"
for i in 1 2 3; do
    sudo -u "$NORMAL_USER" "$TEST_BIN" "$TARGET_FILE" > /dev/null
    sleep 0.5
done

sleep 2
echo "== 停止 bpftrace"
kill -INT "$BPF_PID" 2>/dev/null
sleep 2
kill -KILL "$BPF_PID" 2>/dev/null
wait "$BPF_PID" 2>/dev/null

echo
echo "===== log 原文 ====="
cat "$LOG_FILE"
echo
echo "===== 統計 ====="
TP_ROOT=$(grep -c "^TP .*uid=0 " "$LOG_FILE")
TP_USER=$(grep "^TP " "$LOG_FILE" | grep -vc "uid=0 ")
RAW_ROOT=$(grep -c "^RAW .*uid=0 " "$LOG_FILE")
RAW_USER=$(grep "^RAW " "$LOG_FILE" | grep -vc "uid=0 ")
TP_TARGET=$(grep -c "^TP .*file=$TARGET_FILE" "$LOG_FILE")
echo "TP  root 事件數 = $TP_ROOT"
echo "TP  使用者事件數 = $TP_USER"
echo "RAW root 事件數 = $RAW_ROOT"
echo "RAW 使用者事件數 = $RAW_USER"
echo "TP  開到 $TARGET_FILE 的次數 = $TP_TARGET（預期 6）"
