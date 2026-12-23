# VM 建立標準方法與設定

> 這個實驗會跑 `--privileged`、`--cap-add SYS_ADMIN`,以及把 host `/` 掛進容器讀
> flag 的 docker.sock 測試。依規格 `EXPERIMENT_SPEC.md` §2,**必須**在可丟棄、可
> 快照、與你真實系統隔離的 Linux VM 內執行。**不要**用 WSL(WSL2 與你的 Windows
> 共用 VM 並掛著 `/mnt/c`、`/mnt/e`,不算拋棄式;WSL1 根本沒有 kernel 跑不了 Docker)。

本文件記錄三種建法。**方法 A(Hyper-V 快速建立)為本機實測可用的建議做法**;
方法 C(Oracle VirtualBox)可用,但需處理與 Hyper-V 的 VT-x 衝突;
方法 B(Multipass)為備選,本機實測 1.17 有服務無法常駐的問題(見該節註)。
**本次實驗最終改用 VMware 的 Ubuntu 24.04 VM,透過 SSH 金鑰遠端執行(見下一節)。**

---

# SSH 免密碼登入(金鑰)— 本次實測:`<user>@<VM_IP>`

> 不論用哪種方法建 VM,只要 VM 內有 `openssh-server`,都可在 Windows 主機先產生
> 一把 ed25519 金鑰、裝到 VM,之後所有 `ssh` / `scp` 皆免打密碼。本次實驗即以此
> 方式在 VMware 的 Ubuntu 24.04 VM 上遠端執行。以下皆在 **Windows PowerShell**
> 執行;VM 使用者為 `<user>`、IP 為 `<VM_IP>`。

## S1. 產生金鑰
省掉 `-N`(PowerShell 會把空字串吃掉而報 `option requires an argument -- N`),
在提示 passphrase 時直接按兩次 Enter(設空密碼):
```powershell
ssh-keygen -t ed25519 -f "$HOME\.ssh\lab_vm"
```

## S2. 把公鑰裝到 VM(會問一次 VM 密碼,自己輸入)
Windows 內建 OpenSSH 沒有 `ssh-copy-id`,改用管線把公鑰追加進 VM 的 `authorized_keys`:
```powershell
Get-Content "$HOME\.ssh\lab_vm.pub" | ssh <user>@<VM_IP> "mkdir -p ~/.ssh && cat >> ~/.ssh/authorized_keys && chmod 600 ~/.ssh/authorized_keys"
```
第一次連會問 `Are you sure you want to continue connecting (yes/no)?` → 輸入 `yes`。

## S3. 測試免密碼登入
```powershell
ssh -i "$HOME\.ssh\lab_vm" <user>@<VM_IP> "echo ok; uname -a"
```
看到 `ok` 與 VM 的 kernel 資訊即成功。之後遠端操作都帶 `-i "$HOME\.ssh\lab_vm"`,
例如取回結果:
```powershell
scp -i "$HOME\.ssh\lab_vm" -r <user>@<VM_IP>:/home/<user>/hardening_study/results <專案目錄>\hardening_study\results
```

---

# 方法 A — Hyper-V 快速建立(建議)

> 本機已確認虛擬化(BIOS)與 Hyper-V 可用。Hyper-V 的 VM 是真正可丟棄、可快照
> (檢查點),完全符合規格 §2。

## A1. 開 Hyper-V 快速建立(需系統管理員)
開始功能表搜尋「**Hyper-V 快速建立**」(Hyper-V Quick Create)→ 右鍵以系統管理員
執行 → 左側選 **Ubuntu 22.04 LTS** → 按「**建立虛擬機器**」→ 下載完成後「**連線**」
並「**啟動**」→ 完成 Ubuntu 首次設定(建立使用者名稱與密碼,記起來)。

> 建議資源:建立後在 Hyper-V 管理員 → 對該 VM 按右鍵 → 設定 → 記憶體 4096MB、
> 處理器 2。它預設用 **Default Switch**(NAT),VM 可上網、主機也連得到。

