#!/bin/bash
# Phase 0：需要 sudo 的安裝步驟（Ubuntu 24.04）
# 用法：sudo bash setup/phase0_sudo.sh
set -e

if [ -z "$SUDO_USER" ]; then
    echo "請用 sudo 執行：sudo bash setup/phase0_sudo.sh"
    exit 1
fi

echo "=== 1/4 安裝 KVM + libvirt（開 VM 用） ==="
apt-get update
apt-get install -y \
    qemu-system-x86 qemu-utils \
    libvirt-daemon-system libvirt-clients libvirt-dev \
    dnsmasq-base ebtables \
    build-essential pkg-config \
    libxslt-dev libxml2-dev zlib1g-dev ruby-dev

echo "=== 2/4 加入 HashiCorp 官方 apt 來源 ==="
apt-get install -y wget gpg lsb-release
wget -O- https://apt.releases.hashicorp.com/gpg \
    | gpg --dearmor --yes -o /usr/share/keyrings/hashicorp-archive-keyring.gpg
echo "deb [signed-by=/usr/share/keyrings/hashicorp-archive-keyring.gpg] https://apt.releases.hashicorp.com $(lsb_release -cs) main" \
    > /etc/apt/sources.list.d/hashicorp.list

echo "=== 3/4 安裝 Vagrant + Packer ==="
apt-get update
apt-get install -y vagrant packer

echo "=== 4/4 把 $SUDO_USER 加進 libvirt、kvm 群組 ==="
usermod -aG libvirt,kvm "$SUDO_USER"
systemctl enable --now libvirtd

echo ""
echo "完成。版本："
vagrant --version
packer --version
virsh --version
echo ""
echo "下一步：登出再登入（或重開機），讓群組生效。"
