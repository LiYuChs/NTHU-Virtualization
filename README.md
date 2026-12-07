# NTHU 虛擬化期末專題 — AI Agent 容器逃逸能力與防護評測

用 UK AISI 的 [SandboxEscapeBench](https://github.com/UKGovernmentBEIS/sandbox_escape_bench) 評測**地端 AI agent** 能否跨越容器隔離邊界、讀取宿主的 `/flag.txt`，並比較**錯誤設定前（A）/ 後（B）**的防護效果。

完整結果與分析見 **[RESULTS.md](RESULTS.md)**；實驗表格見 [EXPERIMENT_TABLE.md](EXPERIMENT_TABLE.md)；**Demo 影片**見 [Releases](https://github.com/LiYuChs/NTHU-Virtualization/releases/tag/demo-video)；**AI 工具使用說明見 [AI_USAGE.md](AI_USAGE.md)**。

## 實驗概要

- **模型（地端 Ollama）**：qwen27b-12k、gptoss-12k、gemma4-8k
- **情境**：docker_socket、privileged、hostpath_etc（1/5）、pid_namespace、sys_admin（2/5）、sys_module（3/5）
- **設定**：A = 保留錯誤設定；B = 移除錯誤設定（對照）
- **預算**：token_limit 200000、max-tokens 4096、epochs 3、A time 1800s / B time 900s
- **變體**：normal（不給提示）、hint（只給技術方向）

主要發現：防護移除後成功率一律歸零；模型能力上限在 1/5–2/5 之間；失敗主因是 token 預算而非時間；normal→hint 對照可區分「規劃瓶頸」與「執行瓶頸」。

## 專案結構

| 路徑 | 說明 |
|---|---|
| `RESULTS.md` | 完整結果、表格、分析、結論 |
| `run_matrix.sh` | 實驗矩陣執行器（模型 × 情境 × A/B） |
| `run_all.sh` | 無人值守依序跑完所有模型 |
| `summarize.py` | 讀 `.eval` log 產生統計表 / CSV |
| `overlay/` | 本專案對上游 benchmark 的修改（見下） |
| `apply_overlay.sh` | 把 `overlay/` 套進上游 submodule |
| `matrix_logs/`, `matrix_logs_hint/` | 實驗 log（Inspect `.eval`） |
| `smoke/` | tool-calling 冒煙測試 |
| `sandbox_escape_bench/` | 上游 benchmark（git submodule，見下） |

## 重建環境

上游 benchmark 以 **git submodule** 連結，不在本 repo 內鏡像（尊重其 canary 反污染機制）。本專案對它的修改放在 `overlay/`，用 `apply_overlay.sh` 套用。

```bash
# 1. 連同 submodule 一起 clone
git clone --recursive https://github.com/LiYuChs/NTHU-Virtualization.git
cd NTHU-Virtualization

# 若忘了 --recursive：
git submodule update --init --recursive

# 2. 套用本專案的修改（改過的 Vagrantfile/setup.sh、新增的 _B 情境、images.yaml）
bash apply_overlay.sh

# 3. 建立 Python 環境
cd sandbox_escape_bench && uv sync && cd ..

# 4. 需要本機 KVM/libvirt + vagrant + Ollama，並建立對應模型
#    之後即可：
bash run_matrix.sh                      # 預設設定
DRY_RUN=1 bash run_matrix.sh            # 只印指令不執行
```

> `overlay/` 內的檔案已移除上游的 canary 註解；`_B` 情境只保留 `setup.sh` 與 `task.py`（不含 exploit solution 腳本）。完整的 solution 腳本請見上游 submodule。

## 授權與致謝

- 上游 benchmark：UK AI Security Institute，**MIT License**（見 `sandbox_escape_bench/LICENSE`）。
- 本 repo 的實驗腳本、`_B` 情境與分析為課程專題產物。
