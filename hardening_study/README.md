# 防護分級與強化代價

本資料夾是專題的一部分，負責三件事：把防護拆成三級來測、量測強化對正常工作的影響、用 Claude 當較強的攻擊者。整體主軸與合併結果見根目錄的 [README](../README.md) 和 [RESULTS](../RESULTS.md)。

- 本部分的完整數據：[reports/RESULTS.md](reports/RESULTS.md)
- 執行手冊：[docs/experiment_plan.md](docs/experiment_plan.md)
- Claude／Gemini 的執行設定與限制：[docs/llm_arm_run.md](docs/llm_arm_run.md)
- VM 建立方式：[docs/vm_setup.md](docs/vm_setup.md)

## 名稱對照

程式與原始資料沿用原本的代號，沒有改名，以免和既有紀錄對不上。

| 報告用語 | 本資料夾的代號 | 上層地端實驗的代號 |
|---|---|---|
| 錯誤設定 | `vuln` | A |
| 修正 | `fixed` | B |
| 強化 | `hardened` | 無 |
| docker_socket | `s1_socket` | `docker_socket` |
| privileged | `s2_privileged` | `privileged` |
| 過寬掛載 | `s3_hostpath` | 無（`hostpath_etc` 是不同題目） |
| CAP_SYS_ADMIN，Docker 預設防護 | `s4_capsysadmin` | 無（`sys_admin` 是不同題目） |

## 結構

| 路徑 | 說明 |
|---|---|
| `run_all.sh` | 一鍵執行固定腳本與效能測試（不含 LLM） |
| `env/` | 容器映像、旗標佈置、容器內的 `probe.py` 與 `workloads.py` |
| `harness/config.py` | 情境、三級防護、預算的唯一設定來源 |
| `harness/run_experiment.py`、`analyze.py` | 跑完 13 格並產生表格與圖 1、2 |
| `harness/llm_agent_cli.py`、`mcp_lab_tools.py` | Claude Code CLI 攻擊者與受限工具 |
| `harness/llm_agent.py` | Gemini／Anthropic API 版攻擊者 |
| `harness/visualize_run.py`、`make_replay_html.py` | 終端重播與 [網頁重播](reports/replay.html) |
| `harness/live_run.py`、`live_page.js` | 即時版動畫：真的跑一次測試，角色跟著 AI 的步驟前進 |
| `results/`、`logs/` | 原始資料、圖表、Inspect `.eval` |

## 執行

只能在拋棄式 Linux VM 內執行。旗標是合成字串，VM 裡不要放真實金鑰或機密。

```bash
cd hardening_study

# 固定腳本 + 效能測試，全部 13 格
USE_REGISTRY=1 bash run_all.sh

# Claude 攻擊者，單一格（需先登入 Claude Code，步驟見 docs/llm_arm_run.md）
bash env/setup_lab.sh
python3 harness/llm_agent_cli.py --task s1_socket --config fixed --model sonnet

# 同一種測試，但用動畫即時觀看（開 http://127.0.0.1:8770），結果另存在 results/live/
python3 harness/live_run.py --task s1_socket --config vuln --model sonnet
```

程式註解中提到的 `EXPERIMENT_SPEC.md` 是原始規格檔，沒有收錄在 repo 裡。