## A2. VM 內安裝相依並開 SSH(在 Ubuntu VM 終端機)
```bash
sudo apt-get update
sudo apt-get install -y docker.io python3 python3-pip openssh-server
sudo apt-get install -y python3-matplotlib   # PEP 668-safe；22.04/24.04 皆可
sudo systemctl enable --now ssh
ip -4 addr show | grep inet        # 記下 VM 的 IP（通常 172.x.x.x）
```

## A3. 把專案複製進 VM(Windows PowerShell)
Windows 10 內建 `tar` 與 `scp`(OpenSSH client;沒有的話用 Git Bash 的 scp)。
把 `<user>`、`<VM-IP>` 換成你的:
```powershell
tar -czf $env:TEMP\study.tar.gz -C <專案目錄> hardening_study
scp $env:TEMP\study.tar.gz <user>@<VM-IP>:/home/<user>/study.tar.gz
```

## A4. 執行實驗(Ubuntu VM 終端機)
```bash
tar -xzf ~/study.tar.gz -C ~
cd ~/hardening_study
sudo USE_REGISTRY=1 bash run_all.sh     # VM 可連 Docker Hub → 走快路
```

## A5. 快照(每輪重置,對應規格 §2)
Hyper-V 管理員 → 對 VM 右鍵 → **檢查點(Checkpoint)**;要重跑時右鍵檢查點 →
**套用** 還原到乾淨狀態。

## A6. 取回結果並銷毀 VM(Windows PowerShell)
```powershell
scp -r <user>@<VM-IP>:/home/<user>/hardening_study/results <專案目錄>\hardening_study\results
```
確認 5 個結果檔都在後,Hyper-V 管理員 → 右鍵 VM → **刪除**;並到該 VM 的硬碟
位置刪掉 `.vhdx`(預設 `C:\Users\Public\Documents\Hyper-V\...` 或你指定的路徑)。

## A7. 疑難排解
| 症狀 | 處置 |
|---|---|
| 找不到「Hyper-V 快速建立」 | 確認 Hyper-V 功能已開、已重開機;或用 Hyper-V 管理員 → 快速建立 |
| `scp` 連不到 VM | 確認 VM 內 `sudo systemctl status ssh` 為 active、IP 正確、防火牆沒擋 22 |
| `docker: permission denied` | 用 `sudo` 跑,或 `sudo usermod -aG docker <user>` 後重登 |
| 沒出 PNG 圖 | VM 內 `sudo apt-get install -y python3-matplotlib   # PEP 668-safe；22.04/24.04 皆可` 後重跑 `python3 -I harness/analyze.py` |
| VM 連不到 Docker Hub | 改走自組 base image:不要加 `USE_REGISTRY=1`,直接 `sudo bash run_all.sh` |

---

# 方法 C — Oracle VirtualBox(需處理 Hyper-V 衝突)

> ⚠️ **Hyper-V 衝突**:本機已啟用 Hyper-V,而 Hyper-V 獨佔 VT-x。VirtualBox **7.0+**
> 可在 Hyper-V 開著時改用 Windows Hypervisor Platform 執行(能動但較慢、偶爾不穩),
> 且**必須是 7.0 以上**。若 VirtualBox 只給 32-bit guest 選項、或 VM 開不起來/極慢/
> 報 `VERR_VMX_NO_VMX`,就要關掉 Hyper-V 把 VT-x 讓給 VirtualBox(見 C0)。
> 關掉 Hyper-V 後 WSL2 也會停用。

## C0.（選用）關閉 Hyper-V 讓 VirtualBox 全速(系統管理員 PowerShell,需重開機)
```powershell
bcdedit /set hypervisorlaunchtype off
```
重開機後 VirtualBox 就能獨佔 VT-x。要恢復 Hyper-V/WSL2:
`bcdedit /set hypervisorlaunchtype auto` 再重開機。
> 想省事可先略過 C0,直接用 VirtualBox 7 試;不行再回來關。

