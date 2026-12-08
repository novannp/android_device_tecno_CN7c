#!/bin/bash
# Builds libcrashdump.so against the Fox tree's bionic headers and ramdisk libc.
set -e
T=/home/builder/fox_16.0
CC=$(ls $T/prebuilts/clang/host/linux-x86/clang-r*/bin/clang | tail -1)
LIBDIR=$(dirname $(ls $T/out/target/product/CN7c/recovery/root/system/lib64/libc.so 2>/dev/null || ls $T/out/target/product/CN7c/obj/SHARED_LIBRARIES/libc_intermediates/libc.so))
B=$T/bionic/libc
$CC --target=aarch64-linux-android34 ${SHARED--fPIC -shared} -O2 -nostdlib -nostdinc \
  -isystem $B/include -isystem $B/kernel/uapi -isystem $B/kernel/uapi/asm-arm64 -isystem $B/kernel/android/uapi \
  -isystem $(dirname $CC)/../lib/clang/*/include \
  -fuse-ld=lld -L$LIBDIR -lc -o "${1:-/tmp/libcrashdump.so}" "${2:-$(dirname $0)/crashdump.c}"
