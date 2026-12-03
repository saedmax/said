#!/usr/bin/env bash
# Boot the built system in QEMU (exit: Ctrl-A then X).
set -euo pipefail
HERE="$(cd "$(dirname "$0")" && pwd)"
WORK="${1:-$HERE/work}"
exec qemu-system-aarch64 -M virt -cpu cortex-a57 -smp 2 -m 512M -nographic \
  -kernel "$WORK/linux/arch/arm64/boot/Image" \
  -initrd "$WORK/initramfs.cpio.gz" \
  -append "console=ttyAMA0 rdinit=/init"