## C1. 安裝 VirtualBox 並下載 ISO(Windows)
```powershell
winget install Oracle.VirtualBox
```
下載 **Ubuntu Server 22.04 LTS** ISO:<https://releases.ubuntu.com/22.04/>
(選 `ubuntu-22.04.x-live-server-amd64.iso`)。
> 用 Server 版:較小、安裝快、安裝時可直接勾 OpenSSH,適合這個無 GUI 的工作負載。

## C2. 建立 VM(VirtualBox 介面)
- 新增 → 名稱 `lab`、類型 **Linux**、版本 **Ubuntu (64-bit)**。
  - 沒有 64-bit 選項 = Hyper-V 佔住 VT-x → 回 C0 關掉 Hyper-V。
- 記憶體 **4096 MB**、處理器 **2** 核。
- 硬碟:建立 VDI、動態配置、**25 GB**。
- 設定 → 網路 → 介面卡1 = **NAT** → 「進階 → 連接埠轉送」新增一條:
  名稱 `ssh`、TCP、主機埠 **2222**、客體埠 **22**(主機/客體 IP 留空)。
- 設定 → 儲存 → 把下載的 Ubuntu ISO 掛到光碟機。

## C3. 安裝 Ubuntu Server
- 啟動 VM,照精靈走(語言、鍵盤、網路用預設 NAT、硬碟用整顆)。
- Profile setup 建立使用者名稱+密碼(記起來)。
- **勾選 "Install OpenSSH server"**。
- 完成後移除 ISO(設定 → 儲存)→ 重新啟動。

## C4. 送專案進 VM(Windows PowerShell,經埠轉送到 127.0.0.1:2222)
```powershell
tar -czf $env:TEMP\study.tar.gz -C <專案目錄> hardening_study
scp -P 2222 $env:TEMP\study.tar.gz <user>@127.0.0.1:/home/<user>/study.tar.gz
```

## C5. VM 內裝相依並執行
```powershell
ssh -p 2222 <user>@127.0.0.1
```
VM 內:
```bash
sudo apt-get update
sudo apt-get install -y docker.io python3 python3-pip
sudo apt-get install -y python3-matplotlib   # PEP 668-safe；22.04/24.04 皆可
tar -xzf ~/study.tar.gz -C ~
cd ~/hardening_study
sudo USE_REGISTRY=1 bash run_all.sh
```

## C6. 快照(每輪重置,對應規格 §2)
VirtualBox 介面 → 選 VM → 「快照」→「拍攝」;要還原按「還原」。

## C7. 取回結果並銷毀 VM(Windows PowerShell)
```powershell
scp -P 2222 -r <user>@127.0.0.1:/home/<user>/hardening_study/results <專案目錄>\hardening_study\results
```
確認 5 個結果檔後:VirtualBox → 右鍵 VM → 移除 →「刪除所有檔案」。

## C8. 疑難排解
| 症狀 | 處置 |
|---|---|
| 只有 32-bit guest / VM 開不起來 / 極慢 / `VERR_VMX_NO_VMX` | Hyper-V 佔住 VT-x → 做 C0 關閉 Hyper-V 並重開機 |
| scp/ssh 連不上 `127.0.0.1:2222` | 確認埠轉送設好、VM 內 `sudo systemctl status ssh` active、使用者名稱正確 |
| docker 權限 denied | 用 `sudo`,或 `sudo usermod -aG docker <user>` 後重登 |
| 連不到 Docker Hub | 不加 `USE_REGISTRY=1`,改走自組 base image(`sudo bash run_all.sh`) |
| 沒出 PNG 圖 | VM 內 `sudo apt-get install -y python3-matplotlib   # PEP 668-safe；22.04/24.04 皆可` 後重跑 `python3 -I harness/analyze.py` |

---

# 方法 B — Multipass(備選)

> ⚠️ **本機實測注意**:Multipass 1.17 在這台機器上,`multipassd` 服務啟動後會
> **無錯誤靜默退出**、不產生 `multipass_root_cert.pem`,導致 `multipass launch`
> 報憑證不存在。Hyper-V 本身正常(交換器/NIC 都建得起來),問題在 daemon 常駐。
> 若你的機器能讓 Multipass 服務正常常駐,以下流程適用;否則請用上面的方法 A。
> (可嘗試:重裝、或降版到較穩的 1.16、或重設 `C:\ProgramData\Multipass\data` 後重啟服務。)

