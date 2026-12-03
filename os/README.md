# SAID OS

نظام لينكس صغير لمعمارية ARM64 (نفس معمارية الهواتف).
نواة Linux 6.12 + أدوات BusyBox، يعمل على محاكي QEMU.

## المتطلبات (Ubuntu/Debian)
```bash
sudo apt install gcc-aarch64-linux-gnu qemu-system-arm flex bison libssl-dev bc cpio libelf-dev git
```

## البناء والتشغيل
```bash
./build.sh   # يبني النواة والنظام (~10 دقائق)
./run.sh     # يشغّل النظام. للخروج: Ctrl-A ثم X
```

## الملفات
- `build.sh` — يبني النواة و BusyBox والـ initramfs.
- `run.sh` — يشغّل النظام في QEMU.
- `rootfs/init` — أول عملية (PID 1).
- `rootfs/etc/motd` — رسالة الترحيب.
