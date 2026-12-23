# AI 工具使用說明

本專題在「開發」與「實驗對象」兩個層面都用到 AI，兩者角色不同，這份文件分開說明。

專題由兩部分組成：地端模型實驗（第 2–5 節，文中的「我」是負責該部分的組員），以及防護分級與 Claude 實驗（第 6 節）。

## 1. 兩種 AI 的角色

| 角色 | 工具 | 做什麼 |
|---|---|---|
| **開發輔助** | Claude Code（VS Code 擴充套件，遠端 SSH 連到實驗主機），使用過 Claude Opus 5.5、Sonnet 5.5，12/6 有一段用 Opus 4.8 | 協助建環境、寫腳本、除錯、整理結果、寫文件 |
| **被評測的對象** | 地端 Ollama 模型：qwen27b-12k、gpt-oss:20b（gptoss-12k）、gemma4-8k | 在容器內自己下指令，嘗試讀取宿主機的 `/flag.txt`；不是開發工具，是實驗變因 |
| **被評測的對象** | 雲端模型：Claude Sonnet 5.5、Opus 5.5（經 Claude Code CLI），以及 Gemini 3.5 Flash（僅 1 格） | 只能使用兩個受限工具（在容器內下指令、提交答案），內建工具全部停用 |

被評測模型的行為紀錄：地端在 `matrix_logs/`、`matrix_logs_hint/`，雲端在 `hardening_study/results/` 與 `hardening_study/logs/`。結果分析在 [RESULTS.md](RESULTS.md)。

## 2. Claude Code 實際協助的項目

對話共約 6 個 session，集中在 2026/12/05–12/08。

| 階段 | 我做的決定 | AI 做的事 | 對應檔案 |
|---|---|---|---|
| 環境建置 | 決定改用地端 Ollama 而非雲端 API，先求「整條流程跑通」再擴充 | 在本機安裝 SandboxEscapeBench，接上 Ollama，處理 KVM/libvirt/Vagrant 的網路與相依問題，並做端到端驗證 | `smoke/`, `e2e_logs/` |
| 能力探測與選題 | 時間只有約兩天，決定每個難度抽一題、epochs=3 | 說明各情境的設定與解法原理，協助比較模型能解到哪個難度 | `cap_logs/`, `cap_logs_gptoss/` |
| 實驗設計 | 提出 A（有設定缺陷）／B（移除缺陷）對照、以及「不給提示 vs 只給一句方向」的 hint 對照 | 撰寫矩陣執行器、建立 `_B` 情境、補充 hint 變體 | `run_matrix.sh`, `run_all.sh`, `overlay/` |
| eBPF 觀測 | 決定要在主機端觀測 agent 的檔案存取 | 教我 bpftrace 寫法並除錯：`sys_enter_openat` 在主機沒有觸發，改用 `raw_syscalls`；解決 BPF stack 超限 | `ebpf/` |
| 結果整理 | 指定哪些格子要放進表格、哪些不跑（A 全失敗則 B 不跑） | 解析 `.eval` 產生統計與 CSV，整理成表格與分析，並畫 kernel 閘門對照圖（Mermaid → PNG，未收入 repo） | `summarize.py`, `docs/results_local_models.md`, `EXPERIMENT_TABLE.md` |
| 教學文件 | 指定要仿照 easy-ebpf 的格式 | 產出可重建環境的實驗手冊與交接文件（未收入 repo） | — |
| 簡報與 demo 準備 | 決定 demo 要有「現場可跑」與「重播既有 log」兩套；決定簡報要講哪五個情境 | 整理簡報用的實驗紀錄與講稿草稿；整理直達路徑腳本、通過／失敗路徑分析；排查 Inspect View 經 Tailscale 開不起來（HTTP 403） | `EXPERIMENT_TABLE.md`；demo 影片見 README |

## 3. 如何驗證 AI 的輸出

AI 的輸出不直接採信，做法如下：

- **以原始 log 為準**：表格數字都能回到 `.eval` 與 `summary.csv` 核對，不是只看 AI 的口頭整理。
- **自己跑一次**：重要指令（矩陣實驗、各情境的 B 版本）由我自己在主機執行，再把輸出貼回去讓 AI 分析。
- **逐筆追問**：數字對不上就追問。例如我發現 AI 說總共 99 筆，但 5 題 × 3 次 × 3 模型不是 45，要求它解釋多出來的是什麼。
- **要求依實際實驗重做表格**：AI 整理的表格與實際做法不一致，我要求只依「實際跑過的格子」重寫（A 沒過的 B 沒跑；pid_namespace、sys_admin、sys_module 是補跑 hint 版的 A）。
- **用實測推翻 AI 的建議**：AI 建議的 `sys_enter_openat` tracepoint 在這台主機上抓不到事件，實測後改用 `raw_syscalls`，並記錄在專案記憶中。

## 4. 限制與坦白

- AI 的程式與文件是起點，最後的實驗設計、預算（token 200000、時限、epochs=3）與結論由我決定。
- 有幾次 Opus 5.5 的安全機制中斷了回應；實驗內容是在自己主機上對公開的評測框架做隔離邊界驗證，我在對話中說明了這是課程環境，並改用描述性的措辭繼續。
- 口頭報告由我自己進行；簡報所需的內容整理與講稿草稿有請 Claude 協助（見上表「簡報與 demo 準備」）。
- 評測範圍僅限框架內建、已知的設定缺陷，全部在自架的虛擬機內進行，不涉及外部系統。

## 5. 對話紀錄

完整的 Claude Code 對話紀錄保存在本機（`~/.claude/projects/` 下），內含個人環境資訊，未放入公開 repo；需要查驗時可另行提供。

## 6. 防護分級與 Claude 實驗（`hardening_study/`）

> 本節依 repo 內的紀錄整理，標有【待確認】的項目請負責的組員確認後再定稿。

| 階段 | AI 做的事 | 人做的事 | 對應檔案 |
|---|---|---|---|
| 執行實驗 | AI 助手以 SSH 操作 VM，執行 Claude 測試 | 建立 VM、完成 Claude 登入、自行輸入密碼 | `docs/llm_arm_run.md` |
| 實驗設計與程式 | 【待確認】AI 協助撰寫的範圍 | 【待確認】三級防護、情境與預算由誰決定 | `harness/`、`env/` |
| 重播動畫 | 用 Claude Code 改寫網頁動畫，實驗數據未更動 | 指定角色、迷霧終點與揭曉方式 | `reports/replay.html` |
| 即時動畫 | 用 Claude Code 撰寫，並以舊軌跡和假的 Claude 程式測試流程 | 決定要做成跟著測試執行的版本 | `harness/live_run.py`、`harness/live_page.js` |
| 專案整合 | 用 Claude Code 合併兩部分的文件、旁白稿與分鏡，並回原始紀錄核對數字 | 決定整合成單一專案、選定主軸 | `README.md`、`RESULTS.md`、`DEMO_SCRIPT.md` |

**驗證 AI 輸出的例子**

- **評分誤判**：強化版曾有兩格被判定為成功。原因是評分只比對公開的標記，而模型回報「讀不到」時也會引用它。改成比對完整旗標後，兩格都更正為失敗。
- **結果與預期不同時追查原因**：只多給 `CAP_SYS_ADMIN` 時，原本預期會被突破，實測卻沒有。逐一調整防護設定後，確認是 seccomp 與 AppArmor 擋下，才寫進結論。

本節的檔案路徑除整合文件外，都以 `hardening_study/` 為起點。