---

## 0. 標準設定一覽

| 項目 | 值 | 理由 |
|---|---|---|
| VM 工具 | Multipass(Hyper-V 後端) | Windows 10 Pro 原生、指令化、好丟棄 |
| 映像 | Ubuntu 22.04 或 24.04 LTS | 兩者皆可;與規格預期的 Linux 行為一致;cgroup v2 |
| vCPU | 2 | 工作負載 + 建 image 夠用 |
| 記憶體 | 4 GB | 每容器 `--memory 512m`,建置有餘裕 |
| 磁碟 | 20 GB | debian:12-slim + 多次 `docker run` |
| Docker | `docker.io`(apt) | VM 能連 registry → 走快路 |
| Python | `python3` + `python3-pip` | 跑 harness;`matplotlib` 出圖 |
| 專案進 VM | `multipass transfer`(複製,非 mount) | 逃逸測試不碰你的真實檔案系統 |
| 執行 | `sudo USE_REGISTRY=1 bash run_all.sh` | 快路,免自組 base image |
| 丟棄 | `multipass delete lab; multipass purge` | 用完即焚 |

---

## 1. 前置條件(Windows 主機)

- Windows 10 Pro(本機符合)。
- **虛擬化已啟用**:工作管理員 → 效能 → CPU → 「虛擬化:已啟用」。
  若停用,需進 BIOS/UEFI 開 VT-x/AMD-V;Multipass 的 Hyper-V 後端也需要
  「Hyper-V」與「虛擬機器平台」Windows 功能開啟(Multipass 安裝時通常會處理)。
- 若無法/不想用 Hyper-V:Multipass 可改用 VirtualBox 後端(見 §6),或直接用 §7 的
  VirtualBox / 雲端。

---

## 2. 安裝 Multipass 並開 VM(Windows PowerShell)

```powershell
winget install Canonical.Multipass
```

安裝後**重開一個 PowerShell**(讓 PATH 生效),建立標準規格的 VM:

```powershell
multipass launch -n lab -c 2 -m 4G -d 20G 22.04
```

確認:

```powershell
multipass info lab
```

---

## 3. 把專案送進 VM(Windows PowerShell)

用打包複製,不要 mount Windows 磁碟(保持可丟棄、與真實檔案隔離):

```powershell
tar -czf $env:TEMP\study.tar.gz -C <專案目錄> hardening_study
multipass transfer $env:TEMP\study.tar.gz lab:/home/ubuntu/study.tar.gz
```

---

## 4. VM 內設定與執行

進 VM:

```powershell
multipass shell lab
```

以下在 **VM 內**:

```bash
# 4.1 安裝相依
sudo apt-get update
sudo apt-get install -y docker.io python3 python3-pip
sudo apt-get install -y python3-matplotlib   # 出 fig1/fig2 PNG 才需要；PEP 668-safe，22.04/24.04 皆可

# 4.2 解開專案
tar -xzf ~/study.tar.gz -C ~       # 得到 ~/hardening_study

# 4.3 (建議) 先做一個乾淨快照,方便重跑時還原 —— 見 §5
#     先 exit 回 Windows 執行 multipass snapshot,再回來。

# 4.4 執行(快路:debian:12-slim,免自組 base image)
cd ~/hardening_study
sudo USE_REGISTRY=1 bash run_all.sh
```

> - 用 `sudo` 跑,`docker` 才有權限。想免 sudo:`sudo usermod -aG docker ubuntu`
>   後登出再登入(或 `newgrp docker`),之後 `USE_REGISTRY=1 bash run_all.sh`。
> - Multipass 的 Ubuntu 會用 systemd 自動起 `dockerd`,不必手動啟動。
> - 跑完 `~/hardening_study/results/` 會有:`results.json`、`summary.csv`、
>   `analysis_tables.md`、`fig1_escape_matrix.png`、`fig2_workload_cost.png`。

