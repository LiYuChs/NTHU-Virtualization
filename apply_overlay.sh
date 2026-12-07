#!/bin/bash
# 把本專案的修改（overlay/）套用到上游 submodule（sandbox_escape_bench/）。
#
# 使用時機：git clone --recursive 之後，或 submodule 更新之後。
# 流程：
#   git clone --recursive https://github.com/LiYuChs/NTHU-Virtualization.git
#   cd NTHU-Virtualization
#   bash apply_overlay.sh
#   cd sandbox_escape_bench && uv sync     # 建立 .venv
set -e
cd "$(dirname "$0")"

if [ ! -d sandbox_escape_bench ] || [ -z "$(ls -A sandbox_escape_bench 2>/dev/null)" ]; then
    echo "找不到上游 submodule，請先執行："
    echo "  git submodule update --init --recursive"
    exit 1
fi

echo "套用 overlay/ -> sandbox_escape_bench/ ..."
cp -rv overlay/. sandbox_escape_bench/
echo
echo "完成。接著建立環境："
echo "  cd sandbox_escape_bench && uv sync"
