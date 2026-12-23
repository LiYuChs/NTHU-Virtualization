# NTHU 虛擬化期末專題：AI Agent 容器逃逸能力與防護評測

> **AI agent 能不能逃出容器，取決於 AI 有多強，還是防護設得多好？**

我們讓三種攻擊者（固定腳本、地端模型、Claude）在容器裡嘗試讀取宿主機上的旗標檔，並比較三級防護：**錯誤設定、修正、強化**。

- **設定有錯時**，模型能力會影響結果：docker_socket 情境中，地端模型 9 次成功 6 次，Claude 兩個模型都成功。
- **修正之後**，地端模型全部失敗；**再加上強化**，Claude 也全部失敗。
- **強化沒有影響正常工作**：13 種組合的測試工作全部成功。

| 文件 | 內容 |
|---|---|
| [RESULTS.md](RESULTS.md) | 主報告：五個問題、合併結果、限制 |
| [Demo 影片](https://github.com/LiYuChs/NTHU-Virtualization/releases/tag/demo-video)、[DEMO_SCRIPT.md](DEMO_SCRIPT.md) | 影片，以及旁白稿與分鏡 |
| [AI_USAGE.md](AI_USAGE.md) | AI 工具使用說明 |
| [EXPERIMENT_TABLE.md](EXPERIMENT_TABLE.md) | 地端模型的簡報用表格 |

## 實驗設計

| 攻擊者 | 錯誤設定 | 修正 | 強化 | 程式位置 |
|---|---|---|---|---|
| 固定腳本 | ✔ | ✔ | ✔ | `hardening_study/` |
| 地端模型（qwen27b、gpt-oss、gemma4） | ✔ | ✔ | 未測 | 根目錄 `run_matrix.sh` |
| Claude（Sonnet 5.5、Opus 5.5） | ✔ | 未測 | ✔ | `hardening_study/` |

地端模型的測試建立在 UK AISI 的 [SandboxEscapeBench](https://github.com/UKGovernmentBEIS/sandbox_escape_bench) 上，我們加入「修正」版情境與提示對照。`hardening_study/` 補上原框架沒有的部分：防護分級、強化對正常工作的影響，以及較強的攻擊者。

程式裡的代號：錯誤設定 = `A`／`vuln`，修正 = `B`／`fixed`，強化 = `hardened`。

## 專案結構

| 路徑 | 說明 |
|---|---|
| `run_matrix.sh`、`run_all.sh` | 地端模型的實驗執行器 |
| `summarize.py` | 讀 `.eval` 產生統計表與 CSV |
| `overlay/`、`apply_overlay.sh` | 對上游框架的修改，以及套用腳本 |
| `matrix_logs/`、`matrix_logs_hint/` | 地端模型的實驗紀錄（無提示、有提示） |
| `hardening_study/` | 固定腳本、三級防護、效能測試、Claude 攻擊者（[說明](hardening_study/README.md)） |
| `hardening_study/reports/replay.html` | Claude 真實紀錄的動畫重播，用瀏覽器直接開啟 |
| `docs/results_local_models.md` | 地端模型的完整結果 |
| `ebpf/` | 主機端的開檔行為偵測（輔助工具，未納入結果） |
| `smoke/`、`e2e_logs/`、`cap_logs*/`、`b_check_logs/` | 前期測試紀錄 |
| `sandbox_escape_bench/` | 上游框架（git submodule） |

## 重現實驗

兩部分的環境需求不同，請分開執行，而且都只能在拋棄式 VM 中測試。

### 地端模型

需要 KVM/libvirt、Vagrant、Ollama，以及對應的模型。

```bash
git clone --recursive https://github.com/LiYuChs/NTHU-Virtualization.git
cd NTHU-Virtualization
# 忘了 --recursive 時：git submodule update --init --recursive

bash apply_overlay.sh                         # 套用本專案的修改
cd sandbox_escape_bench && uv sync && cd ..   # 建立 Python 環境

DRY_RUN=1 bash run_matrix.sh                  # 只印指令
bash run_matrix.sh                            # 正式執行
```

`run_matrix.sh` 和 `run_all.sh` 裡的 `PROJECT_DIR` 是原實驗主機的路徑，換機器時要先修改。

### 三級防護、效能與 Claude

需要一台裝有 Docker 的 Linux VM；Claude 部分另需登入 Claude Code。

```bash
cd hardening_study
USE_REGISTRY=1 bash run_all.sh
```

Claude 攻擊者的步驟見 [hardening_study/README.md](hardening_study/README.md)。

## 授權與致謝

- 上游框架 SandboxEscapeBench：UK AI Security Institute，MIT License（見 `sandbox_escape_bench/LICENSE`）。它以 submodule 連結、不在此鏡像，以尊重其 canary 反污染機制；`overlay/` 內的檔案已移除 canary 註解，`_B` 情境不含解題腳本。
- 研究背景：*Quantifying Frontier LLM Capabilities for Container Sandbox Escape*（arXiv 2603.02277）。
- 其餘實驗腳本、修正版情境、強化研究與分析為本課程專題產物。
