#!/usr/bin/env bash
# Build a minimal ARM64 Linux system (kernel + BusyBox) and boot it in QEMU.
# Usage: ./build.sh [WORKDIR]   then   ./run.sh [WORKDIR]
set -euo pipefail

KERNEL_TAG="v6.12"
BUSYBOX_TAG="1_36_1"
CROSS="aarch64-linux-gnu-"
HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="${1:-$HERE/work}"
JOBS="$(nproc)"

mkdir -p "$WORK"
cd "$WORK"

[ -d linux ]   || git clone --depth 1 -b "$KERNEL_TAG"  https://github.com/gregkh/linux linux
[ -d busybox ] || git clone --depth 1 -b "$BUSYBOX_TAG" https://github.com/mirror/busybox busybox

# ---- Kernel: tiny config + only what QEMU "virt" needs ----
cd "$WORK/linux"
make ARCH=arm64 CROSS_COMPILE="$CROSS" tinyconfig
./scripts/config \
  -e PRINTK -e TTY -e SERIAL_AMBA_PL011 -e SERIAL_AMBA_PL011_CONSOLE \
  -e BLK_DEV_INITRD -e RD_GZIP -e BINFMT_ELF -e BINFMT_SCRIPT \
  -e DEVTMPFS -e DEVTMPFS_MOUNT -e PROC_FS -e SYSFS -e TMPFS \
  -e UNIX98_PTYS -e MULTIUSER -e FUTEX -e EPOLL -e SIGNALFD -e TIMERFD \
  -e EVENTFD -e SHMEM -e AIO -e POSIX_TIMERS -e FILE_LOCKING \
  -e SMP -e NET -e UNIX -e INET -e PCI -e PCI_HOST_GENERIC \
  -e VIRTIO_MENU -e VIRTIO -e VIRTIO_PCI -e VIRTIO_NET -e NETDEVICES \
  --set-str LOCALVERSION "-said" \
  --set-str DEFAULT_HOSTNAME "said"
make ARCH=arm64 CROSS_COMPILE="$CROSS" olddefconfig
make ARCH=arm64 CROSS_COMPILE="$CROSS" -j"$JOBS" Image

# ---- BusyBox: static userland (shell + core tools) ----
cd "$WORK/busybox"
make CROSS_COMPILE="$CROSS" defconfig
sed -i 's/^# CONFIG_STATIC is not set/CONFIG_STATIC=y/' .config
sed -i 's/^CONFIG_TC=y/# CONFIG_TC is not set/' .config   # breaks on new kernel headers
make CROSS_COMPILE="$CROSS" -j"$JOBS"
rm -rf "$WORK/rootfs"
make CROSS_COMPILE="$CROSS" CONFIG_PREFIX="$WORK/rootfs" install

# ---- Root filesystem ----
cd "$WORK/rootfs"
mkdir -p proc sys dev tmp etc root
cp "$HERE/rootfs/init" init
cp "$HERE/rootfs/etc/motd" etc/motd
chmod +x init
find . -print0 | cpio --null -o -H newc --quiet | gzip -9 > "$WORK/initramfs.cpio.gz"

echo "Done: $WORK/linux/arch/arm64/boot/Image + $WORK/initramfs.cpio.gz"
