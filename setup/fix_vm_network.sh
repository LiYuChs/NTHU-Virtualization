#!/bin/bash
# 修 libvirt VM 連不到外網的問題（ufw 擋掉 NAT 轉發）
# 用法：sudo bash setup/fix_vm_network.sh
set -e

if [ "$(id -u)" -ne 0 ]; then
    echo "請用 sudo 執行：sudo bash setup/fix_vm_network.sh"
    exit 1
fi

echo "=== 1/3 允許轉發：把 ufw 預設 FORWARD 政策改成 ACCEPT ==="
# libvirt 自己會在 iptables 加規則，把轉發限制在它的 NAT 網段，
# 所以這裡放開 ufw 的總開關是安全的做法。
sed -i 's/^DEFAULT_FORWARD_POLICY=.*/DEFAULT_FORWARD_POLICY="ACCEPT"/' /etc/default/ufw
echo "現在的設定："
grep DEFAULT_FORWARD_POLICY /etc/default/ufw

echo "=== 2/3 重新載入 ufw ==="
ufw reload

echo "=== 3/3 重啟 libvirt 預設與 vagrant 網路，重插 NAT 規則 ==="
systemctl restart libvirtd
for net in default vagrant-libvirt; do
    if virsh -c qemu:///system net-info "$net" >/dev/null 2>&1; then
        virsh -c qemu:///system net-destroy "$net" >/dev/null 2>&1 || true
        virsh -c qemu:///system net-start "$net" >/dev/null 2>&1 || true
        echo "  重啟網路：$net"
    fi
done

echo ""
echo "完成。接著回到 Claude，我會重跑端到端測試確認 VM 能連外網。"