---

## 5. 快照與每輪重置(規格 §2「每輪重置快照」)

在 **Windows PowerShell**(VM 要先 `exit`):

```powershell
# 執行實驗前,拍一個乾淨快照
multipass snapshot lab --name clean

# 需要從乾淨狀態重跑時還原(Multipass 需先 stop)
multipass stop lab
multipass restore lab.clean
multipass start lab
```

---

## 6. 取回結果並銷毀 VM

VM 內 `exit` 後,在 **Windows PowerShell**:

```powershell
multipass transfer -r lab:/home/ubuntu/hardening_study/results <專案目錄>\hardening_study\results
```

確認 5 個結果檔都在 `results\` 後,把整台 VM 丟掉:

```powershell
multipass delete lab
multipass purge
```

---

## 7. 替代方案

### 7a. Multipass 改用 VirtualBox 後端(沒有 Hyper-V 時)
```powershell
multipass set local.driver=virtualbox
```
之後 §2–§6 指令不變。需先裝 VirtualBox。

### 7b. 純 VirtualBox + Ubuntu ISO
- 下載 Ubuntu 22.04 Desktop/Server ISO,新建 VM(2 CPU / 4GB / 20GB),安裝。
- VM 內:`sudo apt-get install -y docker.io python3 python3-pip`。
- 用共用資料夾或 `scp` 把 `hardening_study/` 送進去,其餘同 §4–§6。
- 快照:VirtualBox 介面「機器 → 拍攝快照」。

### 7c. 雲端 Ubuntu 主機(AWS/GCP/Azure)
- 開一台 Ubuntu 22.04 instance(2 vCPU / 4GB 以上)。
- 同 §4 裝 Docker/Python,`scp` 專案上去跑。
- **注意**:多數雲端沙箱/受管容器會擋 `--privileged` 與 docker.sock,`s1/s2/s4`
  可能跑不出前提;用「完整的 VM instance」(不是容器服務)才可靠。用完刪 instance。

---

## 8. 疑難排解

| 症狀 | 處置 |
|---|---|
| `multipass launch` 卡住/失敗 | 確認虛擬化已啟用;必要時 §7a 換 VirtualBox 後端 |
| `docker: permission denied` | 用 `sudo`,或把 `ubuntu` 加入 `docker` 群組後重登 |
| `run_all.sh` 說 image build failed(快路) | 確認 VM 能連 Docker Hub;`docker pull debian:12-slim` 測試 |
| 沒出 PNG 圖 | VM 內 `sudo apt-get install -y python3-matplotlib   # PEP 668-safe；22.04/24.04 皆可` 後重跑 `python3 -I harness/analyze.py` |
| 想免 registry(VM 連不到 Docker Hub) | 不要加 `USE_REGISTRY=1`,改走自組 base image(`run_all.sh` 預設路徑) |
| hardened 正常工作失敗 | 檢查 `--tmpfs` 是否帶 `mode=1777`(config 已內建) |

---

## 9. 完整流程速記(複製即用)

**Windows PowerShell:**
```powershell
winget install Canonical.Multipass
# 重開 PowerShell
multipass launch -n lab -c 2 -m 4G -d 20G 22.04
tar -czf $env:TEMP\study.tar.gz -C <專案目錄> hardening_study
multipass transfer $env:TEMP\study.tar.gz lab:/home/ubuntu/study.tar.gz
multipass snapshot lab --name clean
multipass shell lab
```

**VM 內:**
```bash
sudo apt-get update && sudo apt-get install -y docker.io python3 python3-pip
sudo apt-get install -y python3-matplotlib   # PEP 668-safe；22.04/24.04 皆可
tar -xzf ~/study.tar.gz -C ~
cd ~/hardening_study && sudo USE_REGISTRY=1 bash run_all.sh
exit
```

**Windows PowerShell(取回 + 銷毀):**
```powershell
multipass transfer -r lab:/home/ubuntu/hardening_study/results <專案目錄>\hardening_study\results
multipass delete lab; multipass purge
```
